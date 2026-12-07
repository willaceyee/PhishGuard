import subprocess
from pathlib import Path

import pytest

from app import create_app
from app.app_secrets import SecretsError, init_secrets, read_stored, resolve_secrets, secrets_path

VALID = "v" * 40
OTHER = "w" * 40


def test_init_writes_two_distinct_random_keys_once(tmp_path):
    path = init_secrets(tmp_path)
    stored = read_stored(path)
    assert set(stored) == {"SECRET_KEY", "JWT_SECRET_KEY"}
    assert stored["SECRET_KEY"] != stored["JWT_SECRET_KEY"]
    assert all(len(value) >= 32 for value in stored.values())
    with pytest.raises(SecretsError, match="never overwritten"):
        init_secrets(tmp_path)
    assert read_stored(path) == stored


def test_repeated_starts_reuse_the_stored_keys(tmp_path):
    init_secrets(tmp_path)
    first, _ = resolve_secrets({}, tmp_path)
    second, report = resolve_secrets({}, tmp_path)
    assert first == second == read_stored(secrets_path(tmp_path))
    assert report == ["SECRET_KEY: from secrets.env", "JWT_SECRET_KEY: from secrets.env"]


@pytest.mark.parametrize("placeholder", [
    "replace-with-a-long-random-value", "dev-only-change-me-before-deployment-2026", "short", "",
])
def test_placeholder_environment_values_do_not_override_stored_keys(tmp_path, placeholder):
    init_secrets(tmp_path)
    values, report = resolve_secrets({"SECRET_KEY": placeholder, "JWT_SECRET_KEY": placeholder}, tmp_path)
    assert values == read_stored(secrets_path(tmp_path))
    assert report[0].startswith("SECRET_KEY: WARNING") and report[1] == "SECRET_KEY: from secrets.env"


def test_valid_environment_values_override_and_say_so(tmp_path):
    init_secrets(tmp_path)
    values, report = resolve_secrets({"SECRET_KEY": VALID, "JWT_SECRET_KEY": OTHER}, tmp_path)
    assert values == {"SECRET_KEY": VALID, "JWT_SECRET_KEY": OTHER}
    assert report == ["SECRET_KEY: from environment (overrides the stored value)",
                      "JWT_SECRET_KEY: from environment (overrides the stored value)"]


def test_refuses_without_usable_keys_or_with_identical_keys(tmp_path):
    with pytest.raises(SecretsError, match="app.app_secrets --init"):
        resolve_secrets({}, tmp_path)
    with pytest.raises(SecretsError, match="must be different"):
        resolve_secrets({"SECRET_KEY": VALID, "JWT_SECRET_KEY": VALID}, tmp_path)


def test_reports_never_contain_secret_values(tmp_path):
    init_secrets(tmp_path)
    stored = read_stored(secrets_path(tmp_path))
    _, report = resolve_secrets({"SECRET_KEY": "replace-with-a-long-random-value"}, tmp_path)
    text = "\n".join(report)
    assert all(value not in text for value in stored.values())


def test_app_uses_stored_keys_outside_tests(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    init_secrets(tmp_path)

    class LiveConfig:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'live.db').as_posix()}"
        CORS_ORIGINS = ()

    monkeypatch.setattr("flask.Flask.auto_find_instance_path", lambda self: str(tmp_path))
    app = create_app(LiveConfig)
    assert app.config["SECRET_KEY"] == read_stored(secrets_path(tmp_path))["SECRET_KEY"]
    assert app.config["JWT_SECRET_KEY"] == read_stored(secrets_path(tmp_path))["JWT_SECRET_KEY"]


def test_test_configuration_never_touches_the_secrets_file(app):
    assert app.config["TESTING"] is True
    assert app.config["SECRET_KEY"].startswith("test-")
    assert "SECRETS_REPORT" not in app.config


def test_the_secrets_file_is_ignored_by_git():
    backend = Path(__file__).resolve().parent.parent
    result = subprocess.run(["git", "check-ignore", "-q", "instance/secrets.env"], cwd=backend)
    assert result.returncode == 0
