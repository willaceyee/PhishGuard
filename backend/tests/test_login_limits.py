import logging
import sqlite3

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import login_limits
from app.extensions import db
from app.models import Admin

EMAIL, PASSWORD = "admin@example.com", "secure-password"


@pytest.fixture()
def clock(monkeypatch):
    state = {"now": 1_800_000_000.0}
    monkeypatch.setattr(login_limits, "now", lambda: state["now"])
    return state


@pytest.fixture()
def admin(client):
    response = client.post("/api/auth/bootstrap", json={"name": "Admin", "email": EMAIL, "password": PASSWORD})
    assert response.status_code == 201


def login(client, email=EMAIL, password="wrong-password", **kwargs):
    return client.post("/api/auth/login", json={"email": email, "password": password}, **kwargs)


def rows(where="1=1"):
    return db.session.execute(text(f"SELECT bucket, state FROM login_attempts WHERE {where}")).all()


def test_sixth_failure_is_blocked_with_retry_after_and_other_emails_continue(client, admin, clock):
    assert [login(client).status_code for _ in range(5)] == [401] * 5
    blocked = login(client)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "900"
    assert blocked.get_json() == {"error": "Too many sign-in attempts. Try again later."}
    assert login(client, email="someone@example.com").status_code == 401


def test_a_correct_password_is_not_checked_while_blocked(client, admin, clock, monkeypatch):
    for _ in range(5):
        login(client)
    checked = []
    monkeypatch.setattr(Admin, "check_password", lambda self, value: checked.append(value) or True)
    assert login(client, password=PASSWORD).status_code == 429
    assert checked == []


def test_address_limit_blocks_every_email_from_that_address(client, admin, clock):
    for index in range(20):
        assert login(client, email=f"user{index % 5}@example.com").status_code == 401
    assert login(client, email="fresh@example.com").status_code == 429
    assert login(client, password=PASSWORD).status_code == 429
    other = {"REMOTE_ADDR": "192.0.2.10"}
    assert login(client, password=PASSWORD, environ_base=other).status_code == 200


def test_success_clears_account_failures_but_not_address_failures(client, admin, clock):
    for _ in range(4):
        login(client)
    assert login(client, password=PASSWORD).status_code == 200
    assert rows("bucket = 'account'") == []
    assert len(rows("bucket = 'address' AND state = 'failed'")) == 4
    assert [login(client).status_code for _ in range(6)] == [401] * 5 + [429]


def test_blocks_expire_at_a_fixed_time_and_blocked_attempts_do_not_extend_them(client, admin, clock):
    for _ in range(5):
        login(client)
        clock["now"] += 10
    start_of_block = clock["now"]
    retry_values = []
    for _ in range(5):
        response = login(client)
        assert response.status_code == 429
        retry_values.append(int(response.headers["Retry-After"]))
        clock["now"] += 60
    assert retry_values == sorted(retry_values, reverse=True)
    # The oldest of the five failures leaves the window 15 minutes after it was made.
    clock["now"] = start_of_block - 50 + login_limits.WINDOW_SECONDS + 1
    assert login(client).status_code == 401


def test_crash_leftover_pending_reservations_count_until_they_leave_the_window(client, admin, clock):
    key = login_limits.bucket_key("account", EMAIL)
    for index in range(5):
        db.session.execute(text(
            "INSERT INTO login_attempts (reservation, bucket, key_hash, state, created_at) "
            "VALUES (:r, 'account', :k, 'pending', :t)"), {"r": f"crash{index}", "k": key, "t": clock["now"]})
    db.session.commit()
    assert login(client, password=PASSWORD).status_code == 429
    clock["now"] += login_limits.WINDOW_SECONDS + 1
    assert login(client, password=PASSWORD).status_code == 200


def test_records_older_than_24_hours_are_deleted(client, admin, clock):
    login(client)
    clock["now"] += login_limits.RETENTION_SECONDS + 1
    login(client, email="other@example.com")
    assert len(rows()) == 2  # only the new attempt's account and address rows remain


def test_email_normalization_matches_sign_in(client, admin, clock):
    for variant in (" Admin@Example.COM ", "ADMIN@example.com", "admin@example.com ", "Admin@example.com", EMAIL):
        assert login(client, email=variant).status_code == 401
    assert login(client, email=EMAIL).status_code == 429


def test_forwarded_headers_do_not_change_the_address(client, admin, clock):
    for index in range(20):
        login(client, email=f"user{index}@example.com", headers={"X-Forwarded-For": f"203.0.113.{index}"})
    response = login(client, email="fresh@example.com",
                     headers={"X-Forwarded-For": "198.51.100.1", "CF-Connecting-IP": "198.51.100.2",
                              "X-Real-IP": "198.51.100.3", "Forwarded": "for=198.51.100.4"})
    assert response.status_code == 429


