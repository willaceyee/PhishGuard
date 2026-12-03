import pytest

from app.extensions import db
from app.models import Admin, CampaignRecipient, QuizResult, TrackingEvent, User
from scripts import seed_evidence


@pytest.fixture()
def seeded(app, monkeypatch):
    monkeypatch.setattr(seed_evidence, "create_app", lambda: app)
    seed_evidence.seed()
    return {
        recipient.user.email: sorted(recipient.events, key=lambda event: event.occurred_at)
        for recipient in db.session.scalars(db.select(CampaignRecipient)).all()
    }


def test_evidence_seed_is_anonymous_and_uses_five_question_results(seeded):
    emails = [
        *db.session.scalars(db.select(Admin.email)).all(),
        *db.session.scalars(db.select(User.email)).all(),
    ]
    results = db.session.scalars(
        db.select(QuizResult).order_by(QuizResult.score)
    ).all()

    assert emails
    assert all(email.endswith("@example.test") for email in emails)
    assert [(result.score, result.total_questions) for result in results] == [
        (4, 5),
        (5, 5),
    ]


def test_seeded_delivery_records_are_labelled_synthetic(seeded):
    delivery = db.session.scalars(
        db.select(TrackingEvent).where(TrackingEvent.event_type.like("email_%"))
    ).all()
    assert delivery
    assert {event.delivery_channel for event in delivery} == {seed_evidence.SYNTHETIC_CHANNEL}
    assert "synthetic" in seed_evidence.CAMPAIGN_NAME


def test_seeded_timeline_puts_interactions_after_acceptance(seeded):
    for email in ("alex@example.test", "priya@example.test", "jordan@example.test"):
        events = seeded[email]
        assert events[0].event_type == "email_delivered"
        assert all(event.occurred_at > events[0].occurred_at for event in events[1:])


def test_seed_includes_delivery_issue_unaccepted_and_pre_acceptance_examples(seeded):
    types = {email: [event.event_type for event in events] for email, events in seeded.items()}
    assert types["sam@example.test"] == ["email_failed"]
    assert types["casey@example.test"] == ["link_clicked"]
    assert types["morgan@example.test"] == ["link_clicked", "email_delivered"]


def test_seed_refuses_a_database_that_already_has_an_administrator(seeded):
    with pytest.raises(RuntimeError, match="empty database"):
        seed_evidence.seed()
