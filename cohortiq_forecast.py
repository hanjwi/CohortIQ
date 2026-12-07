from __future__ import annotations

from dataclasses import dataclass
from math import floor, isfinite
from pathlib import Path
from typing import Sequence

import pandas as pd

from generate_monthly_retention import adjusted_probability, classify_frequency


FORECAST_YEAR = 2027
HISTORICAL_CUTOFF = pd.Timestamp("2026-12-31")
FREQUENCIES = ("monthly", "yearly")


@dataclass(frozen=True)
class Pricing:
    intro_price: float
    intro_length_months: int
    renewal_price: float
    renewal_length_months: int


@dataclass(frozen=True)
class ScenarioInputs:
    monthly_acquisition_goals: Sequence[int | float | None]
    monthly_pricing: Pricing
    yearly_pricing: Pricing
    yearly_mix_percent: float = 10.0
    first_renewal_improvement_percent: float = 0.0
    subsequent_renewal_improvement_percent: float = 0.0


@dataclass(frozen=True)
class ForecastData:
    acquisitions: pd.DataFrame
    acquisition_summary: pd.DataFrame
    retention: pd.DataFrame
    cohort_estimates: pd.DataFrame
    historical_revenue: pd.DataFrame


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"{label} is missing required columns: {', '.join(sorted(missing))}")


def _validate_loaded_data(data: ForecastData) -> None:
    _require_columns(
        data.acquisitions,
        {
            "event_date",
            "intro_price",
            "intro_length",
            "next_offer_price",
            "next_offer_length",
        },
        "user_acquisition.csv",
    )
    _require_columns(
        data.acquisition_summary,
        {"month", "total_acquisitions", "monthly_acquisitions", "yearly_acquisitions"},
        "monthly_acquisition_summary.csv",
    )
    _require_columns(
        data.retention,
        {
            "event_month",
            "subscription_frequency",
            "renewal_ordinal",
            "eligible_count",
            "renewed_count",
            "renewal_rate",
        },
        "monthly_retention.csv",
    )
    _require_columns(
        data.cohort_estimates,
        {
            "acquisition_month",
            "subscription_frequency",
            "intro_length",
            "next_offer_length",
            "next_offer_price",
            "acquired_count",
            "renewal_ordinal",
            "event_month",
            "estimated_retained_count",
        },
        "cohort_retention_estimate.csv",
    )
    _require_columns(data.historical_revenue, {"month", "total_billings"}, "revenue_estimate_by_month.csv")
    if data.acquisitions.empty:
        raise ValueError("user_acquisition.csv contains no acquisition records.")
    if data.acquisition_summary.empty:
        raise ValueError("monthly_acquisition_summary.csv contains no monthly records.")


def load_data(data_dir: Path | str | None = None) -> ForecastData:
    root = Path(data_dir) if data_dir is not None else Path(__file__).resolve().parent
    acquisitions = pd.read_csv(root / "user_acquisition.csv", parse_dates=["event_date"])
    acquisition_summary = pd.read_csv(root / "monthly_acquisition_summary.csv")
    retention = pd.read_csv(root / "monthly_retention.csv")
    cohort_estimates = pd.read_csv(root / "cohort_retention_estimate.csv")
    historical_revenue = pd.read_csv(root / "revenue_estimate_by_month.csv")

    acquisitions["subscription_frequency"] = classify_frequency(acquisitions)
    acquisitions["acquisition_month"] = (
        acquisitions["event_date"].dt.to_period("M").astype(str)
    )
    data = ForecastData(
        acquisitions=acquisitions,
        acquisition_summary=acquisition_summary,
        retention=retention,
        cohort_estimates=cohort_estimates,
        historical_revenue=historical_revenue,
    )
    _validate_loaded_data(data)
    return data


def default_monthly_acquisitions(acquisition_summary: pd.DataFrame) -> int:
    _require_columns(
        acquisition_summary,
        {"month", "total_acquisitions"},
        "monthly_acquisition_summary.csv",
    )
    december = acquisition_summary.loc[
        acquisition_summary["month"].astype(str).eq("2026-12"),
        "total_acquisitions",
    ]
    if len(december) != 1:
        raise ValueError(
            "monthly_acquisition_summary.csv must contain exactly one 2026-12 row."
        )
    value = float(december.iloc[0])
    if not isfinite(value) or value < 0 or not value.is_integer():
        raise ValueError("December 2026 acquisitions must be a nonnegative whole number.")
    return int(value)


