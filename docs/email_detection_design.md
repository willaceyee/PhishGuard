# Email Detection Design (Stages B and C)

Status (1 December 2026):

- **Stage B is approved** with the limits below. It is labelled as a partial
  implementation.
- **Stage C is on hold** until the dataset investigation is done. Option (a) was
  chosen: check newer licensed datasets first.
- Donated personal emails will not be pursued at this stage.
Related: [cp1_traceability_audit.md](cp1_traceability_audit.md), items D2, D3 and D6.

The design has two stages:

- **Stage B: email inspection.** This parses a pasted or uploaded email, lists
  header details and rule-based indicators, and sends the email's links to the
  existing URL model. It is a **partial implementation** of the CP1 email
  requirement. It must never be called a trained email detector.
- **Stage C: trained email classifier.** This is a separate, versioned Random
  Forest with SHAP explanations. It is built only if suitable labelled data are
  available and agreed.

Throughout, the result screen keeps four kinds of output apart:

1. **Email-model output**, which is "unavailable" until Stage C.
2. **URL-model output** for links found in the email.
3. **Rule-based findings** (indicators), which have no percentages.
4. **Unavailable evidence**: what could not be checked, and why.

---

## B. Stage B: email inspection inside Detection

### B1. What the administrator sees

The Detection page gets two modes, shown as tabs styled like the existing dark
dashboard: **URL** (unchanged) and **Email**.

```
URL detection                                         [ URL | Email ]
Analyze URL text or a raw email offline. PhishGuard does not visit links,
load images, open attachments or run HTML.

┌ Email to inspect ──────────────────────────────────────────────────────┐
│ Paste the full raw email (headers + body)                              │
│ [ textarea ............................................ ]              │
│ or  [ Choose .eml file ]  (max 1 MB)            [ Inspect email ]      │
└────────────────────────────────────────────────────────────────────────┘

┌ Summary ───────────────────────────────────────────────────────────────┐
│ Email model      Not available. No trained email model is installed.   │
│ URL model        3 links analysed · 1 predicted phishing               │
│ Indicators       4 found · 2 information                               │
│ Partial implementation: this is an email inspection, not a trained     │
│ email classifier.                                                      │
└────────────────────────────────────────────────────────────────────────┘

Sender details (as written in the message, not verified)
  From          "IT Support" <helpdesk@examp1e-support.test>
  Reply-To      reset@another-domain.test      ← differs from From domain
  Return-Path   bounce@mailer.test
  Subject       Action required: password expires today
  Date          Mon, 30 Nov 2026 09:12:00 +0800

Authentication results (claimed by the message)
  SPF pass · DKIM none · DMARC fail   authserv-id: mx.example.test
  ⓘ These lines can be added or forged by anyone who handled the message.
    PhishGuard has not verified them. [How to read this]

Indicators (rule-based, no percentage)
  ▲ Reply-To domain differs from the sender's domain. This is common in
    phishing, but also normal for mailing lists and support systems.
  ▲ 3 urgency phrases: "expires today", "immediately", "account suspended"
  ▲ A link's visible text shows one site, but it points to a different domain.
  ⓘ HTML-only message with no plain-text part

Links found (offline URL model, trained on URLs only)
  https://examp1e-login.test/verify   Phishing 81%   [Show factors]
  https://example.test/help           Legitimate 22% [Show factors]
  …2 more not analysed (limit 25)

Not checked or unavailable
  · No Received headers, so the transmission time-zone check is unavailable
  · 1 attachment (invoice.pdf.exe, 48 KB) was listed but not opened
  · 2 remote images were not loaded
```

All submitted text is displayed as plain escaped text. React escapes by default,
and `dangerouslySetInnerHTML` is never used. HTML source is never rendered.

### B2. API

`POST /api/detection/email`, protected by `@jwt_required()` like `/predict`.

**Request** (one of the following):

