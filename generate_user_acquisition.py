from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


SEED = 42
ID_ALPHABET = np.array(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))
START_MONTH = pd.Period("2017-07", freq="M")
END_MONTH = pd.Period("2026-12", freq="M")
START_DATE = pd.Timestamp("2017-07-03")
END_DATE = pd.Timestamp("2026-12-31")
OUTPUT_DIR = Path(__file__).resolve().parent


def expected_volumes(months: pd.PeriodIndex) -> pd.Series:
    """Return expected monthly volume before random variation."""
    anchors = {
        pd.Period("2017-07", freq="M"): 250.0,
        pd.Period("2017-12", freq="M"): 300.0,
        pd.Period("2018-12", freq="M"): 900.0,
        pd.Period("2019-12", freq="M"): 2000.0,
    }
    anchor_months = list(anchors)
    values: list[float] = []

    for month in months:
        if month <= pd.Period("2019-12", freq="M"):
            for left, right in zip(anchor_months, anchor_months[1:]):
                if left <= month <= right:
                    fraction = (month.ordinal - left.ordinal) / (
                        right.ordinal - left.ordinal
                    )
                    start_value = anchors[left]
                    end_value = anchors[right]
                    value = np.exp(
                        np.log(start_value)
                        + fraction * (np.log(end_value) - np.log(start_value))
                    )
                    break
            else:
                value = anchors[month]
        elif month == pd.Period("2020-01", freq="M"):
            value = 2000.0 * 0.65
        elif month <= pd.Period("2024-06", freq="M"):
            months_since_jan_2020 = month.ordinal - pd.Period(
                "2020-01", freq="M"
            ).ordinal
            value = 1300.0 * 0.98 ** (months_since_jan_2020 / 12)
        elif month <= pd.Period("2026-01", freq="M"):
            months_since_june_2024 = month.ordinal - pd.Period(
                "2024-06", freq="M"
            ).ordinal
            june_2024_value = 1300.0 * 0.98 ** (
                (
                    pd.Period("2024-06", freq="M").ordinal
                    - pd.Period("2020-01", freq="M").ordinal
                )
                / 12
            )
            value = june_2024_value * 1.05 ** (months_since_june_2024 / 12)
        else:
            jan_2026_value = expected_volumes(
                pd.PeriodIndex(["2026-01"], freq="M")
            ).iloc[0]
            value = jan_2026_value * 1.10
        values.append(float(value))

    return pd.Series(values, index=months, dtype="float64")


def offer_terms(month: pd.Period, is_yearly: bool) -> tuple[int, int, int, int]:
    if is_yearly:
        if month < pd.Period("2026-02", freq="M"):
            return 52, 12, 77, 12
        return 77, 12, 100, 12

    if month < pd.Period("2020-01", freq="M"):
        return 1, 6, 9, 1
    if month < pd.Period("2021-01", freq="M"):
        return 4, 2, 12, 1
    if month < pd.Period("2024-07", freq="M"):
        return 1, 2, 12, 1
    if month < pd.Period("2026-02", freq="M"):
        return 1, 1, 14, 1
    return 1, 3, 14, 1


def generate_unique_ids(count: int, rng: np.random.Generator) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    while len(ids) < count:
        remaining = count - len(ids)
        batch = rng.choice(
            ID_ALPHABET,
            size=(max(remaining + 10, int(remaining * 1.01)), 8),
        )
        for characters in batch:
            user_id = "".join(characters.tolist())
            if user_id not in seen:
                ids.append(user_id)
                seen.add(user_id)
                if len(ids) == count:
                    break
    return ids


