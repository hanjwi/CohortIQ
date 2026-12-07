# CohortIQ — Exploratory Data Analysis

**Scope:** Synthetic acquisition and renewal data, July 2017–December 2026. Yearly retention reflects the revised 60% first-renewal baseline; monthly retention rows and acquisition records were preserved.

## Executive readout

The generated data broadly reflects the intended business story: rapid early growth, a sharp January 2020 acquisition drop, a slower decline, and a later recovery. Monthly renewal rates track the configured ordinal curve closely; yearly ordinal-1 renewal is 61.4%, compared with an approximately 61.9% adjusted probability for the $77 annual offer. The most material limitations are short yearly renewal follow-up, pooled event-month price effects, small denominators at late ordinals, and modeled rather than observed cohort outcomes.

## 1. Scope, data definitions, and integrity

- Acquisition: 131,301 unique acquisition records; dates 2017-07-03 through 2026-12-31.
- Subscription mix: 127,368 monthly and 3,933 yearly customers.
- Acquisition summary: 114 monthly rows; monthly total equals monthly plus yearly acquisitions.
- Retention: 5,874 event-month/frequency/ordinal rows, covering 2018-01 through 2026-12.
- Cohort file: 6,225 rows of explicitly modeled diagonal estimates; these are not observed customer-level cohort results.
- Reviewed source definitions and validation reports: [acquisition dictionary](./data_dictionary.md), [acquisition validation](./validation_report.md), [retention dictionary](./monthly_retention_data_dictionary.md), [retention validation](./monthly_retention_validation_report.md).

The primary retention table records simulated opportunities by event month, frequency, and ordinal. A customer who churns is excluded from subsequent opportunities. Rates are count-derived. The cohort view multiplies pooled event-month rates along each cohort's scheduled diagonal.

## 2. Acquisition performance

### Volume and year-over-year movement

Annual totals below include partial 2017 (July–December); 2017's growth comparison is therefore unavailable and 2018 growth is not directly comparable to a full prior year.

| Calendar year | Acquisitions | YoY growth |
|---:|---:|---:|
| 2017 | 1,672 | n/a (partial launch year) |
| 2018 | 6,689 | 300.1% |
| 2019 | 16,852 | 151.9% |
| 2020 | 15,754 | -6.5% |
| 2021 | 15,275 | -3.0% |
| 2022 | 14,934 | -2.2% |
| 2023 | 14,397 | -3.6% |
| 2024 | 14,070 | -2.3% |
| 2025 | 14,953 | 6.3% |
| 2026 | 16,705 | 11.7% |

Annual average monthly acquisitions were 1,404 in 2019, 1,313 in 2020, 1,172 in 2024, 1,246 in 2025, and 1,392 in 2026.

| Business event | Prior month | Event month | MoM change |
|---|---:|---:|---:|
| January 2020 pricing change | 2019-12 (2,083) | 2020-01 (1,371) | -34.2% |
| January 2021 intro price reset | 2020-12 (1,399) | 2021-01 (1,257) | -10.2% |
| July 2024 offer change | 2024-06 (1,076) | 2024-07 (1,208) | +12.3% |
| February 2026 intro-length change | 2026-01 (1,315) | 2026-02 (1,400) | +6.5% |

The January 2020 step-down follows the brief's intended >30% decline. The annual totals then contract through 2024, consistent with the modeled ~2% annual decline despite monthly noise. July 2024's one-month comparison is noisy and should not be read as the 5% annual trend itself. By 2025–2026, annual totals rise; February 2026 is +6.5% versus January, not exactly the modeled 10% one-time lift, which is plausible under the generator's monthly variation.

### Subscription mix and pricing

| Frequency | Intro price | Intro months | Next-offer price | Next billing months | Customers |
|---|---:|---:|---:|---:|---:|
| monthly | $1 | 1 | $14 | 1 | 20,932 |
| monthly | $1 | 2 | $12 | 1 | 51,583 |
| monthly | $1 | 3 | $14 | 1 | 13,886 |
| monthly | $1 | 6 | $9 | 1 | 25,213 |
| monthly | $4 | 2 | $12 | 1 | 15,754 |
| yearly | $52 | 12 | $77 | 12 | 2,429 |
| yearly | $77 | 12 | $100 | 12 | 1,504 |

