"""Seed an empty disposable database with synthetic demonstration data.

Every record is invented. The acceptance records below are not real SMTP
activity: no email is sent, and they carry the delivery channel
"synthetic-seed" so they can be told apart from records written by real
delivery. The clicks, lesson views and quiz results are not participant
results. Run this only against an empty, disposable database.
"""

import secrets
from datetime import timedelta

from app import create_app
from app.extensions import db
from app.models import (
    Admin,
    Campaign,
    CampaignRecipient,
    EmailTemplate,
    QuizResult,
    TrackingEvent,
    TrainingResult,
    User,
    utc_now,
)


DEMO_EMAIL = "evidence.admin@example.test"
DEMO_PASSWORD = "Evidence-Only-Password-2026"
SYNTHETIC_CHANNEL = "synthetic-seed"
CAMPAIGN_NAME = "Quarterly awareness exercise (synthetic demonstration)"

# Minutes after the synthetic send time (negative = before it). Each list is
# (event type, minute). Accepted recipients have every interaction after
# their acceptance, except the explicit pre-acceptance example.
TIMELINE = {
    # Accepted, then clicked, continued, viewed the lesson and took the quiz.
    "alex@example.test": [
        ("email_delivered", 0), ("link_clicked", 10), ("form_submitted", 12),
        ("training_viewed", 13), ("quiz_completed", 20),
    ],
    # Accepted, then clicked and opened the lesson without taking the quiz.
    "priya@example.test": [
        ("email_delivered", 0), ("link_clicked", 180), ("training_viewed", 182),
    ],
    # Accepted, no click; opened the lesson and took the quiz the next day.
    "jordan@example.test": [
        ("email_delivered", 0), ("training_viewed", 1440), ("quiz_completed", 1445),
    ],
    # Delivery issue: the send stopped on an error, no acceptance.
    "sam@example.test": [("email_failed", 0)],
    # Activity without any acceptance: a link test before anything was sent.
    "casey@example.test": [("link_clicked", -60)],
    # Pre-acceptance activity: a link test, then a later acceptance only.
    "morgan@example.test": [("link_clicked", -30), ("email_delivered", 1)],
}
QUIZ_SCORES = {"alex@example.test": 4, "jordan@example.test": 5}
LESSON_ONLY = {"priya@example.test"}


def seed():
    app = create_app()
    with app.app_context():
        db.create_all()
        if db.session.scalar(db.select(Admin.admin_id).limit(1)) is not None:
            raise RuntimeError("Evidence seeding requires an empty database")

        admin = Admin(name="Evidence Admin", email=DEMO_EMAIL)
        admin.set_password(DEMO_PASSWORD)
        template = EmailTemplate(
            template_name="Anonymous evidence template",
            subject="Account review required",
            body="Review your account through the supplied link.",
            category="awareness",
        )
        users = [
            User(name="Alex Morgan", email="alex@example.test", department="Finance"),
            User(name="Priya Shah", email="priya@example.test", department="Operations"),
            User(name="Jordan Lee", email="jordan@example.test", department="Technology"),
            User(name="Sam Rivera", email="sam@example.test", department="Support"),
            User(name="Casey Ng", email="casey@example.test", department="Legal"),
            User(name="Morgan Blake", email="morgan@example.test", department="People"),
        ]
        db.session.add_all([admin, template, *users])
        db.session.flush()

        campaign = Campaign(
            campaign_name=CAMPAIGN_NAME,
            template=template,
            admin=admin,
            status="completed",
        )
        db.session.add(campaign)
        db.session.flush()

        # Two days in the past keeps synthetic acceptances out of the
        # rolling-hour delivery limit.
        sent_at = utc_now() - timedelta(days=2)

        def at(minutes):
            return sent_at + timedelta(minutes=minutes)

        for user in users:
            recipient = CampaignRecipient(
                campaign=campaign,
                user=user,
                tracking_token=secrets.token_urlsafe(32),
                created_at=at(-120),
            )
            db.session.add(recipient)
            steps = TIMELINE[user.email]
            for event_type, minutes in steps:
                db.session.add(TrackingEvent(
                    recipient=recipient,
                    event_type=event_type,
                    occurred_at=at(minutes),
                    delivery_channel=SYNTHETIC_CHANNEL if event_type.startswith("email_") else None,
                ))
            times = dict(steps)
            if user.email in QUIZ_SCORES:
                db.session.add_all([
                    TrainingResult(
                        recipient=recipient, completed=True,
                        created_at=at(times["training_viewed"]),
                        completed_at=at(times["quiz_completed"]),
                    ),
                    QuizResult(
                        recipient=recipient, score=QUIZ_SCORES[user.email], total_questions=5,
                        created_at=at(times["quiz_completed"]),
                        completed_at=at(times["quiz_completed"]),
                    ),
                ])
            elif user.email in LESSON_ONLY:
                db.session.add(TrainingResult(
                    recipient=recipient, completed=False,
                    created_at=at(times["training_viewed"]),
                ))
        db.session.commit()

    print(
        "Synthetic demonstration database seeded (not real SMTP activity or "
        f"participant results). Login: {DEMO_EMAIL} / {DEMO_PASSWORD}"
    )


if __name__ == "__main__":
    seed()
