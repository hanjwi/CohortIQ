from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
FIGURE_DIR = ROOT / "cohortiq_eda_figures"
START_MONTH = pd.Period("2017-07", freq="M")
END_MONTH = pd.Period("2026-12", freq="M")
MONTHS = pd.period_range(START_MONTH, END_MONTH, freq="M")


def money(value: float) -> str:
    return f"${value:,.0f}"


def percentage(value: float) -> str:
    return f"{value:.1%}"


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    acquisitions = pd.read_csv(
        ROOT / "user_acquisition.csv",
        parse_dates=["event_date"],
    )
    acquisition_summary = pd.read_csv(ROOT / "monthly_acquisition_summary.csv")
    retention = pd.read_csv(ROOT / "monthly_retention.csv")
    cohort_estimate = pd.read_csv(ROOT / "cohort_retention_estimate.csv")

    acquisitions["subscription_frequency"] = np.where(
        acquisitions["intro_length"].eq(12),
        "yearly",
        "monthly",
    )
    acquisitions["acquisition_month"] = (
        acquisitions["event_date"].dt.to_period("M").astype(str)
    )
    acquisition_summary["year"] = acquisition_summary["month"].str[:4].astype(int)
    acquisition_summary["period"] = pd.PeriodIndex(
        acquisition_summary["month"], freq="M"
    )
    retention["event_period"] = pd.PeriodIndex(
        retention["event_month"], freq="M"
    )
    cohort_estimate["acquisition_year"] = (
        cohort_estimate["acquisition_month"].str[:4].astype(int)
    )
    cohort_estimate["renewal_ordinal"] = cohort_estimate[
        "renewal_ordinal"
    ].astype(int)
    return acquisitions, acquisition_summary, retention, cohort_estimate


def create_revenue_estimate(
    acquisitions: pd.DataFrame,
    cohort_estimate: pd.DataFrame,
) -> pd.DataFrame:
    revenue = pd.DataFrame(
        {
            "month": [str(month) for month in MONTHS],
            "period": MONTHS,
            "monthly_intro_billings": 0.0,
            "yearly_intro_billings": 0.0,
            "monthly_renewal_billings": 0.0,
            "yearly_renewal_billings": 0.0,
            "monthly_intro_recognized": 0.0,
            "yearly_intro_recognized": 0.0,
            "monthly_renewal_recognized": 0.0,
            "yearly_renewal_recognized": 0.0,
        }
    ).set_index("period")

    acquisition_groups = (
        acquisitions.groupby(
            [
                "acquisition_month",
                "subscription_frequency",
                "intro_price",
                "intro_length",
            ],
            observed=True,
        )
        .size()
        .rename("acquired_count")
        .reset_index()
    )
    for row in acquisition_groups.itertuples(index=False):
        start = pd.Period(row.acquisition_month, freq="M")
        amount = float(row.acquired_count * row.intro_price)
        if row.subscription_frequency == "monthly":
            for offset in range(int(row.intro_length)):
                service_month = start + offset
                if service_month not in revenue.index:
                    continue
                revenue.loc[service_month, "monthly_intro_billings"] += amount
                revenue.loc[service_month, "monthly_intro_recognized"] += amount
        else:
            if start in revenue.index:
                revenue.loc[start, "yearly_intro_billings"] += amount
            monthly_recognition = amount / 12
            for offset in range(12):
                service_month = start + offset
                if service_month in revenue.index:
                    revenue.loc[
                        service_month, "yearly_intro_recognized"
                    ] += monthly_recognition

    for row in cohort_estimate.itertuples(index=False):
        event_month = pd.Period(row.event_month, freq="M")
        if event_month not in revenue.index:
            continue
        amount = float(row.estimated_retained_count * row.next_offer_price)
        if row.subscription_frequency == "monthly":
            revenue.loc[event_month, "monthly_renewal_billings"] += amount
            revenue.loc[event_month, "monthly_renewal_recognized"] += amount
        else:
            revenue.loc[event_month, "yearly_renewal_billings"] += amount
            monthly_recognition = amount / 12
            for offset in range(12):
                service_month = event_month + offset
                if service_month in revenue.index:
                    revenue.loc[
                        service_month, "yearly_renewal_recognized"
                    ] += monthly_recognition

    revenue["intro_billings"] = (
        revenue["monthly_intro_billings"] + revenue["yearly_intro_billings"]
    )
    revenue["renewal_billings"] = (
        revenue["monthly_renewal_billings"] + revenue["yearly_renewal_billings"]
    )
    revenue["total_billings"] = (
        revenue["intro_billings"] + revenue["renewal_billings"]
    )
    revenue["intro_recognized"] = (
        revenue["monthly_intro_recognized"] + revenue["yearly_intro_recognized"]
    )
    revenue["renewal_recognized"] = (
        revenue["monthly_renewal_recognized"]
        + revenue["yearly_renewal_recognized"]
    )
    revenue["total_recognized"] = (
        revenue["intro_recognized"] + revenue["renewal_recognized"]
    )
    revenue = revenue.reset_index()
    revenue["month"] = revenue["period"].astype(str)
    return revenue.drop(columns="period")


