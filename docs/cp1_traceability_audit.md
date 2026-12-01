# CP1 Traceability Audit

Audit date: 1 December 2026. Baseline: `main` at `2097b3c` (includes the overview
workflow map).

This document compares every relevant commitment in the CP1 proposal
(*WillaceYeeWaiRuo_23015571_Proposal.docx*) with the current PhishGuard code. It
records what exists, what is partial or missing, and the smallest update that would
close each gap. It does not change any behaviour.

## How to read this audit

**Status values**

| Status | Meaning |
| --- | --- |
| Implemented | The behaviour exists and a user can carry it out. |
| Partial | Some of the commitment exists; a named part is missing. |
| Missing | No code supports it. |
| Pending evaluation | The software exists, but the promised study or measurement has not been run. |
| Intentional deviation | Built differently on purpose; the reason should be recorded in the report and, where marked, agreed with the supervisor. |

**Three kinds of evidence are kept apart**

1. **Source code**: what the code says it does (file and line references).
2. **Tests run**: suites actually executed for this audit (results below).
3. **Runtime observed**: behaviour actually seen in a running app or API during
   this audit.

A source-code finding alone does not prove runtime behaviour.

## Evidence collected for this audit

### Tests run (1 December 2026, on `main` at `2097b3c`)

| Suite | Command | Result |
| --- | --- | --- |
| Backend | `python -m pytest` (in `backend/`) | **362 passed**, total coverage 93.14% (the minimum required is 85%) |
| Frontend | `npm test` (in `frontend/`) | **72 passed** in 4 files |
| Frontend lint | `npm run lint` | No problems |

### Runtime observed

**A. Campaign status probe.** This used a disposable SQLite database and the Flask
test client, with mail delivery pointed at a closed port so nothing could be sent.

| Action | Observed result |
| --- | --- |
| Create a campaign with `status: "scheduled"` and `scheduled_date: 2020-01-01T00:00:00Z` (in the past) | HTTP 201. Status stays `scheduled`. Nothing runs, and no tracking events are created. |
| PATCH status to `completed` on a campaign with no recipients and no sends | HTTP 200. Accepted. |
| PATCH status to `banana` | HTTP 200. Accepted. Status is free text. |
| Read back `scheduled_date` | `2020-01-01T00:00:00`. The UTC marker was lost on SQLite. |
| `POST /api/detection/predict` without a login token | HTTP 401. The API requires authentication. |

**B. Earlier sessions (30 November 2026).** These used a disposable seeded database
in the browser:

- Signing in showed the overview analytics and the workflow map.
- Selecting a workflow step made no API requests.
- "Open Sending profiles" only made the page's own GET requests.
- The layout was checked at 1900 px, 900 px and 375 px.

These are the only runtime observations. Nothing else in this audit was observed
running.

## A. Traceability table

Code paths are relative to the repository root.

### Objective 1, §1.4.1 and §3.3: Phishing simulation module

