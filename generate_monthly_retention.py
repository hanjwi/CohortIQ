from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd


SEED = 42
SOURCE_FILE = "user_acquisition.csv"
OUTPUT_DIR = Path(__file__).resolve().parent
EVENT_HORIZON = pd.Period("2026-12", freq="M")
EVENT_FIELDS = [
    "event_month",
    "subscription_frequency",
    "renewal_ordinal",
    "eligible_count",
    "renewed_count",
    "churned_count",
    "renewal_rate",
    "churn_rate",
]


def classify_frequency(acquisitions: pd.DataFrame) -> pd.Series:
    yearly = acquisitions["intro_length"].eq(12) & acquisitions[
        "next_offer_length"
    ].eq(12)
    monthly = acquisitions["next_offer_length"].eq(1)
    if not (yearly | monthly).all():
        raise ValueError("Source contains subscription terms that are not monthly or yearly.")
    return pd.Series(np.where(yearly, "yearly", "monthly"), index=acquisitions.index)


def baseline_probability(frequency: str, ordinal: int) -> float:
    if frequency == "yearly":
        return 0.60 if ordinal == 1 else 0.90
    if ordinal == 1:
        return 0.50
    if ordinal <= 5:
        return 0.70
    if ordinal <= 10:
        return 0.90
    if ordinal <= 24:
        return 0.90 + (ordinal - 10) * (0.05 / 14)
    return 0.97


def adjusted_probability(
    frequency: str,
    ordinal: int,
    next_offer_price: float,
) -> float:
    equivalent_monthly_price = (
        next_offer_price if frequency == "monthly" else next_offer_price / 12
    )
    base = baseline_probability(frequency, ordinal)
    adjusted = base - 0.03 * np.log(equivalent_monthly_price / 12)
    return float(np.clip(adjusted, 0.02, 0.995))


def legacy_adjusted_probability(
    frequency: str,
    ordinal: int,
    next_offer_price: float,
) -> float:
    reference_price = 12.0 if frequency == "monthly" else 77.0
    base = (
        (0.40 if ordinal == 1 else 0.90)
        if frequency == "yearly"
        else baseline_probability(frequency, ordinal)
    )
    adjusted = base - 0.03 * np.log(next_offer_price / reference_price)
    return float(np.clip(adjusted, 0.02, 0.995))


