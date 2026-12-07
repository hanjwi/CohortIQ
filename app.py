from __future__ import annotations

from html import escape
from math import ceil, floor, log10
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from matplotlib.ticker import FuncFormatter

from cohortiq_forecast import (
    ForecastData,
    ScenarioInputs,
    annual_revenue_trend,
    classify_frequency,
    cohort_1y_revenue_ltv,
    default_monthly_acquisitions,
    forecast_2027,
    forecast_cohort_1y_revenue_ltv,
    latest_historical_pricing,
    load_data,
    ltv_comparison,
    resolve_pricing_inputs,
)


ROOT = Path(__file__).resolve().parent
COHORT_KEYS = [
    "acquisition_month",
    "subscription_frequency",
    "intro_length",
    "next_offer_length",
    "next_offer_price",
    "acquired_count",
]
MONTH_LABELS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
INPUT_KEYS = (
    [f"acquisition_goal_{month}" for month in range(1, 13)]
    + [
        "monthly_intro_price",
        "monthly_intro_length",
        "monthly_renewal_price",
        "monthly_renewal_length",
        "yearly_intro_price",
        "yearly_intro_length",
        "yearly_renewal_price",
        "yearly_renewal_length",
        "yearly_mix_percent",
        "first_renewal_improvement",
        "subsequent_renewal_improvement",
    ]
)


def opening_active_subscribers_by_frequency(
    data: ForecastData,
) -> dict[str, float]:
    acquisitions = data.acquisitions.copy()
    acquisitions["event_date"] = pd.to_datetime(
        acquisitions["event_date"], errors="raise"
    )
    if "subscription_frequency" not in acquisitions:
        acquisitions["subscription_frequency"] = classify_frequency(acquisitions)
    acquisitions["acquisition_month"] = (
        acquisitions["event_date"].dt.to_period("M").astype(str)
    )
    cohort_sizes = (
        acquisitions.groupby(
            COHORT_KEYS[:-1],
            observed=True,
            sort=True,
        )
        .size()
        .rename("acquired_count")
        .reset_index()
    )
    latest_indices = data.cohort_estimates.groupby(
        COHORT_KEYS,
        observed=True,
        sort=False,
    )["renewal_ordinal"].idxmax()
    latest_estimates = data.cohort_estimates.loc[latest_indices]
    active_cohorts = cohort_sizes.merge(
        latest_estimates[COHORT_KEYS + ["estimated_retained_count"]],
        on=COHORT_KEYS,
        how="left",
        validate="one_to_one",
    )
    active_cohorts["active_subscribers"] = active_cohorts[
        "estimated_retained_count"
    ].fillna(active_cohorts["acquired_count"])
    return active_cohorts.groupby("subscription_frequency")[
        "active_subscribers"
    ].sum().to_dict()


def format_revenue(value: float) -> str:
    magnitude = abs(value)
    if magnitude >= 999_500:
        scale, suffix = 1_000_000, "M"
    elif magnitude >= 999.5:
        scale, suffix = 1_000, "K"
    else:
        scale, suffix = 1, ""
    scaled_value = value / scale
    decimal_places = (
        max(0, 2 - floor(log10(abs(scaled_value)))) if scaled_value else 0
    )
    return f"${scaled_value:,.{decimal_places}f}{suffix}"


def render_kpi(
    column: DeltaGenerator,
    label: str,
    value: str,
    *,
    secondary: bool = False,
    help_text: str | None = None,
) -> None:
    variant = (
        "cohortiq-kpi cohortiq-kpi-secondary"
        if secondary
        else "cohortiq-kpi"
    )
    title = f' title="{escape(help_text)}"' if help_text else ""
    aria_label = escape(f"{label}: {value}")
    column.markdown(
        f'<div class="{variant}" role="group" aria-label="{aria_label}"{title}>'
        f'<div class="cohortiq-kpi-label">{escape(label)}</div>'
        f'<div class="cohortiq-kpi-value">{escape(value)}</div>'
        "</div>",
        unsafe_allow_html=True,
    )


def reset_inputs_to_defaults() -> None:
    for key in INPUT_KEYS:
        st.session_state[key] = 10.0 if key == "yearly_mix_percent" else None


