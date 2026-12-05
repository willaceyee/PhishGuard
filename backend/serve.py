"""Run PhishGuard with waitress: the full app on a local port, recipient pages only on the tunnel port."""

import argparse
import os

from waitress import serve

from app import create_app
from app.public_gate import participant_only


parser = argparse.ArgumentParser()
parser.add_argument("--admin-port", type=int, default=5000)
parser.add_argument("--public-port", type=int, default=5001)
args = parser.parse_args()

if os.getenv("FLASK_DEBUG") == "1":
    raise SystemExit("Refusing to serve with FLASK_DEBUG=1.")

app = create_app()
for line in app.config["SECRETS_REPORT"]:
    print(line)
print(f"Admin and API (this computer only): http://127.0.0.1:{args.admin_port}")
print(f"Recipient pages only (tunnel target): http://127.0.0.1:{args.public_port}")
print(f"PUBLIC_BASE_URL={app.config['PUBLIC_BASE_URL']}  MAIL_DELIVERY_ENABLED={app.config['MAIL_DELIVERY_ENABLED']}")
serve(participant_only(app, args.public_port), listen=f"127.0.0.1:{args.admin_port} 127.0.0.1:{args.public_port}", threads=8)