def build_retention(
    acquisitions: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, object]]]:
    rng = np.random.default_rng(SEED)
    yearly_rng = np.random.default_rng(np.random.SeedSequence([SEED, 1]))
    source = acquisitions.copy()
    source["subscription_frequency"] = classify_frequency(source)
    source["acquisition_month"] = source["event_date"].dt.to_period("M")

    term_fields = [
        "acquisition_month",
        "subscription_frequency",
        "intro_length",
        "next_offer_length",
        "next_offer_price",
    ]
    cohorts = (
        source.groupby(term_fields, observed=True, sort=True)
        .size()
        .rename("acquired_count")
        .reset_index()
    )

    aggregated: dict[tuple[str, str, int], list[int]] = defaultdict(
        lambda: [0, 0]
    )
    cohort_outcomes: list[dict[str, object]] = []

    for cohort in cohorts.itertuples(index=False):
        acquisition_month = cohort.acquisition_month
        frequency = cohort.subscription_frequency
        intro_length = int(cohort.intro_length)
        billing_length = int(cohort.next_offer_length)
        price = float(cohort.next_offer_price)
        acquired_count = int(cohort.acquired_count)
        eligible_count = acquired_count
        legacy_yearly_eligible = acquired_count
        ordinal = 1
        event_month = acquisition_month + intro_length

        while event_month <= EVENT_HORIZON and (
            eligible_count > 0
            or (frequency == "yearly" and legacy_yearly_eligible > 0)
        ):
            probability = adjusted_probability(frequency, ordinal, price)
            if frequency == "yearly":
                # Preserve the legacy RNG sequence used for monthly outcomes.
                if legacy_yearly_eligible > 0:
                    legacy_yearly_renewed = int(
                        rng.binomial(
                            legacy_yearly_eligible,
                            legacy_adjusted_probability(
                                frequency, ordinal, price
                            ),
                        )
                    )
                    legacy_yearly_eligible = legacy_yearly_renewed
                renewed_count = (
                    int(yearly_rng.binomial(eligible_count, probability))
                    if eligible_count > 0
                    else 0
                )
            else:
                renewed_count = int(rng.binomial(eligible_count, probability))
            if eligible_count == 0:
                ordinal += 1
                event_month += billing_length
                continue
            churned_count = eligible_count - renewed_count
            key = (str(event_month), frequency, ordinal)
            aggregated[key][0] += eligible_count
            aggregated[key][1] += renewed_count

            cohort_outcomes.append(
                {
                    "acquisition_month": str(acquisition_month),
                    "subscription_frequency": frequency,
                    "intro_length": intro_length,
                    "next_offer_length": billing_length,
                    "next_offer_price": int(price),
                    "acquired_count": acquired_count,
                    "renewal_ordinal": ordinal,
                    "event_month": str(event_month),
                    "eligible_count": eligible_count,
                    "renewed_count": renewed_count,
                }
            )
            eligible_count = renewed_count
            ordinal += 1
            event_month += billing_length

    records: list[dict[str, object]] = []
    for (event_month, frequency, ordinal), (eligible, renewed) in sorted(
        aggregated.items()
    ):
        churned = eligible - renewed
        records.append(
            {
                "event_month": event_month,
                "subscription_frequency": frequency,
                "renewal_ordinal": ordinal,
                "eligible_count": eligible,
                "renewed_count": renewed,
                "churned_count": churned,
                "renewal_rate": renewed / eligible,
                "churn_rate": churned / eligible,
            }
        )

    retention = pd.DataFrame(records, columns=EVENT_FIELDS)
    retention["renewal_ordinal"] = retention["renewal_ordinal"].astype("int64")
    for field in ["eligible_count", "renewed_count", "churned_count"]:
        retention[field] = retention[field].astype("int64")

    rate_lookup = retention.set_index(
        ["event_month", "subscription_frequency", "renewal_ordinal"]
    )["renewal_rate"]
    cohort_frame = pd.DataFrame(cohort_outcomes)
    cohort_records: list[dict[str, object]] = []
    cohort_key_fields = [
        "acquisition_month",
        "subscription_frequency",
        "intro_length",
        "next_offer_length",
        "next_offer_price",
        "acquired_count",
    ]
    for _, group in cohort_frame.groupby(cohort_key_fields, sort=True):
        group = group.sort_values("renewal_ordinal")
        cumulative = 1.0
        for outcome in group.itertuples(index=False):
            event_rate = float(
                rate_lookup.loc[
                    (
                        outcome.event_month,
                        outcome.subscription_frequency,
                        outcome.renewal_ordinal,
                    )
                ]
            )
            cumulative *= event_rate
            cohort_records.append(
                {
                    "acquisition_month": outcome.acquisition_month,
                    "subscription_frequency": outcome.subscription_frequency,
                    "intro_length": outcome.intro_length,
                    "next_offer_length": outcome.next_offer_length,
                    "next_offer_price": outcome.next_offer_price,
                    "acquired_count": outcome.acquired_count,
                    "renewal_ordinal": outcome.renewal_ordinal,
                    "event_month": outcome.event_month,
                    "event_month_renewal_rate": event_rate,
                    "estimated_cumulative_retention": cumulative,
                    "estimated_retained_count": (
                        outcome.acquired_count * cumulative
                    ),
                    "estimate_type": "pooled_event_rate_diagonal_estimate",
                }
            )

    cohort_estimate = pd.DataFrame(cohort_records)
    return retention, cohort_estimate, cohort_outcomes


