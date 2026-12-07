# Yearly Retention Recalculation

## Change

The first annual renewal baseline is now approximately 60%; ordinal 2 onward remains approximately 90%. Yearly prices are converted to equivalent monthly prices before applying the retained price adjustment:

`adjusted_probability = clip(base_probability - 0.03 * ln(equivalent_monthly_price / 12), 0.02, 0.995)`

For yearly subscriptions, `equivalent_monthly_price = annual_next_offer_price / 12`. This gives $77/year = $6.42/month and $100/year = $8.33/month. Both are below the $12/month reference and therefore receive a small positive adjustment. The adjusted ordinal-1 probability is approximately 61.88% for $77/year and 61.09% for $100/year; ordinal 2 onward has a 90% baseline before price adjustment. Binomial variation is retained with a reproducible frequency-specific stream derived from seed 42.

## Before and after

| Yearly renewal opportunity | Eligible | Renewed | Churned | Renewal rate |
|---|---:|---:|---:|---:|
| Before — prior yearly data (40% ordinal-1 baseline) | 2,246 | 957 | 1,289 | 42.61% |
| After — corrected 60% ordinal-1 baseline | 2,246 | 1,379 | 867 | 61.40% |

Change in realized ordinal-1 renewal rate: **+18.79 percentage points**. The corrected baseline plus the equivalent-monthly-price adjustment raises the $77/year ordinal-1 probability from approximately 41.88% to 61.88%.

## Scope and validation

- The acquisition source was read-only and its SHA-256 hash was checked before and after the recalculation.
- Monthly event-month retention rows and monthly cohort-estimate rows were preserved byte-for-byte.
- Only yearly rows in `monthly_retention.csv` and `cohort_retention_estimate.csv` were recalculated.
- Yearly ordinal 2+ remains outside the approved December 2026 event horizon and is not represented in these results.
- Count reconciliation, rate calculations, unique event keys, monthly-row preservation, and yearly price conversion checks passed.
