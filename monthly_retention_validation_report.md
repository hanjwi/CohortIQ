# Monthly Retention Validation Report

- Source acquisitions: 131,301
- Source yearly subscribers: 3,933
- Event-month rows: 5,874
- Cohort estimate rows: 6,225
- Event-month range: 2018-01 through 2026-12
- Approved event horizon: through 2026-12
- Random seed: 42

## Checks

| Check | Result |
|---|---|
| Required event-month schema is present | PASS |
| Eligible, renewed, and churned counts reconcile | PASS |
| Renewal and churn rates match counts and sum to 1 | PASS |
| Event-month/frequency/ordinal keys are unique | PASS |
| Renewal months follow acquisition terms and ordinal schedule | PASS |
| Only prior renewals remain eligible at the next ordinal | PASS |
| Yearly opportunities are 12 months apart | PASS |
| Event months respect the approved December 2026 cutoff | PASS |
| Cohort diagonal output is labeled and calculates estimates correctly | PASS |
| Monthly renewal rates generally rise across target bands | PASS |
| Yearly ordinal-1 rate is consistent with the 60% baseline and price adjustment | PASS |

## Pooled renewal rates by monthly ordinal band

| Ordinal band | Observed pooled renewal rate |
|---|---:|
| ordinal 1 | 49.95% |
| ordinals 2-5 | 70.01% |
| ordinals 6-10 | 90.11% |
| ordinals 11-24 | 92.51% |
| ordinal 25+ | 97.46% |

## Yearly coverage

- Yearly ordinal-1 pooled renewal rate: 61.40% (60% baseline; adjusted for monthly-equivalent price).
- Yearly ordinal 2+: Not present: yearly ordinal 2 begins in 2027 or later, outside the approved horizon.
- Yearly renewal probabilities are applied separately; annual prices are converted to monthly equivalents before price adjustment.

## Interpretation

The event-month rates are simulated aggregates. The cohort-retention file is a modeled diagonal estimate using those pooled rates; it is not an observed cohort-specific retention result.
- 1,271 event cells have fewer than 10 eligible customers; 1,138 of those realized a 0% or 100% rate. These are binomial outcomes at small denominators, not capped probabilities.
- Rates are calculated directly from counts without smoothing. Interpret low-denominator cells alongside `eligible_count`.