def resolve_acquisition_goals(
    goals: Sequence[int | float | None],
    default_goal: int,
) -> tuple[int, ...]:
    if len(goals) != 12:
        raise ValueError("Provide exactly 12 monthly acquisition goals.")
    if isinstance(default_goal, bool) or int(default_goal) != default_goal or default_goal < 0:
        raise ValueError("The default acquisition goal must be a nonnegative whole number.")

    resolved: list[int] = []
    for month_index, value in enumerate(goals, start=1):
        if value is None:
            resolved.append(int(default_goal))
            continue
        if isinstance(value, bool):
            raise ValueError(f"Month {month_index} acquisition goal must be a whole number.")
        numeric = float(value)
        if not isfinite(numeric) or numeric < 0 or not numeric.is_integer():
            raise ValueError(f"Month {month_index} acquisition goal must be a nonnegative whole number.")
        resolved.append(int(numeric))
    return tuple(resolved)


def _normalize_pricing(pricing: Pricing, label: str) -> Pricing:
    prices: list[float] = []
    for field_name in ("intro_price", "renewal_price"):
        value = float(getattr(pricing, field_name))
        if not isfinite(value) or value < 0:
            raise ValueError(f"{label} {field_name.replace('_', ' ')} must be nonnegative.")
        prices.append(value)

    lengths: list[int] = []
    for field_name in ("intro_length_months", "renewal_length_months"):
        value = getattr(pricing, field_name)
        if isinstance(value, bool):
            raise ValueError(f"{label} {field_name.replace('_', ' ')} must be a positive whole number.")
        numeric = float(value)
        if not isfinite(numeric) or numeric <= 0 or not numeric.is_integer():
            raise ValueError(f"{label} {field_name.replace('_', ' ')} must be a positive whole number.")
        lengths.append(int(numeric))

    return Pricing(prices[0], lengths[0], prices[1], lengths[1])


def resolve_pricing_inputs(
    intro_price: float | None,
    intro_length_months: int | None,
    renewal_price: float | None,
    renewal_length_months: int | None,
    defaults: Pricing,
    label: str,
) -> Pricing:
    return _normalize_pricing(
        Pricing(
            defaults.intro_price if intro_price is None else intro_price,
            defaults.intro_length_months
            if intro_length_months is None
            else intro_length_months,
            defaults.renewal_price if renewal_price is None else renewal_price,
            defaults.renewal_length_months
            if renewal_length_months is None
            else renewal_length_months,
        ),
        label,
    )


def _validate_percentage(value: float, label: str) -> float:
    numeric = float(value)
    if not isfinite(numeric) or not 0 <= numeric <= 100:
        raise ValueError(f"{label} must be between 0% and 100%.")
    return numeric


def _validated_scenario(
    scenario: ScenarioInputs,
    default_goal: int,
) -> tuple[tuple[int, ...], Pricing, Pricing, float, float, float]:
    goals = resolve_acquisition_goals(scenario.monthly_acquisition_goals, default_goal)
    monthly_pricing = _normalize_pricing(scenario.monthly_pricing, "Monthly")
    yearly_pricing = _normalize_pricing(scenario.yearly_pricing, "Yearly")
    yearly_mix = _validate_percentage(scenario.yearly_mix_percent, "Yearly acquisition mix")
    first_improvement = _validate_percentage(
        scenario.first_renewal_improvement_percent,
        "First-renewal improvement",
    )
    subsequent_improvement = _validate_percentage(
        scenario.subsequent_renewal_improvement_percent,
        "Subsequent-renewal improvement",
    )
    return (
        goals,
        monthly_pricing,
        yearly_pricing,
        yearly_mix,
        first_improvement,
        subsequent_improvement,
    )