The yearly mix was 15.0% of 2025 acquisitions and 10.1% of 2026 acquisitions, close to the target periods. Across the full dataset, yearly subscribers are only 3.0% because yearly offers were introduced in 2025.

The acquisition pricing transitions are represented in the rows: monthly next-offer prices move from $9 to $12 in 2020 and $14 in July 2024; yearly next offers are $77 in 2025–January 2026 and $100 from February 2026. The intro duration changes are also present (6, 2, 1, and 3 months for monthly terms across their respective periods). The data contains no customers on other offer terms.

**Assessment:** Directionally the volume series matches the intended assumptions. The early-growth anchors yield a steep multi-year ramp, the 2020 price change produces the specified immediate drop, and the 2024–2026 recovery is visible but obscured at monthly scale by random fluctuation.

## 3. Renewal and churn

### Renewal ordinal performance

| Frequency | Ordinal | Eligible | Renewed | Churned | Renewal rate | Churn rate |
|---|---:|---:|---:|---:|---:|---:|
| monthly | 1 | 123,595 | 61,738 | 61,857 | 49.95% | 50.05% |
| monthly | 2 | 61,147 | 42,798 | 18,349 | 69.99% | 30.01% |
| monthly | 3 | 42,355 | 29,637 | 12,718 | 69.97% | 30.03% |
| monthly | 5 | 20,418 | 14,219 | 6,199 | 69.64% | 30.36% |
| monthly | 6 | 14,075 | 12,710 | 1,365 | 90.30% | 9.70% |
| monthly | 10 | 8,976 | 8,099 | 877 | 90.23% | 9.77% |
| monthly | 12 | 7,227 | 6,568 | 659 | 90.88% | 9.12% |
| monthly | 24 | 2,731 | 2,609 | 122 | 95.53% | 4.47% |
| monthly | 25 | 2,579 | 2,496 | 83 | 96.78% | 3.22% |
| monthly | 36 | 1,687 | 1,647 | 40 | 97.63% | 2.37% |
| monthly | 60 | 631 | 616 | 15 | 97.62% | 2.38% |
| yearly | 1 | 2,246 | 1,379 | 867 | 61.40% | 38.60% |

The opportunity-weighted monthly rates by target band are:

| Monthly ordinal band | Simulated renewal rate | Target |
|---|---:|---:|
| 1 | 49.95% | ~50% |
| 2–5 | 70.01% | ~70% |
| 6–10 | 90.11% | ~90% |
| 11–24 | 92.51% | gradual 90% to 95% |
| 25+ | 97.46% | ~97% |

| Yearly metric | Eligible | Renewed | Churned | Rate |
|---|---:|---:|---:|---:|
| Ordinal 1 | 2,246 | 1,379 | 867 | 61.40% |

Yearly ordinal 2+ is configured at 90% but is not present in the event table because its first scheduled event is in 2027, beyond the approved cutoff. Monthly totals across all ordinals represent repeated opportunities, not unique customers; the all-ordinal overall rate is not a single-customer retention metric.

### Calendar-time patterns

| Event year | Frequency | Eligible at ordinal 1 | Renewed | Ordinal-1 rate |
|---:|---|---:|---:|---:|
| 2018 | monthly | 4,169 | 2,143 | 51.40% |
| 2019 | monthly | 10,931 | 5,606 | 51.29% |
| 2020 | monthly | 23,150 | 11,690 | 50.50% |
| 2021 | monthly | 15,483 | 7,772 | 50.20% |
| 2022 | monthly | 14,877 | 7,489 | 50.34% |
| 2023 | monthly | 14,489 | 7,203 | 49.71% |
| 2024 | monthly | 15,331 | 7,492 | 48.87% |
| 2025 | monthly | 12,834 | 6,315 | 49.21% |
| 2026 | monthly | 12,331 | 6,028 | 48.88% |
| 2026 | yearly | 2,246 | 1,379 | 61.40% |