def check_cohort_schedule(
    outcomes: list[dict[str, object]],
) -> tuple[bool, bool, bool]:
    if not outcomes:
        return False, False, False

    frame = pd.DataFrame(outcomes)
    expected_months = [
        pd.Period(row.acquisition_month, freq="M")
        + int(row.intro_length)
        + (int(row.renewal_ordinal) - 1) * int(row.next_offer_length)
        for row in frame.itertuples(index=False)
    ]
    schedule_valid = all(
        str(expected) == actual
        and expected <= EVENT_HORIZON
        for expected, actual in zip(expected_months, frame["event_month"])
    )

    key_fields = [
        "acquisition_month",
        "subscription_frequency",
        "intro_length",
        "next_offer_length",
        "next_offer_price",
    ]
    flow_valid = True
    for _, group in frame.groupby(key_fields, sort=False):
        group = group.sort_values("renewal_ordinal")
        previous = None
        for row in group.itertuples(index=False):
            if previous is None:
                flow_valid = flow_valid and row.eligible_count == row.acquired_count
            else:
                flow_valid = flow_valid and row.eligible_count == previous.renewed_count
            previous = row

    yearly = frame[frame["subscription_frequency"] == "yearly"]
    yearly_intervals_valid = all(
        int(row.next_offer_length) == 12
        and pd.Period(row.event_month, freq="M").ordinal
        - pd.Period(row.acquisition_month, freq="M").ordinal
        == 12 + (int(row.renewal_ordinal) - 1) * 12
        for row in yearly.itertuples(index=False)
    )
    return bool(schedule_valid), bool(flow_valid), bool(yearly_intervals_valid)


def write_data_dictionary() -> None:
    content = """# Monthly Retention Data Dictionary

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

Monthly prices are used as-is; yearly next-offer prices are divided by 12 before comparison. The reference price is $12 per month for both frequencies. The price adjustment is applied before random sampling and is separate from binomial variation.

For each cohort/terms group, renewed customers are sampled as `Binomial(eligible_count, adjusted_probability)`. Churned customers equal eligible minus renewed, and only renewed customers proceed to the next ordinal. Random seed: `42`.

The ordinal-3 example in the project brief conflicts with the specified target bands. This implementation follows the target bands: ordinal 3 uses the 70% monthly baseline; the 90% baseline begins at ordinal 6.
"""
    (OUTPUT_DIR / "monthly_retention_data_dictionary.md").write_text(
        content, encoding="utf-8"
    )


