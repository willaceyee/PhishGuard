from collections import defaultdict

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import AWARENESS_FLOW, LEGACY_FLOW, Campaign, CampaignRecipient, User


analytics = Blueprint("analytics", __name__, url_prefix="/api/dashboard")


def percentage(numerator, denominator):
    """None when there is no denominator: unavailable, not 0%."""
    return round((numerator / denominator) * 100, 1) if denominator else None


RISK_WEIGHTS = {"clicked": 25, "submitted": 45, "training_incomplete": 20, "quiz_gap_maximum": 10}


def recipient_event_types(recipient):
    return {event.event_type for event in recipient.events}


def continuation_applies(recipient):
    """Only the legacy practice page has a continuation (form submission) step."""
    return recipient.campaign.participant_flow == LEGACY_FLOW


def recipient_risk(recipient):
    event_types = recipient_event_types(recipient)
    applies = continuation_applies(recipient)
    clicked = "link_clicked" in event_types
    # Weights are unchanged. Immediate-awareness assignments have no submission
    # step, so that component is not applicable (0 points), never "passed".
    submitted = applies and "form_submitted" in event_types
    training_completed = bool(
        recipient.training_result and recipient.training_result.completed
    )
    quiz_percentage = (
        recipient.quiz_result.percentage if recipient.quiz_result is not None else None
    )

    factors = [
        {
            "factor": "Clicked simulation link",
            "points": RISK_WEIGHTS["clicked"] if clicked else 0,
            "triggered": clicked,
        },
        {
            "factor": "Submitted simulated form",
            "points": RISK_WEIGHTS["submitted"] if submitted else 0,
            "triggered": submitted,
            "applicable": applies,
        },
        {
            "factor": "Training incomplete",
            "points": RISK_WEIGHTS["training_incomplete"] if not training_completed else 0,
            "triggered": not training_completed,
        },
        {
            "factor": "Quiz knowledge gap",
            "points": RISK_WEIGHTS["quiz_gap_maximum"] if quiz_percentage is None else round((100 - quiz_percentage) * 0.1),
            "triggered": quiz_percentage is None or quiz_percentage < 100,
        },
    ]
    score = min(sum(factor["points"] for factor in factors), 100)
    band = "high" if score >= 60 else "medium" if score >= 30 else "low"
    return {
        "flow": recipient.campaign.participant_flow,
        "score": score,
        "band": band,
        "clicked": clicked,
        "submitted": submitted,
        "training_completed": training_completed,
        "quiz_percentage": quiz_percentage,
        "factors": factors,
    }


# Dashboard metrics follow docs/dashboard_metric_definitions.md. Every count is
# of recipient assignments; rates use only assignments the mail server
# accepted, and only activity at or after that assignment's first acceptance.
OUTCOME_EVENTS = {
    "clicked": "link_clicked",
    "submitted": "form_submitted",
    # No lesson-completion event exists: submit_quiz is the only place that
    # marks training complete, so its quiz_completed event times the outcome.
    "training_completed": "quiz_completed",
}
OUTSIDE_RATES = ("before_acceptance", "no_acceptance", "timing_not_recorded")


def assignment_outcomes(recipient):
    times = defaultdict(list)
    for event in recipient.events:
        times[event.event_type].append(event.occurred_at)
    accepted_at = min(times["email_delivered"], default=None)
    if accepted_at is not None:
        delivery = "accepted"
    elif times["email_failed"]:
        delivery = "delivery_issue"
    else:
        delivery = "not_sent"
    applies = continuation_applies(recipient)
    untimed_training = bool(
        (recipient.training_result and recipient.training_result.completed)
        or recipient.quiz_result
    )

    outcomes = {}
    for name, event_type in OUTCOME_EVENTS.items():
        if name == "submitted" and not applies:
            continue
        seen = times[event_type]
        if not seen and not (name == "training_completed" and untimed_training):
            continue
        if accepted_at is None:
            placements = {"no_acceptance"}
        elif not seen:
            placements = {"timing_not_recorded"}
        else:
            placements = set()
            if max(seen) >= accepted_at:
                placements.add("after")
            if min(seen) < accepted_at:
                placements.add("before_acceptance")
        outcomes[name] = placements

    return {
        "delivery": delivery,
        "continuation_applies": applies,
        "acceptance_records": len(times["email_delivered"]),
        "delivery_issue_records": len(times["email_failed"]),
        "outcomes": outcomes,
        "quiz_percentage": (
            recipient.quiz_result.percentage if recipient.quiz_result is not None else None
        ),
    }


