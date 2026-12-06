"""Sign-in limits against the real stack: serve.py (waitress) in a subprocess with a temporary SQLite file."""

import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
EMAIL, PASSWORD = "admin@example.com", "live-test-password-123"
ROUNDS = 3


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def environment(db_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SECRET_KEY", "JWT_SECRET_KEY", "DATABASE_URL"))}
    env.update(
        DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
        SECRET_KEY=secrets.token_urlsafe(48), JWT_SECRET_KEY=secrets.token_urlsafe(48),
        MAIL_DELIVERY_ENABLED="0", FLASK_DEBUG="0", PUBLIC_BASE_URL="http://localhost",
    )
    return env


SETUP = """
from app import create_app
from app.extensions import db
from app.models import Admin
app = create_app()
with app.app_context():
    db.create_all()
    admin = Admin(name="Live", email="{email}")
    admin.set_password("{password}")
    db.session.add(admin)
    db.session.commit()
"""


def run_serve(env, *args):
    return subprocess.run([sys.executable, "serve.py", *args], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=60)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("live") / "live.db"
    env = environment(db_path)
    subprocess.run([sys.executable, "-c", SETUP.format(email=EMAIL, password=PASSWORD)],
                   cwd=BACKEND, env=env, check=True, timeout=60)
    admin_port, public_port = free_port(), free_port()
    log_path = db_path.with_suffix(".log")
    log_file = open(log_path, "w", encoding="utf-8")  # a file, not an unread pipe that could fill and block
    process = subprocess.Popen([sys.executable, "serve.py", "--admin-port", str(admin_port),
                                "--public-port", str(public_port)], cwd=BACKEND, env=env,
                               stdout=log_file, stderr=subprocess.STDOUT, text=True)
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{admin_port}/", timeout=1)
            break
        except OSError:
            time.sleep(0.2)
    else:
        process.kill()
        log_file.close()
        pytest.fail("serve.py did not start: " + log_path.read_text(encoding="utf-8"))
    yield {"admin": f"http://127.0.0.1:{admin_port}", "public": f"http://127.0.0.1:{public_port}",
           "db": db_path, "env": env, "log": log_path}
    process.terminate()
    process.wait(timeout=10)
    log_file.close()


@pytest.fixture(autouse=True)
def clean_limits(server):
    result = run_serve(server["env"], "--clear-login-limits")
    assert result.returncode == 0, result.stdout + result.stderr
    yield


def post(url, body):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers)


def simultaneously(url, bodies):
    barrier = threading.Barrier(len(bodies))

    def send(body):
        barrier.wait()
        return post(url, body)

    with ThreadPoolExecutor(len(bodies)) as pool:
        return [status for status, _ in pool.map(send, bodies)]


def stored(db_path, where):
    with sqlite3.connect(db_path) as connection:
        return connection.execute(f"SELECT COUNT(*) FROM login_attempts WHERE {where}").fetchone()[0]


@pytest.mark.parametrize("round_number", range(ROUNDS))
def test_30_simultaneous_failures_for_one_email_allow_exactly_5_checks(server, round_number):
    statuses = simultaneously(server["admin"] + "/api/auth/login", [{"email": EMAIL, "password": "wrong"}] * 30)
    assert statuses.count(401) == 5 and statuses.count(429) == 25, statuses
    assert stored(server["db"], "bucket = 'account' AND state = 'failed'") == 5
    assert stored(server["db"], "state = 'pending'") == 0


@pytest.mark.parametrize("round_number", range(ROUNDS))
def test_50_simultaneous_failures_over_10_emails_respect_both_limits(server, round_number):
    bodies = [{"email": f"user{index % 10}@example.com", "password": "wrong"} for index in range(50)]
    statuses = simultaneously(server["admin"] + "/api/auth/login", bodies)
    assert statuses.count(401) == 20 and statuses.count(429) == 30, statuses
    per_email = {}
    for body, status in zip(bodies, statuses):
        per_email[body["email"]] = per_email.get(body["email"], 0) + (status == 401)
    assert max(per_email.values()) <= 5
    assert stored(server["db"], "bucket = 'address' AND state = 'failed'") == 20


@pytest.mark.parametrize("round_number", range(ROUNDS))
def test_five_simultaneous_successful_sign_ins_all_succeed_and_leave_no_records(server, round_number):
    statuses = simultaneously(server["admin"] + "/api/auth/login", [{"email": EMAIL, "password": PASSWORD}] * 5)
    assert statuses == [200] * 5
    assert stored(server["db"], "1=1") == 0


