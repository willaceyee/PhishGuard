# Email Inspection (Stage B, partial implementation)

Email inspection is the **Email** tab on the Detection page. It inspects one raw
email offline and reports four things separately:

| Section | What it means |
| --- | --- |
| **Email model** | Always "Not available". No trained email classifier exists yet (Stage C). PhishGuard gives **no overall email score**. |
| **URL model** | The existing frozen URL model's prediction and probability for each HTTP or HTTPS link in the email. Its 83.35% final accuracy applies to URLs only. |
| **Warning signs** | Rule-based indicators, such as a Reply-To domain that differs from the sender's domain or urgency wording. Each is a reason to look closer, **not proof**, and none has a percentage. |
| **Not checked or unavailable** | Evidence that could not be checked, for example missing authentication results, attachments not opened, images not loaded, or limits reached. Missing evidence means **unknown**. |

This is a **partial implementation** of the CP1 email-header detection requirement.
It must not be described as a trained email detector until Stage C produces an
independently evaluated email model. The design and dataset plan are in
`docs/email_detection_design.md` on branch `docs/cp1-traceability-audit`.

## How to use it

1. Open **Detection** and select **Email**.
2. In your mail app, choose "Show original" or "View source". Copy everything and
   paste it, or select **Open .eml file**.
3. Select **Inspect email**.
4. For any analysed link, **Explain this link** shows the URL model's SHAP factors
   for that link.

## Authentication results (SPF, DKIM, DMARC)

- Every `Authentication-Results`, `ARC-Authentication-Results` or `Received-SPF` line
  is shown as **"Claimed by the message"**. Anyone who handled or forwarded a message
  can add or forge these lines.
- **No result in the message** is shown as **"Unknown"**, never as "failed".
- PhishGuard does not verify SPF or DKIM. Verification needs DNS lookups at delivery
  time, and inspection is offline.
- **Optional setting.** Set `EMAIL_TRUSTED_AUTHSERV_IDS` (comma-separated) to your own
  receiving mail servers. The **topmost** `Authentication-Results` header from one of
  those servers is then shown as "Reported by your mail server". That still means
  *reported*, not *verified by PhishGuard*. When the setting is empty, every result is
  a claim.

## Safety and privacy

- **Login required.** `POST /api/detection/email` requires login, like URL detection.
- **Nothing is stored.** No database rows are written. Raw emails are never logged;
  a failure logs only the error type.
- **Nothing is fetched or run.** No links are visited, no remote images are loaded,
  attachments are listed by name, type and encoded size but never decoded or opened,
  and HTML is tokenised with the standard-library parser. It is never rendered or
  executed.
- **Nothing is sent.** No email is sent.
- **Displayed as text.** The page shows submitted content as plain text. A `<script>`
  in a subject is displayed, not run.
- **No upload to the server.** The browser reads an `.eml` file itself and sends its
  text as JSON. Multipart uploads are not accepted, because the server could spool
  them to a temporary file on disk.

## Limits

| Limit | Value | Setting |
| --- | --- | --- |
| Message size | 1,000,000 bytes (HTTP 413 above it) | `EMAIL_INSPECTION_MAX_BYTES` |
| MIME parts inspected | 100 | `config.py` |
| Message text inspected | 200,000 characters | `config.py` |
| Headers inspected | 300 | `config.py` |
| Links collected / sent to the URL model | 500 / 25 | `config.py` |

Text that is not an email (no recognisable header block) returns HTTP 400. Malformed
MIME is inspected as far as possible, and the problems appear under *Not checked*.

## Design changes made during implementation

| Design said | Implemented | Why |
| --- | --- | --- |
| Accept JSON or a multipart `.eml` upload | JSON only. The browser reads the file. | Werkzeug may write large multipart uploads to a temporary file. JSON keeps the message in memory only. |
| SHAP factors for every analysed link | Link predictions are batched. Factors load when **Explain this link** is selected, using the existing `/api/detection/predict`. | SHAP on the 400-tree URL model takes about 0.5 s per link (about 28 s for 25 links, measured). Batched prediction took 91 ms for 25 links. A test confirms the batch gives the same prediction and probability as `/predict`. |

The URL model file, threshold, features, final test data and evaluation evidence are
unchanged. The model's SHA-256 is still
`ac1dc5aac4d97333faea4bcf49a8323b55c49d9d7994db1a42f17c9f5cef9edc`.

## Tests

- **Backend:** `backend/tests/test_email_inspection.py`, using synthetic `.test` and
  `example` fixtures only. It covers:
  - header parsing
  - authentication shown as claims, and missing authentication as unknown
  - forged lower headers
  - indicator wording
  - attachments never decoded
  - script text ignored
  - link filtering and limits
  - malformed MIME and missing fields
  - non-email input
  - login required
  - URL model unavailable
  - size limit
  - no database writes, network or SMTP calls
  - no message content in logs
  - batch predictions matching `/predict`
- **Frontend:** `frontend/src/pages/Detection.test.jsx` covers:
  - keyboard mode switching
  - separated sections and the partial label
  - claims and unknown wording
  - escaped content
  - URL model unavailable
  - size limit
  - `.eml` reading
  - on-demand factors
  - errors

The fixtures exercise the software only. They are **not** evidence of detection
performance.
