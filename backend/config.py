import os
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Config:
    # Resolved in create_app from the environment or instance/secrets.env; see app/app_secrets.py.
    SECRET_KEY = None
    JWT_SECRET_KEY = None
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/phishguard"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CORS_ORIGINS = tuple(
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    )
    ML_MODEL_PATH = os.getenv(
        "ML_MODEL_PATH",
        str(PROJECT_ROOT / "ml_model" / "artifacts" / "phishguard_url_model.joblib"),
    )
    PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:5000").rstrip("/")
    MAIL_DELIVERY_ENABLED = os.getenv("MAIL_DELIVERY_ENABLED", "0") == "1"
    MAIL_HOST = os.getenv("MAIL_HOST", "127.0.0.1")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "1025"))
    MAIL_FROM = os.getenv("MAIL_FROM", "simulation@phishguard.test")
    MAX_CAMPAIGN_RECIPIENTS = int(os.getenv("MAX_CAMPAIGN_RECIPIENTS", "25"))
    MAX_EMAILS_PER_HOUR = int(os.getenv("MAX_EMAILS_PER_HOUR", "50"))
    SENDING_PROFILE_ENCRYPTION_KEY = os.getenv("SENDING_PROFILE_ENCRYPTION_KEY", "")
    EMAIL_INSPECTION_MAX_BYTES = int(os.getenv("EMAIL_INSPECTION_MAX_BYTES", "1000000"))
    EMAIL_INSPECTION_MAX_PARTS = 100
    EMAIL_INSPECTION_MAX_TEXT_CHARS = 200_000
    EMAIL_INSPECTION_MAX_HEADERS = 300
    EMAIL_INSPECTION_MAX_LINKS_COLLECTED = 500
    EMAIL_INSPECTION_MAX_LINKS_ANALYSED = 25
    # Authentication-Results from these receiving servers are labelled "reported by
    # your mail server" (still not verified by PhishGuard). Empty: every result is a claim.
    EMAIL_TRUSTED_AUTHSERV_IDS = tuple(
        value.strip().lower()
        for value in os.getenv("EMAIL_TRUSTED_AUTHSERV_IDS", "").split(",")
        if value.strip()
    )
    GMAIL_MAX_CAMPAIGN_RECIPIENTS = 10
    GMAIL_MAX_EMAILS_PER_HOUR = 20


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test-app-secret-key-longer-than-thirty-two-bytes"
    JWT_SECRET_KEY = "test-secret-key-longer-than-thirty-two-bytes"
    PUBLIC_BASE_URL = "http://localhost"
    MAIL_DELIVERY_ENABLED = True
    MAX_CAMPAIGN_RECIPIENTS = 5
    MAX_EMAILS_PER_HOUR = 10
    SENDING_PROFILE_ENCRYPTION_KEY = Fernet.generate_key().decode()
