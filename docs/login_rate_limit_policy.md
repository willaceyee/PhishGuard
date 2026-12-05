# Login rate-limit policy (proposal, item 1)

Status: for review. Nothing here is implemented. It follows item 1 of
`security_hardening_proposal.md`.

## Goal

Make password guessing slow without letting one person, or one shared network, lock the
administrator out.

## Routes covered

| Route | Today | Under this policy |
|---|---|---|
| `POST /api/auth/login` | Unlimited attempts | The limits below |
| `POST /api/auth/change-password` | Unlimited guesses of the current password (needs a valid sign-in) | 5 failures per administrator per 15 minutes |
| `POST /api/auth/bootstrap` | Only works while no administrator exists | Unchanged: it is already closed |

None of these routes is reachable through the participant-only public listener; it returns 404 for them.
The limits protect port 5000 and any future setup that exposes the admin API.

## Limits (failures only; a successful sign-in never counts)

| Bucket | Key | Limit | When exceeded |
|---|---|---|---|
| Pair | email + client address | 5 failures in 15 minutes | That email from that address gets 429 until the oldest failure is 15 minutes old |
| Client | client address, any email | 20 failures in 15 minutes | Every sign-in from that address gets 429 |
| Account | email, every address | 50 failures in 1 hour | 429 for that email, **except** from an address that signed in successfully to that account in the last 30 days |

- The pair limit stops most guessing early and affects only the guesser.
- The client limit stops one address trying many emails.
- The account limit slows guessing spread over many addresses. The exemption for recently successful
  addresses means an attacker who triggers it does not lock out the administrator's usual computer.
- A blocked attempt is not checked and not counted. The password is never verified while blocked, so a
  blocked guess can't succeed, and an attacker can't extend the block by hammering it. The block ends at a
  fixed time.
- A successful sign-in clears that email's **pair** failures only. It does not clear client or account
  failures, so knowing one valid password can't reset the limit for guessing another account.

## Response

- `429 Too Many Requests` with `Retry-After: <seconds>` and
  `{"error": "Too many sign-in attempts. Try again in N minutes."}`.
- The same response whether the email exists or not, so it can't be used to discover accounts.
- Wrong passwords keep the existing `401 Invalid email or password`.

## Client address and trusted proxies

The client address decides the pair and client buckets, so it must not be spoofable.

1. **Default: the socket address.** On the admin listener (port 5000) the address is the TCP peer.
   `X-Forwarded-For`, `X-Real-IP`, `Forwarded` and `CF-Connecting-IP` are ignored there. A sender can't
   choose its own bucket or frame someone else.
2. **Behind a proxy, only on a listener configured as behind that proxy.** Today that is only the public
   listener, which doesn't serve sign-in at all. If an admin listener is ever placed behind Cloudflare,
   it must be started with an explicit setting, for example `TRUSTED_PROXY=cloudflare`. Then:
   - use only `CF-Connecting-IP`, which Cloudflare overwrites, and never `X-Forwarded-For` (its first entry
     is whatever the client sent);
   - accept it only when the socket peer is `127.0.0.1` (cloudflared runs on this machine);
   - if the header is missing, use a single shared "unknown" bucket with the pair and client limits halved.
3. **IPv6.** Group by `/64`, because one device can easily rotate addresses inside its own `/64`.
4. **This computer.** With no proxy, every local sign-in comes from `127.0.0.1`. Pair and account limits
   still apply. The client limit does not apply to `127.0.0.1` on the admin listener, because only programs
   on this computer can reach it.

## Shared networks (office, campus, mobile carrier)

Many people can share one public address. The design keeps one person from blocking the rest:

| Situation | Effect |
|---|---|
| A colleague mistypes their own password 5 times | Only that colleague's email on that address is paused for 15 minutes; everyone else, including the administrator on the same network, can sign in |
| Someone on the network guesses many emails | After 20 failures that address is paused for up to 15 minutes. Expected with an attack in progress; it ends by itself |
| An attacker elsewhere targets the administrator's email | Pair and client limits hit the attacker; the account limit pauses that email **except** from addresses that signed in successfully in the last 30 days |
| The administrator is on a new network during an attack | Can be paused for up to 1 hour. Recovery below |

PhishGuard has few administrator accounts and recipients never sign in, so the client limit of 20 leaves
room for normal mistakes on a shared address.

## Storage and privacy

- New table `login_attempts`: bucket type, bucket key, time, outcome. Added by `upgrade-db`.
- Keys are HMAC-SHA-256 of the email or address with `SECRET_KEY`, so raw emails and addresses are not stored.
  The last-success record for the account exemption is stored the same way.
- Rows older than 24 hours (31 days for last-success records) are deleted on each write.
- One database transaction per check, so waitress threads can't race past a limit.

## Logging

A block logs one line: bucket type, the first 8 characters of the hashed key, and the retry time. It never logs
emails, addresses, passwords or tokens.

## Recovery

- Wait for the window to pass (15 minutes, or 1 hour for the account limit).
- Or, on this computer only: `flask --app run.py clear-login-limits --email <address>`. This is a CLI
  command, not an HTTP route.

## Tests to add

- The sixth failure from one pair returns 429 with `Retry-After`; another email from the same address
  still works.
- 20 failures across emails block the address; another address is unaffected.
- The account limit blocks new addresses but not a recently successful one.
- Blocked attempts don't verify the password, don't extend the window, and expire on time.
- Success clears pair failures only.
- Forwarded headers are ignored on the admin listener and honoured only with the proxy setting and a
  loopback peer.
- Unknown and known emails get identical 429 responses.
- No email, address or password appears in logs.

## Not included

CAPTCHA, multi-factor sign-in, permanent lockout and email alerts are out of scope for this item.
Multi-factor sign-in is the strongest next step if the admin dashboard is ever made public.
