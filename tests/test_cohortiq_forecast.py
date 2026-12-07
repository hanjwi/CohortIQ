from __future__ import annotations

import unittest

import pandas as pd

from cohortiq_forecast import (
    ForecastData,
    Pricing,
    ScenarioInputs,
    cohort_1y_revenue_ltv,
    default_monthly_acquisitions,
    forecast_2027,
    forecast_cohort_1y_revenue_ltv,
    latest_historical_pricing,
    resolve_acquisition_goals,
    resolve_pricing_inputs,
    revenue_ltv,
    renewal_probability,
)


class ForecastEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = self._make_data()
        self.monthly_defaults = Pricing(1, 3, 14, 1)
        self.yearly_defaults = Pricing(77, 12, 100, 12)

    @staticmethod
    def _make_data() -> ForecastData:
        acquisitions = pd.DataFrame(
            [
                {
                    "event_date": pd.Timestamp("2026-12-10"),
                    "intro_price": 1,
                    "intro_length": 3,
                    "next_offer_price": 14,
                    "next_offer_length": 1,
                    "subscription_frequency": "monthly",
                    "acquisition_month": "2026-12",
                },
                {
                    "event_date": pd.Timestamp("2026-12-10"),
                    "intro_price": 77,
                    "intro_length": 12,
                    "next_offer_price": 100,
                    "next_offer_length": 12,
                    "subscription_frequency": "yearly",
                    "acquisition_month": "2026-12",
                },
            ]
        )
        acquisition_summary = pd.DataFrame(
            [
                {
                    "month": "2026-12",
                    "total_acquisitions": 1343,
                    "monthly_acquisitions": 1207,
                    "yearly_acquisitions": 136,
                }
            ]
        )
        retention = pd.DataFrame(
            columns=[
                "event_month",
                "subscription_frequency",
                "renewal_ordinal",
                "eligible_count",
                "renewed_count",
                "renewal_rate",
            ]
        )
        cohort_estimates = pd.DataFrame(
            [
                {
                    "acquisition_month": "2026-12",
                    "subscription_frequency": "monthly",
                    "intro_length": 3,
                    "next_offer_length": 1,
                    "next_offer_price": 14,
                    "acquired_count": 1,
                    "renewal_ordinal": 1,
                    "event_month": "2026-12",
                    "estimated_retained_count": 0.0,
                },
                {
                    "acquisition_month": "2026-12",
                    "subscription_frequency": "yearly",
                    "intro_length": 12,
                    "next_offer_length": 12,
                    "next_offer_price": 100,
                    "acquired_count": 1,
                    "renewal_ordinal": 1,
                    "event_month": "2026-12",
                    "estimated_retained_count": 0.0,
                },
            ]
        )
        historical_revenue = pd.DataFrame(
            [{"month": "2026-12", "total_billings": 100.0}]
        )
        return ForecastData(
            acquisitions=acquisitions,
            acquisition_summary=acquisition_summary,
            retention=retention,
            cohort_estimates=cohort_estimates,
            historical_revenue=historical_revenue,
        )

    def _scenario(
        self,
        goals: tuple[int | None, ...] | None = None,
        monthly_pricing: Pricing | None = None,
        yearly_pricing: Pricing | None = None,
        yearly_mix: float = 10,
    ) -> ScenarioInputs:
        return ScenarioInputs(
            monthly_acquisition_goals=goals or (0,) * 12,
            monthly_pricing=monthly_pricing or self.monthly_defaults,
            yearly_pricing=yearly_pricing or self.yearly_defaults,
            yearly_mix_percent=yearly_mix,
        )

    def test_blank_acquisition_goals_use_december_default_and_keep_zero(self) -> None:
        goals = [None] * 12
        goals[0] = 0

        self.assertEqual(default_monthly_acquisitions(self.data.acquisition_summary), 1343)
        self.assertEqual(
            resolve_acquisition_goals(goals, 1343),
            (0,) + (1343,) * 11,
        )

    def test_pricing_blanks_use_latest_historical_offer_terms(self) -> None:
        defaults = latest_historical_pricing(self.data)

        self.assertEqual(defaults["monthly"], self.monthly_defaults)
        self.assertEqual(defaults["yearly"], self.yearly_defaults)
        self.assertEqual(
            resolve_pricing_inputs(None, None, None, None, defaults["yearly"], "Yearly"),
            self.yearly_defaults,
        )

    def test_explicit_zero_pricing_is_not_replaced_by_defaults(self) -> None:
        pricing = resolve_pricing_inputs(
            0,
            None,
            0,
            None,
            self.monthly_defaults,
            "Monthly",
        )

        self.assertEqual(pricing, Pricing(0, 3, 0, 1))
        self.assertEqual(renewal_probability("monthly", 1, 0), 0.995)

    def test_yearly_price_elasticity_uses_equivalent_monthly_price(self) -> None:
        yearly_probability = renewal_probability("yearly", 1, 77)
        monthly_probability = renewal_probability("monthly", 1, 14)

        self.assertAlmostEqual(yearly_probability, 0.6188, places=3)
        self.assertGreater(yearly_probability, monthly_probability)

    def test_improvements_apply_to_the_correct_renewal_ordinals(self) -> None:
        first_baseline = renewal_probability("yearly", 1, 77)
        first_improved = renewal_probability(
            "yearly", 1, 77, first_renewal_improvement_percent=5,
            subsequent_renewal_improvement_percent=30,
        )
        later_baseline = renewal_probability("yearly", 2, 77)
        later_improved = renewal_probability(
            "yearly", 2, 77, first_renewal_improvement_percent=30,
            subsequent_renewal_improvement_percent=5,
        )

        self.assertAlmostEqual(first_improved, first_baseline * 1.05)
        self.assertAlmostEqual(
            later_improved,
            1 - (1 - later_baseline) * 0.95,
        )
        self.assertEqual(
            renewal_probability("yearly", 1, 77, first_renewal_improvement_percent=100),
            1.0,
        )

    def test_monthly_intro_and_renewals_follow_billing_schedule(self) -> None:
        scenario = self._scenario(
            goals=(1,) + (0,) * 11,
            monthly_pricing=Pricing(2, 2, 10, 1),
            yearly_mix=0,
        )

        forecast = forecast_2027(self.data, scenario).set_index("month")

        self.assertEqual(forecast.loc["2027-01", "monthly_intro_billings"], 2)
        self.assertEqual(forecast.loc["2027-02", "monthly_intro_billings"], 2)
        self.assertEqual(forecast.loc["2027-03", "monthly_new_renewal_billings"], 10)
        self.assertEqual(forecast.loc["2027-01", "total_acquisitions"], 1)

    def test_yearly_intro_is_billed_upfront_not_spread_monthly(self) -> None:
        scenario = self._scenario(
            goals=(1,) + (0,) * 11,
            yearly_pricing=Pricing(77, 12, 100, 12),
            yearly_mix=100,
        )

        forecast = forecast_2027(self.data, scenario).set_index("month")

        self.assertEqual(forecast.loc["2027-01", "yearly_intro_billings"], 77)
        self.assertEqual(forecast["yearly_intro_billings"].sum(), 77)
        self.assertEqual(forecast["yearly_new_renewal_billings"].sum(), 0)

    def test_legacy_renewals_keep_the_acquisition_record_price(self) -> None:
        data = self.data
        cohort_estimates = data.cohort_estimates.copy()
        cohort_estimates.loc[
            cohort_estimates["subscription_frequency"].eq("monthly"),
            ["event_month", "renewal_ordinal", "estimated_retained_count"],
        ] = ["2026-12", 3, 0.5]
        data = ForecastData(
            acquisitions=data.acquisitions,
            acquisition_summary=data.acquisition_summary,
            retention=data.retention,
            cohort_estimates=cohort_estimates,
            historical_revenue=data.historical_revenue,
        )
        scenario = self._scenario(
            monthly_pricing=Pricing(0, 3, 1, 1),
            yearly_mix=0,
        )

        forecast = forecast_2027(data, scenario).set_index("month")

        self.assertEqual(forecast.loc["2027-01", "monthly_legacy_renewal_billings"], 7)

    def test_yearly_ltv_bills_upfront_and_each_eligible_annual_renewal(self) -> None:
        self.assertAlmostEqual(
            revenue_ltv("yearly", Pricing(77, 12, 100, 12), 24),
            177,
        )
        self.assertAlmostEqual(
            revenue_ltv("yearly", Pricing(77, 12, 100, 12), 36),
            177 + renewal_probability("yearly", 1, 100) * 100,
        )

    def test_cohort_one_year_ltv_uses_full_window_and_upfront_yearly_billing(self) -> None:
        acquisitions = pd.DataFrame(
            [
                {
                    "event_date": pd.Timestamp("2024-01-03"),
                    "intro_price": 2,
                    "intro_length": 2,
                    "next_offer_price": 10,
                    "next_offer_length": 2,
                    "subscription_frequency": "monthly",
                },
                {
                    "event_date": pd.Timestamp("2024-01-04"),
                    "intro_price": 2,
                    "intro_length": 2,
                    "next_offer_price": 10,
                    "next_offer_length": 2,
                    "subscription_frequency": "monthly",
                },
                {
                    "event_date": pd.Timestamp("2024-01-05"),
                    "intro_price": 120,
                    "intro_length": 12,
                    "next_offer_price": 90,
                    "next_offer_length": 12,
                    "subscription_frequency": "yearly",
                },
                {
                    "event_date": pd.Timestamp("2024-12-05"),
                    "intro_price": 3,
                    "intro_length": 3,
                    "next_offer_price": 11,
                    "next_offer_length": 1,
                    "subscription_frequency": "monthly",
                },
            ]
        )
        retention = pd.DataFrame(
            [
                {
                    "event_month": "2024-12",
                    "subscription_frequency": "monthly",
                    "renewal_ordinal": 1,
                    "eligible_count": 1,
                    "renewed_count": 1,
                    "renewal_rate": 1.0,
                }
            ]
        )
        cohort_estimates = pd.DataFrame(
            [
                {
                    "acquisition_month": "2024-01",
                    "subscription_frequency": "monthly",
                    "intro_length": 2,
                    "next_offer_length": 2,
                    "next_offer_price": 10,
                    "acquired_count": 2,
                    "renewal_ordinal": 1,
                    "event_month": "2024-03",
                    "estimated_retained_count": 1.0,
                },
                {
                    "acquisition_month": "2024-01",
                    "subscription_frequency": "monthly",
                    "intro_length": 2,
                    "next_offer_length": 2,
                    "next_offer_price": 10,
                    "acquired_count": 2,
                    "renewal_ordinal": 2,
                    "event_month": "2024-05",
                    "estimated_retained_count": 0.5,
                },
            ]
        )
        data = ForecastData(
            acquisitions=acquisitions,
            acquisition_summary=self.data.acquisition_summary,
            retention=retention,
            cohort_estimates=cohort_estimates,
            historical_revenue=self.data.historical_revenue,
        )

        result = cohort_1y_revenue_ltv(data).set_index("acquisition_month")

        self.assertTrue(result.loc["2024-01", "is_matured"])
        self.assertEqual(result.loc["2024-01", "original_subscribers_acquired"], 3)
        self.assertAlmostEqual(result.loc["2024-01", "monthly_1y_revenue_ltv"], 11.5)
        self.assertEqual(result.loc["2024-01", "yearly_1y_revenue_ltv"], 120.0)
        self.assertAlmostEqual(
            result.loc["2024-01", "blended_1y_revenue_ltv"],
            143 / 3,
        )
        self.assertFalse(result.loc["2024-12", "is_matured"])
        self.assertTrue(pd.isna(result.loc["2024-12", "blended_1y_revenue_ltv"]))

    def test_forecast_cohort_ltv_matches_billing_schedule_and_full_year_horizon(self) -> None:
        monthly_pricing = Pricing(2, 2, 10, 3)
        yearly_pricing = Pricing(120, 1, 90, 12)
        scenario = ScenarioInputs(
            monthly_acquisition_goals=(10,) + (0,) * 11,
            monthly_pricing=monthly_pricing,
            yearly_pricing=yearly_pricing,
            yearly_mix_percent=20,
            first_renewal_improvement_percent=10,
            subsequent_renewal_improvement_percent=5,
        )
        forecast = forecast_2027(self.data, scenario)
        ltv = forecast_cohort_1y_revenue_ltv(
            self.data,
            scenario,
            forecast,
        ).set_index("acquisition_month")

        monthly_ltv = revenue_ltv("monthly", monthly_pricing, 12, 10, 5)
        yearly_ltv = revenue_ltv("yearly", yearly_pricing, 12, 10, 5)
        january = ltv.loc["2027-01"]
        self.assertEqual(january["monthly_subscribers_acquired"], 8)
        self.assertEqual(january["yearly_subscribers_acquired"], 2)
        self.assertAlmostEqual(january["monthly_1y_revenue_ltv"], monthly_ltv)
        self.assertAlmostEqual(january["yearly_1y_revenue_ltv"], yearly_ltv)
        self.assertAlmostEqual(
            january["blended_1y_revenue_ltv"],
            (8 * monthly_ltv + 2 * yearly_ltv) / 10,
        )
        self.assertAlmostEqual(
            january["blended_1y_revenue_ltv"] * 10,
            forecast["total_revenue"].sum(),
        )
        self.assertTrue(pd.isna(ltv.loc["2027-02", "blended_1y_revenue_ltv"]))

        december_scenario = ScenarioInputs(
            monthly_acquisition_goals=(0,) * 11 + (10,),
            monthly_pricing=monthly_pricing,
            yearly_pricing=yearly_pricing,
            yearly_mix_percent=20,
        )
        december_forecast = forecast_2027(self.data, december_scenario)
        december_ltv = forecast_cohort_1y_revenue_ltv(
            self.data,
            december_scenario,
            december_forecast,
        ).set_index("acquisition_month").loc["2027-12"]
        expected_december_monthly_ltv = revenue_ltv(
            "monthly", monthly_pricing, 12
        )
        expected_december_yearly_ltv = revenue_ltv(
            "yearly", yearly_pricing, 12
        )
        self.assertAlmostEqual(
            december_ltv["monthly_1y_revenue_ltv"],
            expected_december_monthly_ltv,
        )
        self.assertAlmostEqual(
            december_ltv["yearly_1y_revenue_ltv"],
            expected_december_yearly_ltv,
        )
        self.assertGreater(
            december_ltv["blended_1y_revenue_ltv"] * 10,
            december_forecast["total_revenue"].sum(),
        )


if __name__ == "__main__":
    unittest.main()
