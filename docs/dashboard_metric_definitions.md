# Dashboard metric definitions (proposal)

Status: proposal for review. Nothing in this document is implemented yet. The
current dashboard divides every outcome by assigned recipients (review
finding 2). This proposal defines each metric and its population before that
behaviour changes.

## Unit of counting

Every campaign metric counts **recipient assignments**: one person in one
campaign (a `CampaignRecipient` row). A person in two campaigns is two
assignments. The overall summary adds assignments across campaigns; it never
mixes assignment counts with counts of distinct people.

## Populations

| Name | Definition | Source |
|---|---|---|
| Assigned (A) | All assignments in the campaign. | `campaign_recipients` |
| Accepted (S) | Assignments with an `email_delivered` event: the mail server (Mailpit or Gmail SMTP) accepted the message. | `tracking_events` |
| Failed (F) | Assignments whose latest delivery event is `email_failed`. | `tracking_events` |
| Not sent | A minus S minus F. | derived |
| Confirmed inbox delivery | Not measurable. PhishGuard cannot see whether a message reached an inbox or a spam folder. No metric is shown. For Mailpit, acceptance means the message is in the local test inbox. | none |

The interface says "accepted by the mail server", not "delivered".

## Metrics

All outcome metrics use the **same assignment set** in numerator and
denominator: S, the accepted assignments.

| Metric | Numerator | Denominator | Shown as |
|---|---|---|---|
| Emails accepted | \|S\| | \|A\| | "3 of 3 assigned" |
| Clicked | assignments in S with `link_clicked` | \|S\| | "2 of 3 accepted emails (67%)" |
| Continued on the practice page | assignments in S with `form_submitted` | \|S\| | "1 of 3 (33%)" |
| Training completed | assignments in S with a completed training result | \|S\| | "2 of 3 (67%)" |
| Quiz responses | assignments in S with a quiz result | \|S\| | "2 responses" |
| Average quiz score | mean percentage over quiz responses only | number of responses | "90% across 2 responses" |

A missing quiz result is never counted as zero.

## Activity on assignments that were not accepted

A tracking link can be opened before or without an accepted email. For
example, an administrator copies the link and opens it, or an email security
scanner follows it. Such events stay out of every rate above. They are
counted separately:

- **Activity without an accepted email**: assignments not in S that have any
  click, submission, training or quiz record. Shown as a short notice with the
  count, for example "1 link opened before any email was accepted. Not counted
  in the rates."

## Zero denominators

When \|S\| is 0 (nothing accepted yet), the API returns `null` for each rate,
not `0.0`. The interface shows "No emails accepted yet" instead of 0%. The
same applies to the average quiz score with no responses (already `null`
today).

## Out of scope for this change

- **The risk score** (review finding 1) has its own fix and is reviewed
  separately.
- **Scanner clicks.** Separating automated scanner clicks from human clicks
  cannot be done reliably with current data. The interface keeps its note that
  a click can come from a scanner.

## Questions for review

1. **Event timing.** Should an event that happened *before* the acceptance
   time count as "activity without an accepted email", even if the email was
   accepted later? The proposal says yes.
2. **Failed then resent.** Should a failed send that is retried and then
   accepted count only as accepted? The proposal says yes: the latest delivery
   event decides.