| ID | Proposal requirement | Status | Code / evidence | What a user can actually do | Smallest appropriate update | Acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | Create and customise templates (§1.4.1, §3.3) | Implemented | `backend/app/routes.py` template CRUD; `frontend/src/pages/Templates.jsx`; link placeholder `backend/app/email_delivery.py:24` | Create, edit and delete templates with a subject, body, category and tracking-link placeholder. | None. | — |
| S2 | Built-in library: credential, IT notice, prize, payroll scenarios (§3.3) | Missing | No seeded templates. `backend/scripts/seed_evidence.py` holds one evidence template. | The administrator writes every template by hand. | Add an optional seed command that loads four clearly fictional templates, one per CP1 scenario. | Running it on an empty database creates four templates. Running it again creates no duplicates. Tests cover both. |
| S3 | AI role-based template generation through a language-model API (§1.4.1, §1.4.2, §3.3) | Missing | No LLM client in `backend/requirements.txt` or `backend/app/`. | None. | **Supervisor decision.** Either (a) role- and department-aware placeholders (`{{name}}`, `{{department}}`, `{{role}}`) with role-tagged templates and no external API, or (b) an optional LLM-assisted draft that the administrator must edit and approve. Option (b) sends organisation data to a third party. | (a) Each recipient's message uses their own role and department, and tests cover the substitution. (b) A draft is never sent without explicit approval, and a manual library still works when the API is down. |
| S4 | Schedule campaigns and set attack time windows (§1.4.1, §3.2.1, §3.3) | Missing (decorative) | `routes.py:199-210` accepts `scheduled_date` and any status. `Campaigns.jsx:226-230` offers Draft/Scheduled/Active, with no date field. No scheduler exists. `email_delivery.py:302,308` only sets `delivery_failed` or `active`. Runtime probe A. | Picking "Scheduled" changes a label only. Email is sent only by the manual confirmation flow. | **Stage D:** real scheduling (see "Stage D outline" below). | See Stage D. |
| S5 | Manage target users (§3.3; "uploading of users" in §3.8.4) | Partial | `frontend/src/pages/Users.jsx` adds users one at a time and handles approve/revoke. No bulk import. | Add, approve, revoke and delete users individually. | Optional CSV import with validation. New users start not approved. | Valid rows are imported and invalid rows are reported. No imported user is approved automatically. |
| S6 | Unique per-user tracking tokens (§3.3, §3.6.1) | Implemented | `models.py:172` (`tracking_token` unique); `simulation.py:37` `add_campaign_recipients` | Each assigned recipient gets a unique link. | — | — |
| S7 | Tokens "expire where necessary" (§3.6.1) | Missing | `simulation.py:22` `recipient_for_token` has no expiry check. | Links work indefinitely. | Optional expiry per campaign (for example, N days after delivery). Expired links show the existing `simulation_expired.html`. | An expired token returns the expired page and records no event. Tests cover this. |
| S8 | Fake landing page keeps no user data (§3.3, §3.6) | Implemented | `simulation.py:174-182` (submitted values are deliberately ignored); `simulation_landing.html` has no input fields | The recipient can only choose "I would continue". | — | — |
| S9 | Send through a controlled SMTP environment (§3.2.1, §3.7) | Implemented | `email_delivery.py` uses smtplib with Mailpit or Gmail, a typed confirmation phrase, recipient approval, and recipient and hourly limits | Preview, confirm and send to approved recipients. | — | — |
| S10 | Track click and submission events (§3.2.1) | Implemented | `simulation.py:157-182` (`link_clicked`, `landing_viewed`, `form_submitted`) | Clicks and submissions appear on the overview. | — | — |
| S11 | Track email opens (§3.2.1, §3.5.1) | Missing | No open pixel or open event. | None. | **Supervisor decision.** A remote tracking image is unreliable (mail privacy proxies pre-load images, and blocked images hide real opens) and is itself a privacy concern. Recommendation: record this as an intentional deviation, or label any open metric "image loaded (unreliable)". | If implemented: shown with its caveat and never counted towards risk. |

### Objective 2 and §3.4: Machine-learning detection engine

| ID | Proposal requirement | Status | Code / evidence | What a user can actually do | Smallest appropriate update | Acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | Random Forest URL classifier (§1.4.1, §3.4.2) | Implemented, with deviations | `backend/app/ml/features.py` (19 extracted features, 18 used); `ml/service.py`; `detection.py`; `Detection.jsx` | Paste a URL and get a prediction, a probability and the top SHAP factors, entirely offline. | None to the model. It is frozen; see D8. | — |
| D1a | WHOIS domain-age feature (§3.4.2) | Intentional deviation | `docs/phase5_ml_detection.md` §"Safety boundary": no WHOIS, DNS or HTTP lookups | — | Record it in the report: domain age needs a network lookup, which breaks the offline safety rule. | Report states the reason. |
| D1b | Datasets PhishTank, UCI (30 features), Tranco or Alexa (§3.4.1) | Intentional deviation | Current model: PhishTank-format phishing, an external legitimate-URL archive and Tranco homepages (`phase5_ml_detection.md` §3). UCI pre-extracted features cannot be computed from raw URLs, so the live model does not use them. | — | Record the change and the reason in the report. | Report states the reason. |
| D2 | Email-header features (§3.4.3) | Missing | No email parsing anywhere in `backend/app`. | None. | **Stage B** (inspection) and **Stage C** (trained model). See [email_detection_design.md](email_detection_design.md). | See the design document. |
| D3 | A classifier that labels an email as phishing or legitimate (§1.3.2 Obj 2, §1.4.1) | Missing | No email model artifact. | None. URL analysis of one link is **not** email classification. | Stage C, only with suitable data. | See the design document. |
| D4 | SHAP explanations as plain-language statements (§3.4.4) | Partial | `ml/service.py:76` returns feature labels such as "URL length" with observed values. `Detection.jsx:41-48` shows them. | Read which feature pushed the prediction up or down. | Add a sentence template per feature, for example "The link uses an IP address instead of a name". | Every URL feature has a sentence. Tests check that the sentences match the direction of the SHAP value. |
| D5 | Separate ML microservice and API (§3.2) | Intentional deviation | `detection.py` is a Flask blueprint inside the main API. The model is a replaceable joblib file (`config.py` `ML_MODEL_PATH`). | — | Record in the report. The model can still be retrained independently, which was the stated goal. | Report states it. |
| D6 | Simulation automatically sends email or URL characteristics to the classifier (§3.2.1) | Missing | No connection between `simulation.py` and `ml/`. | None. | After Stage B: an "Inspect this template" action in Templates runs the email inspector on the composed message, with a sample link. The results can feed targeted training (T2). It never classifies recipient behaviour. | Inspecting a template sends nothing and stores nothing. The results match the Detection page's email mode. |
| D7 | Detection explanations reused in training (§3.4.4) | Missing | `simulation_training.html` contains generic text. | — | Combine with T2. | See T2. |
| D8 | Model evaluation: accuracy, precision, recall, F1 and false-positive rate against the targets in Table 3.2 (§3.4.6, §3.8.5) | URL: complete, targets not met. Email: missing. | `ml_model/artifacts/final_untouched_evaluation.json`: accuracy 83.35%; phishing precision 87.77%; recall 77.5%; F1 82.32%; confusion matrix legitimate 892/108 and phishing 225/775, so false-positive rate 10.8%. | — | Report these honestly against the targets of 95% accuracy and under 5% false positives. Do **not** retrain or overwrite the frozen URL model or its evidence. Email metrics are reported separately in Stage C. | The URL figures stay unchanged. Email metrics appear in a separate file. |