Monthly first-renewal rates edge down from about 51% in 2018–2019 to around 49% in 2024–2026. This is consistent with the modeled price effect and the higher next-offer prices in later acquisition cohorts, but is not evidence that price caused the change: calendar time, offer mix, and other synthetic settings move together. The yearly series has only 2026 ordinal-1 renewals.

The monthly event table records 460,826 renewal opportunities, of which 340,861 renewed and 119,965 churned. These counts repeat customers across ordinals and must not be interpreted as unique customers or independent observations.

## 4. Acquisition-cohort retention

The following values are diagonal estimates. For each acquisition month/terms group, the schedule starts at acquisition month plus intro length, then advances by the billing interval. The event-month conditional rates on that path are multiplied to estimate cumulative retention. Rates are pooled across acquisition cohorts within event month/frequency/ordinal; therefore these curves are not direct observed cohort outcomes.

| Frequency | Acquisition year | Ordinal | Estimated cumulative retention |
|---|---:|---:|---:|
| monthly | 2017 | 1 | 52.27% |
| monthly | 2017 | 3 | 26.91% |
| monthly | 2017 | 6 | 12.32% |
| monthly | 2017 | 12 | 6.82% |
| monthly | 2018 | 1 | 51.22% |
| monthly | 2018 | 3 | 26.37% |
| monthly | 2018 | 6 | 11.86% |
| monthly | 2018 | 12 | 6.83% |
| monthly | 2019 | 1 | 50.97% |
| monthly | 2019 | 3 | 25.58% |
| monthly | 2019 | 6 | 11.15% |
| monthly | 2019 | 12 | 6.22% |
| monthly | 2020 | 1 | 50.19% |
| monthly | 2020 | 3 | 24.88% |
| monthly | 2020 | 6 | 10.99% |
| monthly | 2020 | 12 | 5.70% |
| monthly | 2021 | 1 | 50.07% |
| monthly | 2021 | 3 | 24.67% |
| monthly | 2021 | 6 | 11.33% |
| monthly | 2021 | 12 | 5.89% |
| monthly | 2022 | 1 | 50.64% |
| monthly | 2022 | 3 | 24.63% |
| monthly | 2022 | 6 | 11.08% |
| monthly | 2022 | 12 | 6.23% |
| monthly | 2023 | 1 | 49.27% |
| monthly | 2023 | 3 | 24.15% |
| monthly | 2023 | 6 | 10.49% |
| monthly | 2023 | 12 | 5.59% |
| monthly | 2024 | 1 | 48.94% |
| monthly | 2024 | 3 | 23.48% |
| monthly | 2024 | 6 | 10.23% |
| monthly | 2024 | 12 | 5.40% |
| monthly | 2025 | 1 | 49.18% |
| monthly | 2025 | 3 | 22.89% |
| monthly | 2025 | 6 | 10.13% |
| monthly | 2025 | 12 | 5.16% |
| yearly | 2025 | 1 | 61.40% |

Monthly acquisition-year curves are compared only through the common first 12 ordinals for 2017–2025 cohorts. 2026 cohorts are right-censored at the December 2026 event cutoff, so they are excluded from this like-for-like comparison. Yearly cohorts have only ordinal 1 in the data; no yearly multi-renewal curve can be assessed. Intro lengths shift the diagonal: a one-month monthly intro starts one month after acquisition, a two-month intro two months after, a three-month intro three months after, and a yearly intro twelve months after. Subsequent yearly events advance 12 months at a time.

For a concrete example, the November 2025 monthly cohort contains 1,058 customers, has a one-month intro, and first renews in December 2025. Its estimated diagonal is:

| Ordinal | Scheduled event month | Pooled conditional rate used | Estimated cumulative retention |
|---:|---|---:|---:|
| 1 | 2025-12 | 48.87% | 48.87% |
| 2 | 2026-01 | 68.47% | 33.46% |
| 3 | 2026-02 | 65.25% | 21.83% |
| 6 | 2026-05 | 85.71% | 9.64% |
| 12 | 2026-11 | 89.09% | 4.63% |