def test_unknown_and_known_emails_get_identical_blocks(client, admin, clock):
    for _ in range(5):
        login(client)
        login(client, email="nobody@example.com")
    known, unknown = login(client), login(client, email="nobody@example.com")
    assert (known.status_code, known.get_json(), known.headers["Retry-After"]) == \
        (unknown.status_code, unknown.get_json(), unknown.headers["Retry-After"])


def test_change_password_is_limited_per_administrator(client, auth_headers, clock):
    attempt = lambda current: client.post(  # noqa: E731
        "/api/auth/change-password", headers=auth_headers,
        json={"current_password": current, "new_password": "a-new-password-123"})
    assert [attempt("wrong").status_code for _ in range(5)] == [401] * 5
    assert attempt("wrong").status_code == 429
    assert attempt("secure-password").status_code == 429


def test_block_logs_contain_no_email_address_or_password(client, admin, clock, caplog):
    caplog.set_level(logging.WARNING, logger="phishguard.login_limits")
    for _ in range(6):
        login(client, password="Sup3r-Secret-Guess")
    assert "login blocked bucket=account" in caplog.text
    for value in (EMAIL, "127.0.0.1", "Sup3r-Secret-Guess", login_limits.bucket_key("account", EMAIL)):
        assert value not in caplog.text


def test_a_locked_database_returns_503_without_checking_the_password(client, admin, clock, monkeypatch):
    original = db.session.execute

    def locked(statement, *args, **kwargs):
        if "BEGIN IMMEDIATE" in str(statement):
            raise OperationalError("BEGIN IMMEDIATE", {}, sqlite3.OperationalError("database is locked"))
        return original(statement, *args, **kwargs)

    checked = []
    monkeypatch.setattr(Admin, "check_password", lambda self, value: checked.append(value) or True)
    monkeypatch.setattr(db.session, "execute", locked)
    response = login(client, password=PASSWORD)
    monkeypatch.setattr(db.session, "execute", original)
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
    assert response.get_json() == {"error": "Sign-in is temporarily unavailable. Try again shortly."}
    assert checked == [] and rows() == []


def test_a_missing_limiter_table_returns_503_not_500(client, admin, clock):
    db.session.execute(text("DROP TABLE login_attempts"))
    db.session.commit()
    response = login(client, password=PASSWORD)
    assert response.status_code == 503


def test_recovery_clears_one_account_or_everything(client, admin, clock):
    for _ in range(5):
        login(client)
    for index in range(15):
        login(client, email=f"user{index}@example.com")
    assert login(client, password=PASSWORD).status_code == 429
    assert login_limits.clear(login_limits.bucket_key("account", EMAIL)) == 5
    assert login(client, password=PASSWORD).status_code == 429  # the address limit (20) still applies
    assert login_limits.clear() > 0
    assert rows() == []
    assert login(client, password=PASSWORD).status_code == 200


@pytest.mark.parametrize("uri", ["postgresql://user:pw@localhost/phishguard", "sqlite:///:memory:", "sqlite://"])
def test_unsupported_databases_are_refused(uri):
    with pytest.raises(RuntimeError, match="not supported"):
        login_limits.check_supported_database(uri)


def test_a_sqlite_file_is_supported():
    login_limits.check_supported_database("sqlite:///phishguard.db")


def test_ipv6_addresses_are_grouped_by_64():
    assert login_limits.address_value("2001:db8:1:2::1") == login_limits.address_value("2001:db8:1:2:ffff::9")
    assert login_limits.address_value("2001:db8:1:2::1") != login_limits.address_value("2001:db8:1:3::1")
    assert login_limits.address_value("::ffff:192.0.2.1") == "192.0.2.1"
    assert login_limits.address_value("not-an-ip") == "unknown"


def test_blocks_caused_only_by_in_flight_attempts_say_retry_in_one_second(client, admin, clock):
    key = login_limits.bucket_key("account", EMAIL)
    for index in range(5):
        db.session.execute(text(
            "INSERT INTO login_attempts (reservation, bucket, key_hash, state, created_at) "
            "VALUES (:r, 'account', :k, 'pending', :t)"), {"r": f"flight{index}", "k": key, "t": clock["now"] - 2})
    db.session.commit()
    response = login(client, password=PASSWORD)
    assert response.status_code == 429 and response.headers["Retry-After"] == "1"
    clock["now"] += login_limits.IN_FLIGHT_SECONDS
    response = login(client, password=PASSWORD)
    assert response.status_code == 429 and int(response.headers["Retry-After"]) > 800