def latest_historical_pricing(data: ForecastData) -> dict[str, Pricing]:
    acquisitions = data.acquisitions.copy()
    if "subscription_frequency" not in acquisitions:
        acquisitions["subscription_frequency"] = classify_frequency(acquisitions)
    acquisitions["event_date"] = pd.to_datetime(acquisitions["event_date"], errors="raise")
    acquisitions = acquisitions.loc[acquisitions["event_date"] <= HISTORICAL_CUTOFF]
    latest: dict[str, Pricing] = {}
    for frequency in FREQUENCIES:
        records = acquisitions.loc[
            acquisitions["subscription_frequency"].eq(frequency)
        ]
        if records.empty:
            raise ValueError(f"No historical {frequency} acquisition offers are available.")
        latest_date = records["event_date"].max()
        offers = records.loc[
            records["event_date"].eq(latest_date),
            ["intro_price", "intro_length", "next_offer_price", "next_offer_length"],
        ].drop_duplicates()
        if len(offers) != 1:
            raise ValueError(
                f"The latest historical {frequency} acquisition records have inconsistent offer terms."
            )
        offer = offers.iloc[0]
        latest[frequency] = _normalize_pricing(
            Pricing(
                float(offer["intro_price"]),
                int(offer["intro_length"]),
                float(offer["next_offer_price"]),
                int(offer["next_offer_length"]),
            ),
            f"Latest historical {frequency}",
        )
    return latest


def renewal_probability(
    frequency: str,
    ordinal: int,
    renewal_price: float,
    first_renewal_improvement_percent: float = 0.0,
    subsequent_renewal_improvement_percent: float = 0.0,
) -> float:
    if frequency not in FREQUENCIES:
        raise ValueError("Subscription frequency must be 'monthly' or 'yearly'.")
    if isinstance(ordinal, bool) or not float(ordinal).is_integer() or ordinal < 1:
        raise ValueError("Renewal ordinal must be a positive whole number.")
    ordinal = int(ordinal)
    if not isfinite(float(renewal_price)) or renewal_price < 0:
        raise ValueError("Renewal price must be nonnegative.")

    first_improvement = _validate_percentage(
        first_renewal_improvement_percent,
        "First-renewal improvement",
    ) / 100
    subsequent_improvement = _validate_percentage(
        subsequent_renewal_improvement_percent,
        "Subsequent-renewal improvement",
    ) / 100

    equivalent_monthly_price = (
        float(renewal_price) if frequency == "monthly" else float(renewal_price) / 12
    )
    if equivalent_monthly_price == 0:
        adjusted = 0.995
    else:
        adjusted = adjusted_probability(frequency, ordinal, float(renewal_price))

    if ordinal == 1:
        improved = adjusted * (1 + first_improvement)
    else:
        improved = 1 - (1 - adjusted) * (1 - subsequent_improvement)
    return min(1.0, max(0.0, float(improved)))


def revenue_ltv(
    frequency: str,
    pricing: Pricing,
    horizon_months: int,
    first_renewal_improvement_percent: float = 0.0,
    subsequent_renewal_improvement_percent: float = 0.0,
) -> float:
    if frequency not in FREQUENCIES:
        raise ValueError("Subscription frequency must be 'monthly' or 'yearly'.")
    if isinstance(horizon_months, bool) or horizon_months <= 0:
        raise ValueError("LTV horizon must be a positive whole number of months.")
    if int(horizon_months) != horizon_months:
        raise ValueError("LTV horizon must be a positive whole number of months.")
    pricing = _normalize_pricing(pricing, frequency.capitalize())

    if frequency == "monthly":
        intro_billings = min(pricing.intro_length_months, int(horizon_months))
        total = intro_billings * pricing.intro_price
    else:
        total = pricing.intro_price

    active = 1.0
    ordinal = 1
    event_offset = pricing.intro_length_months
    while event_offset < horizon_months and active > 0:
        total += active * pricing.renewal_price
        active *= renewal_probability(
            frequency,
            ordinal,
            pricing.renewal_price,
            first_renewal_improvement_percent,
            subsequent_renewal_improvement_percent,
        )
        ordinal += 1
        event_offset += pricing.renewal_length_months
    return float(total)


def _round_share(count: int, share_percent: float) -> int:
    return int(floor(count * share_percent / 100 + 0.5))


def _add_bill(
    revenue: pd.DataFrame,
    event_month: pd.Period,
    column: str,
    amount: float,
) -> None:
    if event_month in revenue.index:
        revenue.loc[event_month, column] += float(amount)