Differences between acquisition-year curves should be interpreted cautiously. Each curve uses a different set of event months and price/term compositions, and the event rates are pooled. The source does not contain customer-level histories linking a particular customer's renewal result to their acquisition cohort.

## 5. Price relationship and elasticity

The retention generator applies a stipulated adjustment, not an empirically estimated elasticity:

`p_adjusted = clip(p_base - 0.03 × ln(equivalent_monthly_price / $12), 0.02, 0.995)`

Monthly prices are used as-is; yearly next-offer prices are divided by 12 before comparison. The reference is $12 per month for both frequencies, so $77/year is $6.42/month and $100/year is $8.33/month. Example ordinal-1 probabilities:

| Scenario | Price | Adjusted probability |
|---|---:|---:|
| Monthly ordinal 1 | $9 | 50.86% |
| Monthly ordinal 1 | $12 | 50.00% |
| Monthly ordinal 1 | $14 | 49.54% |
| Yearly ordinal 1 | $77 | 61.88% |
| Yearly ordinal 1 | $100 | 61.09% |

Thus, monthly $9 to $14 changes the modeled ordinal-1 probability by about -1.33 percentage points; yearly $77 to $100 changes it by about -0.78 points after converting both prices to monthly equivalents. This is modest by design.

**What can and cannot be concluded:** the observed renewal rates are generated under this formula, so they cannot independently validate it. The event-month retention table has no price field and pools different offer prices. Price also changes with calendar time and subscription terms. The available data therefore cannot isolate a price-renewal association or establish causation. A price-stratified retention table and randomized or otherwise credible price variation would be needed to estimate elasticity.

## 6. Revenue estimate

This is a model-based gross billings and straight-line recognized-revenue estimate for months July 2017–December 2026, not audited revenue, net revenue, or lifetime value.

### Assumptions

1. Monthly introductory price is billed once per month during each introductory month, starting in the acquisition month. Yearly introductory price is billed upfront once for its 12-month term.
2. Successful monthly renewals bill the acquisition-record next-offer price in the scheduled event month. Successful yearly renewals bill the annual next-offer price upfront in the event month.
3. Renewal volumes are estimated using the `estimated_retained_count` from the diagonal cohort estimate and multiplied by each cohort's acquisition-record next-offer price. This preserves price mix, but the figures can be fractional and are not the raw renewal table's counts.
4. Monthly billings are recognized in their billing month. Yearly billings are recognized evenly over 12 service months, beginning in the billing month. Recognition and cash billings are both truncated at December 2026.
5. No refunds, discounts beyond listed offers, taxes, payment failures beyond modeled churn, deferred-revenue adjustments, or customer-specific proration are included. Prices for existing subscribers remain fixed at their acquisition terms.

### In-horizon amounts

| Component | Estimated gross billings |
|---|---:|
| Monthly introductory billings | $439,480 |
| Yearly introductory billings | $242,116 |
| Monthly renewal billings (estimated) | $3,933,521 |
| Yearly renewal billings (estimated) | $106,183 |
| **Total billings estimate** | **$4,721,300** |

| Revenue recognition | Estimate |
|---|---:|
| Monthly recognized revenue | $4,373,001 |
| Yearly recognized revenue | $242,706 |
| **Total recognized revenue through Dec 2026** | **$4,615,708** |

Compared with the previous Task 3 estimate, corrected yearly renewal billings are $106,183, up $32,494 from $73,689. Yearly recognized revenue, including introductory and renewal revenue, is $242,706, up $17,678 from $225,028. Monthly revenue components are unchanged.

The recognized-revenue total is lower than billed cash because yearly subscription amounts are spread over service months; annual payments near the end of 2026 have service extending beyond the reporting cutoff. Introductory monthly billings and renewal billings are separated in [the monthly revenue estimate](./revenue_estimate_by_month.csv).