- JSON `{ "raw": "<raw RFC 5322 message>" }`
- `multipart/form-data` with field `file` (`.eml`, or content type
  `message/rfc822` or `text/plain`)

**Response, in outline:**

```json
{
  "analysis_type": "email_inspection",
  "partial_implementation": true,
  "email_model": { "available": false, "reason": "No trained email model is installed" },
  "headers": {
    "from": {"display_name": "...", "address": "...", "domain": "..."},
    "reply_to": [...], "return_path": "...", "sender": "...",
    "subject": "...", "date": "...", "message_id_domain": "...",
    "received_count": 0
  },
  "authentication": {
    "trust": "claimed",
    "results": [{"method": "spf", "result": "pass", "authserv_id": "...", "source_header": "Authentication-Results"}],
    "dkim_signatures": [{"domain": "...", "selector": "..."}],
    "note": "Parsed from the message; not independently verified."
  },
  "message": {
    "has_plain_text": true, "has_html": true, "html_text_ratio": 0.42,
    "text_truncated": false, "urgency_phrases": ["expires today"],
    "attachments": [{"filename": "...", "content_type": "...", "size": 48123, "opened": false}],
    "remote_images_blocked": 2
  },
  "indicators": [{"code": "reply_to_domain_mismatch", "kind": "indicator", "text": "..."}],
  "links": {
    "found": 5, "analysed": 3, "limit": 25,
    "results": [{"url": "...", "source": "html_href", "display_text_domain": "...", "prediction": "phishing", "phishing_probability": 0.81, "top_factors": [...]}],
    "skipped": [{"reason": "non_http_scheme", "count": 1}]
  },
  "unavailable": [{"code": "no_received_headers", "text": "..."}],
  "parse_defects": ["MissingHeaderBodySeparatorDefect"]
}
```

`kind` is either `indicator` or `information`. **No indicator carries a score or
percentage.** The only percentages shown come from the URL model's probability
(later, also the Stage C model).

### B3. Parsing rules