def validate_outputs(
    acquisitions: pd.DataFrame,
    retention: pd.DataFrame,
    cohort_estimate: pd.DataFrame,
    outcomes: list[dict[str, object]],
) -> None:
    saved = pd.read_csv(OUTPUT_DIR / "monthly_retention.csv")
    saved_cohort = pd.read_csv(OUTPUT_DIR / "cohort_retention_estimate.csv")
    expected_fields = EVENT_FIELDS
    count_identity = bool(
        (saved["eligible_count"] >= saved["renewed_count"]).all()
        and (
            saved["renewed_count"] + saved["churned_count"]
            == saved["eligible_count"]
        ).all()
    )
    rates_valid = bool(
        np.allclose(
            saved["renewal_rate"],
            saved["renewed_count"] / saved["eligible_count"],
            atol=1e-12,
        )
        and np.allclose(
            saved["churn_rate"],
            saved["churned_count"] / saved["eligible_count"],
            atol=1e-12,
        )
        and np.allclose(saved["renewal_rate"] + saved["churn_rate"], 1.0)
    )
    keys_unique = not saved.duplicated(
        ["event_month", "subscription_frequency", "renewal_ordinal"]
    ).any()
    schedule_valid, flow_valid, yearly_intervals_valid = check_cohort_schedule(
        outcomes
    )
    horizon_valid = (
        saved["event_month"].max() <= str(EVENT_HORIZON)
        and saved["event_month"].min() >= "2017-07"
    )
    estimate_valid = bool(
        not saved_cohort.empty
        and saved_cohort["estimate_type"].eq(
            "pooled_event_rate_diagonal_estimate"
        ).all()
        and np.allclose(
            saved_cohort["estimated_retained_count"],
            saved_cohort["acquired_count"]
            * saved_cohort["estimated_cumulative_retention"],
        )
        and (saved_cohort["estimated_cumulative_retention"].between(0, 1)).all()
    )

    monthly_rows = saved[saved["subscription_frequency"] == "monthly"]

    def band_rate(mask: pd.Series) -> float:
        band = monthly_rows.loc[mask]
        return float(band["renewed_count"].sum() / band["eligible_count"].sum())

    monthly_band_rates = {
        "ordinal 1": band_rate(monthly_rows["renewal_ordinal"] == 1),
        "ordinals 2-5": band_rate(monthly_rows["renewal_ordinal"].between(2, 5)),
        "ordinals 6-10": band_rate(monthly_rows["renewal_ordinal"].between(6, 10)),
        "ordinals 11-24": band_rate(monthly_rows["renewal_ordinal"].between(11, 24)),
        "ordinal 25+": band_rate(monthly_rows["renewal_ordinal"] >= 25),
    }
    monthly_pattern_valid = (
        monthly_band_rates["ordinal 1"] < monthly_band_rates["ordinals 2-5"]
        < monthly_band_rates["ordinals 6-10"]
        < monthly_band_rates["ordinals 11-24"]
        < monthly_band_rates["ordinal 25+"]
    )
    yearly_rates = (
        saved[saved["subscription_frequency"] == "yearly"]
        .groupby("renewal_ordinal")
        .apply(
            lambda group: group["renewed_count"].sum()
            / group["eligible_count"].sum(),
            include_groups=False,
        )
    )
    yearly_ordinal_one_rate = float(yearly_rates.loc[1])
    yearly_ordinal_one_outcomes = [
        row
        for row in outcomes
        if row["subscription_frequency"] == "yearly"
        and row["renewal_ordinal"] == 1
    ]
    yearly_ordinal_one_eligible = sum(
        int(row["eligible_count"]) for row in yearly_ordinal_one_outcomes
    )
    expected_yearly_ordinal_one_renewed = sum(
        int(row["eligible_count"])
        * adjusted_probability(
            "yearly",
            1,
            float(row["next_offer_price"]),
        )
        for row in yearly_ordinal_one_outcomes
    )
    expected_yearly_ordinal_one_rate = (
        expected_yearly_ordinal_one_renewed / yearly_ordinal_one_eligible
    )
    yearly_ordinal_one_standard_error = np.sqrt(
        expected_yearly_ordinal_one_rate
        * (1 - expected_yearly_ordinal_one_rate)
        / yearly_ordinal_one_eligible
    )
    yearly_first_rate_valid = (
        abs(yearly_ordinal_one_rate - expected_yearly_ordinal_one_rate)
        <= 4 * yearly_ordinal_one_standard_error
    )
    yearly_ordinal_two_present = bool((yearly_rates.index >= 2).any())
    small_denominator_rows = saved[saved["eligible_count"] < 10]
    small_denominator_extremes = small_denominator_rows[
        small_denominator_rows["renewal_rate"].isin([0.0, 1.0])
    ]

    checks = [
        ("Required event-month schema is present", list(saved.columns) == expected_fields),
        ("Eligible, renewed, and churned counts reconcile", count_identity),
        ("Renewal and churn rates match counts and sum to 1", rates_valid),
        ("Event-month/frequency/ordinal keys are unique", keys_unique),
        ("Renewal months follow acquisition terms and ordinal schedule", schedule_valid),
        ("Only prior renewals remain eligible at the next ordinal", flow_valid),
        ("Yearly opportunities are 12 months apart", yearly_intervals_valid),
        ("Event months respect the approved December 2026 cutoff", horizon_valid),
        ("Cohort diagonal output is labeled and calculates estimates correctly", estimate_valid),
        ("Monthly renewal rates generally rise across target bands", monthly_pattern_valid),
        (
            "Yearly ordinal-1 rate is consistent with the 60% baseline and price adjustment",
            yearly_first_rate_valid,
        ),
    ]

    yearly_source_count = int(
        acquisitions["intro_length"].eq(12).sum()
    )
    yearly_ordinal_two_note = (
        "Present in horizon"
        if yearly_ordinal_two_present
        else "Not present: yearly ordinal 2 begins in 2027 or later, outside the approved horizon"
    )
    report_lines = [
        "# Monthly Retention Validation Report",
        "",
        f"- Source acquisitions: {len(acquisitions):,}",
        f"- Source yearly subscribers: {yearly_source_count:,}",
        f"- Event-month rows: {len(saved):,}",
        f"- Cohort estimate rows: {len(saved_cohort):,}",
        f"- Event-month range: {saved['event_month'].min()} through {saved['event_month'].max()}",
        f"- Approved event horizon: through {EVENT_HORIZON}",
        f"- Random seed: {SEED}",
        "",
        "## Checks",
        "",
        "| Check | Result |",
        "|---|---|",
    ]
    report_lines.extend(
        f"| {description} | {'PASS' if passed else 'FAIL'} |"
        for description, passed in checks
    )
    report_lines.extend(
        [
            "",
            "## Pooled renewal rates by monthly ordinal band",
            "",
            "| Ordinal band | Observed pooled renewal rate |",
            "|---|---:|",
        ]
    )
    report_lines.extend(
        f"| {band} | {rate:.2%} |"
        for band, rate in monthly_band_rates.items()
    )
    report_lines.extend(
        [
            "",
            "## Yearly coverage",
            "",
            f"- Yearly ordinal-1 pooled renewal rate: {yearly_ordinal_one_rate:.2%} (60% baseline; adjusted for monthly-equivalent price).",
            f"- Yearly ordinal 2+: {yearly_ordinal_two_note}.",
            "- Yearly renewal probabilities are applied separately from monthly probabilities.",
            "",
            "## Interpretation",
            "",
            "The event-month rates are simulated aggregates. The cohort-retention file is a modeled diagonal estimate using those pooled rates; it is not an observed cohort-specific retention result.",
            f"- {len(small_denominator_rows):,} event cells have fewer than 10 eligible customers; {len(small_denominator_extremes):,} of those realized a 0% or 100% rate. These are binomial outcomes at small denominators, not capped probabilities.",
            "- Rates are calculated directly from counts without smoothing. Interpret low-denominator cells alongside `eligible_count`.",
            "",
        ]
    )
    (OUTPUT_DIR / "monthly_retention_validation_report.md").write_text(
        "\n".join(report_lines), encoding="utf-8"
    )

    failures = [description for description, passed in checks if not passed]
    if failures:
        raise RuntimeError("Retention validation failed: " + "; ".join(failures))


