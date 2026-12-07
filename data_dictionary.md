# CohortIQ User Acquisition Data Dictionary

## Files

- `user_acquisition.csv`: one row per newly acquired customer.
- `monthly_acquisition_summary.csv`: one row for each month from July 2017 through December 2026.
- `validation_report.md`: generated data-quality and trend checks.
- `generate_user_acquisition.py`: reproducible generator.

## User acquisition fields

| Field | CSV type | Definition |
|---|---|---|
| `unique_userid` | string | Randomly generated, unique 8-character ID using uppercase A–Z and digits 0–9. |
| `event_date` | date (`YYYY-MM-DD`) | Acquisition date, sampled uniformly within the month; dates begin no earlier than 2017-07-03. |
| `intro_price` | integer (USD) | Introductory subscription price applicable on the acquisition date. |
| `intro_length` | integer (months) | Number of months in the introductory period. |
| `next_offer_price` | integer (USD) | Recurring price after the introductory period. |
| `next_offer_length` | integer (months) | Number of months in the subsequent billing period. |

## Monthly summary fields

| Field | CSV type | Definition |
|---|---|---|
| `month` | string (`YYYY-MM`) | Calendar month represented by the row. |
| `total_acquisitions` | integer | All customers acquired in the month. |
| `monthly_acquisitions` | integer | Customers assigned monthly offers. |
| `yearly_acquisitions` | integer | Customers assigned yearly offers. |
| `average_acquisition_volume` | decimal | Trailing three-calendar-month average of total acquisitions; uses available months at the beginning of the series. |

## Pricing rules

| Offer | Effective from | Intro price / length | Next offer price / length |
|---|---|---|---|
| Monthly | 2017-07 | $1 / 6 months | $9 / 1 month |
| Monthly | 2020-01 | $4 / 2 months | $12 / 1 month |
| Monthly | 2021-01 | $1 / 2 months | $12 / 1 month |
| Monthly | 2024-07 | $1 / 1 month | $14 / 1 month |
| Monthly | 2026-02 | $1 / 3 months | $14 / 1 month |
| Yearly | 2025-01 | $52 / 12 months | $77 / 12 months |
| Yearly | 2026-02 | $77 / 12 months | $100 / 12 months |

Only monthly and yearly offers are assigned. Yearly offers are assigned to a seeded binomial sample of 15% of each month's cohort from January 2025 through January 2026 inclusive, then 10% from February through December 2026. All other customers receive monthly offers.

## Synthetic generation assumptions

- Random seed: `42`; Python, NumPy, and pandas are used.
- Expected monthly volume follows log-linear interpolation through the early-growth anchors July 2017: 250, December 2017: 300, December 2018: 900, and December 2019: 2,000.
- January 2020 has a 35% initial decline. Expected volume then declines 2% annually through June 2024, grows 5% annually beginning July 2024, increases 10% in February 2026, and remains stable thereafter.
- Monthly volume receives mean-corrected lognormal variation with 5% coefficient of variation and is rounded to whole customers.
- Dates are sampled uniformly over valid days in each month. Pricing is assigned from the offer effective in that calendar month.
- `average_acquisition_volume` is the trailing three-month average of observed total acquisitions.