st.set_page_config(
    page_title="CohortIQ | 2027 Scenario Planner",
    layout="wide",
)
st.markdown(
    """
    <style>
    .stApp { background-color: #f5f7fb; }
    .cohortiq-kpi {
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 10px;
        padding: 14px 16px;
        box-shadow: 0 1px 2px rgba(16, 24, 40, 0.05);
    }
    .cohortiq-kpi-secondary {
        background: #f8fafc;
        border-color: #e8edf3;
    }
    .cohortiq-kpi-label {
        min-height: 2.4em;
        color: #475569;
        font-size: 0.84rem;
        line-height: 1.2;
        overflow-wrap: anywhere;
    }
    .cohortiq-kpi-value {
        color: #101828;
        font-size: 1.65rem;
        line-height: 1.15;
        white-space: nowrap;
    }
    .cohortiq-kpi-secondary .cohortiq-kpi-value {
        color: #475569;
        font-size: 1.4rem;
    }
    .cohortiq-disclaimer {
        margin: 0 0 1rem;
        padding: 0.55rem 0.75rem;
        border-left: 3px solid #cbd5e1;
        border-radius: 0 6px 6px 0;
        background: #f8fafc;
        color: #475569;
        font-size: 0.86rem;
        line-height: 1.45;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner="Loading CohortIQ datasets...")
def get_data() -> ForecastData:
    return load_data(ROOT)


data = get_data()
historical_pricing = latest_historical_pricing(data)
default_goal = default_monthly_acquisitions(data.acquisition_summary)
opening_active_by_frequency = opening_active_subscribers_by_frequency(data)
total_active_subscribers = sum(opening_active_by_frequency.values())

st.markdown(
    '<div class="cohortiq-disclaimer">Disclaimer: This application uses synthetic '
    "data generated with AI for demonstration and portfolio purposes. The "
    "subscription reading-material business is entirely fictional and was created "
    "on my son's birthday.</div>",
    unsafe_allow_html=True,
)
st.title("CohortIQ")
st.subheader("2027 Business Scenario Planner")
st.caption(
    "Explore how acquisition, subscription pricing, and retention assumptions "
    "could affect 2027 billings and revenue LTV."
)

with st.sidebar:
    st.header("Business assumptions")
    st.button(
        "Reset all inputs to defaults",
        width="stretch",
        on_click=reset_inputs_to_defaults,
    )

    st.markdown("### Monthly acquisition goals")
    st.caption(
        f"Enter a whole number for each month. Leave a month blank to use "
        f"December 2026's actual volume of {default_goal:,}; zero remains zero."
    )
    goals: list[int | float | None] = []
    with st.expander("2027 monthly targets", expanded=True):
        for row_start in range(0, 12, 2):
            left, right = st.columns(2)
            for offset, column in enumerate((left, right)):
                month_index = row_start + offset
                with column:
                    goals.append(
                        st.number_input(
                            MONTH_LABELS[month_index],
                            min_value=0,
                            step=1,
                            value=None,
                            placeholder=f"Default {default_goal:,}",
                            key=f"acquisition_goal_{month_index + 1}",
                        )
                    )

    st.markdown("### Subscription pricing assumptions")
    st.caption("Blank pricing fields use the latest historical offer for that frequency.")

    with st.expander("Monthly offer", expanded=True):
        monthly_intro_price = st.number_input(
            "Intro price (USD per month)",
            min_value=0.0,
            step=1.0,
            value=None,
            placeholder=f"${historical_pricing['monthly'].intro_price:,.2f}",
            key="monthly_intro_price",
        )
        monthly_intro_length = st.number_input(
            "Intro length (months)",
            min_value=1,
            step=1,
            value=None,
            placeholder=str(historical_pricing["monthly"].intro_length_months),
            key="monthly_intro_length",
        )
        monthly_renewal_price = st.number_input(
            "Renewal price (USD per month)",
            min_value=0.0,
            step=1.0,
            value=None,
            placeholder=f"${historical_pricing['monthly'].renewal_price:,.2f}",
            key="monthly_renewal_price",
        )
        monthly_renewal_length = st.number_input(
            "Renewal billing interval (months)",
            min_value=1,
            step=1,
            value=None,
            placeholder=str(historical_pricing["monthly"].renewal_length_months),
            key="monthly_renewal_length",
        )

    with st.expander("Yearly offer and acquisition mix", expanded=True):
        yearly_intro_price = st.number_input(
            "Intro price (USD, billed upfront)",
            min_value=0.0,
            step=1.0,
            value=None,
            placeholder=f"${historical_pricing['yearly'].intro_price:,.2f}",
            key="yearly_intro_price",
        )
        yearly_intro_length = st.number_input(
            "Intro length (months)",
            min_value=1,
            step=1,
            value=None,
            placeholder=str(historical_pricing["yearly"].intro_length_months),
            key="yearly_intro_length",
        )
        yearly_renewal_price = st.number_input(
            "Renewal price (USD, billed per interval)",
            min_value=0.0,
            step=1.0,
            value=None,
            placeholder=f"${historical_pricing['yearly'].renewal_price:,.2f}",
            key="yearly_renewal_price",
        )
        yearly_renewal_length = st.number_input(
            "Renewal billing interval (months)",
            min_value=1,
            step=1,
            value=None,
            placeholder=str(historical_pricing["yearly"].renewal_length_months),
            key="yearly_renewal_length",
        )
        yearly_mix = st.number_input(
            "Yearly subscribers (% of total acquisitions)",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            value=10.0,
            key="yearly_mix_percent",
        )
        st.caption(
            "The yearly share is applied to each month's total acquisition goal; "
            "monthly subscribers receive the remainder."
        )

    st.markdown("### Retention improvement assumptions")
    first_improvement_input = st.number_input(
        "First renewal improvement (%)",
        min_value=0.0,
        max_value=100.0,
        step=1.0,
        value=None,
        placeholder="Default 0%",
        key="first_renewal_improvement",
    )
    subsequent_improvement_input = st.number_input(
        "Ordinal 2+ improvement (%)",
        min_value=0.0,
        max_value=100.0,
        step=1.0,
        value=None,
        placeholder="Default 0%",
        key="subsequent_renewal_improvement",
    )
    st.info(
        "Retention improvements are modeled as reductions in customer churn, "
        "rather than simply adding percentage points to renewal rates.\n\n"
        "For the first renewal, the improvement is applied proportionally to "
        "the existing renewal rate.\n\n"
        "For subsequent renewals, the improvement reduces the percentage of "
        "customers who currently churn. For example, if the current renewal "
        "rate is 80%, a 5% improvement reduces churn from 20% to 19%, resulting "
        "in an 81% renewal rate.\n\n"
        "These are planning assumptions, not guaranteed results. Actual "
        "retention performance may vary."
    )

try:
    monthly_pricing = resolve_pricing_inputs(
        monthly_intro_price,
        monthly_intro_length,
        monthly_renewal_price,
        monthly_renewal_length,
        historical_pricing["monthly"],
        "Monthly",
    )
    yearly_pricing = resolve_pricing_inputs(
        yearly_intro_price,
        yearly_intro_length,
        yearly_renewal_price,
        yearly_renewal_length,
        historical_pricing["yearly"],
        "Yearly",
    )
    scenario = ScenarioInputs(
        monthly_acquisition_goals=goals,
        monthly_pricing=monthly_pricing,
        yearly_pricing=yearly_pricing,
        yearly_mix_percent=yearly_mix,
        first_renewal_improvement_percent=(
            0.0 if first_improvement_input is None else first_improvement_input
        ),
        subsequent_renewal_improvement_percent=(
            0.0
            if subsequent_improvement_input is None
            else subsequent_improvement_input
        ),
    )
    monthly_forecast = forecast_2027(data, scenario)
    annual_trend = annual_revenue_trend(data.historical_revenue, monthly_forecast)
    ltv_results = ltv_comparison(data, scenario)
except ValueError as error:
    st.error(f"Please review the business assumptions: {error}")
    st.stop()

total_acquisitions = int(monthly_forecast["total_acquisitions"].sum())
total_revenue = float(monthly_forecast["total_revenue"].sum())
yearly_acquisitions = int(monthly_forecast["yearly_acquisitions"].sum())
yearly_mix_percent = (
    yearly_acquisitions / total_acquisitions * 100 if total_acquisitions else 0.0
)

st.markdown("## 2027 monthly revenue forecast")
st.caption(
    "Forecast revenue is modeled gross subscription billings. Annual subscription "
    "payments are shown in the month they are billed, not spread across service months."
)
metric_columns = st.columns(4)
render_kpi(
    metric_columns[0],
    "Total New Subscribers",
    f"{total_acquisitions:,}",
)
render_kpi(
    metric_columns[1],
    "Total Active (Paying) Subscribers",
    f"{total_active_subscribers:,.0f}",
    help_text=(
        "Opening active subscribers carried into 2027: "
        f"{opening_active_by_frequency.get('monthly', 0):,.0f} monthly + "
        f"{opening_active_by_frequency.get('yearly', 0):,.0f} yearly. "
        "Counts use the latest retained-cohort estimates; cohorts without an "
        "estimate use their acquired count."
    ),
)
render_kpi(metric_columns[2], "Total Revenue", format_revenue(total_revenue))
render_kpi(
    metric_columns[3],
    "Yearly Subscription Mix (%)",
    f"{yearly_mix_percent:.1f}%",
    secondary=True,
)

monthly_forecast["month_start"] = pd.to_datetime(monthly_forecast["month"] + "-01")
fig, axis = plt.subplots(figsize=(12, 4.5))
axis.bar(
    monthly_forecast["month_start"],
    monthly_forecast["total_acquisitions"],
    width=18,
    color="#dce6f1",
    label="New subscribers",
)
axis.set_ylabel("New subscribers")
axis.set_xlabel("")
axis.xaxis.set_major_locator(mdates.MonthLocator())
axis.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
axis.grid(axis="y", alpha=0.2)
revenue_axis = axis.twinx()
revenue_axis.plot(
    monthly_forecast["month_start"],
    monthly_forecast["total_revenue"],
    color="#155eef",
    linewidth=2.5,
    marker="o",
    markersize=4,
    label="Gross billings",
)
revenue_axis.set_ylabel("Gross billings (USD)")
gross_billings_max = float(monthly_forecast["total_revenue"].max())
revenue_axis.set_ylim(
    0,
    max(25_000, ceil(gross_billings_max * 1.2 / 25_000) * 25_000),
)
revenue_axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"${value:,.0f}"))
axis.set_title("Monthly acquisitions and projected gross billings")
handles_left, labels_left = axis.get_legend_handles_labels()
handles_right, labels_right = revenue_axis.get_legend_handles_labels()
axis.legend(handles_left + handles_right, labels_left + labels_right, loc="upper left")
fig.tight_layout()
st.pyplot(fig, width="stretch")
plt.close(fig)

monthly_display = monthly_forecast.drop(columns="month_start").rename(
    columns={
        "month": "Month",
        "monthly_acquisitions": "Monthly subscribers",
        "yearly_acquisitions": "Yearly subscribers",
        "total_acquisitions": "Total subscribers",
        "monthly_intro_billings": "Monthly intro billings",
        "yearly_intro_billings": "Yearly intro billings",
        "monthly_renewal_billings": "Monthly renewal billings",
        "yearly_renewal_billings": "Yearly renewal billings",
        "intro_billings": "Total intro billings",
        "renewal_billings": "Total renewal billings",
        "total_revenue": "Total revenue",
        "monthly_legacy_renewal_billings": "Monthly legacy renewals",
        "yearly_legacy_renewal_billings": "Yearly legacy renewals",
        "monthly_new_renewal_billings": "Monthly new-cohort renewals",
        "yearly_new_renewal_billings": "Yearly new-cohort renewals",
    }
)
monthly_display = monthly_display.sort_values("Month", kind="stable")
monthly_display = monthly_display[["Month"] + [
    column for column in monthly_display.columns if column != "Month"
]]
monthly_styler = monthly_display.style.set_properties(
    subset=["Month"],
    **{
        "background-color": "#edf2f7",
        "color": "#344054",
        "font-weight": "600",
    },
)
monthly_numeric_columns = {
    "Monthly subscribers": (
        "Mth new sub",
        "%d",
        "Monthly subscribers acquired.",
    ),
    "Yearly subscribers": (
        "Yrly new sub",
        "%d",
        "Yearly subscribers acquired.",
    ),
    "Total subscribers": (
        "Total new sub",
        "%d",
        "Total new subscribers acquired.",
    ),
    "Monthly intro billings": (
        "rev - Mth intro",
        "$%.0f",
        "Monthly intro billings in USD.",
    ),
    "Yearly intro billings": (
        "rev -Yrly intro",
        "$%.0f",
        "Yearly upfront intro billings in USD.",
    ),
    "Monthly renewal billings": (
        "rev - Mth renew",
        "$%.0f",
        "Monthly renewal billings in USD, including legacy and new cohorts.",
    ),
    "Yearly renewal billings": (
        "rev - Yrly renew",
        "$%.0f",
        "Yearly renewal billings in USD, including legacy and new cohorts.",
    ),
    "Total intro billings": (
        "rev - all intros",
        "$%.0f",
        "Combined monthly and yearly intro billings in USD.",
    ),
    "Total renewal billings": (
        "rev - all renewals",
        "$%.0f",
        "Combined monthly and yearly renewal billings in USD.",
    ),
    "Total revenue": (
        "Total Revenue",
        "$%.0f",
        "Total gross billings in USD.",
    ),
    "Monthly legacy renewals": (
        "rev - Mth legacy",
        "$%.0f",
        "Monthly legacy-cohort renewal billings in USD.",
    ),
    "Yearly legacy renewals": (
        "rev - Yrly legacy",
        "$%.0f",
        "Yearly legacy-cohort renewal billings in USD.",
    ),
    "Monthly new-cohort renewals": (
        "rev -Mth 27 renew",
        "$%.0f",
        "Monthly renewal billings from 2027 cohorts in USD.",
    ),
    "Yearly new-cohort renewals": (
        "rev - Yrly 27 renew",
        "$%.0f",
        "Yearly renewal billings from 2027 cohorts in USD.",
    ),
}
st.dataframe(
    monthly_styler,
    hide_index=True,
    width="stretch",
    column_config={
        "Month": st.column_config.TextColumn(
            "Month",
            width="small",
            pinned=True,
            help="Forecast month, in chronological order.",
        ),
        **{
            column: st.column_config.NumberColumn(
                label,
                width="small",
                alignment="right",
                format=number_format,
                help=description,
            )
            for column, (label, number_format, description) in monthly_numeric_columns.items()
        },
    },
    row_height=32,
)

st.markdown("## Historical and forecast revenue trend")
st.caption(
    "2017-2026 values are modeled historical gross-billings estimates from the "
    "existing analysis file; they are not accounting actuals. 2017 covers July-December "
    "only, so its growth comparison is not a full-year comparison. 2027 is the current scenario."
)
fig, axis = plt.subplots(figsize=(12, 4.5))
historical_rows = annual_trend.loc[
    annual_trend["source"].eq("Modeled historical estimate")
]
forecast_rows = annual_trend.loc[annual_trend["source"].eq("Scenario forecast")]
axis.bar(
    historical_rows["year"],
    historical_rows["revenue"],
    color="#8da9c4",
    label="Modeled historical estimate",
)
axis.bar(
    forecast_rows["year"],
    forecast_rows["revenue"],
    color="#f79009",
    label="2027 scenario forecast",
)
axis.set_xticks(annual_trend["year"])
axis.set_ylabel("Gross billings (USD)")
axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"${value / 1_000_000:.1f}M"))
axis.set_title("Annual gross billings: modeled historical estimates vs. forecast")
axis.grid(axis="y", alpha=0.2)
axis.legend()
fig.tight_layout()
st.pyplot(fig, width="stretch")
plt.close(fig)

st.dataframe(
    annual_trend.rename(
        columns={
            "year": "Year",
            "source": "Data status",
            "revenue": "Annual gross billings",
            "year_over_year_growth_percent": "Year-over-year growth (%)",
        }
    ),
    hide_index=True,
    width="stretch",
    column_config={
        "Annual gross billings": st.column_config.NumberColumn(
            "Annual gross billings", format="$%,.0f"
        ),
        "Year-over-year growth (%)": st.column_config.NumberColumn(
            "Year-over-year growth (%)", format="%.1f%%"
        ),
    },
)

st.markdown("## Revenue LTV impact")
st.caption(
    "Revenue LTV is undiscounted expected gross subscription billings per acquired "
    "subscriber, not profit or contribution-margin LTV. Baseline uses the latest "
    "historical prices and no retention improvement; baseline and scenario use the "
    "same selected yearly acquisition mix."
)
for horizon in (2, 5):
    st.subheader(f"{horizon}-year revenue LTV")
    horizon_rows = ltv_results.loc[ltv_results["horizon_years"].eq(horizon)].copy()
    horizon_rows = horizon_rows.drop(columns="horizon_years").rename(
        columns={
            "subscriber_type": "Subscriber type",
            "baseline_ltv": "Baseline LTV",
            "scenario_ltv": "Scenario LTV",
            "dollar_difference": "Dollar difference",
            "percentage_difference": "Percentage difference",
        }
    )
    st.dataframe(
        horizon_rows,
        hide_index=True,
        width="stretch",
        column_config={
            column: st.column_config.NumberColumn(column, format="$%.2f")
            for column in ("Baseline LTV", "Scenario LTV", "Dollar difference")
        }
        | {
            "Percentage difference": st.column_config.NumberColumn(
                "Percentage difference", format="%.1f%%"
            )
        },
    )

st.markdown("## 1-Year LTV Trend")
st.markdown("### 1-Year Revenue LTV (Gross Billings)")
st.caption(
    "Historical values are modeled estimates from pooled event-month retention "
    "rates, not customer-level observed billings. Future cohort forecasts use the "
    "current 2027 scenario inputs and project the complete first 12 months, even "
    "when billings extend beyond 2027. Solid lines are historical estimates; "
    "dashed lines are scenario forecasts. Incomplete historical cohorts are N/A."
)
historical_cohort_ltv = cohort_1y_revenue_ltv(data)
historical_cohort_ltv["cohort_status"] = historical_cohort_ltv["is_matured"].map(
    {
        True: "Historical (modeled)",
        False: "Incomplete (N/A)",
    }
)
future_cohort_ltv = forecast_cohort_1y_revenue_ltv(
    data,
    scenario,
    monthly_forecast,
)
cohort_ltv = pd.concat(
    [historical_cohort_ltv, future_cohort_ltv],
    ignore_index=True,
)
matured_ltv = historical_cohort_ltv.loc[
    historical_cohort_ltv["is_matured"]
].copy()
if matured_ltv.empty:
    st.info("No acquisition cohorts have a complete 12-month data window yet.")
else:
    latest_matured = matured_ltv.iloc[-1]
    latest_month = pd.Period(latest_matured["acquisition_month"], freq="M")
    prior_month = str(latest_month - 12)
    prior_year_rows = matured_ltv.loc[
        matured_ltv["acquisition_month"].eq(prior_month)
    ]
    latest_blended = latest_matured["blended_1y_revenue_ltv"]
    blended_yoy_change = None
    if not prior_year_rows.empty:
        prior_blended = prior_year_rows.iloc[0]["blended_1y_revenue_ltv"]
        if pd.notna(prior_blended) and prior_blended != 0:
            blended_yoy_change = (
                latest_blended - prior_blended
            ) / abs(prior_blended) * 100

    st.caption(f"Latest fully matured acquisition cohort: {latest_month}.")
    summary_columns = st.columns(4)
    for column, label, value in (
        (
            summary_columns[0],
            "Monthly LTV",
            latest_matured["monthly_1y_revenue_ltv"],
        ),
        (
            summary_columns[1],
            "Yearly LTV",
            latest_matured["yearly_1y_revenue_ltv"],
        ),
        (summary_columns[2], "Blended LTV", latest_blended),
    ):
        column.metric(
            label,
            f"${value:,.2f}" if pd.notna(value) else "N/A",
            help="1-Year Revenue LTV (Gross Billings) per originally acquired subscriber.",
        )
    summary_columns[3].metric(
        "Blended LTV year-over-year",
        f"{blended_yoy_change:+.1f}%"
        if blended_yoy_change is not None
        else "N/A",
        help=(
            f"Compared with the {prior_month} acquisition cohort; shown only when "
            "both cohorts are matured and the earlier LTV is nonzero."
        ),
    )

    fig, axis = plt.subplots(figsize=(12, 4.2))
    historical_dates = pd.to_datetime(
        matured_ltv["acquisition_month"] + "-01"
    )
    forecast_dates = pd.to_datetime(
        future_cohort_ltv["acquisition_month"] + "-01"
    )
    for column, label, color in (
        ("monthly_1y_revenue_ltv", "Monthly", "#155eef"),
        ("yearly_1y_revenue_ltv", "Yearly", "#039855"),
        ("blended_1y_revenue_ltv", "Blended", "#f79009"),
    ):
        axis.plot(
            historical_dates,
            matured_ltv[column],
            label=f"{label} (historical/model)",
            color=color,
            linewidth=2,
        )
        axis.plot(
            forecast_dates,
            future_cohort_ltv[column],
            label=f"{label} (forecast)",
            color=color,
            linewidth=2,
            linestyle="--",
        )
    axis.set_title("1-Year Revenue LTV by acquisition cohort")
    axis.set_xlabel("Acquisition cohort month")
    axis.set_ylabel("Gross billings per acquired subscriber (USD)")
    axis.xaxis.set_major_locator(mdates.YearLocator())
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"${value:,.0f}"))
    axis.grid(axis="y", alpha=0.2)
    axis.legend(ncol=2)
    fig.tight_layout()
    st.pyplot(fig, width="stretch")
    plt.close(fig)

ltv_table = cohort_ltv[
    [
        "acquisition_month",
        "cohort_status",
        "original_subscribers_acquired",
        "monthly_1y_revenue_ltv",
        "yearly_1y_revenue_ltv",
        "blended_1y_revenue_ltv",
    ]
].rename(
    columns={
        "acquisition_month": "Acquisition Cohort Month",
        "cohort_status": "Data Status",
        "original_subscribers_acquired": "Original Subscribers Acquired",
        "monthly_1y_revenue_ltv": "Monthly 1-Year Revenue LTV",
        "yearly_1y_revenue_ltv": "Yearly 1-Year Revenue LTV",
        "blended_1y_revenue_ltv": "Blended 1-Year Revenue LTV",
    }
)
ltv_table["Original Subscribers Acquired"] = ltv_table[
    "Original Subscribers Acquired"
].map(lambda value: f"{value:,}")
for column in (
    "Monthly 1-Year Revenue LTV",
    "Yearly 1-Year Revenue LTV",
    "Blended 1-Year Revenue LTV",
):
    ltv_table[column] = ltv_table[column].map(
        lambda value: f"${value:,.2f}" if pd.notna(value) else "N/A"
    )
st.dataframe(
    ltv_table,
    hide_index=True,
    width="stretch",
    column_config={
        "Acquisition Cohort Month": st.column_config.TextColumn(
            "Acquisition Cohort Month", width="small"
        ),
        "Data Status": st.column_config.TextColumn(
            "Data Status", width="small"
        ),
        "Original Subscribers Acquired": st.column_config.TextColumn(
            "Original Subscribers Acquired", width="small"
        ),
        **{
            column: st.column_config.TextColumn(column, width="small")
            for column in (
                "Monthly 1-Year Revenue LTV",
                "Yearly 1-Year Revenue LTV",
                "Blended 1-Year Revenue LTV",
            )
        },
    },
)

with st.expander("Modeling assumptions and limitations"):
    st.markdown(
        """
        - Existing subscribers keep the prices and terms recorded in their acquisition cohorts. Scenario pricing applies only to new 2027 customers.
        - The opening active population and its prior survival are modeled from `cohort_retention_estimate.csv`, which is a pooled event-rate cohort estimate, not customer-level observed survival.
        - 2027 renewal probabilities use the existing monthly/yearly ordinal assumptions and price elasticity. Yearly prices are divided by 12 before comparison with the $12 monthly reference price.
        - Yearly intro and renewal payments are billed upfront in their scheduled billing months. Monthly intro charges recur monthly during the intro period.
        - Forecasts use expected customer counts and deterministic rounding for each month's yearly mix; they are not stochastic confidence intervals.
        - Historical revenue uses modeled gross billings and should not be read as audited actual revenue. No costs, contribution margins, refunds, taxes, discount rate, or customer-level billing dates are available.
        - LTV is undiscounted expected gross billings over the stated 2-year and 5-year horizons, measured from acquisition.
        """
    )