def build_cohort_diagonals(
    acquisitions: pd.DataFrame,
    retention: pd.DataFrame,
) -> pd.DataFrame:
    rate_lookup = retention.set_index(
        ["event_month", "subscription_frequency", "renewal_ordinal"]
    )["renewal_rate"]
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
        )
        .size()
        .rename("acquired_count")
        .reset_index()
    )
    records: list[dict[str, object]] = []
    for row in cohort_sizes.itertuples(index=False):
        acquisition_month = pd.Period(row.acquisition_month, freq="M")
        interval = int(row.next_offer_length)
        first_event = acquisition_month + int(row.intro_length)
        cumulative = 1.0
        ordinal = 1
        while first_event <= END_MONTH:
            key = (
                str(first_event),
                row.subscription_frequency,
                ordinal,
            )
            try:
                conditional_rate = float(rate_lookup.loc[key])
            except KeyError:
                break
            cumulative *= conditional_rate
            records.append(
                {
                    "acquisition_month": str(acquisition_month),
                    "acquisition_year": acquisition_month.year,
                    "subscription_frequency": row.subscription_frequency,
                    "intro_length": int(row.intro_length),
                    "next_offer_length": interval,
                    "next_offer_price": int(row.next_offer_price),
                    "acquired_count": int(row.acquired_count),
                    "renewal_ordinal": ordinal,
                    "event_month": str(first_event),
                    "conditional_renewal_rate": conditional_rate,
                    "estimated_cumulative_retention": cumulative,
                    "estimated_retained_count": int(row.acquired_count) * cumulative,
                }
            )
            first_event += interval
            ordinal += 1
    return pd.DataFrame(records)


