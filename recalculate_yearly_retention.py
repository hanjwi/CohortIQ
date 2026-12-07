from __future__ import annotations

import csv
import hashlib
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from generate_monthly_retention import (
    EVENT_HORIZON,
    SEED,
    adjusted_probability,
    baseline_probability,
)


ROOT = Path(__file__).resolve().parent
RETENTION_FILE = ROOT / "monthly_retention.csv"
COHORT_FILE = ROOT / "cohort_retention_estimate.csv"
DICTIONARY_FILE = ROOT / "monthly_retention_data_dictionary.md"
VALIDATION_FILE = ROOT / "monthly_retention_validation_report.md"
CHANGE_REPORT = ROOT / "yearly_retention_recalculation_report.md"
RETENTION_FIELDS = [
    "event_month",
    "subscription_frequency",
    "renewal_ordinal",
    "eligible_count",
    "renewed_count",
    "churned_count",
    "renewal_rate",
    "churn_rate",
]
COHORT_KEY_FIELDS = [
    "acquisition_month",
    "subscription_frequency",
    "intro_length",
    "next_offer_length",
    "next_offer_price",
    "acquired_count",
    "renewal_ordinal",
    "event_month",
]


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_rows_preserving_others(
    path: Path,
    frequency_field: str,
    replacement_rows: dict[tuple[object, ...], dict[str, object]],
    key_fields: list[str],
) -> tuple[list[str], list[str]]:
    raw_lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)
    if not raw_lines:
        raise ValueError(f"{path.name} is empty.")
    header = next(csv.reader([raw_lines[0].rstrip("\r\n")]))
    monthly_lines: list[str] = []
    yearly_lines: list[str] = []
    output_lines = [raw_lines[0]]
    replaced_keys: set[tuple[object, ...]] = set()

    for line in raw_lines[1:]:
        body = line.rstrip("\r\n")
        ending = line[len(body) :]
        values = next(csv.reader([body]))
        row = dict(zip(header, values))
        if row[frequency_field] != "yearly":
            monthly_lines.append(line)
            output_lines.append(line)
            continue

        key: tuple[object, ...] = tuple(
            _parse_key_value(field, row[field]) for field in key_fields
        )
        replacement = replacement_rows.get(key)
        if replacement is None:
            raise ValueError(f"No recalculated yearly row for key {key}.")
        new_line = ",".join(
            _format_csv_value(field, replacement[field]) for field in header
        )
        yearly_lines.append(new_line + ending)
        output_lines.append(new_line + ending)
        replaced_keys.add(key)

    if replaced_keys != set(replacement_rows):
        missing = set(replacement_rows).difference(replaced_keys)
        raise ValueError(f"Recalculated yearly rows do not match existing keys: {missing}")
    path.write_bytes("".join(output_lines).encode("utf-8"))
    return monthly_lines, yearly_lines


def _parse_key_value(field: str, value: str) -> object:
    if field in {
        "intro_length",
        "next_offer_length",
        "next_offer_price",
        "acquired_count",
        "renewal_ordinal",
    }:
        return int(value)
    return value


def _format_csv_value(field: str, value: object) -> str:
    if field in {
        "intro_length",
        "next_offer_length",
        "next_offer_price",
        "acquired_count",
        "renewal_ordinal",
        "eligible_count",
        "renewed_count",
        "churned_count",
    }:
        return str(int(value))
    if field in {"renewal_rate", "churn_rate", "event_month_renewal_rate",
                 "estimated_cumulative_retention", "estimated_retained_count"}:
        return f"{float(value):.8f}"
    return str(value)