| Topic | Rule |
| --- | --- |
| Parser | Python standard library `email.parser.BytesParser(policy=email.policy.default)`. If a header raises an error on access, fall back to its raw string and record a defect. No new dependency is needed. |
| Malformed MIME | Never fail as a whole. Report `parse_defects` (from `msg.defects` and each part's defects). Missing fields become `null` and appear under *Unavailable evidence*. Input that is not an email at all (no header block) returns HTTP 400: "This does not look like a raw email". |
| Header fields | From, Reply-To, Return-Path, Sender, Subject, Date, Message-ID, Received (count, and the time-zone offsets of their dates), Authentication-Results, ARC-Authentication-Results, Received-SPF, and DKIM-Signature (`d=` and `s=` only). |
| Body | Walk the MIME tree. Decode `text/plain` and `text/html` parts. Report HTML/text characteristics. Attachments are listed by filename, declared type and size only, and are **never decoded or opened**. |
| HTML | Parse with the standard library `html.parser.HTMLParser` to collect visible text and `<a href>` values. Nothing is rendered or executed, and nothing remote is fetched. Remote `<img src>` values are counted only. |
| Links | Collect from `href` values and plain text. Keep **only** `http://` and `https://`. Skip `mailto:`, `javascript:`, `data:` and others, counted under a skip reason. Normalise with the existing `normalize_url`, remove duplicates, then pass the first 25 to the existing `predict_url`. The URL model, its file and its threshold are unchanged. |

### B4. Indicators and the trusted-header boundary

Every indicator is worded as a reason to look more closely. None is worded as proof.

| Code | Shown when | Wording rule |
| --- | --- | --- |
| `reply_to_domain_mismatch` | The Reply-To domain differs from the From domain | "differs from…; common in phishing, but also normal for mailing lists and help desks" |
| `return_path_domain_mismatch` | The Return-Path domain differs from the From domain | `information`: often normal for bulk-mail services |
| `display_name_address_mismatch` | The display name contains an email address or domain different from the real address | indicator |
| `urgency_language` | One or more phrases from a short documented list in the subject or body | Lists the phrases found |
| `link_text_domain_mismatch` | An anchor's visible text looks like a URL with a different domain from its `href` | indicator |
| `ip_or_shortener_link` | A link uses an IP address host or a known shortener (reusing URL features) | indicator |
| `html_only` | HTML with no plain-text part | `information` |
| `risky_attachment_name` | An attachment extension such as `.exe`, `.js`, `.scr`, `.html` or a double extension | indicator. "Not opened." |
| `claimed_auth_fail` | A parsed SPF, DKIM or DMARC result is `fail` or `softfail` | "This message *claims* that … failed. PhishGuard has not verified this." |

**Authentication: what PhishGuard can and cannot say**

- **Missing authentication headers** mean **"Unknown"**. They are never treated as
  "failed".
- **Pasted `Authentication-Results` lines can be forged.** Anyone who handled or
  forwarded the message can add one. Every parsed result is labelled **"claimed"**.
- **Reading an SPF or DKIM result is not verification.** Real checking requires
  DNS lookups at delivery time, using the connecting IP address. PhishGuard runs
  offline, and the message may be days old (keys rotate and records change).
  PhishGuard will therefore never show "verified" or "authenticated".
- **Trusted-header boundary (optional, off by default).** An administrator may set
  `TRUSTED_AUTHSERV_IDS` to their own organisation's receiving mail servers. Only an
  `Authentication-Results` header that both carries one of those IDs **and** appears
  above every `Received` header added by other servers is then labelled "reported
  by your mail server". This still means *reported*, not *verified by PhishGuard*.
  With the setting empty, every result is "claimed".

### B5. Security and privacy limits

| Limit | Value (configurable) |
| --- | --- |
| Raw message or upload size | 1 MB, checked with `request.content_length` before reading. Returns 413. |
| MIME parts walked | 100. Further parts are counted, not parsed. |
| Decoded text kept for analysis | 200,000 characters per message. Further text is marked as truncated. |
| Headers parsed | 300 |
| Links collected / analysed | 500 collected, 25 sent to the URL model |
| Attachments | Listed only. Never decoded. |

**Privacy and safety guarantees**

- **No persistence.** No database rows are written. Raw emails, bodies and
  attachments are never logged; only the error type is logged on failure.
- **No outbound network.** The code makes no HTTP, DNS or SMTP calls.
- **Escaped display.** The response contains text only, and the frontend displays
  it as text.
- **Analysis never sends email.** The email-delivery module is never imported by
  the inspection code.

### B6. Files (Stage B branch `feature/email-inspection`)

| File | Change |
| --- | --- |
| `backend/app/email_inspection.py` | New: the parser, indicators and limits (pure functions with no database access) |
| `backend/app/detection.py` | New `POST /api/detection/email` route |
| `backend/config.py` | Limits and `TRUSTED_AUTHSERV_IDS` (default empty) |
| `backend/tests/test_email_inspection.py` | New tests (see below) |
| `frontend/src/pages/Detection.jsx` | URL and Email tabs; the URL mode is unchanged |
| `frontend/src/services/api.js` | `inspectEmail()` |
| `frontend/src/pages/Detection.test.jsx` | New tests |
| `frontend/src/styles.css` | New `email-` prefixed rules added at the end. Existing rules are unchanged. |
| `frontend/src/components/workflows.js` | Wording only, for the *Check a URL* track (optional, see question 3). The map layout is unchanged. |

### B7. Acceptance criteria and tests

All test emails are **synthetic fixtures** using `.test` and `example` domains, for
software testing only. They are never used to claim detection performance.

Backend:

1. **Header parsing.** Fixtures cover From, Reply-To, Return-Path, Subject and the
   authentication headers. Each field parses correctly, and every authentication
   result is labelled `claimed`.
2. **Missing authentication.** "Unknown" appears, `claimed_auth_fail` does not, and
   the unavailable-evidence list includes it.
3. **Malformed MIME.** A missing boundary, bad encodings and truncated parts give
   HTTP 200 with `parse_defects`, and no exception is raised. Non-email text gives
   HTTP 400.
4. **Limits.** An oversized body returns 413. Too many parts or links are truncated
   and counted.
5. **Link filtering.** `javascript:`, `data:` and `mailto:` links are skipped. Only
   HTTP and HTTPS links reach `predict_url`, which is mocked to assert its call list.
6. **No side effects.** The database row count is unchanged. Network access is
   blocked with a mocked `socket.socket.connect`. `smtplib.SMTP` is mocked and must
   not be called.
7. **Authentication.** A request without a JWT returns 401.
8. **URL model unchanged.** The model file's SHA-256 is unchanged before and after
   the test suite.

Frontend:

1. Switching between URL and Email modes works by keyboard.
2. A `<script>` string in the subject is shown as text.
3. The "partial implementation" and "Email model: not available" labels are always
   visible.

Manual checks: desktop and mobile screenshots of both modes, and the existing URL
mode unchanged.

---

## C. Stage C: a trained email classifier, done honestly

### C1. Model

- A new, separately versioned model, for example
  `ml_model/email/artifacts/phishguard_email_model_v1.joblib`, with its own feature
  list, protocol and metrics files under `ml_model/email/`.
- A Random Forest with SHAP, matching CP1.
- **The frozen URL model, its protocol, its final test set and its 83.35% report
  are not touched.**
- The email model may use a link-count feature, but it does **not** feed URL-model
  predictions in as features. That would mix the two evaluations.

### C2. Can the datasets support the CP1 features?

Status at the time of writing (1 December 2026). The pages were read, but **no files
have been downloaded or inspected yet**. Cells marked "expected" must be confirmed by
inspecting the files.

| Source | Label | Licence / terms | Era | Notes |
| --- | --- | --- | --- | --- |
| Nazario phishing corpus | Phishing only (hand-classified, one person's inbox) | README states **CC BY 4.0** (attribution required). `private-phishing4.mbox` has no stated terms, so exclude it. | 2005–2025 (mbox files, plus yearly directories 2015–2025) | Early files are anonymised (destination IPs and domains) and later ones are not, so formatting differs by year. |
| Enron (CMU, May 2015 version) | Legitimate only (in principle; it contains spam and newsletters) | **No licence stated.** The page asks users to respect the privacy of the people involved. Messages were deleted on request. | 1998–2002 | No attachments. Invalid addresses were rewritten. Expected (to verify): no `Received` or authentication headers, plus dataset-specific `X-From`, `X-Folder` and `X-FileName` headers. |
| SpamAssassin public corpus | Ham and spam (spam is **not** the same as phishing) | Copyright stays with the senders. **No licence.** | 2002–2006 | Full headers kept. Some hostnames were replaced with `spamassassin.taint.org`. |
| MeAJOR corpus (arXiv 2507.17978) | Multi-source phishing and legitimate | Not yet checked | Mixed | Candidate only. Must check its fields (headers present?) and licence. |

**Feature availability: CP1 §3.4.3 against an Enron + Nazario pairing**

| CP1 feature | Usable? | Why |
| --- | --- | --- |
| Display name vs sender domain mismatch | Probably | Both sources have From. Enron's rewritten addresses distort it. |
| Unusual Reply-To | Risky | Expected to be rare in Enron and common in phishing, which partly reflects the decades rather than phishing. |
| SPF/DKIM results | **No** | Enron (2000–2002) is from before SPF and DKIM were in general use. The feature would perfectly separate the sources, which is pure leakage. |
| HTML/text ratio | Risky | 2001 corporate mail is mostly plain text and modern phishing is HTML. This reflects the era, not phishing. |
| External link count | Possible | Era confounding remains. |
| Urgency keywords | Possible | This is body content, so it reduces the "header-only privacy" benefit described in §2.7. |
| Transmission time-zone mismatch | **No** (expected) | It needs `Received` headers, which Enron is not expected to contain. |

**Conclusion.** A model trained on Enron (legitimate, 2001) against Nazario
(phishing, 2005–2025) would mostly learn *which dataset and which decade* a message
came from. It could easily report over 95% accuracy that means nothing for real
email. PhishGuard should not claim email-detection performance from that pairing.

### C3. What data are needed

**Required.** Legitimate emails that are:

- **contemporaneous** with the phishing data (for example 2015–2025),
- **full-header** (including `Received` and authentication results),
- **licensed for research use**, and
- ideally **from more than one organisation**.

**Ways to get them**

1. **A published corpus with a clear licence.** Check MeAJOR and similar recent
   corpora for header fields and licence. This is the lowest-risk option if one fits.
2. **Consented volunteer donation.** Participants export selected legitimate emails
   themselves. This needs ethics approval and an anonymisation procedure, so it is
   a **supervisor decision**.
3. **Fallback.** If neither is possible by the deadline, Stage C is reported as
   *not completed due to data availability*. Stage B remains clearly labelled as
   partial. No email-classifier metric is reported.

### C4. Leakage controls and evaluation protocol

The protocol is fixed and committed (with checksums) **before** the test data are
opened, following the URL model's `protocol.json` pattern.

**Before splitting the data**

1. **Remove duplicates.** Use exact SHA-256 of the normalised body, the Message-ID,
   and near-duplicate clusters (MinHash over body shingles). Each cluster counts as
   one sample.
2. **Group split, never random by message.** Messages that belong together are kept
   in the same split:
   - **Thread:** In-Reply-To, References, normalised subject.
   - **Campaign:** near-duplicate cluster, plus sender domain within a time window.
   - **Source mailbox.**
3. **Time split.** For example, train up to 2021, validate 2022–2023, and keep
   2024–2025 as a final test used **once**. Within each period, sources are kept
   balanced.

**Checks for "formatting shortcuts"** (the model learning the dataset instead of
phishing)

- Remove dataset-specific headers (`X-Folder`, `X-FileName`, `X-From`, anonymisation
  placeholders, the corpus owner's own address) before extracting features.
- **Source-probe test.** Train a model to predict the *source dataset* within a
  single class. If it succeeds easily, that feature set is leaking.
- **Shuffled-label sanity run**, which must fall to chance level.
- **SHAP review.** Top features must be plausible phishing signals, not artefacts.

**Tuning and reporting**

- Hyperparameters are tuned only on the validation period. The final test is not
  used for tuning.
- Report, separately for email detection:
  - accuracy, precision, recall, F1, false-positive rate and the confusion matrix
  - ROC-AUC and PR-AUC
  - a breakdown by source and by year
- Compare against CP1 Table 3.2 honestly.

### C5. Leakage the URL work already taught us

The URL pipeline excluded `uses_https` because it separated the *sources* rather
than phishing (`backend/app/ml/features.py:30-33`). The email pipeline applies the
same rule to authentication headers and dataset-specific headers.

---

## Questions that block progress

1. **Approve Stage B as designed?** This includes the 1 MB, 25-link and 100-part
   limits and the "claimed / unknown" authentication wording.
2. **Stage C dataset.** Choose one:
   - (a) check MeAJOR and similar licensed corpora first,
   - (b) seek supervisor and ethics approval for volunteer-donated legitimate email, or
   - (c) accept the fallback.

   Also: may I download the Nazario CC BY 4.0 files into an ignored local folder to
   confirm which header fields they contain? That is about 140 MB: five mbox files
   (about 40 MB) and the 2015–2025 folders (about 98 MB), excluding
   `private-phishing4.mbox`.
3. **Workflow map wording.** May I update only the *Check a URL* track's text to
   mention email inspection, with the layout unchanged?