def _add_new_cohort_billings(
    revenue: pd.DataFrame,
    acquisition_month: pd.Period,
    frequency: str,
    count: int,
    pricing: Pricing,
    first_improvement: float,
    subsequent_improvement: float,
) -> None:
    if count <= 0:
        return
    if frequency == "monthly":
        for offset in range(min(pricing.intro_length_months, 12)):
            _add_bill(
                revenue,
                acquisition_month + offset,
                "monthly_intro_billings",
                count * pricing.intro_price,
            )
    else:
        _add_bill(
            revenue,
            acquisition_month,
            "yearly_intro_billings",
            count * pricing.intro_price,
        )

    active = float(count)
    event_month = acquisition_month + pricing.intro_length_months
    ordinal = 1
    renewal_column = f"{frequency}_new_renewal_billings"
    while event_month <= revenue.index[-1] and active > 0:
        _add_bill(
            revenue,
            event_month,
            renewal_column,
            active * pricing.renewal_price,
        )
        active *= renewal_probability(
            frequency,
            ordinal,
            pricing.renewal_price,
            first_improvement,
            subsequent_improvement,
        )
        ordinal += 1
        event_month += pricing.renewal_length_months


def _cohort_key(
    acquisition_month: object,
    frequency: object,
    intro_length: object,
    renewal_length: object,
    renewal_price: object,
    acquired_count: object,
) -> tuple[str, str, int, int, float, int]:
    return (
        str(acquisition_month),
        str(frequency),
        int(intro_length),
        int(renewal_length),
        float(renewal_price),
        int(acquired_count),
    )


def _latest_cohort_estimates(
    cohort_estimates: pd.DataFrame,
) -> dict[tuple[str, str, int, int, float, int], tuple[str, int, float]]:
    latest: dict[tuple[str, str, int, int, float, int], tuple[str, int, float]] = {}
    if cohort_estimates.empty:
        return latest
    _require_columns(
        cohort_estimates,
        {
            "acquisition_month",
            "subscription_frequency",
            "intro_length",
            "next_offer_length",
            "next_offer_price",
            "acquired_count",
            "renewal_ordinal",
            "event_month",
            "estimated_retained_count",
        },
        "cohort_retention_estimate.csv",
    )
    for row in cohort_estimates.itertuples(index=False):
        key = _cohort_key(
            row.acquisition_month,
            row.subscription_frequency,
            row.intro_length,
            row.next_offer_length,
            row.next_offer_price,
            row.acquired_count,
        )
        ordinal = int(row.renewal_ordinal)
        previous = latest.get(key)
        if previous is None or ordinal > previous[1]:
            latest[key] = (
                str(row.event_month),
                ordinal,
                float(row.estimated_retained_count),
            )
    return latest


