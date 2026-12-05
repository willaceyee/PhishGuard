"""Application and JWT signing secrets, kept in a Git-ignored file and reused across restarts.

Precedence, outside tests:
  1. A valid environment value (SECRET_KEY / JWT_SECRET_KEY) overrides the stored one.
  2. A placeholder, the old code default, or a too-short environment value is ignored with a warning.
  3. Otherwise the value stored in instance/secrets.env is used.
  4. With neither, the app refuses to start.
Test configurations (TESTING=True) use their own values and never read or write the file.
SENDING_PROFILE_ENCRYPTION_KEY is deliberately not handled here.

Create the file once, from backend/:  python -m app.app_secrets --init
Values are never printed; only names and sources are reported.
"""

import os
import secrets
import sys
from pathlib import Path

SECRET_NAMES = ("SECRET_KEY", "JWT_SECRET_KEY")
FILE_NAME = "secrets.env"
MIN_LENGTH = 32
INSTANCE_PATH = Path(__file__).resolve().parent.parent / "instance"
# Known non-secret values: the old code default and the .env.example placeholders.
PLACEHOLDERS = {
    "dev-only-change-me-before-deployment-2026",
    "replace-with-a-long-random-value",
    "replace-with-a-different-long-random-value",
    "change-me",
}


class SecretsError(RuntimeError):
    pass


def secrets_path(instance_path=INSTANCE_PATH):
    return Path(instance_path) / FILE_NAME


def usable(value):
    return isinstance(value, str) and len(value) >= MIN_LENGTH and value.strip().lower() not in PLACEHOLDERS


def read_stored(path):
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() in SECRET_NAMES:
            values[name.strip()] = value.strip()
    return values


def init_secrets(instance_path=INSTANCE_PATH):
    """Write new random keys once. Refuses to replace an existing file."""
    path = secrets_path(instance_path)
    if path.exists():
        raise SecretsError(f"{path} already exists; it is reused as is and never overwritten.")
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# PhishGuard signing secrets. Git-ignored. Do not share or commit."]
    lines += [f"{name}={secrets.token_urlsafe(48)}" for name in SECRET_NAMES]
    with open(path, "x", encoding="utf-8") as handle:  # "x": never overwrite, even in a race
        handle.write("\n".join(lines) + "\n")
    return path


def resolve_secrets(environ=os.environ, instance_path=INSTANCE_PATH):
    """Return (values, report). report lists names, sources and warnings, never values."""
    path = secrets_path(instance_path)
    stored = read_stored(path)
    values, report = {}, []
    for name in SECRET_NAMES:
        from_env = environ.get(name)
        if from_env is not None and usable(from_env):
            values[name] = from_env
            note = " (overrides the stored value)" if usable(stored.get(name)) and stored[name] != from_env else ""
            report.append(f"{name}: from environment{note}")
            continue
        if from_env is not None:
            report.append(f"{name}: WARNING environment value is a placeholder or too short; ignored")
        if usable(stored.get(name)):
            values[name] = stored[name]
            report.append(f"{name}: from {path.name}")
        else:
            raise SecretsError(
                f"No usable {name}. Create the secrets file once, from backend/: python -m app.app_secrets --init"
            )
    if values["SECRET_KEY"] == values["JWT_SECRET_KEY"]:
        raise SecretsError("SECRET_KEY and JWT_SECRET_KEY must be different.")
    return values, report


if __name__ == "__main__":
    if sys.argv[1:] != ["--init"]:
        raise SystemExit("Usage: python -m app.app_secrets --init")
    try:
        created = init_secrets()
    except SecretsError as error:
        raise SystemExit(str(error))
    print(f"Created {created} with new SECRET_KEY and JWT_SECRET_KEY (values not shown).")