def outcome_metrics(recipients):
    rows = [assignment_outcomes(recipient) for recipient in recipients]
    accepted = sum(row["delivery"] == "accepted" for row in rows)

    def count(name, placement):
        return sum(placement in row["outcomes"].get(name, ()) for row in rows)

    clicked = count("clicked", "after")
    submitted = count("submitted", "after")
    # Continuation is only measured where the flow has that step (legacy campaigns).
    continuation_accepted = sum(
        row["delivery"] == "accepted" and row["continuation_applies"] for row in rows
    )
    completed = count("training_completed", "after")
    quiz_percentages = [
        row["quiz_percentage"]
        for row in rows
        if "after" in row["outcomes"].get("training_completed", ())
        and row["quiz_percentage"] is not None
    ]
    return {
        "delivery": {
            "accepted": accepted,
            "delivery_issue": sum(row["delivery"] == "delivery_issue" for row in rows),
            "not_sent": sum(row["delivery"] == "not_sent" for row in rows),
            "acceptance_records": sum(row["acceptance_records"] for row in rows),
            "delivery_issue_records": sum(row["delivery_issue_records"] for row in rows),
        },
        "unique_clicked": clicked,
        "unique_submitted": submitted,
        "training_completed": completed,
        "click_through_rate": percentage(clicked, accepted),
        "submission_rate": percentage(submitted, continuation_accepted),
        "continuation": {
            "applicable": any(row["continuation_applies"] for row in rows),
            "accepted": continuation_accepted,
        },
        "training_completion_rate": percentage(completed, accepted),
        "quiz_responses": len(quiz_percentages),
        "average_quiz_percentage": (
            round(sum(quiz_percentages) / len(quiz_percentages), 1)
            if quiz_percentages
            else None
        ),
        "outside_rates": {
            placement: {name: count(name, placement) for name in OUTCOME_EVENTS}
            for placement in OUTSIDE_RATES
        },
    }


def campaign_metrics(campaign):
    return {
        "campaign_id": campaign.campaign_id,
        "campaign_name": campaign.campaign_name,
        "status": campaign.status,
        "participant_flow": campaign.participant_flow,
        "recipient_count": len(campaign.recipients),
        **outcome_metrics(campaign.recipients),
    }


def aggregate_user_risks(recipients):
    by_user = defaultdict(list)
    for recipient in recipients:
        by_user[recipient.user_id].append(recipient_risk(recipient))

    users = db.session.scalars(
        db.select(User).where(User.user_id.in_(by_user.keys()))
    ).all() if by_user else []
    results = []
    for user in users:
        assessments = by_user[user.user_id]
        flows = {flow: sum(item["flow"] == flow for item in assessments) for flow in (LEGACY_FLOW, AWARENESS_FLOW)}
        # Scores from the two flows have different maximums, so say which one a score comes from.
        basis = "mixed" if all(flows.values()) else (LEGACY_FLOW if flows[LEGACY_FLOW] else AWARENESS_FLOW)
        score = round(sum(item["score"] for item in assessments) / len(assessments))
        band = "high" if score >= 60 else "medium" if score >= 30 else "low"
        results.append(
            {
                "user_id": user.user_id,
                "name": user.name,
                "email": user.email,
                "department": user.department,
                "risk_score": score,
                "risk_band": band,
                "campaigns_assessed": len(assessments),
                "assessment_flows": flows,
                "score_basis": basis,
                "clicked_campaigns": sum(item["clicked"] for item in assessments),
                "submitted_campaigns": sum(item["submitted"] for item in assessments),
                "completed_training": sum(
                    item["training_completed"] for item in assessments
                ),
                "average_quiz_percentage": (
                    round(
                        sum(
                            item["quiz_percentage"]
                            for item in assessments
                            if item["quiz_percentage"] is not None
                        )
                        / sum(item["quiz_percentage"] is not None for item in assessments),
                        1,
                    )
                    if any(item["quiz_percentage"] is not None for item in assessments)
                    else None
                ),
            }
        )
    return sorted(results, key=lambda item: (-item["risk_score"], item["name"].lower()))


@analytics.get("/overview")
@jwt_required()
def overview():
    campaigns = db.session.scalars(
        db.select(Campaign).order_by(Campaign.created_at.desc())
    ).unique().all()
    recipients = db.session.scalars(db.select(CampaignRecipient)).all()
    campaign_rows = [campaign_metrics(campaign) for campaign in campaigns]

    user_risks = aggregate_user_risks(recipients)

    return jsonify(
        summary={
            "total_campaigns": len(campaigns),
            "total_users": db.session.scalar(db.select(db.func.count(User.user_id))),
            "total_recipients": len(recipients),
            "people_assigned": len({recipient.user_id for recipient in recipients}),
            **outcome_metrics(recipients),
            "high_risk_users": sum(item["risk_band"] == "high" for item in user_risks),
            "risk_score_bases": {
                basis: sum(item["score_basis"] == basis for item in user_risks)
                for basis in (LEGACY_FLOW, AWARENESS_FLOW, "mixed")
            },
        },
        campaigns=campaign_rows,
        user_risks=user_risks,
        risk_method={
            "high_threshold": 60,
            "medium_threshold": 30,
            "weights": RISK_WEIGHTS,
            "submission_applies_to": LEGACY_FLOW,
            # Without the submission component a score cannot exceed this.
            "immediate_awareness_maximum": 100 - RISK_WEIGHTS["submitted"],
        },
    )
