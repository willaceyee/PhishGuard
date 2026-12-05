# Dashboard metric definitions (revision 4)

Status: approved direction with two clarifications (delivery issues,
training completion); implemented on `feature/dashboard-metric-definitions`. The current
dashboard divides every outcome by assigned recipients (review finding 2).
This document defines each metric, its population and its limits before that
behaviour changes. The risk score (review finding 1) is out of scope.

Revision 4 (branch `feature/immediate-awareness-flow`) adds the two campaign
flows: see "Campaign flows" below. Every other definition is unchanged.

## What the records can and cannot show

These facts come from the current code, not from assumptions:

| Record | What it holds | Limit |
|---|---|---|
| `campaign_recipients` | One row per person per campaign (unique pair). | None for counting. |
| `campaigns.participant_flow` | `legacy_continuation` or `immediate_awareness`, fixed per campaign. Campaigns that existed before revision 4 were set to `legacy_continuation` by `upgrade-db`; new campaigns default to `immediate_awareness`. | No per-person flow: everyone in a campaign gets the same pages. |
| `tracking_events` | One row per event, with `occurred_at` set by the application server clock. Types used here: `email_delivered`, `email_failed`, `link_clicked`, `landing_viewed`, `form_submitted`, `training_viewed`, `quiz_completed`. Repeated clicks add more rows. | See "Timing" below. |
| `email_delivered` | Written after the mail server (Mailpit or Gmail SMTP) accepts one message. | Acceptance is not inbox delivery. |
| `email_failed` | Written when a send batch stops on a connection or SMTP error, for the failing recipient **and every recipient after it in that batch** (`send_campaign` in `backend/app/email_delivery.py`). | It is not a record of a failed attempt: an assignment may never have been attempted. Records cannot tell the two apart. |
| `training_results` | One row per assignment, created when the lesson page is opened. `completed` becomes true only in `submit_quiz` (`backend/app/training.py`); `completed_at` is overwritten on every submission. | There is no lesson-completion event. "Training completed" means "quiz submitted". |
| `quiz_results` | One row per assignment. A resubmission overwrites `score` and `completed_at`. | Only the latest score exists. Earlier scores are lost. |

## Unit of counting

Every metric counts **recipient assignments** (one person in one campaign).
The overall summary adds assignments across campaigns. Distinct people are
reported separately and labelled as people, never mixed into assignment
rates.

Each assignment counts **at most once per outcome**, however many matching
events it has.

## Delivery populations (mutually exclusive)

Every assignment falls into exactly one of these:

| Population | Rule |
|---|---|
| **Accepted** | At least one `email_delivered` event. |
| **Delivery issue** | No `email_delivered` event, and at least one `email_failed` event. Shown as "delivery issue: send error or not attempted after a send error". Never called "failed send attempts". |
| **Not sent** | Neither event. |

An acceptance is never erased by a later event. With no acceptance, every
delivery record is an issue record, so "latest record is an issue" and "has
an issue record" give the same answer.

