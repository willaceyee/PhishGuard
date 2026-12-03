# Dashboard metric definitions (proposal, revision 2)

Status: proposal for review. Nothing here is implemented. The current
dashboard divides every outcome by assigned recipients (review finding 2).
This document defines each metric, its population and its limits before that
behaviour changes. The risk score (review finding 1) is out of scope.

## What the records can and cannot show

These facts come from the current code, not from assumptions:

| Record | What it holds | Limit |
|---|---|---|
| `campaign_recipients` | One row per person per campaign (unique pair). | None for counting. |
| `tracking_events` | One row per event, with `occurred_at` set by the application server clock. Types used here: `email_delivered`, `email_failed`, `link_clicked`, `form_submitted`, `training_viewed`, `quiz_completed`. Repeated clicks add more rows. | See "Timing" below. |
| `email_delivered` | Written after the mail server (Mailpit or Gmail SMTP) accepts one message. | Acceptance is not inbox delivery. |
| `email_failed` | Written when a send batch stops on a connection or SMTP error, for the failing recipient **and every recipient after it in that batch**. | A "failed" assignment may never have been attempted. Records cannot tell the two apart. |
| `training_results` | One row per assignment. `completed` becomes true when the quiz is submitted; `completed_at` is overwritten on every submission. | The first completion time is lost; use the first `quiz_completed` event instead. |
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
| **Failed** | No `email_delivered` event, and at least one `email_failed` event. Shown as "failed or not attempted after a send error" because of the batch limit above. |
| **Not sent** | Neither event. |

An acceptance is never erased by a later event. With no acceptance, every
delivery event is a failure, so "latest attempt failed" and "has a failure"
give the same answer.

**Delivery attempts** are reported separately as raw event counts ("4
acceptance records, 1 failure record"). They are never used as recipient
counts, so a retry cannot count one assignment twice.

**Acceptance time** for an assignment = its earliest `email_delivered`
`occurred_at`.

## Outcome timing

Each outcome uses its own events: `link_clicked` (clicked),
`form_submitted` (continued on the practice page), first `quiz_completed`
(training completed and quiz answered).

For an **Accepted** assignment, each outcome is placed in one of three groups:

- **After acceptance**: at least one matching event at or after the
  acceptance time. Counted in the rates.
- **Before acceptance only**: matching events exist, all earlier than the
  acceptance time. Not counted in the rates; shown separately as "recorded
  before the email was accepted".
- **Timing unknown**: the outcome is recorded without any timestamped event
  (for example a completed training result with no `quiz_completed` event).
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

## Metrics

| Metric | Numerator | Denominator | Shown as |
|---|---|---|---|
| Emails accepted | Accepted assignments | Assigned | "3 of 3 assignments" |
| Failed or not attempted | Failed assignments | Assigned | "1 of 3 assignments" |
| Clicked | Accepted assignments with a click after acceptance | Accepted | "2 of 3 accepted (67%)" |
| Continued on the practice page | Accepted assignments with a submission after acceptance | Accepted | "1 of 3 accepted (33%)" |
| Training completed | Accepted assignments whose first `quiz_completed` is after acceptance | Accepted | "2 of 3 accepted (67%)" |
| Quiz responses | Same assignments as training completed | Accepted | "2 responses" |
| Average quiz score | Mean of the stored (latest) scores of those responses | Number of responses | "90% across 2 responses" |

Separate notices (never in a rate):

- "Recorded before the email was accepted", per outcome.
- "Recorded with no accepted email", per outcome.
- "Timing not recorded", per outcome.

### Unavailable values

- With no accepted assignments, every rate is **unavailable**. The API returns
  `null`, and the interface shows "No emails accepted yet", never 0%.
- With no quiz responses, the average is unavailable ("No quiz responses"). A
  missing quiz result is never a score of zero.
- "Accepted by the mail server" is never described as delivered to an inbox.

## Acceptance examples

In each example A, B and C are assignments in one campaign. t1 < t2 < t3 are
`occurred_at` times.

| # | Situation | Records | Expected result |
|---|---|---|---|
| 1 | No emails sent | 3 assignments, no events | Accepted 0 of 3; Failed 0; Not sent 3. All rates unavailable ("No emails accepted yet"). |
| 2 | Failure, then successful retry | A: `email_failed` t1, `email_delivered` t2 | A is Accepted (one assignment), acceptance time t2. Attempts: 1 acceptance record, 1 failure record. Failed count 0. |
| 3 | Duplicate acceptance | A: `email_delivered` t1, `email_delivered` t2 | Accepted counts A once. Acceptance time t1. Attempts: 2 acceptance records. |
| 4 | Click before acceptance | A: `link_clicked` t1, `email_delivered` t2 | Accepted 1; Clicked 0 of 1 (0%). Notice: 1 click recorded before the email was accepted. |
| 5 | Click after acceptance | A: `email_delivered` t1, `link_clicked` t2, `link_clicked` t3 | Clicked 1 of 1 (100%). Two click events still count once. |
| 5b | Clicks both before and after | A: `link_clicked` t1, `email_delivered` t2, `link_clicked` t3 | Clicked 1 of 1 in the rate; the notice also shows 1 assignment with a click before acceptance. |
| 6 | Activity with no acceptance | A: `link_clicked` t1, `form_submitted` t2; no delivery events | A is Not sent. Rates unavailable if nothing else is accepted. Notice: 1 click and 1 submission recorded with no accepted email. |
| 6b | Activity after a failure only | A: `email_failed` t1, `link_clicked` t2 | A is Failed. The click is shown as recorded with no accepted email. |
| 7 | Missing quiz results | A and B accepted; A has `quiz_completed` after acceptance with score 4/5; B has none | Quiz responses 1; average 80% across 1 response. B is not a zero. Training completed 1 of 2. |
| 7b | Training result without a timestamped event | A accepted; training result completed, no `quiz_completed` event | Training completed excludes A. Notice: 1 training completion with timing not recorded. |
| 8 | Same person in two campaigns | Person P assigned to campaigns X and Y; accepted in both; clicked after acceptance in X only | Overall: 2 assignments accepted, Clicked 1 of 2 assignments. People: 1 person, who clicked in 1 of 2 campaigns. Per-campaign: X 1 of 1, Y 0 of 1. |

### Effect on the existing evidence seed

The evidence seed (`backend/scripts/seed_evidence.py`) creates clicks,
submissions, training and quiz results but **no `email_delivered` events**.
Under these rules every rate on the seeded dashboard becomes unavailable, and
its activity appears as "recorded with no accepted email". Before
implementation, decide one of:

1. **Update the seed:** add acceptance events before the activity, so the
   dashboard shows rates.
2. **Keep the seed as it is:** it then documents the no-acceptance case, and
   existing screenshots that show rates are labelled as produced by the
   earlier counting.

This is a decision about evidence, so it is left to you.

## Out of scope

- The risk score (review finding 1).
- Recording more delivery detail, such as which batch recipients were really
  attempted, or keeping every quiz score. These would need new columns or
  events and are listed here as possible follow-ups only.
