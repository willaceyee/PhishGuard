"""Sign-in rate limiting for one serve.py process with a local SQLite file.

Policy: docs/login_rate_limit_policy.md. Each attempt first reserves a slot in a short
BEGIN IMMEDIATE transaction (counting failures and in-flight reservations), and only then is
the password checked, so simultaneous requests cannot exceed a limit. A reservation left
"pending" by a crash counts as a failure until it leaves the 15-minute window.
"""

import hashlib
import hmac
import ipaddress
import logging
import math
import threading
import time
import uuid

from flask import current_app, jsonify
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.extensions import db

WINDOW_SECONDS = 15 * 60
RETENTION_SECONDS = 24 * 60 * 60
LIMITS = {"account": 5, "address": 20, "admin": 5}
UNAVAILABLE_RETRY_SECONDS = 5
# A reservation still pending after this long is treated as left behind by a crash.
IN_FLIGHT_SECONDS = 30

log = logging.getLogger("phishguard.login_limits")
_reservation_lock = threading.Lock()  # one process: keeps waitress threads from racing for the SQLite lock


class Blocked(Exception):
    def __init__(self, retry_after, bucket="", key=""):
        super().__init__(retry_after)
        self.retry_after, self.bucket, self.key = retry_after, bucket, key


class Unavailable(Exception):
    pass


def now():
    return time.time()


def bucket_key(bucket, value):
    secret = current_app.config["SECRET_KEY"].encode()
    return hmac.new(secret, f"{bucket}:{value}".encode(), hashlib.sha256).hexdigest()


def address_value(remote_addr):
    """The TCP peer address; IPv6 grouped by /64. Forwarded headers are never used."""
    try:
        ip = ipaddress.ip_address(remote_addr or "")
    except ValueError:
        return "unknown"
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def _transaction(work):
    """Run work() inside BEGIN IMMEDIATE. Lock and setup errors become Unavailable (fail closed)."""
    with _reservation_lock:
        db.session.rollback()
        try:
            db.session.execute(text("BEGIN IMMEDIATE"))
            result = work()
            db.session.commit()
            return result
        except OperationalError as error:
            db.session.rollback()
            message = str(error.orig).lower()
            reason = "database locked" if "locked" in message or "busy" in message else "limiter table unavailable"
        except Exception:
            db.session.rollback()
            raise
    log.warning("login limiter unavailable: %s", reason)
    raise Unavailable(reason)


def reserve(entries):
    """entries: [(bucket, key_hash)]. Returns a reservation id, or raises Blocked / Unavailable."""
    reservation = uuid.uuid4().hex

    def work():
        moment = now()
        db.session.execute(
            text("DELETE FROM login_attempts WHERE created_at < :cutoff"),
            {"cutoff": moment - RETENTION_SECONDS},
        )
        waits = []
        for bucket, key in entries:
            attempts = db.session.execute(
                text(
                    "SELECT created_at, state FROM login_attempts WHERE bucket = :bucket AND key_hash = :key "
                    "AND created_at >= :start ORDER BY created_at"
                ),
                {"bucket": bucket, "key": key, "start": moment - WINDOW_SECONDS},
            ).all()
            limit = LIMITS[bucket]
            if len(attempts) < limit:
                continue  # every attempt, including ones still in flight, holds a slot
            # Retry-After comes from failures and crash leftovers only: in-flight attempts free
            # their slot within seconds, so a block caused by them says "1 second".
            settled = [created for created, state in attempts
                       if state == "failed" or created < moment - IN_FLIGHT_SECONDS]
            if len(settled) >= limit:
                # The count drops below the limit when the (n - limit + 1)th oldest leaves the window.
                waits.append((settled[len(settled) - limit] + WINDOW_SECONDS - moment, bucket, key))
            else:
                waits.append((1, bucket, key))
        if waits:
            wait, bucket, key = max(waits)
            raise Blocked(max(1, math.ceil(wait)), bucket, key)
        for bucket, key in entries:
            db.session.execute(
                text(
                    "INSERT INTO login_attempts (reservation, bucket, key_hash, state, created_at) "
                    "VALUES (:reservation, :bucket, :key, 'pending', :moment)"
                ),
                {"reservation": reservation, "bucket": bucket, "key": key, "moment": moment},
            )
        return reservation

    try:
        return _transaction(work)
    except Blocked as blocked:
        # Logged after the lock is released, so a slow log destination cannot stall other sign-ins.
        log.warning("login blocked bucket=%s key=%s retry_after=%ss", blocked.bucket, blocked.key[:8], blocked.retry_after)
        raise


def _resolve(work):
    # If the database is locked here, the reservation stays pending and counts as a failure
    # until it leaves the window: the safe direction.
    try:
        _transaction(work)
    except Unavailable:
        pass


def record_failure(reservation):
    _resolve(lambda: db.session.execute(
        text("UPDATE login_attempts SET state = 'failed' WHERE reservation = :reservation"),
        {"reservation": reservation},
    ))


def record_success(reservation, clear):
    """Drop this reservation and the completed failures of the buckets in `clear`.

    Other requests' pending reservations are kept, so a success racing with guesses
    cannot erase failures that are still being checked.
    """

    def work():
        db.session.execute(
            text("DELETE FROM login_attempts WHERE reservation = :reservation"), {"reservation": reservation}
        )
        for bucket, key in clear:
            db.session.execute(
                text("DELETE FROM login_attempts WHERE bucket = :bucket AND key_hash = :key AND state = 'failed'"),
                {"bucket": bucket, "key": key},
            )

    _resolve(work)


def clear(email_key=None):
    """Local recovery: remove every record, or one account's records. Returns the count removed."""

    def work():
        if email_key is None:
            return db.session.execute(text("DELETE FROM login_attempts")).rowcount
        return db.session.execute(
            text("DELETE FROM login_attempts WHERE bucket = 'account' AND key_hash = :key"), {"key": email_key}
        ).rowcount

    return _transaction(work)


def blocked_response(retry_after):
    response = jsonify(error="Too many sign-in attempts. Try again later.")
    response.status_code = 429
    response.headers["Retry-After"] = str(retry_after)
    return response


def unavailable_response():
    response = jsonify(error="Sign-in is temporarily unavailable. Try again shortly.")
    response.status_code = 503
    response.headers["Retry-After"] = str(UNAVAILABLE_RETRY_SECONDS)
    return response


def check_supported_database(uri):
    """The limiter's concurrency guarantee holds only for one process on a local SQLite file."""
    from sqlalchemy.engine import make_url

    url = make_url(uri)
    if url.get_backend_name() != "sqlite" or url.database in (None, "", ":memory:"):
        raise RuntimeError(
            "Sign-in rate limiting supports only a SQLite database file, used by one serve.py process. "
            f"The configured database ({url.get_backend_name()}) is not supported, so the app will not start. "
            "Set DATABASE_URL to the SQLite file, for example sqlite:///phishguard.db."
        )
