# Login rate-limit policy (proposal, item 1, revision 2)

Status: approved and implemented (`backend/app/login_limits.py`) for one `serve.py` process with a local SQLite file. It follows item 1 of `security_hardening_proposal.md`.

Revision 2 changes:
- Removed the 30-day exemption for previously successful addresses. An address doesn't identify a person
  or device.
- States the shared-address trade-off honestly.
- Removes proxy support and forwarded headers.
- Specifies how simultaneous attempts are handled and tested, and the deployment that is supported.

## Goal

Make password guessing slow, with limits that hold under simultaneous requests and with an honest account
of who a block can affect.

## Architecture boundary (unchanged by this item)

- The admin listener stays **local-only**: `127.0.0.1:5000`.
- The public participant listener keeps rejecting every authentication route with 404:
  `/api/auth/login`, `/api/auth/bootstrap`, `/api/auth/me` and `/api/auth/change-password`. The gate tests
  will list all four.
- **Forwarded headers are ignored for authentication**: `X-Forwarded-For`, `X-Real-IP`, `Forwarded` and
  `CF-Connecting-IP`. The client address is always the TCP peer address.
- **Proxy support is deferred.** No sign-in through a tunnel or proxy until there is an approved deployment
  design and a verified proxy trust boundary. This policy is then reviewed again.

Consequence: today every sign-in arrives from `127.0.0.1`, so "the client address" means **this computer**.

## Routes covered

| Route | Limit |
|---|---|
| `POST /api/auth/login` | Account and address limits below |
| `POST /api/auth/change-password` | 5 failures per administrator per 15 minutes (requires a valid sign-in) |
| `POST /api/auth/bootstrap` | Unchanged; it only works while no administrator exists |

## Limits

Failures only. A blocked attempt is not counted.

| Bucket | Key | Limit | When exceeded |
|---|---|---|---|
| Account | Email, normalized exactly as sign-in does (`normalized_email`: trim, lower-case) | 5 failures in 15 minutes | Sign-in for that email returns 429 |
| Address | TCP peer address (IPv4 exact; IPv6 grouped by `/64`) | 20 failures in 15 minutes | Every sign-in from that address returns 429 |

- Unknown emails are counted the same way as real ones, so responses don't reveal which accounts exist.
- The block ends at a fixed time: 15 minutes after the oldest failure that counts toward the limit.
  `Retry-After` gives the remaining seconds, rounded up.
- While blocked, the password is **not checked**. A correct password during a block still gets 429, so a
  blocked guess can't succeed.
- A successful sign-in clears that email's account failures. It doesn't clear the address count.

## Who a block can affect (shared-address trade-off)

Everything that can reach `127.0.0.1:5000` shares one address. Today that means this computer: its users
and its programs.

| Situation | Effect |
|---|---|
| Someone gets an administrator's password wrong 5 times | **That administrator** can't sign in for up to 15 minutes, from anywhere. Anyone who knows the email and can reach the port can cause this |
| 20 failures from this computer, for any emails | **Every administrator** on this computer is blocked for up to 15 minutes, including one who types the right password |
| The administrator mistypes a few times, then succeeds | Their account count is cleared; the address count remains until it expires |

This is a deliberate choice: slowing guessing comes before uninterrupted access. The limits are small, the
blocks expire by themselves, and there is a local recovery command. If the admin dashboard is ever served
beyond this computer, many people may share one address (an office, campus or mobile network), and the
address limit would then block all of them together. That is part of the deferred deployment design.

## Recovery (local only)

```
python serve.py --clear-login-limits                # clear every block
python serve.py --clear-login-limits --email EMAIL  # clear one account
```

It runs through `serve.py`, not `flask`, so it never reads `backend/.env` (which still has a PostgreSQL
`DATABASE_URL`). Run it in the terminal where `DATABASE_URL` points at the SQLite database. It is a
command-line action, never an HTTP route. It prints only how many records were cleared.

## Simultaneous attempts

Counting failures and then checking the password can be overtaken: several requests can count "4 failures"
at the same moment and all go on to guess. A transaction on its own doesn't stop that. The design:

1. **Reserve before checking.** In one short write transaction, the request counts the recent failures plus
   the in-flight attempts for both buckets. If either bucket is at its limit, the request returns 429.
   Otherwise it inserts an attempt row marked `pending` and commits. Only then is the password checked,
   outside the lock.
