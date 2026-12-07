"""Run PhishGuard with waitress: the full app on a local port, recipient pages only on a second port.

Local recovery for sign-in limits (never an HTTP route):
    python serve.py --clear-login-limits                # clear every block
    python serve.py --clear-login-limits --email EMAIL  # clear one account
"""

import argparse
import os

from sqlalchemy import inspect
from waitress import serve

from app import create_app, login_limits
from app.auth import normalized_email
from app.extensions import db
from app.public_gate import participant_only


parser = argparse.ArgumentParser()
parser.add_argument("--admin-port", type=int, default=5000)
parser.add_argument("--public-port", type=int, default=5001)
parser.add_argument("--clear-login-limits", action="store_true", help="clear sign-in blocks and exit")
parser.add_argument("--email", help="with --clear-login-limits: clear only this account")
args = parser.parse_args()

if os.getenv("FLASK_DEBUG") == "1":
    raise SystemExit("Refusing to serve with FLASK_DEBUG=1.")

try:
    app = create_app()
except RuntimeError as error:
    raise SystemExit(str(error))

with app.app_context():
    if not inspect(db.engine).has_table("login_attempts"):
        raise SystemExit(
            "Sign-in rate limiting is not set up (no login_attempts table), so the server will not start. "
            "Back up the database, then run: python -m flask --app run.py upgrade-db"
        )
    if args.clear_login_limits:
        key = login_limits.bucket_key("account", normalized_email(args.email)) if args.email else None
        removed = login_limits.clear(key)
        print(f"Cleared {removed} sign-in limit record(s){' for that account' if args.email else ''}.")
        raise SystemExit(0)

for line in app.config["SECRETS_REPORT"]:
    print(line)
print(f"Admin and API (this computer only): http://127.0.0.1:{args.admin_port}")
print(f"Recipient pages only (tunnel target): http://127.0.0.1:{args.public_port}")
print(f"PUBLIC_BASE_URL={app.config['PUBLIC_BASE_URL']}  MAIL_DELIVERY_ENABLED={app.config['MAIL_DELIVERY_ENABLED']}")
serve(participant_only(app, args.public_port), listen=f"127.0.0.1:{args.admin_port} 127.0.0.1:{args.public_port}", threads=8)
