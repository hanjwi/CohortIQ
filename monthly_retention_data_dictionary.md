# Monthly Retention Data Dictionary

## Files

- `monthly_retention.csv`: event-month renewal outcomes aggregated by subscription frequency and renewal ordinal.
- `cohort_retention_estimate.csv`: explicitly modeled cohort estimates formed from diagonal event-month rates; not observed cohort-specific outcomes.
- `monthly_retention_validation_report.md`: generated data-quality and coverage checks.
- `generate_monthly_retention.py`: reproducible generator.

## Event-month table fields

| Field | Type | Definition |
|---|---|---|
| `event_month` | string (`YYYY-MM`) | Calendar month in which the renewal opportunity is scheduled. |
| `subscription_frequency` | string | `monthly` or `yearly`, inferred from the source subscription terms. |
| `renewal_ordinal` | integer | Sequential renewal opportunity; the first opportunity is ordinal 1 regardless of prior successful payments. |
| `eligible_count` | integer | Customers still active and eligible at this event month and ordinal. |
| `renewed_count` | integer | Eligible customers who renew in the simulated binomial draw. |
| `churned_count` | integer | `eligible_count - renewed_count`; these customers are not eligible at later ordinals. |
| `renewal_rate` | decimal | `renewed_count / eligible_count`. |
| `churn_rate` | decimal | `churned_count / eligible_count`. |

The primary key is `(event_month, subscription_frequency, renewal_ordinal)`. Rows with zero eligible customers are omitted. Event months are capped at December 2026 as approved; scheduled opportunities after that month are not included.

Rates are calculated directly from integer simulated counts without smoothing or capping. Cells with very few eligible customers can therefore show 0% or 100% realized rates; interpret those values together with `eligible_count`.

## Cohort estimate fields

| Field | Type | Definition |
|---|---|---|
| `acquisition_month` | string (`YYYY-MM`) | Customer acquisition cohort month. |
| `subscription_frequency` | string | `monthly` or `yearly`. |
| `intro_length` | integer (months) | Introductory term from the acquisition record. |
| `next_offer_length` | integer (months) | Subsequent billing interval from the acquisition record. |
| `next_offer_price` | integer (USD) | Acquisition-record price used for the modeled renewal probabilities. |
| `acquired_count` | integer | Source customers in the acquisition-month/terms group. |
| `renewal_ordinal` | integer | Renewal opportunity along this cohort's schedule. |
| `event_month` | string (`YYYY-MM`) | Scheduled month for this cohort and ordinal. |
| `event_month_renewal_rate` | decimal | Conditional rate from the corresponding pooled event-month table row. |
| `estimated_cumulative_retention` | decimal | Product of the event-month renewal rates along this cohort's diagonal through this ordinal. |
| `estimated_retained_count` | decimal | `acquired_count * estimated_cumulative_retention`; an estimate, so it may be fractional. |
| `estimate_type` | string | Constant label identifying the value as a pooled event-rate diagonal estimate. |

These are modeled cohort-retention estimates, not observed cohort-specific renewal outcomes. Event-month rates pool customers from multiple acquisition cohorts and prices; multiplying rates along a cohort's diagonal does not recover an exact observed result for that cohort.

## Eligibility schedule

The first renewal month is `acquisition_month + intro_length` calendar months. For ordinal `k`, the scheduled month is `acquisition_month + intro_length + (k - 1) * next_offer_length`. Calendar months are used; individual billing days are not modeled. Only the acquisition record's monthly or yearly terms are used.

For example, an acquisition in January with a two-month intro first renews in March. A yearly subscriber with a 12-month intro first renews in the same calendar month one year later and then renews every 12 months.

## Renewal probabilities and price sensitivity

Monthly baseline rates: ordinal 1 = 50%; ordinals 2–5 = 70%; 6–10 = 90%; 11–24 increase linearly from 90% at ordinal 10 to 95% at ordinal 24; ordinal 25 onward = 97%. Yearly baseline rates: ordinal 1 = 60%; ordinal 2 onward = 90%.

For every renewal, the acquisition-record `next_offer_price` is held fixed. The adjusted probability is:

`clip(base_probability - 0.03 * ln(next_offer_price / reference_price), 0.02, 0.995)`

Convert yearly next-offer prices to monthly equivalents by dividing by 12; monthly prices are used as-is. The reference price is $12 per month for both frequencies. Thus, $77/year is $6.42/month and $100/year is $8.33/month. The price adjustment is applied before random sampling and is separate from binomial variation.

For each cohort/terms group, renewed customers are sampled as `Binomial(eligible_count, adjusted_probability)`. Churned customers equal eligible minus renewed, and only renewed customers proceed to the next ordinal. Random seed: `42`.

The ordinal-3 example in the project brief conflicts with the specified target bands. This implementation follows the target bands: ordinal 3 uses the 70% monthly baseline; the 90% baseline begins at ordinal 6.