def generate_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(SEED)
    volume_rng = np.random.default_rng(np.random.SeedSequence([SEED, 1]))
    months = pd.period_range(START_MONTH, END_MONTH, freq="M")
    expected = expected_volumes(months)

    # Mean-corrected lognormal noise gives realistic variation without biasing volume.
    coefficient_of_variation = 0.05
    sigma = np.sqrt(np.log1p(coefficient_of_variation**2))
    noise = volume_rng.lognormal(
        mean=-(sigma**2) / 2,
        sigma=sigma,
        size=len(months),
    )
    counts = np.maximum(1, np.rint(expected.to_numpy() * noise).astype(int))

    date_parts: list[np.ndarray] = []
    yearly_parts: list[np.ndarray] = []
    month_parts: list[np.ndarray] = []

    for month, count in zip(months, counts):
        first_day = month.start_time
        if month == START_MONTH:
            first_day = START_DATE
        next_month = (month + 1).start_time
        day_count = (next_month - first_day).days
        offsets = rng.integers(0, day_count, size=count)
        dates = first_day + pd.to_timedelta(offsets, unit="D")

        if month < pd.Period("2025-01", freq="M"):
            yearly_share = 0.0
        elif month < pd.Period("2026-02", freq="M"):
            yearly_share = 0.15
        else:
            yearly_share = 0.10

        is_yearly = rng.random(count) < yearly_share
        date_parts.append(dates.to_numpy())
        yearly_parts.append(is_yearly)
        month_parts.append(np.full(count, str(month), dtype=object))

    dates = pd.to_datetime(np.concatenate(date_parts))
    is_yearly = np.concatenate(yearly_parts)
    acquisition_months = np.concatenate(month_parts)
    total_count = len(dates)

    offer_values = [
        offer_terms(pd.Period(month, freq="M"), bool(yearly))
        for month, yearly in zip(acquisition_months, is_yearly)
    ]
    offers = np.asarray(offer_values, dtype=np.int16)

    acquisitions = pd.DataFrame(
        {
            "unique_userid": generate_unique_ids(total_count, rng),
            "event_date": dates,
            "is_yearly": is_yearly,
            "intro_price": offers[:, 0],
            "intro_length": offers[:, 1],
            "next_offer_price": offers[:, 2],
            "next_offer_length": offers[:, 3],
        }
    )
    acquisitions = acquisitions.sort_values("event_date", kind="stable").reset_index(
        drop=True
    )

    acquisitions["event_month"] = acquisitions["event_date"].dt.to_period("M")
    yearly_counts = (
        acquisitions.groupby("event_month", observed=True)["is_yearly"]
        .sum()
        .reindex(months, fill_value=0)
        .astype(int)
    )
    totals = (
        acquisitions.groupby("event_month", observed=True)
        .size()
        .reindex(months, fill_value=0)
        .astype(int)
    )
    summary = pd.DataFrame(
        {
            "month": [str(month) for month in months],
            "total_acquisitions": totals.to_numpy(),
            "monthly_acquisitions": (totals - yearly_counts).to_numpy(),
            "yearly_acquisitions": yearly_counts.to_numpy(),
        }
    )
    summary["average_acquisition_volume"] = (
        summary["total_acquisitions"].rolling(window=3, min_periods=1).mean()
    ).round(2)
    return acquisitions, summary, expected


def write_data_dictionary() -> None:
    content = """# CohortIQ User Acquisition Data Dictionary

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
"""
    (OUTPUT_DIR / "data_dictionary.md").write_text(content, encoding="utf-8")