def main() -> None:
    source_path = OUTPUT_DIR / SOURCE_FILE
    acquisitions = pd.read_csv(
        source_path,
        parse_dates=["event_date"],
    )
    required = {
        "unique_userid",
        "event_date",
        "intro_price",
        "intro_length",
        "next_offer_price",
        "next_offer_length",
    }
    missing = required.difference(acquisitions.columns)
    if missing:
        raise ValueError(f"Acquisition source is missing fields: {sorted(missing)}")
    if acquisitions[list(required)].isna().any().any():
        raise ValueError("Acquisition source contains missing required values.")

    retention, cohort_estimate, outcomes = build_retention(acquisitions)
    retention.to_csv(OUTPUT_DIR / "monthly_retention.csv", index=False, float_format="%.8f")
    cohort_estimate.to_csv(
        OUTPUT_DIR / "cohort_retention_estimate.csv",
        index=False,
        float_format="%.8f",
    )
    write_data_dictionary()
    validate_outputs(acquisitions, retention, cohort_estimate, outcomes)
    print(
        f"Generated {len(retention):,} event-month rows and "
        f"{len(cohort_estimate):,} cohort-estimate rows."
    )
    print(f"Event horizon: through {EVENT_HORIZON}")


if __name__ == "__main__":
    main()
