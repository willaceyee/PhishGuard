# Synthetic metrics preview screenshots

**Data source: synthetic demonstration data only.** These images were captured
on 3 December 2026 from a new, disposable SQLite database seeded by
`backend/scripts/seed_evidence.py` as revised on branch
`feature/synthetic-seed-acceptance`. Every person, acceptance record, click,
lesson view and quiz result in them is invented. The acceptance records are
labelled `synthetic-seed` and are not real SMTP activity. Nothing shown is a
participant result.

They preview the dashboard counting on branch
`feature/dashboard-metric-definitions` (see
`docs/dashboard_metric_definitions.md`). They do not replace or update the
historical screenshots in `docs/evidence/screenshots/`, which were produced
with the earlier counting.

| File | Viewport | Shows |
|---|---|---|
| `overview-desktop-summary.jpg` | 1440 × 900 | Workflow guide and summary figures |
| `overview-desktop-campaign.jpg` | 1440 × 900 | Delivery line and rates out of accepted emails |
| `overview-desktop-not-counted.jpg` | 1440 × 900 | Activity kept out of the rates |
| `overview-mobile-summary.jpg` | 390 × 844 | Summary figures on a phone |
| `overview-mobile-not-counted.jpg` | 390 × 844 | Method note, excluded activity and quiz results |

The coaching list and risk scores in these images use the unchanged risk
score, which still counts activity regardless of acceptance (review finding
1, out of scope here).
