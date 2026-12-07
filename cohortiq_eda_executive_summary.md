# CohortIQ EDA — Executive Summary

## What matters

- **Acquisition scale and direction:** 131,301 synthetic customers were acquired from July 2017 through December 2026. Monthly volume rose to 2,083 in December 2019, fell 34.2% in January 2020, then declined gradually before recovering after mid-2024.
- **Subscription mix:** 3,933 customers (3.0%) are yearly subscribers overall; the mix is concentrated in 2025–2026. The observed yearly share is 15.0% in 2025 and 10.1% in 2026, close to the stated 15% then 10% targets.
- **Renewal behavior matches the simulation targets:** monthly opportunity-weighted rates are 50.0% at ordinal 1, 70.0% at ordinals 2–5, 90.1% at 6–10, 92.5% at 11–24, and 97.5% at 25+. Yearly ordinal 1 is 61.4%, near the 60% baseline after price adjustment.
- **Coverage limits the yearly story:** the approved event horizon ends in December 2026. Yearly ordinal 2+ begins in 2027, so the 90% subsequent-yearly target cannot yet be assessed from this retention file.
- **Revenue is an estimate, not accounting actuals:** the in-horizon gross billings estimate is $4,721,300; estimated recognized revenue through December 2026 is $4,615,708. Annual billings are modeled as upfront and annual recognized revenue is spread over 12 service months.

## Decisions before modeling

1. Extend renewal event coverage past 2026 to observe yearly ordinal 2+ and longer yearly curves.
2. Preserve price, acquisition cohort, intro length, and billing frequency in future retention outputs; current event-month rates pool price groups.
3. Treat the current cohort curves and revenue as modeled estimates, not customer-level observations or audited financials.
4. Add low-denominator handling and longer follow-up before making LTV decisions. 1,271 event cells have fewer than 10 eligible opportunities; 1,138 of these realize 0% or 100% rates.

See [the detailed report](./cohortiq_eda_report.md) and [monthly revenue estimates](./revenue_estimate_by_month.csv).