@pytest.mark.parametrize("round_number", range(ROUNDS))
def test_more_than_five_simultaneous_successes_wait_one_second_not_fifteen_minutes(server, round_number):
    url = server["admin"] + "/api/auth/login"
    barrier = threading.Barrier(12)

    def send(_):
        barrier.wait()
        return post(url, {"email": EMAIL, "password": PASSWORD})

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(send, range(12)))
    statuses = [status for status, _ in results]
    assert statuses.count(200) >= 5 and set(statuses) <= {200, 429}
    assert all(headers["Retry-After"] == "1" for status, headers in results if status == 429)
    assert stored(server["db"], "1=1") == 0
    assert post(url, {"email": EMAIL, "password": PASSWORD})[0] == 200


@pytest.mark.parametrize("round_number", range(ROUNDS))
def test_a_correct_password_racing_29_guesses(server, round_number):
    bodies = [{"email": EMAIL, "password": PASSWORD}] + [{"email": EMAIL, "password": "wrong"}] * 29
    statuses = simultaneously(server["admin"] + "/api/auth/login", bodies)
    failures = statuses[1:].count(401)
    if statuses[0] == 200:
        # Up to 4 guesses checked before the success, then a fresh allowance of 5 after it cleared the account.
        assert failures <= 9
    else:
        assert statuses[0] == 429 and failures == 5
    assert statuses.count(401) + statuses.count(200) + statuses.count(429) == 30
    assert stored(server["db"], "state = 'pending'") == 0


def test_a_short_database_lock_is_waited_out(server):
    holder = sqlite3.connect(server["db"], timeout=1, isolation_level=None, check_same_thread=False)
    holder.execute("BEGIN IMMEDIATE")
    threading.Timer(1.0, holder.rollback).start()
    status, _ = post(server["admin"] + "/api/auth/login", {"email": EMAIL, "password": "wrong"})
    holder.close()
    assert status == 401


def test_a_long_database_lock_returns_503_and_checks_nothing(server):
    holder = sqlite3.connect(server["db"], timeout=1, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        started = time.time()
        status, headers = post(server["admin"] + "/api/auth/login", {"email": EMAIL, "password": PASSWORD})
        waited = time.time() - started
    finally:
        holder.rollback()
        holder.close()
    assert status == 503 and headers["Retry-After"] == "5"
    assert 4 <= waited < 15
    assert stored(server["db"], "1=1") == 0
    assert post(server["admin"] + "/api/auth/login", {"email": EMAIL, "password": PASSWORD})[0] == 200


def test_the_public_listener_rejects_authentication_routes(server):
    for path in ("/api/auth/login", "/api/auth/bootstrap", "/api/auth/change-password"):
        assert post(server["public"] + path, {"email": EMAIL, "password": PASSWORD})[0] == 404
    assert stored(server["db"], "1=1") == 0


def test_recovery_command_clears_one_account_and_prints_no_secrets(server):
    simultaneously(server["admin"] + "/api/auth/login", [{"email": EMAIL, "password": "wrong"}] * 6)
    result = run_serve(server["env"], "--clear-login-limits", "--email", " Admin@Example.com ")
    assert result.returncode == 0
    assert result.stdout.strip() == "Cleared 5 sign-in limit record(s) for that account."
    for value in (server["env"]["SECRET_KEY"], server["env"]["JWT_SECRET_KEY"], EMAIL):
        assert value not in result.stdout + result.stderr
    assert post(server["admin"] + "/api/auth/login", {"email": EMAIL, "password": PASSWORD})[0] == 200


def test_startup_refuses_unsupported_databases(tmp_path):
    env = environment(tmp_path / "unused.db")
    env["DATABASE_URL"] = "postgresql://user:password@localhost:5432/phishguard"
    result = run_serve(env)
    assert result.returncode != 0 and "not supported" in result.stderr
    assert "password@" not in result.stderr


def test_startup_refuses_a_database_without_the_limiter_table(tmp_path):
    db_path = tmp_path / "old.db"
    sqlite3.connect(db_path).execute("CREATE TABLE admins (admin_id INTEGER PRIMARY KEY)").connection.close()
    result = run_serve(environment(db_path))
    assert result.returncode != 0 and "not set up" in result.stderr


def test_server_log_has_no_emails_or_secrets(server):
    simultaneously(server["admin"] + "/api/auth/login", [{"email": EMAIL, "password": "Guess-Pa55"}] * 7)
    log = server["log"].read_text(encoding="utf-8")
    assert "login blocked bucket=account" in log
    for value in (EMAIL, "Guess-Pa55", server["env"]["SECRET_KEY"], server["env"]["JWT_SECRET_KEY"]):
        assert value not in log
