# Security hardening proposal (before further public testing)

Status: items 1 (`app/login_limits.py`, policy in `login_rate_limit_policy.md`) and 2 (`app/app_secrets.py`) are approved and implemented. Item 3 is a proposal and needs approval before work starts.

## Context

The first public test (5 December 2026) used a Cloudflare quick tunnel to `127.0.0.1:5001`, served by
`backend/serve.py` with waitress. Port 5001 answers only the recipient routes; everything else returned 404
through the tunnel. The tunnel has been stopped. Three gaps remain before any further public testing.

## 1. Login rate limiting

**Gap.** `POST /api/auth/login` accepts unlimited password attempts. It was not reachable through the tunnel,
but it is unprotected on port 5000 and would be exposed by any setup that publishes the admin API.

**Proposal.**
- Count failed sign-ins per normalized email and per client address in a small database table, so the limit
  holds across waitress threads and restarts.
- After 5 failures in 15 minutes, answer `429 Too Many Requests` with `Retry-After` until the window passes.
  Use a temporary block, not a permanent lockout, so an attacker cannot lock the administrator out for good.
- Keep the same "Invalid email or password" message whether or not the account exists.
- Apply the same limit to `POST /api/auth/change-password` (current-password guesses).
- Client address: behind a tunnel every request arrives from `127.0.0.1`. Trust `CF-Connecting-IP` /
  `X-Forwarded-For` only when the request came through the tunnel listener; otherwise use the socket address.
  The per-email limit works either way.
- Tests: the sixth failure returns 429, a success resets the count, the window expires, and the limit is
  shared across emails from one address.

**Cost.** One table (added by `upgrade-db`), one helper, and tests. No new dependency.

## 2. Persistent random application and JWT secrets

**Gap.** `SECRET_KEY` and `JWT_SECRET_KEY` in `backend/.env` are still the `.env.example` placeholders, and
`config.py` falls back to a default written in the code. The public test used random keys created in the
terminal; they disappear when that terminal closes. Nothing in the app reads `.env` automatically.

**Implemented.** Precedence outside tests: a valid environment value overrides the stored key; a
placeholder, the old code default or a value under 32 characters is ignored with a warning; otherwise the
stored key is used; with neither, the app refuses to start. Test configurations use fixed test values and never
read or write the file. Create the file once with `python -m app.app_secrets --init`, which refuses to overwrite.

**Original proposal.**
- Store the two keys in a git-ignored file outside version control, for example `backend/instance/secrets.env`
  (`backend/instance/` is already ignored). A one-off script generates them with `secrets.token_urlsafe(48)`,
  writes the file, and prints only "created", never the values.
- `serve.py` loads that file before starting. It overrides only these two names, so `DATABASE_URL` and mail
  settings keep coming from the terminal, as today.
- `create_app` refuses to start outside tests when either key is missing, shorter than 32 characters, equal
  to the code default, or equal to the `.env.example` placeholder. `JWT_SECRET_KEY` must differ from
  `SECRET_KEY`.
- Replace the placeholder lines in `backend/.env` with a comment that points to the new file, so the old
  values can't be loaded by accident.
- Effect of the change: existing dashboard sign-ins end once and the administrator signs in again. No stored
  data depends on these two keys.

**Out of scope: `SENDING_PROFILE_ENCRYPTION_KEY` stays unchanged.** It encrypts the saved Gmail App Password.
Replacing it without a migration would make that password unreadable. If rotation is ever needed, it is a
separate change: decrypt with the old key and re-encrypt with the new one (`MultiFernet`), with a backup
taken first.

## 3. Public routes and production-server configuration

**Already in place:** waitress instead of the Flask development server; `serve.py` refuses `FLASK_DEBUG=1`;
the participant-only listener (`app/public_gate.py`, 18 tests); `no-store`, `no-referrer`, `nosniff` and CSP
headers on participant pages; and one-hour JWT expiry.

**Proposal: checks and changes before the next public test.**
- A pre-flight command (`serve.py --check`) that reports, without printing values: debug off, secrets valid,
  database path resolved to `backend/instance/phishguard.db`, `PUBLIC_BASE_URL` uses https, mail delivery
  state, and the encryption key present. It refuses to start the public listener if a check fails.
- Request logging on the public listener with method, route pattern, status and time, and with tracking
  tokens redacted, so later questions ("who opened this?", "was this a scanner?") have evidence.
- An audit record for administrator deletions. Deleting a campaign currently cascades to its recipients,
  tracking events and quiz results with no trace. Proposal: record who deleted what and when, and refuse to
  delete a campaign that has recorded events unless an explicit confirmation flag is sent.
- Quick tunnels are for testing only: the address changes on each start, there is no account-level access
  control, and Cloudflare caps them at 200 in-flight requests. For any deployment beyond a test, use a named
  tunnel on a stable hostname, keep it pointed only at the participant listener, and never route the admin
  dashboard through it without an access gate such as Cloudflare Access.

## Approval

Suggested order: 2 (small, removes the code-default secret), then 1, then 3. The risk weights, the frozen URL
model, the evaluation evidence and the database are not touched by any of these items.