### §3.5: Awareness training

| ID | Proposal requirement | Status | Code / evidence | What a user can actually do | Smallest appropriate update | Acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | Triggered immediately on a failure event (click **or** submission) (§1.4.1, §3.5) | Partial | A click opens the landing page (`simulation.py:157-171`). Training opens only after "I would continue" (`simulation.py:174-182`). | A recipient who clicks but does not continue never sees the lesson. | Add a "What should I have noticed?" link on the landing page that opens the same training page. A recipient who clicks then reaches training without having to "submit". | A click-only recipient can reach training. Tests check that it records no `form_submitted` event. |
| T2 | Explainer showing what this user missed in this email, with highlighted indicators (§1.4.1, §3.5) | Missing | The lesson is the same five generic checks for every campaign (`simulation_training.html`). | Read generic advice. | Store per-template "red flags" (short administrator-written notes, optionally pre-filled from Stage B template inspection). Show them on the training page with the subject and sender as escaped text. | Each campaign's lesson shows its own template's red flags. Templates without flags fall back to the generic checks. |
| T3 | Short educational video (§3.5) | Missing | — | — | **Decision.** It needs a properly licensed or self-made video, self-hosted or embedded without third-party tracking. Alternative: record it as a deviation. | If added: the video plays from PhishGuard's own server and has captions. |
| T4 | Five-question multiple-choice quiz (§1.4.1, §3.5) | Implemented | `training.py:19` `QUIZ_QUESTIONS` (5); `training_quiz.html` | Answer and submit five questions. | — | — |
| T5 | Record quiz scores and completion timestamps and feed risk scoring (§3.5) | Implemented, with a caveat | `training.py:146-160` overwrites one `QuizResult` per recipient on retake. `analytics.py` risk score. | Scores appear per campaign and in risk scores. | Keep quiz-attempt history (an attempt table) so retakes do not erase the first score. Needed for E2. | Every attempt is stored. The dashboard states which attempt it uses. |

### §1.4.1 and §3.5.1: Administrative analytics dashboard

