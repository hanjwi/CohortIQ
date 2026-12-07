# CohortIQ 2027 Scenario Planner

A local Streamlit app for exploring 2027 acquisition, subscription pricing, retention, gross-billings, and revenue-LTV scenarios. The original acquisition and retention datasets are read-only inputs.

## Run locally

From this folder, install dependencies and start the app:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`.

Run the forecast-engine tests with:

```powershell
python -m unittest discover -s tests -v
```

## Using the planner

- Enter total new-customer goals for January–December 2027. Each blank month independently uses the December 2026 acquisition total from `monthly_acquisition_summary.csv`; an explicit zero remains zero.
- Blank monthly and yearly pricing fields use the latest offer for that frequency in the acquisition dataset. Monthly and yearly offers have separate controls.
- Choose the yearly share of each month's acquisition goal. The monthly share is the remainder. Yearly counts are rounded to the nearest whole customer, half up, independently for each month.
- Retention improvements are relative percentages. The first-ordinal improvement multiplies the existing first-renewal probability; the ordinal-2+ improvement proportionally reduces existing churn.
- Use **Reset all inputs to defaults** to restore blank fields and the standard 10% yearly mix.

## Forecast methodology

- The engine in `cohortiq_forecast.py` is separate from the Streamlit presentation in `app.py`. It reads the existing CSVs and does not write or regenerate them.
- Historical customers who may renew during 2027 retain the offer price and terms recorded for their acquisition cohort. Their opening modeled active counts come from `cohort_retention_estimate.csv`; this file is built from pooled event-month renewal rates and is not customer-level observed survival.
- New 2027 customers use the selected frequency-specific offer. Monthly introductory charges are billed each month of the intro term. Yearly introductory and renewal charges are billed upfront in their scheduled billing months. Annual payments are not divided into monthly billings.
- Retention probabilities reuse the existing assumptions and price-elasticity helper from `generate_monthly_retention.py`. Yearly renewal prices are converted to monthly equivalents (annual price divided by 12) before comparison with the $12 monthly reference price:

  `adjusted renewal rate = clip(baseline rate - 0.03 × ln(equivalent monthly price / 12), 0.02, 0.995)`

- The first-renewal improvement multiplies the price-adjusted renewal rate by `(1 + improvement)`. The subsequent improvement applies to churn: `new rate = 1 - (1 - existing rate) * (1 - improvement)`. Final rates are constrained to 0-100%.
- Forecast customer counts are expected values, not Monte Carlo outcomes or confidence intervals. Historical cohort survival is modeled; future 2027 survival uses the existing monthly/yearly renewal assumptions.
- 2017-2026 annual revenue values come from `revenue_estimate_by_month.csv` and are modeled gross billings, not audited accounting actuals. 2017 is a partial July-December year. 2027 is a scenario forecast.
- Baseline LTV uses the latest historical monthly and yearly offer prices, with no retention improvement. Baseline and scenario use the same selected yearly mix. LTV is undiscounted expected gross subscription billings per acquired subscriber over 2- and 5-year horizons, measured from acquisition. It is not profit or contribution-margin LTV.

## Limitations

- Retention and historical revenue are synthetic/model-derived. Cohort survival estimates are pooled event-rate diagonals, not direct customer-level retention observations.
- No cost, contribution-margin, refund, tax, or discount-rate data is available, so the app cannot calculate profit or contribution-margin LTV.
- Billing is modeled by calendar month, not by individual acquisition day or payment-processing date.
- Results are planning estimates and depend on the selected assumptions; they are not guaranteed outcomes.