def validate(
    acquisitions: pd.DataFrame,
    summary: pd.DataFrame,
    expected: pd.Series,
) -> None:
    read_back = pd.read_csv(
        OUTPUT_DIR / "user_acquisition.csv",
        dtype={"unique_userid": "string"},
        parse_dates=["event_date"],
    )
    required_fields = [
        "unique_userid",
        "event_date",
        "intro_price",
        "intro_length",
        "next_offer_price",
        "next_offer_length",
    ]
    dates = read_back["event_date"]
    periods = dates.dt.to_period("M")
    yearly = (
        (periods >= pd.Period("2025-01", freq="M"))
        & (read_back["intro_length"] == 12)
    )

    expected_offers = [
        offer_terms(period, is_yearly)
        for period, is_yearly in zip(periods, yearly)
    ]
    offer_matrix = read_back[
        ["intro_price", "intro_length", "next_offer_price", "next_offer_length"]
    ].to_numpy()
    pricing_valid = bool(np.array_equal(offer_matrix, np.asarray(expected_offers)))

    yearly_mix_results: list[tuple[str, float, float]] = []
    for start, end, target in [
        ("2025-01", "2026-01", 0.15),
        ("2026-02", "2026-12", 0.10),
    ]:
        period_mask = (periods >= pd.Period(start, freq="M")) & (
            periods <= pd.Period(end, freq="M")
        )
        actual = float(yearly[period_mask].mean())
        yearly_mix_results.append((f"{start} to {end}", target, actual))

    mix_valid = all(abs(actual - target) <= 0.02 for _, target, actual in yearly_mix_results)
    monthly_observed = summary.set_index("month")["total_acquisitions"]
    dec_2019 = int(monthly_observed.loc["2019-12"])
    jan_2020 = int(monthly_observed.loc["2020-01"])
    jan_2020_decline = 1 - jan_2020 / dec_2019

    first_growth = (
        summary.loc[summary["month"].str.startswith("2017-"), "total_acquisitions"].mean()
        < summary.loc[summary["month"].str.startswith("2019-"), "total_acquisitions"].mean()
    )
    initial_decline = jan_2020_decline > 0.30
    post_2020_decline = (
        summary.loc[summary["month"].between("2020-01", "2020-12"), "total_acquisitions"].mean()
        > summary.loc[summary["month"].between("2024-01", "2024-06"), "total_acquisitions"].mean()
    )
    post_2024_growth = (
        summary.loc[summary["month"].between("2024-07", "2024-12"), "total_acquisitions"].mean()
        < summary.loc[summary["month"].between("2025-07", "2025-12"), "total_acquisitions"].mean()
    )
    february_increase = (
        0
        < summary.loc[summary["month"] == "2026-02", "total_acquisitions"].iloc[0]
        / summary.loc[summary["month"] == "2026-01", "total_acquisitions"].iloc[0]
        - 1
        < 0.25
    )

    summary_consistent = bool(
        (summary["total_acquisitions"]
         == summary["monthly_acquisitions"] + summary["yearly_acquisitions"]).all()
        and len(summary) == len(expected)
        and acquisitions.shape[0] == int(summary["total_acquisitions"].sum())
    )
    dates_valid = bool(
        dates.notna().all()
        and dates.min() >= START_DATE
        and dates.max() <= END_DATE
    )
    checks = [
        ("All required fields are present and non-missing", read_back[required_fields].notna().all().all()),
        ("Customer IDs are unique", read_back["unique_userid"].is_unique),
        (
            "Customer IDs are exactly 8 uppercase alphanumeric characters",
            read_back["unique_userid"].str.fullmatch(r"[A-Z0-9]{8}").all(),
        ),
        ("Acquisition dates are valid and within the requested range", dates_valid),
        ("All monthly and yearly offers match the pricing history", pricing_valid),
        ("Yearly mix is within 2 percentage points of each target", mix_valid),
        ("Summary counts reconcile to the acquisition records", summary_consistent),
        ("Early acquisition volume grows from 2017 to 2019", first_growth),
        ("January 2020 acquisition decline exceeds 30%", initial_decline),
        ("Acquisitions decline after the 2020 pricing change", post_2020_decline),
        ("Acquisitions grow after the July 2024 pricing change", post_2024_growth),
        ("February 2026 shows a positive, bounded step-up", february_increase),
    ]

    report_lines = [
        "# CohortIQ User Acquisition Validation Report",
        "",
        f"- Records: {len(read_back):,}",
        f"- Months summarized: {len(summary)}",
        f"- Acquisition date range: {dates.min().date()} through {dates.max().date()}",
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
            "## Yearly offer mix",
            "",
            "| Period | Target | Observed |",
            "|---|---:|---:|",
        ]
    )
    report_lines.extend(
        f"| {period} | {target:.0%} | {actual:.2%} |"
        for period, target, actual in yearly_mix_results
    )
    report_lines.extend(
        [
            "",
            "## Volume trend indicators",
            "",
            f"- December 2019 acquisitions: {dec_2019:,}",
            f"- January 2020 acquisitions: {jan_2020:,} ({jan_2020_decline:.1%} decline)",
            f"- 2017 monthly average: {summary.loc[summary['month'].str.startswith('2017-'), 'total_acquisitions'].mean():,.1f}",
            f"- 2019 monthly average: {summary.loc[summary['month'].str.startswith('2019-'), 'total_acquisitions'].mean():,.1f}",
            f"- Expected monthly volume after February 2026 step-up: {expected.loc[pd.Period('2026-02', freq='M')]:,.1f}",
            "",
        ]
    )
    (OUTPUT_DIR / "validation_report.md").write_text(
        "\n".join(report_lines),
        encoding="utf-8",
    )

    failures = [description for description, passed in checks if not passed]
    if failures:
        raise RuntimeError("Data validation failed: " + "; ".join(failures))


def main() -> None:
    acquisitions, summary, expected = generate_data()
    export = acquisitions.drop(columns=["event_month", "is_yearly"])
    export.to_csv(OUTPUT_DIR / "user_acquisition.csv", index=False, date_format="%Y-%m-%d")
    summary.to_csv(OUTPUT_DIR / "monthly_acquisition_summary.csv", index=False)
    write_data_dictionary()
    validate(acquisitions, summary, expected)
    print(f"Generated and validated {len(export):,} acquisition records.")
    print(f"Output directory: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