def save_figures(
    acquisitions: pd.DataFrame,
    acquisition_summary: pd.DataFrame,
    retention: pd.DataFrame,
    cohort_diagonals: pd.DataFrame,
    revenue: pd.DataFrame,
) -> list[str]:
    FIGURE_DIR.mkdir(exist_ok=True)
    plt.rcParams.update(
        {
            "figure.dpi": 120,
            "savefig.dpi": 160,
            "font.size": 9,
            "axes.titlesize": 12,
            "axes.labelsize": 9,
        }
    )
    filenames: list[str] = []

    monthly = acquisition_summary.copy()
    monthly["date"] = monthly["period"].dt.to_timestamp()
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(
        monthly["date"],
        monthly["total_acquisitions"],
        color="#9ab6cf",
        linewidth=1.0,
        label="Monthly acquisitions",
    )
    ax.plot(
        monthly["date"],
        monthly["average_acquisition_volume"],
        color="#174a7e",
        linewidth=2.0,
        label="Trailing 3-month average",
    )
    for date, label in [
        ("2020-01-01", "Jan 2020: $4 intro"),
        ("2024-07-01", "Jul 2024: $14 next offer"),
        ("2026-02-01", "Feb 2026: 3-month intro"),
    ]:
        ax.axvline(pd.Timestamp(date), color="#d95f02", linestyle="--", alpha=0.65)
        ax.text(
            pd.Timestamp(date),
            ax.get_ylim()[1] * 0.95,
            label,
            rotation=90,
            va="top",
            ha="right",
            fontsize=8,
            color="#8c3b00",
        )
    ax.set(title="Acquisitions grew, reset after 2020, then recovered", ylabel="Customers")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    name = "acquisition_volume.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    annual = acquisition_summary.groupby("year")["total_acquisitions"].sum()
    yoy = annual.pct_change() * 100
    fig, ax = plt.subplots(figsize=(9, 4.5))
    bars = ax.bar(annual.index.astype(str), annual.values, color="#4c78a8")
    bars[0].set_color("#9aa5b1")
    ax.set_ylabel("Customers acquired")
    ax.set_title("Annual acquisition totals; 2017 is a partial year")
    ax.grid(axis="y", alpha=0.25)
    ax2 = ax.twinx()
    ax2.plot(
        annual.index.astype(str),
        yoy.values,
        color="#e45756",
        marker="o",
        linewidth=1.6,
        label="YoY growth",
    )
    ax2.set_ylabel("Year-over-year growth (%)", color="#a83434")
    ax2.axhline(0, color="#777777", linewidth=0.8)
    fig.tight_layout()
    name = "annual_acquisitions_yoy.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    mix = acquisition_summary.copy()
    mix["yearly_share"] = (
        mix["yearly_acquisitions"] / mix["total_acquisitions"]
    )
    yearly = mix.groupby("year")["yearly_acquisitions"].sum()
    total = mix.groupby("year")["total_acquisitions"].sum()
    monthly_count = total - yearly
    fig, ax = plt.subplots(figsize=(9, 4.5))
    years = total.index.astype(str)
    ax.bar(years, monthly_count.values, color="#4c78a8", label="Monthly")
    ax.bar(
        years,
        yearly.values,
        bottom=monthly_count.values,
        color="#f2a541",
        label="Yearly",
    )
    ax.set_ylabel("Acquisitions")
    ax.set_title("Yearly offers began in 2025 and reached the planned mix")
    ax.grid(axis="y", alpha=0.2)
    ax.legend(frameon=False)
    ax2 = ax.twinx()
    ax2.plot(
        years,
        (yearly / total * 100).values,
        color="#6a3d9a",
        marker="o",
        linewidth=1.8,
    )
    ax2.set_ylabel("Yearly share (%)", color="#6a3d9a")
    ax2.set_ylim(0, max(20, float((yearly / total * 100).max()) + 3))
    fig.tight_layout()
    name = "subscription_mix.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    monthly_retention = retention[
        retention["subscription_frequency"] == "monthly"
    ]
    ordinal_rates = monthly_retention.groupby("renewal_ordinal").apply(
        lambda group: group["renewed_count"].sum()
        / group["eligible_count"].sum(),
        include_groups=False,
    )
    ordinal_eligible = monthly_retention.groupby("renewal_ordinal")[
        "eligible_count"
    ].sum()
    fig, (rate_ax, eligible_ax) = plt.subplots(
        2, 1, figsize=(10, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]}
    )
    shown = ordinal_rates.loc[ordinal_rates.index <= 60]
    rate_ax.plot(shown.index, shown.values * 100, color="#174a7e", linewidth=2)
    rate_ax.axhline(50, color="#999999", linestyle=":", linewidth=1)
    rate_ax.axhline(70, color="#f28e2b", linestyle="--", linewidth=1, label="Target bands")
    rate_ax.axhline(90, color="#f28e2b", linestyle="--", linewidth=1)
    rate_ax.axhline(95, color="#f28e2b", linestyle="--", linewidth=1)
    rate_ax.axhline(97, color="#f28e2b", linestyle="--", linewidth=1)
    rate_ax.set_ylabel("Renewal rate (%)")
    rate_ax.set_title("Monthly renewal rates rise by ordinal; later ordinals have fewer eligible customers")
    rate_ax.set_ylim(40, 102)
    rate_ax.grid(alpha=0.22)
    rate_ax.legend(frameon=False, loc="lower right")
    eligible_ax.bar(
        ordinal_eligible.index[ordinal_eligible.index <= 60],
        ordinal_eligible.loc[ordinal_eligible.index <= 60],
        color="#9ab6cf",
        width=0.8,
    )
    eligible_ax.set(xlabel="Renewal ordinal", ylabel="Eligible")
    eligible_ax.grid(axis="y", alpha=0.22)
    fig.tight_layout()
    name = "monthly_retention_by_ordinal.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    first_renewal = retention[retention["renewal_ordinal"] == 1].copy()
    fig, ax = plt.subplots(figsize=(11, 4.5))
    colors = {"monthly": "#174a7e", "yearly": "#e07b39"}
    for frequency, group in first_renewal.groupby("subscription_frequency"):
        ax.plot(
            pd.PeriodIndex(group["event_month"], freq="M").to_timestamp(),
            group["renewal_rate"] * 100,
            marker="o",
            markersize=3,
            linewidth=1.5,
            label=f"{frequency.title()} ordinal 1",
            color=colors[frequency],
        )
    ax.axhline(50, color=colors["monthly"], linestyle=":", alpha=0.6)
    ax.axhline(60, color=colors["yearly"], linestyle=":", alpha=0.6)
    ax.set(
        title="First-renewal rates by event month (yearly history begins in 2026)",
        ylabel="Renewal rate (%)",
        ylim=(30, 75),
    )
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    name = "first_renewal_calendar_trend.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    event_volume = (
        retention.groupby(["event_period", "subscription_frequency"])[
            ["eligible_count", "renewed_count"]
        ]
        .sum()
        .reset_index()
    )
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for ax, frequency in zip(axes, ["monthly", "yearly"]):
        group = event_volume[event_volume["subscription_frequency"] == frequency]
        dates = group["event_period"].dt.to_timestamp()
        ax.plot(
            dates,
            group["eligible_count"],
            color="#4c78a8",
            linewidth=1.6,
            label="Eligible",
        )
        ax.plot(
            dates,
            group["renewed_count"],
            color="#59a14f",
            linewidth=1.6,
            label="Renewed",
        )
        ax.set_ylabel(frequency.title())
        ax.grid(axis="y", alpha=0.22)
        ax.legend(frameon=False, loc="upper left")
    axes[0].set_title("Eligible renewal opportunities and renewals by event month")
    axes[-1].xaxis.set_major_locator(mdates.YearLocator())
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.tight_layout()
    name = "renewal_volume_by_month.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    fig, (monthly_ax, yearly_ax) = plt.subplots(
        1, 2, figsize=(12, 4.8), gridspec_kw={"width_ratios": [3, 1]}
    )
    monthly_cohorts = cohort_diagonals[
        (cohort_diagonals["subscription_frequency"] == "monthly")
        & cohort_diagonals["acquisition_year"].between(2017, 2025)
        & cohort_diagonals["renewal_ordinal"].between(1, 12)
    ]
    for year, group in monthly_cohorts.groupby("acquisition_year"):
        by_ordinal = group.groupby("renewal_ordinal").apply(
            lambda part: part["estimated_retained_count"].sum()
            / part["acquired_count"].sum(),
            include_groups=False,
        )
        monthly_ax.plot(
            by_ordinal.index,
            by_ordinal.values * 100,
            marker="o",
            markersize=2.5,
            linewidth=1.4,
            label=str(year),
        )
    monthly_ax.set(
        title="Monthly cohorts (2017–2025)",
        xlabel="Renewal ordinal",
        ylabel="Estimated cumulative retention (%)",
        ylim=(0, 60),
    )
    monthly_ax.grid(alpha=0.22)
    monthly_ax.legend(title="Acquisition year", fontsize=7, ncol=2, frameon=False)

    yearly_cohorts = cohort_diagonals[
        cohort_diagonals["subscription_frequency"] == "yearly"
    ]
    yearly_summary = yearly_cohorts.groupby("renewal_ordinal").apply(
        lambda group: group["estimated_retained_count"].sum()
        / group["acquired_count"].sum(),
        include_groups=False,
    )
    if not yearly_summary.empty:
        yearly_ax.bar(
            yearly_summary.index.astype(str),
            yearly_summary.values * 100,
            color="#e07b39",
        )
    yearly_ax.set(
        title="Yearly cohorts",
        xlabel="Renewal ordinal",
        ylabel="Estimated cumulative retention (%)",
        ylim=(0, 75),
    )
    yearly_ax.text(
        0.5,
        0.96,
        "Only ordinal 1 is observable\nby the Dec 2026 cutoff",
        transform=yearly_ax.transAxes,
        ha="center",
        va="top",
        fontsize=8,
    )
    yearly_ax.grid(axis="y", alpha=0.22)
    fig.suptitle("Cohort retention is a modeled diagonal estimate, not observed cohort history")
    fig.tight_layout()
    name = "cohort_retention_curves.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    price_cases = [
        ("Monthly\n$9", 0.50 - 0.03 * np.log(9 / 12), "#4c78a8"),
        ("Monthly\n$12", 0.50, "#4c78a8"),
        ("Monthly\n$14", 0.50 - 0.03 * np.log(14 / 12), "#4c78a8"),
        ("Yearly\n$77", 0.60 - 0.03 * np.log((77 / 12) / 12), "#e07b39"),
        ("Yearly\n$100", 0.60 - 0.03 * np.log((100 / 12) / 12), "#e07b39"),
    ]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(
        [case[0] for case in price_cases],
        [case[1] * 100 for case in price_cases],
        color=[case[2] for case in price_cases],
    )
    for bar, (_, probability, _) in zip(bars, price_cases):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f"{probability:.2%}",
            ha="center",
            fontsize=8,
        )
    ax.set(
        title="Yearly prices use monthly equivalents in the modest price adjustment",
        ylabel="Ordinal-1 renewal probability (%)",
        ylim=(0, 70),
    )
    ax.grid(axis="y", alpha=0.22)
    fig.tight_layout()
    name = "price_sensitivity_scenarios.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(
        pd.PeriodIndex(revenue["month"], freq="M").to_timestamp(),
        revenue["total_billings"] / 1_000,
        color="#4c78a8",
        linewidth=1.7,
        label="Gross billings estimate",
    )
    ax.plot(
        pd.PeriodIndex(revenue["month"], freq="M").to_timestamp(),
        revenue["total_recognized"] / 1_000,
        color="#e45756",
        linewidth=1.7,
        label="Recognized revenue estimate",
    )
    ax.set(
        title="Estimated monthly billings and recognized revenue",
        ylabel="USD (thousands)",
    )
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    name = "revenue_estimate.png"
    fig.savefig(FIGURE_DIR / name, bbox_inches="tight")
    plt.close(fig)
    filenames.append(name)

    return filenames