**Delivery records** are reported separately as raw counts ("4 acceptance
records, 1 delivery-issue record"). They are never used as recipient counts,
so a retry cannot count one assignment twice, and issue records are not
presented as attempts.

**Separate fix (not part of this change):** record each real attempt and its
outcome, and mark recipients skipped after a batch error as "not attempted".
Until then, the delivery-issue count is an upper bound on failed attempts.

**Acceptance time** for an assignment = its earliest `email_delivered`
`occurred_at`.

## Outcome timing

Each outcome uses its own events: `link_clicked` (clicked),
`form_submitted` (continued on the practice page) and `quiz_completed`
(quiz submitted).

**Training completion is quiz submission.** The code has no explicit lesson
completion event. The only place that marks training complete is
`submit_quiz`, which also writes `quiz_completed`. The lesson page writes
`training_viewed` but nothing marks reading it as finished. So:

- The interface labels the outcome "Training completed (quiz submitted)".
- Its time is the **first quiz submission time**, described as such. It is
  not presented as a measured lesson-completion time.
- The **latest quiz score** is the only stored score. It is reported apart
  from the first submission time; the two may come from different
  submissions.

For an **Accepted** assignment, each outcome is placed in one of three groups:

- **After acceptance**: at least one matching event at or after the
  acceptance time. Counted in the rates.
- **Before acceptance only**: matching events exist, all earlier than the
  acceptance time. Not counted in the rates; shown separately as "recorded
  before the email was accepted".
- **Timing unknown**: the outcome is recorded without any timestamped event
  (for example a completed training result or a quiz result with no
  `quiz_completed` event).
  Not counted in the rates; shown separately as "timing not recorded".

If an assignment has events both before and after acceptance, it counts once
in the rate (after acceptance). It also counts once in the "before
acceptance" notice, so the earlier activity stays visible. A later acceptance
never moves earlier activity into the rates.

For **Failed** and **Not sent** assignments, any outcome is shown as
"recorded with no accepted email" and never counted in the rates.

### Timing uncertainty (shown in the method note)

- All timestamps come from one application server clock, so their order is
  reliable only to that clock's resolution. Equal timestamps count as "at or
  after" acceptance.
- The acceptance record is written just after the mail server accepts the
  message. Activity in that short gap would appear as "before acceptance".
- Events show that a tracking link was requested. They do not prove that a
  person acted: an email security scanner, a link preview or an administrator
  testing the link produces the same record. Scanner activity cannot
  currently be separated from human activity.

## Campaign flows

Each campaign records which pages a recipient sees after clicking.

| | Legacy practice page (`legacy_continuation`) | Immediate awareness page (`immediate_awareness`) |
|---|---|---|
| After the click | A simulated "verify your account" practice page with a continue button | An awareness page that says the email was a practice phishing email and explains warning signs |
| Next step | Continue (POST `/simulation/<token>/submit`), then the lesson and quiz | A link straight to the lesson and quiz |
| Events, in order | `link_clicked`, `landing_viewed`, `form_submitted`, `training_viewed`, `quiz_completed` | `link_clicked`, `landing_viewed`, `training_viewed`, `quiz_completed` |
| "Continued on the practice page" | Counted | **Not applicable**: the step does not exist |

The old submission endpoint still answers for every campaign, so links
in emails already sent keep working. Only legacy-flow campaigns count a
`form_submitted` event as a continuation.

What each event shows, and what it does not:

- `link_clicked`: the server received a request for the tracking link. Mail
  security scanners and link previews can produce the same request.
- `landing_viewed`, `training_viewed`: the server received a request for the
  page and sent it. They do not prove the page was displayed, or read.
- `quiz_completed`: the quiz form was submitted. This is recorded activity, not
  proof that a person took the quiz; automated tools can also submit forms.

Each step is a separate event, so a click is never counted as a page view
and a page view is never counted as quiz completion.

### Risk score across flows

The risk weights are unchanged: click 25, simulated submission 45,
incomplete training 20, quiz gap up to 10. Changing them needs a separate
proposal. For an immediate-awareness assignment the submission factor is
**not applicable** (0 points, marked `applicable: false`), so its score
cannot exceed 55 and cannot reach High (60 or more). Each person's score
carries a `score_basis`: `legacy_continuation`, `immediate_awareness` or
`mixed`. The dashboard states how many people have awareness-only or mixed
scores and says to compare scores only within the same flow. Historical
legacy scores are calculated as before.

## Metrics

| Metric | Numerator | Denominator | Shown as |
|---|---|---|---|
| Emails accepted | Accepted assignments | Assigned | "3 of 3 assignments" |
| Delivery issues | Delivery-issue assignments | Assigned | "1 of 3 assignments" |
| Not sent | Not-sent assignments | Assigned | "1 of 3 assignments" |
| Clicked | Accepted assignments with a click after acceptance | Accepted | "2 of 3 accepted (67%)" |
| Continued on the practice page | Accepted legacy-flow assignments with a submission after acceptance | Accepted legacy-flow assignments | "1 of 3 accepted (33%)"; "Not applicable" for an immediate-awareness campaign |
| Training completed (quiz submitted) | Accepted assignments with a `quiz_completed` event at or after acceptance | Accepted | "2 of 3 accepted (67%)" |
| Quiz responses | Same assignments, with a stored quiz result | Accepted | "2 responses" |
| Average quiz score | Mean of the latest stored scores of those responses | Number of responses | "90% across 2 responses (latest score each)" |

Separate notices (never in a rate):

- "Recorded before the email was accepted", per outcome.
- "Recorded with no accepted email", per outcome.
- "Timing not recorded", per outcome.

### Unavailable values

- With no accepted assignments, every rate is **unavailable**. The API returns
  `null`, and the interface shows "No emails accepted yet", never 0%.
- With no quiz responses, the average is unavailable ("No quiz responses"). A
  missing quiz result is never a score of zero.
- For a campaign without a practice-page step, the continuation rate is **not
  applicable**. The API returns `submission_rate: null` with
  `continuation.applicable: false`, and the interface shows "Not applicable",
  never 0%. Across campaigns, the continuation rate uses only accepted
  legacy-flow assignments.
- "Accepted by the mail server" is never described as delivered to an inbox.

## Acceptance examples

In each example A, B and C are assignments in one campaign. t1 < t2 < t3 are
`occurred_at` times.

| # | Situation | Records | Expected result |
|---|---|---|---|
| 1 | No emails sent | 3 assignments, no events | Accepted 0 of 3; delivery issues 0; Not sent 3. All rates unavailable ("No emails accepted yet"). |
| 2 | Delivery issue, then successful retry | A: `email_failed` t1, `email_delivered` t2 | A is Accepted (one assignment), acceptance time t2. Records: 1 acceptance, 1 delivery issue. Delivery-issue assignments 0. |
| 3 | Duplicate acceptance | A: `email_delivered` t1, `email_delivered` t2 | Accepted counts A once. Acceptance time t1. Records: 2 acceptance. |
| 4 | Click before acceptance | A: `link_clicked` t1, `email_delivered` t2 | Accepted 1; Clicked 0 of 1 (0%). Notice: 1 click recorded before the email was accepted. |
| 5 | Click after acceptance | A: `email_delivered` t1, `link_clicked` t2, `link_clicked` t3 | Clicked 1 of 1 (100%). Two click events still count once. |
| 5b | Clicks both before and after | A: `link_clicked` t1, `email_delivered` t2, `link_clicked` t3 | Clicked 1 of 1 in the rate; the notice also shows 1 assignment with a click before acceptance. |
| 6 | Activity with no acceptance | A: `link_clicked` t1, `form_submitted` t2; no delivery events | A is Not sent. Rates unavailable if nothing else is accepted. Notice: 1 click and 1 submission recorded with no accepted email. |
| 6b | Activity after a delivery issue only | A: `email_failed` t1, `link_clicked` t2 | A is a delivery issue. The click is shown as recorded with no accepted email. |
| 7 | Missing quiz results | A and B accepted; A has `quiz_completed` after acceptance with score 4/5; B has none | Quiz responses 1; average 80% across 1 response. B is not a zero. Training completed 1 of 2. |
| 7b | Training result without a timestamped event | A accepted; training result completed, no `quiz_completed` event | Training completed excludes A. Notice: 1 quiz submission with timing not recorded. |
| 7c | Quiz retaken after acceptance | A: `email_delivered` t1, `quiz_completed` t2 (score 2/5, overwritten), `quiz_completed` t3 (stored 5/5) | Training completed 1 of 1; first submission time t2; average uses the stored latest score 5/5. |
| 8 | Same person in two campaigns | Person P assigned to campaigns X and Y; accepted in both; clicked after acceptance in X only | Overall: 2 assignments accepted, Clicked 1 of 2 assignments. People: 1 person, who clicked in 1 of 2 campaigns. Per-campaign: X 1 of 1, Y 0 of 1. |

### Evidence seed

Decision: the synthetic seed gains labelled acceptance records with a
consistent timeline (branch `feature/synthetic-seed-acceptance`). Existing
screenshots and historical evidence are not changed.

## Out of scope

- Changing the risk weights (review finding 1). Revision 4 only discloses the score basis.
- Recording each delivery attempt separately (see "Separate fix" above).
- Keeping every quiz score, or adding an explicit lesson-completion event.
  These need new columns or events and are follow-ups only.