| ID | Proposal requirement | Status | Code / evidence | What a user can actually do | Smallest appropriate update | Acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | Click-through, credential-attempt, training-completion and quiz metrics | Implemented | `backend/app/analytics.py`; `frontend/src/pages/Overview.jsx` | See KPIs and per-campaign outcomes. | — | — |
| A2 | Per-user risk score | Implemented | `analytics.py` `risk_method`; Coaching priorities panel | See ranked users with their method. | — | — |
| A3 | Department statistics and heatmap (§1.4.1, §3.5.1) | Missing | `User.department` exists (`models.py:45`), but `analytics.py` only aggregates per user. | None. | Department aggregation in the API, plus a compact department-by-metric table or heatmap panel added *below* the current panels. The approved layout is unchanged. | Rates per department match the underlying events. Departments with fewer than N people are flagged as small samples. |
| A4 | Repeat-failure rate (§3.5.1, §3.8.6) | Missing | Data exists: `TrackingEvent` per recipient across campaigns. | None. | Compute users who failed (clicked or submitted) in two or more campaigns, divided by users assessed in two or more. | Hand-built fixtures produce the expected rate. |
| A5 | Awareness trend over time across campaigns (§1.4.1) | Missing | — | None. | Per-campaign series (by send date) of click, submission and quiz averages. | Ordered by the campaign's actual send time. Campaigns never sent are excluded. |
| A6 | Reporting rate (§1.4.1) | Missing | No "reported" event exists. | None. | **Decision.** Real reporting happens outside PhishGuard (the organisation's report button or mailbox). Smallest honest option: an administrator records "reported" per recipient, with the time and an optional note. Alternative: a deviation. | If added: reported events are separate from clicks, and the rate is shown as "recorded reports". |
| A6b | Open rate | See S11 | | | | |

### §3.6 and §3.6.1: Ethics and security controls

| ID | Proposal requirement | Status | Code / evidence | What a user can actually do | Smallest appropriate update | Acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- |
| X1 | Institutional consent before simulations | Procedural; partly supported | Per-recipient approval `User.simulation_email_approved` (`models.py:47`); delivery confirmation phrase | Only approved recipients can be sent to. | None in code. Document the consent procedure. | — |
| X2 | No real credentials captured | Implemented | `simulation.py:174-182`; landing page has no fields; `backend/tests/test_security.py` | — | — | — |
| X3 | Domain whitelisting (§3.6, §3.6.1, §3.8.3) | Partial | Per-recipient approval; Gmail requires one valid mailbox (`email_delivery.py:87`); public URL must be HTTPS outside localhost. There is **no domain allowlist**. | Any approved address in any domain can be emailed. | Add a configurable `ALLOWED_RECIPIENT_DOMAINS`, enforced when approving and when sending (including scheduled sends). | Approving or sending to an address outside the list fails with a clear message. Tests cover both. |
| X4 | Anonymised exported reports | Missing (there is no export) | — | — | Only needed if exports are added. Otherwise record it as not applicable. | — |
| X5 | Opt-out mechanism (§3.6) | Missing | — | — | Per-user opt-out flag recorded by an administrator (date only, with no medical details). It blocks assignment and every send path, including the scheduler. Optional: a participant self-service opt-out link (**decision**). | An opted-out user cannot be assigned, sent to, or scheduled. Tests cover each path. |
| X6 | Role-based access control | Partial | All `/api/*` routes need a JWT (`flask_jwt_extended`). There is one administrator role and no separate roles. End users have no accounts, only token pages. | Every administrator can do everything. | Record as acceptable for this scope, or add read-only analyst roles if the supervisor wants them. | — |
| X7 | Secure password hashing and sessions | Implemented | `models.py` `Admin.set_password`; JWT expires after 1 hour (`config.py`) | — | — | — |
| X8 | Administrator action audit log (§3.6.1) | Missing | — | — | An append-only `admin_actions` table recording who did what and when (create campaign, approve user, edit template, send, schedule, cancel). It never stores message bodies or passwords. | Each listed action writes one row. There is no update or delete API. |

### §3.8: Testing and evaluation

| ID | Proposal requirement | Status | Evidence | Next step |
| --- | --- | --- | --- | --- |
| E1 | Unit and integration tests, including "email header features extracted properly" (§3.8.1, §3.8.2) | Implemented for the existing features. Email-header extraction is missing. | 362 backend and 72 frontend tests passed (see above). | Stage B adds parser tests. |
| E2 | Pre- and post-training assessment (§1.3.2 Obj 3, §3.8.6) | Missing | There is no pre-test. Quiz retakes overwrite (T5). | Separate pre- and post-assessment records linked to the participant and campaign. A retake is **not** a baseline. |
| E3 | Usability testing with volunteers (§3.8.4) | Pending evaluation | `docs/usability_testing_guide.md`, `docs/usability_questionnaire.md`, `backend/scripts/analyze_usability.py` | Postponed by you. No results exist and none will be invented. |
| E4 | Awareness-improvement evaluation (§3.8.6) | Pending evaluation | Requires E2 and participants | Postponed. |
| E5 | Security tests: authentication, no credential storage, domain whitelisting (§3.8.3) | Partial | `test_security.py`, `test_auth.py`. There are no domain-allowlist tests because the allowlist does not exist. | Added with X3. |

### Architecture and stack deviations (§3.2, §3.7)

| Proposal | Current | Status |
| --- | --- | --- |
| PostgreSQL | PostgreSQL by default (`config.py`); SQLite for tests and demos | Matches |
| Separate ML microservice | In-process blueprint | Intentional deviation (D5) |
| Docker and Nginx deployment | Only `docker-compose.mailpit.yml` | Missing. Record as a deviation, or add containers late if needed. |
| Schema migrations | Hand-written `ALTER TABLE` upgrades in `backend/app/__init__.py:54-90`. No migration framework. | Works for small additive changes. Each new stage adds one small, reversible upgrade and backs up the real database first. |
| Dataset: Enron and Nazario for email | Not used, and not yet assessed in the code | See [email_detection_design.md](email_detection_design.md) §C. |

## Items needing supervisor agreement

1. **S3 AI template generation:** a placeholder-based alternative, or an external LLM.
2. **S11 / A6 open and reporting rates:** implement with caveats, or record as deviations.
3. **T3 educational video:** source and licence, or a deviation.
4. **D1a, D1b, D5 and deployment:** the deviations already taken.
5. **D8:** URL targets not met (83.35% accuracy and a 10.8% false-positive rate against
   targets of 95% and under 5%).
6. **Stage C email dataset:** the choice of legitimate-email source (see the design
   document). This may need ethics approval if volunteers donate emails.

## Recommended priority order

| Order | Stage | Why |
| --- | --- | --- |
| 1 | **B: email inspection in Detection** (partial implementation, clearly labelled) | Closes the most visible CP1 gap without needing data. Unblocks D6 and T2. |
| 2 | **C: trained email classifier** | Only once a suitable dataset is agreed. Runs in parallel with D if data arrives later. |
| 3 | **D: campaign lifecycle and scheduling** | CP1 promises scheduling explicitly. Today the status is decorative and free text. |
| 4 | **E2 + T5: pre/post assessment storage and quiz-attempt history** | Needed before any participant evaluation. |
| 5 | **A3–A5: department analytics, repeat failure, trends** | Data already exists, so this is mostly aggregation. |
| 6 | **T1 + T2 (+ D6, D7): click-to-training path and template-specific feedback** | Builds on Stage B inspection. |
| 7 | **X5, X3, S7, X8: opt-out, domain allowlist, token expiry, audit log** | Small safety controls. X5 and X3 should be in place before real participants. |
| 8 | Decisions: S2, S3, S5, S11, A6, T3 | After the supervisor's answers. |

## Stage D outline (campaign lifecycle and scheduling)

This is a summary for planning; the detailed design comes after Stage B.

**Verified current sending behaviour**

- Email is sent only by `POST /api/campaigns/<id>/send` after the confirmation phrase.
- Already-delivered recipients are skipped (`pending_recipients`).
- On an SMTP error, the remaining recipients get `email_failed` and the status becomes
  `delivery_failed`. Otherwise the status becomes `active`.
- The status can also be set to any text through PATCH.

**Proposed states, each tied to real behaviour**

| State | Meaning |
| --- | --- |
| `draft` | Editable. Nothing can be sent. |
| `scheduled` | A saved schedule exists: send time (UTC), the administrator's timezone, the reviewing administrator, and a snapshot of the review (template version, sending profile, recipient list). Editing the template, profile or recipients invalidates it and returns the campaign to `draft`. |
| `sending` | The executor holds a lease on the campaign. |
| `active` | At least one email was delivered. Tracking is open. |
| `partially_failed` | Some deliveries failed. Retrying failed recipients needs the confirmation phrase again. |
| `completed` | The administrator closed the campaign. Links can expire. |
| `cancelled` | Cancelled before execution. Nothing was sent. |

**Transition rules**

- Only listed transitions are allowed, and arbitrary status text is rejected.
- Changing a status never sends email.

**Scheduler**

- An in-process poller runs once a minute (no new infrastructure).
- It claims due campaigns with an atomic status update (`scheduled` to `sending`).
- At execution time it re-checks recipient approval, opt-out, domain allowlist,
  profile readiness, limits and already-delivered recipients.
- Every run is logged in a `campaign_runs` table.
- After a restart, any run left in `sending` past its lease is marked
  `needs_review`. It is **not** resent automatically.

**Migration**

- Existing campaigns keep their status text.
- Legacy `scheduled` campaigns become `draft`, with a note.
- Nothing is activated or sent during migration.

## Sources consulted for dataset provenance

- Nazario phishing corpus index, README and licence (CC BY 4.0):
  <https://monkey.org/~jose/phishing/>
- Enron Email Dataset, CMU (May 2015 version, no licence stated, privacy request):
  <https://www.cs.cmu.edu/~enron/>
- SpamAssassin public corpus readme (full headers, copyright with senders, no
  licence): <https://spamassassin.apache.org/old/publiccorpus/readme.html>
- MeAJOR multi-source phishing email corpus (candidate, not yet assessed):
  <https://arxiv.org/abs/2507.17978>