| Highest-billings months | Gross billings estimate | Recognized revenue estimate |
|---|---:|---:|
| 2026-10 | $72,878 | $69,220 |
| 2026-12 | $71,499 | $71,464 |
| 2026-11 | $69,662 | $70,491 |
| 2026-08 | $68,730 | $66,301 |
| 2026-09 | $68,256 | $67,881 |

The revenue chart compares billed cash with service-period recognition. Annual upfront billing can create a visible gap and spikes, while straight-line recognition is smoother.

## 7. Data quality and modeling concerns

1. **Synthetic output is not observed business performance.** Validation proves consistency with generation rules, not external realism or accuracy.
2. **Yearly follow-up is incomplete.** Only yearly ordinal 1 is observed by the chosen event cutoff; the 90% second-renewal assumption is untested.
3. **Event-month aggregation loses price and cohort detail.** Renewal rates cannot be directly compared by price or treated as exact cohort rates.
4. **Cohort diagonals are modeled estimates.** Pooled event-month rates are multiplied along each terms-aware diagonal; no customer-level path exists.
5. **Late ordinals have small denominators.** 1,271 event cells have fewer than 10 eligible opportunities; 1,138 of these have 0% or 100% observed simulated rates. These are binomial outcomes, not smoothed underlying probabilities.
6. **Revenue is not finance-grade.** It is a synthetic billings/straight-line estimate with no refunds, taxes, payment failures distinct from churn, proration, or complete annual service recognition beyond 2026.
7. **Retention specification conflict:** the supplied ordinal-3 cohort example used 90%, while the explicit target table assigns ordinals 2–5 to 70%. The generator follows the target table.
8. **Pricing effects are assumed.** The 0.03 coefficient is user-approved but not estimated from data; no causal price effect can be claimed.
9. **Acquisition-year comparisons have censoring.** 2017 is a partial acquisition year; 2026 acquisition totals cover the full year, but 2026 renewal cohorts are right-censored at the event cutoff. Early year-over-year growth is mechanically large from a small partial-year base.
10. **Annual summary average:** `average_acquisition_volume` is a trailing three-month moving average, not a yearly average.

## 8. Recommendations for the next stage

1. Extend retention event generation through at least December 2027 to observe yearly ordinal 2, and preferably several annual cycles; continue to label future values as simulated.
2. Carry cohort and price strata (`acquisition_month`, subscription frequency, intro term, next-offer price, renewal ordinal) into the retention output, or publish a separate stratified table alongside the event-month aggregate.
3. Decide whether future pricing changes reprice existing subscribers; model price exposure as a time-varying contract attribute if so.
4. For LTV/revenue, distinguish billings, recognized revenue, discounts, refunds, and payment failure from voluntary churn; validate accounting assumptions with finance.
5. Before forecasting, run sensitivity scenarios for renewal targets, price coefficient, random variation, and the cohort-event horizon. Report uncertainty ranges rather than a single point estimate.
6. For empirical price elasticity, use an experiment or a defensible quasi-experimental design, with price variation and retention outcomes retained at compatible customer/cohort granularity.
7. Treat event-month low-count tail rates as noisy; pool periods or use an explicit statistical smoothing model only as a separate analytical layer, never silently overwrite the count-derived rates.

## Charts

![Acquisition Volume](./cohortiq_eda_figures/acquisition_volume.png)

![Annual Acquisitions Yoy](./cohortiq_eda_figures/annual_acquisitions_yoy.png)

![Subscription Mix](./cohortiq_eda_figures/subscription_mix.png)

![Monthly Retention By Ordinal](./cohortiq_eda_figures/monthly_retention_by_ordinal.png)

![First Renewal Calendar Trend](./cohortiq_eda_figures/first_renewal_calendar_trend.png)

![Renewal Volume By Month](./cohortiq_eda_figures/renewal_volume_by_month.png)

![Cohort Retention Curves](./cohortiq_eda_figures/cohort_retention_curves.png)

![Price Sensitivity Scenarios](./cohortiq_eda_figures/price_sensitivity_scenarios.png)

![Revenue Estimate](./cohortiq_eda_figures/revenue_estimate.png)