def create_report(
    acquisitions: pd.DataFrame,
    acquisition_summary: pd.DataFrame,
    retention: pd.DataFrame,
    cohort_estimate: pd.DataFrame,
    cohort_diagonals: pd.DataFrame,
    revenue: pd.DataFrame,
    figure_filenames: list[str],
) -> tuple[str, str]:
    annual = acquisition_summary.groupby("year")["total_acquisitions"].sum()
    annual_yoy = annual.pct_change()
    annual_table = []
    for year, count in annual.items():
        growth = annual_yoy.loc[year]
        growth_label = "n/a (partial launch year)" if pd.isna(growth) else percentage(growth)
        annual_table.append(f"| {year} | {int(count):,} | {growth_label} |")

    yearly_count = int((acquisitions["subscription_frequency"] == "yearly").sum())
    monthly_count = len(acquisitions) - yearly_count
    yearly_share = yearly_count / len(acquisitions)
    mix_2025 = int(
        acquisitions.loc[
            acquisitions["event_date"].dt.year.eq(2025)
            & acquisitions["subscription_frequency"].eq("yearly")
        ].shape[0]
    ) / int(acquisitions["event_date"].dt.year.eq(2025).sum())
    mix_2026 = int(
        acquisitions.loc[
            acquisitions["event_date"].dt.year.eq(2026)
            & acquisitions["subscription_frequency"].eq("yearly")
        ].shape[0]
    ) / int(acquisitions["event_date"].dt.year.eq(2026).sum())

    annual_means = acquisition_summary.groupby("year")["total_acquisitions"].mean()
    monthly_values = acquisition_summary.set_index("month")["total_acquisitions"]
    event_changes = []
    for before, after, label in [
        ("2019-12", "2020-01", "January 2020 pricing change"),
        ("2020-12", "2021-01", "January 2021 intro price reset"),
        ("2024-06", "2024-07", "July 2024 offer change"),
        ("2026-01", "2026-02", "February 2026 intro-length change"),
    ]:
        before_value = int(monthly_values.loc[before])
        after_value = int(monthly_values.loc[after])
        change = after_value / before_value - 1
        event_changes.append(
            f"| {label} | {before} ({before_value:,}) | {after} ({after_value:,}) | {change:+.1%} |"
        )

    pricing_counts = (
        acquisitions.groupby(
            [
                "subscription_frequency",
                "intro_price",
                "intro_length",
                "next_offer_price",
                "next_offer_length",
            ]
        )
        .size()
        .reset_index(name="customers")
    )
    pricing_table = [
        f"| {row.subscription_frequency} | ${row.intro_price} | {row.intro_length} | ${row.next_offer_price} | {row.next_offer_length} | {row.customers:,} |"
        for row in pricing_counts.itertuples(index=False)
    ]

    opportunity_totals = retention.groupby("subscription_frequency").agg(
        eligible=("eligible_count", "sum"),
        renewed=("renewed_count", "sum"),
        churned=("churned_count", "sum"),
    )
    ordinal_stats = (
        retention.groupby(["subscription_frequency", "renewal_ordinal"])
        .agg(
            eligible=("eligible_count", "sum"),
            renewed=("renewed_count", "sum"),
            churned=("churned_count", "sum"),
        )
        .reset_index()
    )
    ordinal_stats["renewal_rate"] = (
        ordinal_stats["renewed"] / ordinal_stats["eligible"]
    )
    ordinal_stats["churn_rate"] = (
        ordinal_stats["churned"] / ordinal_stats["eligible"]
    )
    ordinal_focus = ordinal_stats[
        ordinal_stats["renewal_ordinal"].isin([1, 2, 3, 5, 6, 10, 12, 24, 25, 36, 60])
    ]
    ordinal_table = [
        f"| {row.subscription_frequency} | {row.renewal_ordinal} | {row.eligible:,} | {row.renewed:,} | {row.churned:,} | {row.renewal_rate:.2%} | {row.churn_rate:.2%} |"
        for row in ordinal_focus.itertuples(index=False)
    ]
    monthly_rates = ordinal_stats[
        ordinal_stats["subscription_frequency"] == "monthly"
    ].set_index("renewal_ordinal")["renewal_rate"]
    monthly_band_values = {
        "1": monthly_rates.loc[[1]].iloc[0],
        "2–5": (
            retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].between(2, 5),
                "renewal_rate",
            ]
            * retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].between(2, 5),
                "eligible_count",
            ]
        ).sum()
        / retention.loc[
            (retention["subscription_frequency"] == "monthly")
            & retention["renewal_ordinal"].between(2, 5),
            "eligible_count",
        ].sum(),
        "6–10": (
            retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].between(6, 10),
                "renewed_count",
            ].sum()
            / retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].between(6, 10),
                "eligible_count",
            ].sum()
        ),
        "11–24": (
            retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].between(11, 24),
                "renewed_count",
            ].sum()
            / retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].between(11, 24),
                "eligible_count",
            ].sum()
        ),
        "25+": (
            retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].ge(25),
                "renewed_count",
            ].sum()
            / retention.loc[
                (retention["subscription_frequency"] == "monthly")
                & retention["renewal_ordinal"].ge(25),
                "eligible_count",
            ].sum()
        ),
    }

    first_renewal = retention[retention["renewal_ordinal"] == 1].copy()
    first_renewal["event_year"] = first_renewal["event_month"].str[:4].astype(int)
    calendar_first = (
        first_renewal.groupby(["subscription_frequency", "event_year"])
        .agg(eligible=("eligible_count", "sum"), renewed=("renewed_count", "sum"))
        .reset_index()
    )
    calendar_first["rate"] = calendar_first["renewed"] / calendar_first["eligible"]
    calendar_rows = [
        f"| {row.event_year} | {row.subscription_frequency} | {row.eligible:,} | {row.renewed:,} | {row.rate:.2%} |"
        for row in calendar_first.itertuples(index=False)
    ]

    monthly_opportunities = opportunity_totals.loc["monthly"]
    yearly_opportunities = opportunity_totals.loc["yearly"]
    monthly_overall_rate = monthly_opportunities["renewed"] / monthly_opportunities["eligible"]
    yearly_overall_rate = yearly_opportunities["renewed"] / yearly_opportunities["eligible"]
    yearly_ordinal_2 = bool(
        ((retention["subscription_frequency"] == "yearly") & (retention["renewal_ordinal"] >= 2)).any()
    )

    cohort_year_stats = (
        cohort_diagonals[
            cohort_diagonals["acquisition_year"].between(2017, 2025)
            & cohort_diagonals["renewal_ordinal"].isin([1, 3, 6, 12])
        ]
        .groupby(["subscription_frequency", "acquisition_year", "renewal_ordinal"])
        .apply(
            lambda group: group["estimated_retained_count"].sum()
            / group["acquired_count"].sum(),
            include_groups=False,
        )
        .rename("cumulative_rate")
        .reset_index()
    )
    cohort_year_rows = [
        f"| {row.subscription_frequency} | {row.acquisition_year} | {row.renewal_ordinal} | {row.cumulative_rate:.2%} |"
        for row in cohort_year_stats.itertuples(index=False)
    ]
    example_cohort = cohort_diagonals[
        (cohort_diagonals["acquisition_month"] == "2025-11")
        & (cohort_diagonals["subscription_frequency"] == "monthly")
        & cohort_diagonals["renewal_ordinal"].isin([1, 2, 3, 6, 12])
    ]
    example_cohort_rows = [
        f"| {row.renewal_ordinal} | {row.event_month} | {row.conditional_renewal_rate:.2%} | {row.estimated_cumulative_retention:.2%} |"
        for row in example_cohort.itertuples(index=False)
    ]

    monthly_p1_12 = 0.50 - 0.03 * np.log(12 / 12)
    monthly_p1_9 = 0.50 - 0.03 * np.log(9 / 12)
    monthly_p1_14 = 0.50 - 0.03 * np.log(14 / 12)
    yearly_p1_77 = 0.60 - 0.03 * np.log((77 / 12) / 12)
    yearly_p1_100 = 0.60 - 0.03 * np.log((100 / 12) / 12)
    price_scenarios = [
        ("Monthly ordinal 1", "$9", monthly_p1_9),
        ("Monthly ordinal 1", "$12", monthly_p1_12),
        ("Monthly ordinal 1", "$14", monthly_p1_14),
        ("Yearly ordinal 1", "$77", yearly_p1_77),
        ("Yearly ordinal 1", "$100", yearly_p1_100),
    ]

    revenue_columns = [
        "monthly_intro_billings",
        "yearly_intro_billings",
        "monthly_renewal_billings",
        "yearly_renewal_billings",
        "monthly_intro_recognized",
        "yearly_intro_recognized",
        "monthly_renewal_recognized",
        "yearly_renewal_recognized",
        "intro_billings",
        "renewal_billings",
        "total_billings",
        "intro_recognized",
        "renewal_recognized",
        "total_recognized",
    ]
    revenue_totals = revenue[revenue_columns].sum()
    previous_yearly_renewal_billings = 73_689.0
    previous_yearly_recognized_revenue = 225_028.42
    yearly_recognized_revenue = (
        revenue_totals["yearly_intro_recognized"]
        + revenue_totals["yearly_renewal_recognized"]
    )
    revenue_rows = [
        f"| Monthly introductory billings | {money(revenue_totals['monthly_intro_billings'])} |",
        f"| Yearly introductory billings | {money(revenue_totals['yearly_intro_billings'])} |",
        f"| Monthly renewal billings (estimated) | {money(revenue_totals['monthly_renewal_billings'])} |",
        f"| Yearly renewal billings (estimated) | {money(revenue_totals['yearly_renewal_billings'])} |",
        f"| **Total billings estimate** | **{money(revenue_totals['total_billings'])}** |",
    ]
    recognized_rows = [
        f"| Monthly recognized revenue | {money(revenue_totals['monthly_intro_recognized'] + revenue_totals['monthly_renewal_recognized'])} |",
        f"| Yearly recognized revenue | {money(revenue_totals['yearly_intro_recognized'] + revenue_totals['yearly_renewal_recognized'])} |",
        f"| **Total recognized revenue through Dec 2026** | **{money(revenue_totals['total_recognized'])}** |",
    ]
    top_revenue_months = revenue.nlargest(5, "total_billings")
    revenue_month_rows = [
        f"| {row.month} | {money(row.total_billings)} | {money(row.total_recognized)} |"
        for row in top_revenue_months.itertuples(index=False)
    ]

    low_denominator = retention[retention["eligible_count"] < 10]
    extreme_low = low_denominator[
        low_denominator["renewal_rate"].isin([0.0, 1.0])
    ]
    figure_markdown = "\n\n".join(
        f"![{name.replace('_', ' ').replace('.png', '').title()}](./cohortiq_eda_figures/{name})"
        for name in figure_filenames
    )

    executive_summary = f"""# CohortIQ EDA — Executive Summary

## What matters

- **Acquisition scale and direction:** {len(acquisitions):,} synthetic customers were acquired from July 2017 through December 2026. Monthly volume rose to {int(monthly_values.loc['2019-12']):,} in December 2019, fell {abs(monthly_values.loc['2020-01'] / monthly_values.loc['2019-12'] - 1):.1%} in January 2020, then declined gradually before recovering after mid-2024.
- **Subscription mix:** {yearly_count:,} customers ({yearly_share:.1%}) are yearly subscribers overall; the mix is concentrated in 2025–2026. The observed yearly share is {mix_2025:.1%} in 2025 and {mix_2026:.1%} in 2026, close to the stated 15% then 10% targets.
- **Renewal behavior matches the simulation targets:** monthly opportunity-weighted rates are {monthly_band_values['1']:.1%} at ordinal 1, {monthly_band_values['2–5']:.1%} at ordinals 2–5, {monthly_band_values['6–10']:.1%} at 6–10, {monthly_band_values['11–24']:.1%} at 11–24, and {monthly_band_values['25+']:.1%} at 25+. Yearly ordinal 1 is {yearly_overall_rate:.1%}, near the 60% baseline after price adjustment.
- **Coverage limits the yearly story:** the approved event horizon ends in December 2026. Yearly ordinal 2+ begins in 2027, so the 90% subsequent-yearly target cannot yet be assessed from this retention file.
- **Revenue is an estimate, not accounting actuals:** the in-horizon gross billings estimate is {money(revenue_totals['total_billings'])}; estimated recognized revenue through December 2026 is {money(revenue_totals['total_recognized'])}. Annual billings are modeled as upfront and annual recognized revenue is spread over 12 service months.

## Decisions before modeling

1. Extend renewal event coverage past 2026 to observe yearly ordinal 2+ and longer yearly curves.
2. Preserve price, acquisition cohort, intro length, and billing frequency in future retention outputs; current event-month rates pool price groups.
3. Treat the current cohort curves and revenue as modeled estimates, not customer-level observations or audited financials.
4. Add low-denominator handling and longer follow-up before making LTV decisions. {len(low_denominator):,} event cells have fewer than 10 eligible opportunities; {len(extreme_low):,} of these realize 0% or 100% rates.

See [the detailed report](./cohortiq_eda_report.md) and [monthly revenue estimates](./revenue_estimate_by_month.csv).
"""

    report = f"""# CohortIQ — Exploratory Data Analysis

**Scope:** Synthetic acquisition and renewal data, July 2017–December 2026. Yearly retention reflects the revised 60% first-renewal baseline; monthly retention rows and acquisition records were preserved.

## Executive readout

The generated data broadly reflects the intended business story: rapid early growth, a sharp January 2020 acquisition drop, a slower decline, and a later recovery. Monthly renewal rates track the configured ordinal curve closely; yearly ordinal-1 renewal is {yearly_overall_rate:.1%}, compared with an approximately {yearly_p1_77:.1%} adjusted probability for the $77 annual offer. The most material limitations are short yearly renewal follow-up, pooled event-month price effects, small denominators at late ordinals, and modeled rather than observed cohort outcomes.

## 1. Scope, data definitions, and integrity

- Acquisition: {len(acquisitions):,} unique acquisition records; dates {acquisitions['event_date'].min().date()} through {acquisitions['event_date'].max().date()}.
- Subscription mix: {monthly_count:,} monthly and {yearly_count:,} yearly customers.
- Acquisition summary: {len(acquisition_summary)} monthly rows; monthly total equals monthly plus yearly acquisitions.
- Retention: {len(retention):,} event-month/frequency/ordinal rows, covering {retention['event_month'].min()} through {retention['event_month'].max()}.
- Cohort file: {len(cohort_estimate):,} rows of explicitly modeled diagonal estimates; these are not observed customer-level cohort results.
- Reviewed source definitions and validation reports: [acquisition dictionary](./data_dictionary.md), [acquisition validation](./validation_report.md), [retention dictionary](./monthly_retention_data_dictionary.md), [retention validation](./monthly_retention_validation_report.md).

The primary retention table records simulated opportunities by event month, frequency, and ordinal. A customer who churns is excluded from subsequent opportunities. Rates are count-derived. The cohort view multiplies pooled event-month rates along each cohort's scheduled diagonal.

## 2. Acquisition performance

### Volume and year-over-year movement

Annual totals below include partial 2017 (July–December); 2017's growth comparison is therefore unavailable and 2018 growth is not directly comparable to a full prior year.

| Calendar year | Acquisitions | YoY growth |
|---:|---:|---:|
{chr(10).join(annual_table)}

Annual average monthly acquisitions were {annual_means.loc[2019]:,.0f} in 2019, {annual_means.loc[2020]:,.0f} in 2020, {annual_means.loc[2024]:,.0f} in 2024, {annual_means.loc[2025]:,.0f} in 2025, and {annual_means.loc[2026]:,.0f} in 2026.

| Business event | Prior month | Event month | MoM change |
|---|---:|---:|---:|
{chr(10).join(event_changes)}

The January 2020 step-down follows the brief's intended >30% decline. The annual totals then contract through 2024, consistent with the modeled ~2% annual decline despite monthly noise. July 2024's one-month comparison is noisy and should not be read as the 5% annual trend itself. By 2025–2026, annual totals rise; February 2026 is {monthly_values.loc['2026-02'] / monthly_values.loc['2026-01'] - 1:+.1%} versus January, not exactly the modeled 10% one-time lift, which is plausible under the generator's monthly variation.

### Subscription mix and pricing

| Frequency | Intro price | Intro months | Next-offer price | Next billing months | Customers |
|---|---:|---:|---:|---:|---:|
{chr(10).join(pricing_table)}

The yearly mix was {mix_2025:.1%} of 2025 acquisitions and {mix_2026:.1%} of 2026 acquisitions, close to the target periods. Across the full dataset, yearly subscribers are only {yearly_share:.1%} because yearly offers were introduced in 2025.

The acquisition pricing transitions are represented in the rows: monthly next-offer prices move from $9 to $12 in 2020 and $14 in July 2024; yearly next offers are $77 in 2025–January 2026 and $100 from February 2026. The intro duration changes are also present (6, 2, 1, and 3 months for monthly terms across their respective periods). The data contains no customers on other offer terms.

**Assessment:** Directionally the volume series matches the intended assumptions. The early-growth anchors yield a steep multi-year ramp, the 2020 price change produces the specified immediate drop, and the 2024–2026 recovery is visible but obscured at monthly scale by random fluctuation.

## 3. Renewal and churn

### Renewal ordinal performance

| Frequency | Ordinal | Eligible | Renewed | Churned | Renewal rate | Churn rate |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(ordinal_table)}

The opportunity-weighted monthly rates by target band are:

| Monthly ordinal band | Simulated renewal rate | Target |
|---|---:|---:|
| 1 | {monthly_band_values['1']:.2%} | ~50% |
| 2–5 | {monthly_band_values['2–5']:.2%} | ~70% |
| 6–10 | {monthly_band_values['6–10']:.2%} | ~90% |
| 11–24 | {monthly_band_values['11–24']:.2%} | gradual 90% to 95% |
| 25+ | {monthly_band_values['25+']:.2%} | ~97% |

| Yearly metric | Eligible | Renewed | Churned | Rate |
|---|---:|---:|---:|---:|
| Ordinal 1 | {int(yearly_opportunities['eligible']):,} | {int(yearly_opportunities['renewed']):,} | {int(yearly_opportunities['churned']):,} | {yearly_overall_rate:.2%} |

Yearly ordinal 2+ is configured at 90% but is not present in the event table because its first scheduled event is in 2027, beyond the approved cutoff. Monthly totals across all ordinals represent repeated opportunities, not unique customers; the all-ordinal overall rate is not a single-customer retention metric.

### Calendar-time patterns

| Event year | Frequency | Eligible at ordinal 1 | Renewed | Ordinal-1 rate |
|---:|---|---:|---:|---:|
{chr(10).join(calendar_rows)}

Monthly first-renewal rates edge down from about 51% in 2018–2019 to around 49% in 2024–2026. This is consistent with the modeled price effect and the higher next-offer prices in later acquisition cohorts, but is not evidence that price caused the change: calendar time, offer mix, and other synthetic settings move together. The yearly series has only 2026 ordinal-1 renewals.

The monthly event table records {int(monthly_opportunities['eligible']):,} renewal opportunities, of which {int(monthly_opportunities['renewed']):,} renewed and {int(monthly_opportunities['churned']):,} churned. These counts repeat customers across ordinals and must not be interpreted as unique customers or independent observations.

## 4. Acquisition-cohort retention

The following values are diagonal estimates. For each acquisition month/terms group, the schedule starts at acquisition month plus intro length, then advances by the billing interval. The event-month conditional rates on that path are multiplied to estimate cumulative retention. Rates are pooled across acquisition cohorts within event month/frequency/ordinal; therefore these curves are not direct observed cohort outcomes.

| Frequency | Acquisition year | Ordinal | Estimated cumulative retention |
|---|---:|---:|---:|
{chr(10).join(cohort_year_rows)}

Monthly acquisition-year curves are compared only through the common first 12 ordinals for 2017–2025 cohorts. 2026 cohorts are right-censored at the December 2026 event cutoff, so they are excluded from this like-for-like comparison. Yearly cohorts have only ordinal 1 in the data; no yearly multi-renewal curve can be assessed. Intro lengths shift the diagonal: a one-month monthly intro starts one month after acquisition, a two-month intro two months after, a three-month intro three months after, and a yearly intro twelve months after. Subsequent yearly events advance 12 months at a time.

For a concrete example, the November 2025 monthly cohort contains 1,058 customers, has a one-month intro, and first renews in December 2025. Its estimated diagonal is:

| Ordinal | Scheduled event month | Pooled conditional rate used | Estimated cumulative retention |
|---:|---|---:|---:|
{chr(10).join(example_cohort_rows)}

Differences between acquisition-year curves should be interpreted cautiously. Each curve uses a different set of event months and price/term compositions, and the event rates are pooled. The source does not contain customer-level histories linking a particular customer's renewal result to their acquisition cohort.

## 5. Price relationship and elasticity

The retention generator applies a stipulated adjustment, not an empirically estimated elasticity:

`p_adjusted = clip(p_base - 0.03 × ln(equivalent_monthly_price / $12), 0.02, 0.995)`

Monthly prices are used as-is; yearly next-offer prices are divided by 12 before comparison. The reference is $12 per month for both frequencies, so $77/year is $6.42/month and $100/year is $8.33/month. Example ordinal-1 probabilities:

| Scenario | Price | Adjusted probability |
|---|---:|---:|
{chr(10).join(f'| {label} | {price} | {prob:.2%} |' for label, price, prob in price_scenarios)}

Thus, monthly $9 to $14 changes the modeled ordinal-1 probability by about {(monthly_p1_14 - monthly_p1_9) * 100:.2f} percentage points; yearly $77 to $100 changes it by about {(yearly_p1_100 - yearly_p1_77) * 100:.2f} points after converting both prices to monthly equivalents. This is modest by design.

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
{chr(10).join(revenue_rows)}

| Revenue recognition | Estimate |
|---|---:|
{chr(10).join(recognized_rows)}

Compared with the previous Task 3 estimate, corrected yearly renewal billings are {money(revenue_totals['yearly_renewal_billings'])}, up {money(revenue_totals['yearly_renewal_billings'] - previous_yearly_renewal_billings)} from {money(previous_yearly_renewal_billings)}. Yearly recognized revenue, including introductory and renewal revenue, is {money(yearly_recognized_revenue)}, up {money(yearly_recognized_revenue - previous_yearly_recognized_revenue)} from {money(previous_yearly_recognized_revenue)}. Monthly revenue components are unchanged.

The recognized-revenue total is lower than billed cash because yearly subscription amounts are spread over service months; annual payments near the end of 2026 have service extending beyond the reporting cutoff. Introductory monthly billings and renewal billings are separated in [the monthly revenue estimate](./revenue_estimate_by_month.csv).

| Highest-billings months | Gross billings estimate | Recognized revenue estimate |
|---|---:|---:|
{chr(10).join(revenue_month_rows)}

The revenue chart compares billed cash with service-period recognition. Annual upfront billing can create a visible gap and spikes, while straight-line recognition is smoother.

## 7. Data quality and modeling concerns

1. **Synthetic output is not observed business performance.** Validation proves consistency with generation rules, not external realism or accuracy.
2. **Yearly follow-up is incomplete.** Only yearly ordinal 1 is observed by the chosen event cutoff; the 90% second-renewal assumption is untested.
3. **Event-month aggregation loses price and cohort detail.** Renewal rates cannot be directly compared by price or treated as exact cohort rates.
4. **Cohort diagonals are modeled estimates.** Pooled event-month rates are multiplied along each terms-aware diagonal; no customer-level path exists.
5. **Late ordinals have small denominators.** {len(low_denominator):,} event cells have fewer than 10 eligible opportunities; {len(extreme_low):,} of these have 0% or 100% observed simulated rates. These are binomial outcomes, not smoothed underlying probabilities.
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

{figure_markdown}
"""

    (ROOT / "cohortiq_eda_executive_summary.md").write_text(
        executive_summary, encoding="utf-8"
    )
    (ROOT / "cohortiq_eda_report.md").write_text(report, encoding="utf-8")
    return executive_summary, report


def main() -> None:
    acquisitions, acquisition_summary, retention, cohort_estimate = load_inputs()
    revenue = create_revenue_estimate(acquisitions, cohort_estimate)
    revenue.to_csv(ROOT / "revenue_estimate_by_month.csv", index=False, float_format="%.2f")
    cohort_diagonals = build_cohort_diagonals(acquisitions, retention)
    figure_filenames = save_figures(
        acquisitions,
        acquisition_summary,
        retention,
        cohort_diagonals,
        revenue,
    )
    create_report(
        acquisitions,
        acquisition_summary,
        retention,
        cohort_estimate,
        cohort_diagonals,
        revenue,
        figure_filenames,
    )
    print(f"Acquisitions: {len(acquisitions):,}")
    print(f"Retention event rows: {len(retention):,}")
    print(f"Revenue months: {len(revenue):,}")
    print(f"Charts: {len(figure_filenames)}")
    print(
        f"Estimated billings: ${revenue['total_billings'].sum():,.2f}; "
        f"recognized revenue: ${revenue['total_recognized'].sum():,.2f}"
    )


if __name__ == "__main__":
    main()
