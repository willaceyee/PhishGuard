"""Immediate awareness flow: new campaigns show the awareness page straight after a click."""

import pytest

from app.analytics import outcome_metrics, recipient_risk
from app.extensions import db
from app.models import (
    AWARENESS_FLOW,
    LEGACY_FLOW,
    Campaign,
    CampaignRecipient,
    TrackingEvent,
)
from app.training import QUIZ_QUESTIONS


@pytest.fixture()
def campaign_token(client, auth_headers):
    """Create a campaign through the API (default flow) and return (campaign_id, token)."""
    user = client.post(
        "/api/users", headers=auth_headers,
        json={"name": "Synthetic Person", "email": "synthetic@example.test"},
    ).get_json()["user"]
    client.patch(
        f"/api/users/{user['user_id']}", headers=auth_headers,
        json={"simulation_email_approved": True},
    )
    template = client.post(
        "/api/templates", headers=auth_headers,
        json={"template_name": "Synthetic", "subject": "Review", "body": "Body"},
    ).get_json()["template"]
    campaign = client.post(
        "/api/campaigns", headers=auth_headers,
        json={"campaign_name": "Synthetic awareness test", "template_id": template["template_id"]},
    ).get_json()["campaign"]
    recipient = client.post(
        f"/api/campaigns/{campaign['campaign_id']}/recipients", headers=auth_headers,
        json={"user_ids": [user["user_id"]]},
    ).get_json()["recipients"][0]
    return campaign, recipient["tracking_url"].rsplit("/", 1)[-1]


def event_types(token):
    recipient = db.session.scalar(
        db.select(CampaignRecipient).where(CampaignRecipient.tracking_token == token)
    )
    db.session.refresh(recipient)
    return [event.event_type for event in sorted(recipient.events, key=lambda e: e.event_id)], recipient


def set_flow(campaign_id, flow):
    db.session.get(Campaign, campaign_id).participant_flow = flow
    db.session.commit()


def test_new_campaigns_use_the_immediate_awareness_flow(campaign_token):
    campaign, _ = campaign_token
    assert campaign["participant_flow"] == AWARENESS_FLOW


def test_click_opens_the_awareness_page_and_keeps_every_step_separate(client, campaign_token):
    _, token = campaign_token

    click = client.get(f"/track/{token}")
    assert click.status_code == 302
    assert click.headers["Location"].endswith(f"/simulation/{token}")
    assert event_types(token)[0] == ["link_clicked"]

    page = client.get(click.headers["Location"])
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "You opened a link in a practice phishing email." in html
    assert "does not by itself mean any of your data was taken" in html
    assert f'href="/training/{token}"' in html
    assert "<form" not in html and 'type="password"' not in html
    assert page.headers["Cache-Control"] == "no-store"

    events, recipient = event_types(token)
    assert events == ["link_clicked", "landing_viewed"]
    assert recipient.training_result is None

    client.get(f"/training/{token}")
    events, recipient = event_types(token)
    assert events == ["link_clicked", "landing_viewed", "training_viewed"]
    assert recipient.training_result.completed is False

    answers = {question["id"]: question["correct"] for question in QUIZ_QUESTIONS}
    assert client.post(f"/quiz/{token}", data=answers).status_code == 303
    events, recipient = event_types(token)
    assert events == ["link_clicked", "landing_viewed", "training_viewed", "quiz_completed"]
    assert recipient.training_result.completed is True


def test_each_click_request_records_one_click(client, campaign_token):
    _, token = campaign_token
    client.get(f"/track/{token}")
    client.get(f"/track/{token}")
    assert event_types(token)[0].count("link_clicked") == 2


def test_legacy_campaigns_keep_the_practice_page_and_submission(client, campaign_token):
    campaign, token = campaign_token
    set_flow(campaign["campaign_id"], LEGACY_FLOW)
    html = client.get(f"/simulation/{token}").get_data(as_text=True)
    assert "Verify your account" in html and "/submit" in html
    submitted = client.post(f"/simulation/{token}/submit")
    assert submitted.headers["Location"].endswith(f"/training/{token}")
    assert "form_submitted" in event_types(token)[0]


def test_old_submission_endpoint_still_answers_for_new_campaigns(client, campaign_token):
    _, token = campaign_token
    response = client.post(f"/simulation/{token}/submit")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/training/{token}")


def deliver_and_submit(token):
    recipient = db.session.scalar(
        db.select(CampaignRecipient).where(CampaignRecipient.tracking_token == token)
    )
    for event_type in ("email_delivered", "link_clicked", "form_submitted"):
        db.session.add(TrackingEvent(recipient=recipient, event_type=event_type))
    db.session.commit()
    return recipient


def test_continuation_is_not_applicable_for_awareness_campaigns(campaign_token):
    _, token = campaign_token
    recipient = deliver_and_submit(token)
    metrics = outcome_metrics([recipient])
    assert metrics["continuation"] == {"applicable": False, "accepted": 0}
    assert metrics["unique_submitted"] == 0
    assert metrics["submission_rate"] is None
    assert metrics["unique_clicked"] == 1
    assert metrics["click_through_rate"] == 100.0


def test_risk_keeps_its_weights_and_marks_the_missing_component(campaign_token):
    campaign, token = campaign_token
    recipient = deliver_and_submit(token)

    awareness = recipient_risk(recipient)
    submitted = next(item for item in awareness["factors"] if item["factor"] == "Submitted simulated form")
    assert awareness["flow"] == AWARENESS_FLOW
    assert submitted == {"factor": "Submitted simulated form", "points": 0, "triggered": False, "applicable": False}
    assert awareness["score"] == 25 + 20 + 10

    set_flow(campaign["campaign_id"], LEGACY_FLOW)
    db.session.refresh(recipient)
    legacy = recipient_risk(recipient)
    assert legacy["score"] == min(25 + 45 + 20 + 10, 100)


def test_dashboard_discloses_score_basis_and_flow(client, auth_headers, campaign_token):
    campaign, token = campaign_token
    deliver_and_submit(token)
    body = client.get("/api/dashboard/overview", headers=auth_headers).get_json()
    row = body["campaigns"][0]
    assert row["participant_flow"] == AWARENESS_FLOW
    assert row["submission_rate"] is None
    person = body["user_risks"][0]
    assert person["score_basis"] == AWARENESS_FLOW
    assert person["assessment_flows"] == {LEGACY_FLOW: 0, AWARENESS_FLOW: 1}
    assert body["summary"]["risk_score_bases"] == {LEGACY_FLOW: 0, AWARENESS_FLOW: 1, "mixed": 0}
    assert body["risk_method"]["immediate_awareness_maximum"] == 55
    assert body["risk_method"]["weights"]["submitted"] == 45