def _add_legacy_renewals(
    revenue: pd.DataFrame,
    data: ForecastData,
    first_improvement: float,
    subsequent_improvement: float,
) -> None:
    acquisitions = data.acquisitions.copy()
    acquisitions["event_date"] = pd.to_datetime(acquisitions["event_date"], errors="raise")
    if "subscription_frequency" not in acquisitions:
        acquisitions["subscription_frequency"] = classify_frequency(acquisitions)
    acquisitions["acquisition_month"] = (
        acquisitions["event_date"].dt.to_period("M").astype(str)
    )
    cohort_sizes = (
        acquisitions.groupby(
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
    latest_estimates = _latest_cohort_estimates(data.cohort_estimates)
    for row in cohort_sizes.itertuples(index=False):
        key = _cohort_key(
            row.acquisition_month,
            row.subscription_frequency,
            row.intro_length,
            row.next_offer_length,
            row.next_offer_price,
            row.acquired_count,
        )
        latest = latest_estimates.get(key)
        if latest is None:
            active = float(row.acquired_count)
            ordinal = 1
            event_month = pd.Period(row.acquisition_month, freq="M") + int(row.intro_length)
        else:
            last_event, last_ordinal, active = latest
            ordinal = last_ordinal + 1
            event_month = pd.Period(last_event, freq="M") + int(row.next_offer_length)

        frequency = str(row.subscription_frequency)
        renewal_price = float(row.next_offer_price)
        renewal_column = f"{frequency}_legacy_renewal_billings"
        while event_month <= revenue.index[-1] and active > 0:
            _add_bill(revenue, event_month, renewal_column, active * renewal_price)
            active *= renewal_probability(
                frequency,
                ordinal,
                renewal_price,
                first_improvement,
                subsequent_improvement,
            )
            ordinal += 1
            event_month += int(row.next_offer_length)


def forecast_2027(data: ForecastData, scenario: ScenarioInputs) -> pd.DataFrame:
    _validate_loaded_data(data)
    default_goal = default_monthly_acquisitions(data.acquisition_summary)
    (
        goals,
        monthly_pricing,
        yearly_pricing,
        yearly_mix,
        first_improvement,
        subsequent_improvement,
    ) = _validated_scenario(scenario, default_goal)

    months = pd.period_range("2027-01", "2027-12", freq="M")
    columns = [
        "monthly_acquisitions",
        "yearly_acquisitions",
        "total_acquisitions",
        "monthly_intro_billings",
        "yearly_intro_billings",
        "monthly_legacy_renewal_billings",
        "yearly_legacy_renewal_billings",
        "monthly_new_renewal_billings",
        "yearly_new_renewal_billings",
    ]
    revenue = pd.DataFrame(0.0, index=months, columns=columns)
    _add_legacy_renewals(
        revenue,
        data,
        first_improvement,
        subsequent_improvement,
    )

    for month, total_count in zip(months, goals):
        yearly_count = _round_share(total_count, yearly_mix)
        monthly_count = total_count - yearly_count
        revenue.loc[month, "monthly_acquisitions"] = monthly_count
        revenue.loc[month, "yearly_acquisitions"] = yearly_count
        revenue.loc[month, "total_acquisitions"] = total_count
        _add_new_cohort_billings(
            revenue,
            month,
            "monthly",
            monthly_count,
            monthly_pricing,
            first_improvement,
            subsequent_improvement,
        )
        _add_new_cohort_billings(
            revenue,
            month,
            "yearly",
            yearly_count,
            yearly_pricing,
            first_improvement,
            subsequent_improvement,
        )

    revenue["monthly_renewal_billings"] = (
        revenue["monthly_legacy_renewal_billings"]
        + revenue["monthly_new_renewal_billings"]
    )
    revenue["yearly_renewal_billings"] = (
        revenue["yearly_legacy_renewal_billings"]
        + revenue["yearly_new_renewal_billings"]
    )
    revenue["intro_billings"] = (
        revenue["monthly_intro_billings"] + revenue["yearly_intro_billings"]
    )
    revenue["renewal_billings"] = (
        revenue["monthly_renewal_billings"] + revenue["yearly_renewal_billings"]
    )
    revenue["total_revenue"] = revenue["intro_billings"] + revenue["renewal_billings"]
    revenue.index.name = "period"
    result = revenue.reset_index()
    result["month"] = result["period"].astype(str)
    return result.drop(columns="period")


def annual_revenue_trend(
    historical_revenue: pd.DataFrame,
    forecast: pd.DataFrame,
) -> pd.DataFrame:
    _require_columns(historical_revenue, {"month", "total_billings"}, "historical revenue")
    _require_columns(forecast, {"month", "total_revenue"}, "2027 forecast")
    historical = historical_revenue.copy()
    historical["year"] = historical["month"].astype(str).str[:4].astype(int)
    historical = historical.loc[historical["year"] <= 2026]
    yearly = (
        historical.groupby("year", as_index=False)["total_billings"]
        .sum()
        .rename(columns={"total_billings": "revenue"})
    )
    yearly["source"] = "Modeled historical estimate"

    forecast_total = float(forecast["total_revenue"].sum())
    forecast_row = pd.DataFrame(
        [{"year": FORECAST_YEAR, "revenue": forecast_total, "source": "Scenario forecast"}]
    )
    yearly = pd.concat([yearly, forecast_row], ignore_index=True).sort_values("year")
    yearly["year_over_year_growth_percent"] = yearly["revenue"].pct_change() * 100
    return yearly.reset_index(drop=True)


def cohort_1y_revenue_ltv(data: ForecastData) -> pd.DataFrame:
    _validate_loaded_data(data)
    if data.retention.empty or data.cohort_estimates.empty:
        raise ValueError(
            "Retention event data and cohort estimates are required to calculate "
            "1-year cohort LTV."
        )

    acquisitions = data.acquisitions.copy()
    acquisitions["event_date"] = pd.to_datetime(
        acquisitions["event_date"], errors="raise"
    )
    if "subscription_frequency" not in acquisitions:
        acquisitions["subscription_frequency"] = classify_frequency(acquisitions)
    acquisitions["acquisition_month"] = (
        acquisitions["event_date"].dt.to_period("M").astype(str)
    )
    cohort_fields = [
        "acquisition_month",
        "subscription_frequency",
        "intro_length",
        "next_offer_length",
        "next_offer_price",
    ]
    cohort_keys = cohort_fields + ["acquired_count"]
    cohorts = (
        acquisitions.groupby(cohort_fields, observed=True, sort=True)
        .agg(
            acquired_count=("intro_price", "size"),
            intro_price_total=("intro_price", "sum"),
        )
        .reset_index()
    )
    cohorts["window_end_month"] = (
        pd.PeriodIndex(cohorts["acquisition_month"], freq="M") + 11
    ).astype(str)
    intro_billing_count = cohorts["intro_length"].clip(upper=12).where(
        cohorts["subscription_frequency"].eq("monthly"),
        1,
    )
    cohorts["intro_billings"] = (
        cohorts["intro_price_total"] * intro_billing_count
    )

    retention_through = pd.PeriodIndex(
        data.retention["event_month"].astype(str), freq="M"
    ).max()
    estimates = data.cohort_estimates.copy()
    estimates["acquisition_month"] = estimates["acquisition_month"].astype(str)
    estimates["event_month"] = estimates["event_month"].astype(str)
    coverage_through = retention_through

    estimates = estimates.merge(
        cohorts[cohort_keys + ["window_end_month"]],
        on=cohort_keys,
        how="left",
        validate="many_to_one",
    )
    if estimates["window_end_month"].isna().any():
        raise ValueError(
            "Cohort retention estimates do not match the acquisition cohorts."
        )
    first_year_renewals = estimates.loc[
        estimates["event_month"].le(estimates["window_end_month"])
        & estimates["event_month"].le(str(coverage_through))
    ].copy()
    first_year_renewals["renewal_billings"] = (
        first_year_renewals["estimated_retained_count"]
        * first_year_renewals["next_offer_price"]
    )
    renewal_totals = (
        first_year_renewals.groupby(cohort_keys, as_index=False, sort=True)[
            "renewal_billings"
        ]
        .sum()
    )
    cohorts = cohorts.merge(
        renewal_totals,
        on=cohort_keys,
        how="left",
        validate="one_to_one",
    )
    cohorts["renewal_billings"] = cohorts["renewal_billings"].fillna(0.0)
    cohorts["first_year_gross_billings"] = (
        cohorts["intro_billings"] + cohorts["renewal_billings"]
    )

    frequency_totals = (
        cohorts.groupby(
            ["acquisition_month", "subscription_frequency"],
            as_index=False,
            sort=True,
        )
        .agg(
            original_subscribers=("acquired_count", "sum"),
            first_year_gross_billings=("first_year_gross_billings", "sum"),
        )
    )
    subscriber_counts = frequency_totals.pivot(
        index="acquisition_month",
        columns="subscription_frequency",
        values="original_subscribers",
    )
    gross_billings = frequency_totals.pivot(
        index="acquisition_month",
        columns="subscription_frequency",
        values="first_year_gross_billings",
    )
    category_ltv = gross_billings.div(subscriber_counts.where(subscriber_counts > 0))
    cohort_months = pd.Index(
        sorted(cohorts["acquisition_month"].unique()),
        name="acquisition_month",
    )
    result = pd.DataFrame(index=cohort_months)
    for frequency in FREQUENCIES:
        result[f"{frequency}_subscribers_acquired"] = (
            subscriber_counts[frequency].reindex(cohort_months).fillna(0).astype(int)
            if frequency in subscriber_counts
            else 0
        )
        result[f"{frequency}_1y_revenue_ltv"] = (
            category_ltv[frequency].reindex(cohort_months)
            if frequency in category_ltv
            else float("nan")
        )

    result["original_subscribers_acquired"] = (
        result["monthly_subscribers_acquired"]
        + result["yearly_subscribers_acquired"]
    )
    cohort_gross_billings = gross_billings.reindex(cohort_months).sum(axis=1)
    result["blended_1y_revenue_ltv"] = cohort_gross_billings.div(
        result["original_subscribers_acquired"].where(
            result["original_subscribers_acquired"] > 0
        )
    )
    result["is_matured"] = pd.Series(
        [
            pd.Period(month, freq="M") + 11 <= coverage_through
            for month in cohort_months
        ],
        index=cohort_months,
        dtype=bool,
    )
    ltv_columns = [
        "monthly_1y_revenue_ltv",
        "yearly_1y_revenue_ltv",
        "blended_1y_revenue_ltv",
    ]
    result.loc[~result["is_matured"], ltv_columns] = float("nan")
    return result.reset_index()


def forecast_cohort_1y_revenue_ltv(
    data: ForecastData,
    scenario: ScenarioInputs,
    monthly_forecast: pd.DataFrame,
) -> pd.DataFrame:
    _validate_loaded_data(data)
    _require_columns(
        monthly_forecast,
        {"month", "monthly_acquisitions", "yearly_acquisitions"},
        "2027 forecast",
    )
    default_goal = default_monthly_acquisitions(data.acquisition_summary)
    (
        _,
        monthly_pricing,
        yearly_pricing,
        _,
        first_improvement,
        subsequent_improvement,
    ) = _validated_scenario(scenario, default_goal)

    rows: list[dict[str, object]] = []
    for row in monthly_forecast.itertuples(index=False):
        monthly_count = int(row.monthly_acquisitions)
        yearly_count = int(row.yearly_acquisitions)
        total_count = monthly_count + yearly_count
        monthly_ltv = (
            revenue_ltv(
                "monthly",
                monthly_pricing,
                12,
                first_improvement,
                subsequent_improvement,
            )
            if monthly_count
            else float("nan")
        )
        yearly_ltv = (
            revenue_ltv(
                "yearly",
                yearly_pricing,
                12,
                first_improvement,
                subsequent_improvement,
            )
            if yearly_count
            else float("nan")
        )
        blended_ltv = (
            (
                (monthly_count * monthly_ltv if monthly_count else 0.0)
                + (yearly_count * yearly_ltv if yearly_count else 0.0)
            )
            / total_count
            if total_count
            else float("nan")
        )
        rows.append(
            {
                "acquisition_month": str(row.month),
                "monthly_subscribers_acquired": monthly_count,
                "yearly_subscribers_acquired": yearly_count,
                "original_subscribers_acquired": total_count,
                "monthly_1y_revenue_ltv": monthly_ltv,
                "yearly_1y_revenue_ltv": yearly_ltv,
                "blended_1y_revenue_ltv": blended_ltv,
                "is_matured": False,
                "cohort_status": "Scenario forecast",
            }
        )
    return pd.DataFrame(rows)


def ltv_comparison(data: ForecastData, scenario: ScenarioInputs) -> pd.DataFrame:
    default_goal = default_monthly_acquisitions(data.acquisition_summary)
    (
        _,
        monthly_scenario_pricing,
        yearly_scenario_pricing,
        yearly_mix,
        first_improvement,
        subsequent_improvement,
    ) = _validated_scenario(scenario, default_goal)
    baseline_pricing = latest_historical_pricing(data)
    rows: list[dict[str, object]] = []

    for horizon_years, horizon_months in ((2, 24), (5, 60)):
        baseline_monthly = revenue_ltv("monthly", baseline_pricing["monthly"], horizon_months)
        scenario_monthly = revenue_ltv(
            "monthly",
            monthly_scenario_pricing,
            horizon_months,
            first_improvement,
            subsequent_improvement,
        )
        baseline_yearly = revenue_ltv("yearly", baseline_pricing["yearly"], horizon_months)
        scenario_yearly = revenue_ltv(
            "yearly",
            yearly_scenario_pricing,
            horizon_months,
            first_improvement,
            subsequent_improvement,
        )
        comparisons = (
            ("Monthly subscribers", baseline_monthly, scenario_monthly),
            ("Yearly subscribers", baseline_yearly, scenario_yearly),
            (
                "Blended acquisition mix",
                baseline_monthly * (1 - yearly_mix / 100)
                + baseline_yearly * yearly_mix / 100,
                scenario_monthly * (1 - yearly_mix / 100)
                + scenario_yearly * yearly_mix / 100,
            ),
        )
        for subscriber_type, baseline, scenario_value in comparisons:
            difference = scenario_value - baseline
            percent_difference = difference / baseline * 100 if baseline else float("nan")
            rows.append(
                {
                    "horizon_years": horizon_years,
                    "subscriber_type": subscriber_type,
                    "baseline_ltv": baseline,
                    "scenario_ltv": scenario_value,
                    "dollar_difference": difference,
                    "percentage_difference": percent_difference,
                }
            )
    return pd.DataFrame(rows)
