"""Acceptance examples from docs/dashboard_metric_definitions.md."""

import secrets
from datetime import datetime, timedelta, timezone

import pytest

from app.analytics import outcome_metrics
from app.extensions import db
from app.models import (
    AWARENESS_FLOW,
    LEGACY_FLOW,
    Admin,
    Campaign,
    CampaignRecipient,
    EmailTemplate,
    QuizResult,
    TrackingEvent,
    TrainingResult,
    User,
)

T0 = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)


def t(minutes):
    return T0 + timedelta(minutes=minutes)


@pytest.fixture()
def make(app):
    admin = Admin(name="Metrics Admin", email="metrics@example.test")
    admin.set_password("metrics-password-123")
    template = EmailTemplate(template_name="Metrics", subject="Review", body="Body")
    db.session.add_all([admin, template])
    db.session.flush()
    counter = iter(range(1000))

    # The definition examples were written for the legacy practice-page flow.
    def campaign(*timelines, name="Metrics campaign", users=None, flow=LEGACY_FLOW):
        item = Campaign(campaign_name=name, template=template, admin=admin, participant_flow=flow)
        db.session.add(item)
        recipients = []
        for index, events in enumerate(timelines):
            user = users[index] if users else User(
                name=f"Person {next(counter)}", email=f"p{next(counter)}@example.test"
            )
            recipient = CampaignRecipient(
                campaign=item, user=user, tracking_token=secrets.token_urlsafe(16)
            )
            db.session.add(recipient)
            for event_type, minutes in events:
                db.session.add(TrackingEvent(
                    recipient=recipient, event_type=event_type, occurred_at=t(minutes)
                ))
            recipients.append(recipient)
        db.session.commit()
        return recipients

    return campaign


def outside(metrics, placement, name):
    return metrics["outside_rates"][placement][name]


def test_no_emails_sent_leaves_rates_unavailable(make):
    metrics = outcome_metrics(make([], [], []))
    assert metrics["delivery"] == {
        "accepted": 0, "delivery_issue": 0, "not_sent": 3,
        "acceptance_records": 0, "delivery_issue_records": 0,
    }
    assert metrics["click_through_rate"] is None
    assert metrics["submission_rate"] is None
    assert metrics["training_completion_rate"] is None
    assert metrics["average_quiz_percentage"] is None


def test_delivery_issue_then_retry_counts_one_accepted_assignment(make):
    metrics = outcome_metrics(make([("email_failed", 0), ("email_delivered", 5), ("link_clicked", 6)]))
    assert metrics["delivery"]["accepted"] == 1
    assert metrics["delivery"]["delivery_issue"] == 0
    assert metrics["delivery"]["acceptance_records"] == 1
    assert metrics["delivery"]["delivery_issue_records"] == 1
    assert metrics["unique_clicked"] == 1


def test_later_delivery_issue_never_erases_an_acceptance(make):
    metrics = outcome_metrics(make([("email_delivered", 0), ("email_failed", 5)]))
    assert metrics["delivery"]["accepted"] == 1
    assert metrics["delivery"]["delivery_issue"] == 0


def test_duplicate_acceptance_counts_once_from_the_first_time(make):
    metrics = outcome_metrics(make([("email_delivered", 0), ("link_clicked", 3), ("email_delivered", 5)]))
    assert metrics["delivery"]["accepted"] == 1
    assert metrics["delivery"]["acceptance_records"] == 2
    assert metrics["unique_clicked"] == 1
    assert outside(metrics, "before_acceptance", "clicked") == 0


def test_click_before_acceptance_stays_out_of_the_rate(make):
    metrics = outcome_metrics(make([("link_clicked", 0), ("email_delivered", 5)]))
    assert metrics["unique_clicked"] == 0
    assert metrics["click_through_rate"] == 0.0
    assert outside(metrics, "before_acceptance", "clicked") == 1