2. **Resolve afterwards.** A wrong password turns the row into `failed`. A correct one deletes it and clears
   that email's failures. If the process stops before resolving, the row stays `pending` and counts as a
   failure until it expires, so a crash never frees a slot.
3. **Serialize the reservation.** On SQLite the reservation starts with `BEGIN IMMEDIATE`, which takes the
   database write lock before counting. A second request waits (busy timeout 5 seconds) and then counts the
   first request's row. Within the process, a module-level lock around the reservation also keeps waitress
   threads from contending for the SQLite lock.

### Supported deployment boundary

- **Supported and tested:** one `serve.py` process (waitress, its default thread pool) with one SQLite file
  on a local disk.
- **Not supported:** several backend processes or computers, network file systems, or PostgreSQL. They need
  a different serialization method, such as row or advisory locks, and their own tests. `serve.py` already
  runs a single process. The implementation will log a startup warning if the database isn't SQLite.

### Concurrency tests (against the real stack)

These start the real app under **waitress in a subprocess** with a **temporary SQLite file**, not the test
client or an in-memory database:
- 30 simultaneous wrong sign-ins for one email: exactly **5** get 401 and **25** get 429, and the database
  holds exactly 5 failures for that email.
- 50 simultaneous wrong sign-ins spread over 10 emails: no more than **20** get 401 in total, and no email
  gets more than 5.
- A correct password sent together with wrong ones: no more than 5 attempts are checked, and the right
  password succeeds only if it was among the attempts that were checked.
- Each scenario runs several times to catch timing-dependent failures.

## Responses

- Blocked: `429 Too Many Requests`, `Retry-After: <seconds>`,
  `{"error": "Too many sign-in attempts. Try again later."}`. The same response for every email and both
  buckets.
- Wrong password: the existing `401 Invalid email or password`.

## Storage and retention

- Table `login_attempts`: bucket type, bucket key, state (`pending` or `failed`), time. Added by `upgrade-db`.
- Keys are HMAC-SHA-256 of the normalized email or the address, using the stored `SECRET_KEY`. Raw emails
  and addresses are not stored.
- Rows older than 24 hours are deleted in every reservation transaction. The limits keep the table small:
  at most 20 failures per address and 5 per email in each 15-minute window.

## Logging

A block logs one line: bucket type (`account` or `address`), the first 8 characters of the hashed key, and
the retry time in seconds. It never logs emails, addresses, passwords, tokens or secrets. A test checks this.

## Other tests to add

- The sixth failure for one email returns 429 with `Retry-After`; a different email still works until the
  address limit.
- 20 failures across emails block the address.
- Blocks expire on time; blocked attempts don't extend them; a correct password while blocked gets 429.
- Success clears that email's failures only.
- Email normalization matches sign-in (`" Admin@Example.COM "` and `"admin@example.com"` share a bucket).
- Forwarded headers have no effect on the address bucket.
- The public listener returns 404 for all four authentication routes.
- Change-password limit per administrator.
- The recovery command clears the right records and prints no secrets.

## Not included

CAPTCHA, multi-factor sign-in, permanent lockout, email alerts, proxy or tunnel support for the admin
dashboard, and multi-process or PostgreSQL concurrency.

## Implementation notes (found while testing)

- **In-flight attempts hold slots.** More than 5 simultaneous sign-ins for one account, or more than 20 from
  one address, are refused with 429 even if the password is correct, until earlier attempts finish. These
  blocks say `Retry-After: 1`, because the slots free within seconds.
- **`Retry-After` comes from settled attempts only**: failures, plus reservations still `pending` after
  30 seconds, which are treated as crash leftovers. A crash leftover keeps counting until it leaves the
  15-minute window, and its row is deleted after 24 hours.
- **Locked database.** The request waits up to SQLite's 5-second busy timeout. If the lock is still held, it
  returns 503 with `Retry-After: 5`, `{"error": "Sign-in is temporarily unavailable. Try again shortly."}`,
  and the password is not checked. A missing `login_attempts` table gives the same 503.
- **Logging happens after the lock is released.** In testing, a server whose output pipe filled up stopped
  while holding the reservation lock. Logging outside the lock prevents a slow log from stalling sign-ins.
- **Startup refusals.** `create_app` refuses non-SQLite and in-memory databases outside tests. `serve.py`
  refuses to start without the `login_attempts` table and says to back up the database and run `upgrade-db`.
