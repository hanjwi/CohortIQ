from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from matplotlib.ticker import FuncFormatter

from cohortiq_forecast import (
    ForecastData,
    ScenarioInputs,
    annual_revenue_trend,
    default_monthly_acquisitions,
    forecast_2027,
    latest_historical_pricing,
    load_data,
    ltv_comparison,
    resolve_pricing_inputs,
)


ROOT = Path(__file__).resolve().parent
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
    div[data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e4e9f0;
        border-radius: 10px;
        padding: 14px 16px;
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
monthly_acquisitions = int(monthly_forecast["monthly_acquisitions"].sum())

st.markdown("## 2027 monthly revenue forecast")
st.caption(
    "Forecast revenue is modeled gross subscription billings. Annual subscription "
    "payments are shown in the month they are billed, not spread across service months."
)
metric_columns = st.columns(3)
metric_columns[0].metric("Projected 2027 revenue", f"${total_revenue:,.0f}")
metric_columns[1].metric("Total new subscribers", f"{total_acquisitions:,}")
metric_columns[2].metric(
    "Monthly / yearly mix",
    f"{monthly_acquisitions:,} / {yearly_acquisitions:,}",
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
revenue_axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"${value:,.0f}"))
axis.set_title("Monthly acquisitions and projected gross billings")
handles_left, labels_left = axis.get_legend_handles_labels()
handles_right, labels_right = revenue_axis.get_legend_handles_labels()
axis.legend(handles_left + handles_right, labels_left + labels_right, loc="upper left")
fig.tight_layout()
st.pyplot(fig, width="stretch")
plt.close(fig)

st.dataframe(
    monthly_forecast.drop(columns="month_start").rename(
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
    ),
    hide_index=True,
    width="stretch",
    column_config={
        column: st.column_config.NumberColumn(column, format="$%.2f")
        for column in (
            "Monthly intro billings",
            "Yearly intro billings",
            "Monthly renewal billings",
            "Yearly renewal billings",
            "Total intro billings",
            "Total renewal billings",
            "Total revenue",
            "Monthly legacy renewals",
            "Yearly legacy renewals",
            "Monthly new-cohort renewals",
            "Yearly new-cohort renewals",
        )
    },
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
            "Annual gross billings", format="$%.2f"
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