def generate_yearly_rows(
    source: pd.DataFrame,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    yearly_source = source[
        source["intro_length"].eq(12) & source["next_offer_length"].eq(12)
    ].copy()
    yearly_source["subscription_frequency"] = "yearly"
    yearly_source["acquisition_month"] = (
        yearly_source["event_date"].dt.to_period("M").astype(str)
    )
    grouped = (
        yearly_source.groupby(
            [
                "acquisition_month",
                "subscription_frequency",
                "intro_length",
                "next_offer_length",
                "next_offer_price",
            ],
            observed=True,
            sort=True,
        )
        .size()
        .rename("acquired_count")
        .reset_index()
    )

    rng = np.random.default_rng(np.random.SeedSequence([SEED, 1]))
    aggregate: dict[tuple[str, str, int], list[int]] = defaultdict(lambda: [0, 0])
    cohort_rows: list[dict[str, object]] = []

    for cohort in grouped.itertuples(index=False):
        acquisition_month = pd.Period(cohort.acquisition_month, freq="M")
        event_month = acquisition_month + int(cohort.intro_length)
        eligible = int(cohort.acquired_count)
        ordinal = 1
        cumulative = 1.0
        while event_month <= EVENT_HORIZON and eligible > 0:
            probability = adjusted_probability(
                "yearly",
                ordinal,
                float(cohort.next_offer_price),
            )
            renewed = int(rng.binomial(eligible, probability))
            key = (str(event_month), "yearly", ordinal)
            aggregate[key][0] += eligible
            aggregate[key][1] += renewed
            cumulative *= probability
            cohort_rows.append(
                {
                    "acquisition_month": str(acquisition_month),
                    "subscription_frequency": "yearly",
                    "intro_length": int(cohort.intro_length),
                    "next_offer_length": int(cohort.next_offer_length),
                    "next_offer_price": int(cohort.next_offer_price),
                    "acquired_count": int(cohort.acquired_count),
                    "renewal_ordinal": ordinal,
                    "event_month": str(event_month),
                    "eligible_count": eligible,
                    "renewed_count": renewed,
                    "churned_count": eligible - renewed,
                    "renewal_rate": renewed / eligible,
                    "churn_rate": (eligible - renewed) / eligible,
                    "event_month_renewal_rate": 0.0,
                    "estimated_cumulative_retention": 0.0,
                    "estimated_retained_count": 0.0,
                    "estimate_type": "pooled_event_rate_diagonal_estimate",
                }
            )
            eligible = renewed
            ordinal += 1
            event_month += int(cohort.next_offer_length)

    event_rows = []
    for (event_month, frequency, ordinal), (eligible, renewed) in sorted(
        aggregate.items()
    ):
        event_rows.append(
            {
                "event_month": event_month,
                "subscription_frequency": frequency,
                "renewal_ordinal": ordinal,
                "eligible_count": eligible,
                "renewed_count": renewed,
                "churned_count": eligible - renewed,
                "renewal_rate": renewed / eligible,
                "churn_rate": (eligible - renewed) / eligible,
            }
        )

    rates = {
        (row["event_month"], row["subscription_frequency"], row["renewal_ordinal"]):
        row["renewal_rate"]
        for row in event_rows
    }
    for row in cohort_rows:
        event_rate = rates[
            (row["event_month"], row["subscription_frequency"], row["renewal_ordinal"])
        ]
        row["event_month_renewal_rate"] = event_rate
        row["estimated_cumulative_retention"] = event_rate
        row["estimated_retained_count"] = row["acquired_count"] * event_rate
    return event_rows, cohort_rows


def update_documentation(
    yearly_rate: float,
    eligible: int,
    renewed: int,
    churned: int,
    before_eligible: int,
    before_renewed: int,
    before_churned: int,
) -> None:
    dictionary = DICTIONARY_FILE.read_text(encoding="utf-8")
    old_formula = (
        "The reference price is $12 for monthly offers and $77 for yearly offers. "
        "The price adjustment is applied before random sampling and is separate from binomial variation."
    )
    new_formula = (
        "Convert yearly next-offer prices to monthly equivalents by dividing by 12; "
        "monthly prices are used as-is. The reference price is $12 per month for both "
        "frequencies. Thus, $77/year is $6.42/month and $100/year is $8.33/month. "
        "The price adjustment is applied before random sampling and is separate from binomial variation."
    )
    if old_formula in dictionary:
        dictionary = dictionary.replace(old_formula, new_formula)
        DICTIONARY_FILE.write_text(dictionary, encoding="utf-8")
    elif new_formula not in dictionary:
        raise ValueError("Could not locate the price-elasticity text in the data dictionary.")
    dictionary = dictionary.replace(
        "Yearly baseline rates: ordinal 1 = 40%; ordinal 2 onward = 90%.",
        "Yearly baseline rates: ordinal 1 = 60%; ordinal 2 onward = 90%.",
    )
    if "Yearly baseline rates: ordinal 1 = 60%; ordinal 2 onward = 90%." not in dictionary:
        raise ValueError("Could not update the yearly baseline in the data dictionary.")
    DICTIONARY_FILE.write_text(dictionary, encoding="utf-8")

    report = VALIDATION_FILE.read_text(encoding="utf-8")
    report, count = re.subn(
        r"(- Yearly ordinal-1 pooled renewal rate: )[\d.]+%",
        rf"\g<1>{yearly_rate:.2%}",
        report,
        count=1,
    )
    if count != 1:
        raise ValueError("Could not locate the yearly rate in the validation report.")
    report = report.replace(
        "Yearly ordinal-1 rate is near its 40% target",
        "Yearly ordinal-1 rate is consistent with the 60% baseline and price adjustment",
    )
    report = report.replace(
        "(target approximately 40%).",
        "(60% baseline; adjusted for monthly-equivalent price).",
    )
    report = report.replace(
        "- Yearly renewal probabilities are applied separately from monthly probabilities.",
        "- Yearly renewal probabilities are applied separately; annual prices are converted to monthly equivalents before price adjustment.",
    )
    VALIDATION_FILE.write_text(report, encoding="utf-8")

    before_rate = before_renewed / before_eligible
    CHANGE_REPORT.write_text(
        f"""# Yearly Retention Recalculation

## Change

The first annual renewal baseline is now approximately 60%; ordinal 2 onward remains approximately 90%. Yearly prices are converted to equivalent monthly prices before applying the retained price adjustment:

`adjusted_probability = clip(base_probability - 0.03 * ln(equivalent_monthly_price / 12), 0.02, 0.995)`

For yearly subscriptions, `equivalent_monthly_price = annual_next_offer_price / 12`. This gives $77/year = $6.42/month and $100/year = $8.33/month. Both are below the $12/month reference and therefore receive a small positive adjustment. The adjusted ordinal-1 probability is approximately 61.88% for $77/year and 61.09% for $100/year; ordinal 2 onward has a 90% baseline before price adjustment. Binomial variation is retained with a reproducible frequency-specific stream derived from seed {SEED}.

## Before and after

| Yearly renewal opportunity | Eligible | Renewed | Churned | Renewal rate |
|---|---:|---:|---:|---:|
| Before — prior yearly data (40% ordinal-1 baseline) | {before_eligible:,} | {before_renewed:,} | {before_churned:,} | {before_rate:.2%} |
| After — corrected 60% ordinal-1 baseline | {eligible:,} | {renewed:,} | {churned:,} | {yearly_rate:.2%} |

Change in realized ordinal-1 renewal rate: **{(yearly_rate - before_rate) * 100:+.2f} percentage points**. The corrected baseline plus the equivalent-monthly-price adjustment raises the $77/year ordinal-1 probability from approximately 41.88% to 61.88%.

## Scope and validation

- The acquisition source was read-only and its SHA-256 hash was checked before and after the recalculation.
- Monthly event-month retention rows and monthly cohort-estimate rows were preserved byte-for-byte.
- Only yearly rows in `monthly_retention.csv` and `cohort_retention_estimate.csv` were recalculated.
- Yearly ordinal 2+ remains outside the approved December 2026 event horizon and is not represented in these results.
- Count reconciliation, rate calculations, unique event keys, monthly-row preservation, and yearly price conversion checks passed.
""",
        encoding="utf-8",
    )


def main() -> None:
    source_path = ROOT / "user_acquisition.csv"
    source_hash_before = file_hash(source_path)
    source = pd.read_csv(source_path, parse_dates=["event_date"])
    retention_before = pd.read_csv(RETENTION_FILE)
    cohort_before = pd.read_csv(COHORT_FILE)
    monthly_before = retention_before[
        retention_before["subscription_frequency"] == "monthly"
    ].copy()
    monthly_cohort_before = cohort_before[
        cohort_before["subscription_frequency"] == "monthly"
    ].copy()
    old_yearly = retention_before[
        retention_before["subscription_frequency"] == "yearly"
    ].copy()
    before_eligible = int(old_yearly["eligible_count"].sum())
    before_renewed = int(old_yearly["renewed_count"].sum())
    before_churned = int(old_yearly["churned_count"].sum())
    if CHANGE_REPORT.exists():
        existing_change_report = CHANGE_REPORT.read_text(encoding="utf-8")
        baseline_match = re.search(
            r"\| Before — prior yearly data \(40% ordinal-1 baseline\) \| ([\d,]+) \| ([\d,]+) \| ([\d,]+) \| [\d.]+% \|",
            existing_change_report,
        )
        if baseline_match is not None:
            before_eligible, before_renewed, before_churned = (
                int(value.replace(",", "")) for value in baseline_match.groups()
            )

    yearly_rows, yearly_cohorts = generate_yearly_rows(source)
    retention_replacements = {
        (
            row["event_month"],
            row["subscription_frequency"],
            row["renewal_ordinal"],
        ): row
        for row in yearly_rows
    }
    cohort_replacements = {
        tuple(row[field] for field in COHORT_KEY_FIELDS): row
        for row in yearly_cohorts
    }

    retention_monthly_lines, _ = replace_rows_preserving_others(
        RETENTION_FILE,
        "subscription_frequency",
        retention_replacements,
        ["event_month", "subscription_frequency", "renewal_ordinal"],
    )
    cohort_monthly_lines, _ = replace_rows_preserving_others(
        COHORT_FILE,
        "subscription_frequency",
        cohort_replacements,
        COHORT_KEY_FIELDS,
    )
    retention_after = pd.read_csv(RETENTION_FILE)
    cohort_after = pd.read_csv(COHORT_FILE)
    monthly_after = retention_after[
        retention_after["subscription_frequency"] == "monthly"
    ].copy()
    monthly_cohort_after = cohort_after[
        cohort_after["subscription_frequency"] == "monthly"
    ].copy()
    yearly_after = retention_after[
        retention_after["subscription_frequency"] == "yearly"
    ].copy()

    if not monthly_before.equals(monthly_after):
        raise RuntimeError("Monthly retention values changed.")
    if not monthly_cohort_before.equals(monthly_cohort_after):
        raise RuntimeError("Monthly cohort-estimate values changed.")
    if not retention_monthly_lines:
        raise RuntimeError("No monthly retention rows were preserved.")
    if not cohort_monthly_lines:
        raise RuntimeError("No monthly cohort-estimate rows were preserved.")

    eligible = int(yearly_after["eligible_count"].sum())
    renewed = int(yearly_after["renewed_count"].sum())
    churned = int(yearly_after["churned_count"].sum())
    yearly_rate = renewed / eligible
    count_valid = bool(
        (yearly_after["eligible_count"] >= yearly_after["renewed_count"]).all()
        and (
            yearly_after["renewed_count"] + yearly_after["churned_count"]
            == yearly_after["eligible_count"]
        ).all()
    )
    rates_valid = bool(
        np.allclose(
            yearly_after["renewal_rate"],
            yearly_after["renewed_count"] / yearly_after["eligible_count"],
        )
        and np.allclose(
            yearly_after["churn_rate"],
            yearly_after["churned_count"] / yearly_after["eligible_count"],
        )
        and np.allclose(yearly_after["renewal_rate"] + yearly_after["churn_rate"], 1)
    )
    keys_valid = not retention_after.duplicated(
        ["event_month", "subscription_frequency", "renewal_ordinal"]
    ).any()
    yearly_ordinal_one_cohorts = [
        row
        for row in yearly_cohorts
        if row["renewal_ordinal"] == 1
    ]
    expected_ordinal_one_eligible = sum(
        int(row["eligible_count"]) for row in yearly_ordinal_one_cohorts
    )
    expected_ordinal_one_rate = sum(
        int(row["eligible_count"])
        * adjusted_probability(
            "yearly",
            1,
            float(row["next_offer_price"]),
        )
        for row in yearly_ordinal_one_cohorts
    ) / expected_ordinal_one_eligible
    expected_ordinal_one_standard_error = np.sqrt(
        expected_ordinal_one_rate
        * (1 - expected_ordinal_one_rate)
        / expected_ordinal_one_eligible
    )
    expected_77_price_probability = 0.60 - 0.03 * np.log((77 / 12) / 12)
    expected_100_price_probability = 0.60 - 0.03 * np.log((100 / 12) / 12)
    baseline_valid = (
        baseline_probability("yearly", 1) == 0.60
        and baseline_probability("yearly", 2) == 0.90
    )
    price_valid = (
        np.isclose(adjusted_probability("yearly", 1, 77), expected_77_price_probability)
        and np.isclose(adjusted_probability("yearly", 1, 100), expected_100_price_probability)
        and np.isclose(
            adjusted_probability("yearly", 2, 77),
            0.90 - 0.03 * np.log((77 / 12) / 12),
        )
    )
    yearly_rate_valid = (
        abs(yearly_rate - expected_ordinal_one_rate)
        <= 4 * expected_ordinal_one_standard_error
    )
    yearly_ordinal_coverage_valid = yearly_after["renewal_ordinal"].eq(1).all()
    validations = [
        ("Yearly baselines are 60% at ordinal 1 and 90% thereafter", baseline_valid),
        ("Yearly counts reconcile", count_valid),
        ("Yearly rate fields calculate correctly", rates_valid),
        ("Yearly ordinal-1 realized rate is consistent with adjusted probability", yearly_rate_valid),
        ("Yearly ordinal 2+ remains outside the approved horizon", yearly_ordinal_coverage_valid),
        ("Event-month/frequency/ordinal keys remain unique", keys_valid),
        ("Monthly event rows are unchanged", monthly_before.equals(monthly_after)),
        ("Monthly cohort-estimate rows are unchanged", monthly_cohort_before.equals(monthly_cohort_after)),
        ("Yearly equivalent-monthly-price adjustments calculate correctly", price_valid),
        ("Source acquisition file is unchanged", source_hash_before == file_hash(source_path)),
    ]
    failures = [description for description, passed in validations if not passed]
    if failures:
        raise RuntimeError("Yearly retention validation failed: " + "; ".join(failures))

    update_documentation(
        yearly_rate,
        eligible,
        renewed,
        churned,
        before_eligible,
        before_renewed,
        before_churned,
    )
    print("Yearly retention recalculated; monthly rows and source data unchanged.")
    print(
        f"Yearly ordinal 1: {before_renewed:,}/{before_eligible:,} "
        f"({before_renewed / before_eligible:.2%}) -> "
        f"{renewed:,}/{eligible:,} ({yearly_rate:.2%})"
    )
    print("All yearly-only validation checks passed.")


if __name__ == "__main__":
    main()