def test_repeated_clicks_after_acceptance_count_once(make):
    metrics = outcome_metrics(make(
        [("email_delivered", 0), ("link_clicked", 5), ("link_clicked", 9)],
        [("email_delivered", 0)],
    ))
    assert metrics["unique_clicked"] == 1
    assert metrics["click_through_rate"] == 50.0


def test_clicks_before_and_after_count_once_each_side(make):
    metrics = outcome_metrics(make([("link_clicked", 0), ("email_delivered", 5), ("link_clicked", 9)]))
    assert metrics["unique_clicked"] == 1
    assert outside(metrics, "before_acceptance", "clicked") == 1


def test_click_at_the_acceptance_time_counts_as_after(make):
    metrics = outcome_metrics(make([("email_delivered", 5), ("link_clicked", 5)]))
    assert metrics["unique_clicked"] == 1


def test_activity_with_no_acceptance_is_reported_separately(make):
    metrics = outcome_metrics(make(
        [("link_clicked", 0), ("form_submitted", 2)],
        [("email_failed", 0), ("link_clicked", 4)],
    ))
    assert metrics["delivery"]["not_sent"] == 1
    assert metrics["delivery"]["delivery_issue"] == 1
    assert metrics["unique_clicked"] == 0
    assert metrics["click_through_rate"] is None
    assert outside(metrics, "no_acceptance", "clicked") == 2
    assert outside(metrics, "no_acceptance", "submitted") == 1


def test_missing_quiz_result_is_not_a_zero(make):
    first, _second = make(
        [("email_delivered", 0), ("quiz_completed", 10)],
        [("email_delivered", 0)],
    )
    db.session.add(QuizResult(recipient=first, score=4, total_questions=5))
    db.session.commit()
    metrics = outcome_metrics([first, _second])
    assert metrics["quiz_responses"] == 1
    assert metrics["average_quiz_percentage"] == 80.0
    assert metrics["training_completed"] == 1
    assert metrics["training_completion_rate"] == 50.0


def test_training_without_a_timed_event_is_timing_not_recorded(make):
    (recipient,) = make([("email_delivered", 0)])
    db.session.add(TrainingResult(recipient=recipient, completed=True))
    db.session.commit()
    metrics = outcome_metrics([recipient])
    assert metrics["training_completed"] == 0
    assert outside(metrics, "timing_not_recorded", "training_completed") == 1


def test_retaken_quiz_uses_latest_score_and_counts_once(make):
    (recipient,) = make([("email_delivered", 0), ("quiz_completed", 10), ("quiz_completed", 20)])
    db.session.add(QuizResult(recipient=recipient, score=5, total_questions=5))
    db.session.commit()
    metrics = outcome_metrics([recipient])
    assert metrics["training_completed"] == 1
    assert metrics["quiz_responses"] == 1
    assert metrics["average_quiz_percentage"] == 100.0


def test_same_person_in_two_campaigns_counts_assignments_and_people(client, auth_headers, make):
    person = User(name="Pat Example", email="pat@example.test")
    make([("email_delivered", 0), ("link_clicked", 5)], name="Campaign X", users=[person])
    make([("email_delivered", 0)], name="Campaign Y", users=[person])

    body = client.get("/api/dashboard/overview", headers=auth_headers).get_json()
    summary = body["summary"]
    assert summary["total_recipients"] == 2
    assert summary["people_assigned"] == 1
    assert summary["delivery"]["accepted"] == 2
    assert summary["unique_clicked"] == 1
    assert summary["click_through_rate"] == 50.0
    rates = {row["campaign_name"]: row["click_through_rate"] for row in body["campaigns"]}
    assert rates == {"Campaign X": 100.0, "Campaign Y": 0.0}
    (pat,) = [user for user in body["user_risks"] if user["name"] == "Pat Example"]
    assert (pat["campaigns_assessed"], pat["clicked_campaigns"]) == (2, 1)
