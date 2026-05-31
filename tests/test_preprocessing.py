"""派生指标计算测试。"""

from __future__ import annotations

import math

import pytest

from house_advisor.models import HouseInputs, FinanceInputs, build_sample_inputs
from house_advisor.preprocessing import (
    annual_depreciation_rate,
    compute_metrics,
    equal_installment_monthly_payment,
    liquidity_safety_months,
    opportunity_cost_diff_wan,
    rent_to_price_ratio,
)


class TestEqualInstallment:
    def test_zero_principal(self):
        assert equal_installment_monthly_payment(0, 0.05, 30) == 0.0

    def test_zero_rate(self):
        assert equal_installment_monthly_payment(120.0, 0.0, 10) == pytest.approx(1.0)

    def test_known_value(self):
        payment = equal_installment_monthly_payment(245.0, 0.041, 30)
        assert payment == pytest.approx(1.184, abs=0.02)

    def test_higher_rate_yields_higher_payment(self):
        low = equal_installment_monthly_payment(200, 0.03, 30)
        high = equal_installment_monthly_payment(200, 0.06, 30)
        assert high > low


class TestRentRatio:
    def test_basic(self):
        h = HouseInputs(
            total_price_wan=400.0,
            annual_rent_wan=8.0,
            land_years_remaining=70,
            built_year=2024,
            has_elevator=True,
            property_fee_per_sqm_month=2.0,
            area_sqm=80.0,
            holding_years=10,
        )
        assert rent_to_price_ratio(h) == pytest.approx(0.02)

    def test_zero_price(self):
        h = HouseInputs(
            total_price_wan=0,
            annual_rent_wan=8.0,
            land_years_remaining=70,
            built_year=2024,
            has_elevator=True,
            property_fee_per_sqm_month=2.0,
            area_sqm=80.0,
            holding_years=10,
        )
        assert rent_to_price_ratio(h) == 0.0


class TestDepreciationRate:
    @pytest.mark.parametrize(
        "year_built,current,elevator,expected",
        [
            (2024, 2026, True, 0.005),
            (2018, 2026, True, 0.01),
            (2008, 2026, True, 0.015),
            (1990, 2026, True, 0.025),
            (1990, 2026, False, 0.030),
            (2024, 2026, False, 0.010),
        ],
    )
    def test_ladder(self, year_built, current, elevator, expected):
        h = HouseInputs(
            total_price_wan=300,
            annual_rent_wan=6,
            land_years_remaining=60,
            built_year=year_built,
            has_elevator=elevator,
            property_fee_per_sqm_month=2.0,
            area_sqm=80,
            holding_years=8,
        )
        assert annual_depreciation_rate(h, current) == pytest.approx(expected)


class TestOpportunityCost:
    def test_positive_when_rent_is_cheap(self):
        h = HouseInputs(
            total_price_wan=500.0,
            annual_rent_wan=5.0,
            land_years_remaining=60,
            built_year=2020,
            has_elevator=True,
            property_fee_per_sqm_month=3.0,
            area_sqm=100.0,
            holding_years=5,
        )
        f = FinanceInputs(
            household_annual_income_wan=40.0,
            liquid_assets_wan=200.0,
            down_payment_wan=150.0,
            mortgage_rate=0.04,
            mortgage_years=30,
        )
        diff = opportunity_cost_diff_wan(f, h, 0.07, 0.01)
        assert diff > 0


class TestLiquiditySafety:
    def test_months_calculation(self):
        f = FinanceInputs(
            household_annual_income_wan=36.0,
            liquid_assets_wan=120.0,
            down_payment_wan=60.0,
            mortgage_rate=0.04,
            mortgage_years=30,
            annual_household_expense_wan=24.0,
        )
        months = liquidity_safety_months(f)
        assert months == pytest.approx((120 - 60) / (24 / 12))

    def test_infinite_when_no_expense(self):
        f = FinanceInputs(
            household_annual_income_wan=36.0,
            liquid_assets_wan=120.0,
            down_payment_wan=60.0,
            mortgage_rate=0.04,
            mortgage_years=30,
            annual_household_expense_wan=0,
        )
        assert math.isinf(liquidity_safety_months(f))


class TestComputeMetrics:
    def test_sample_metrics(self):
        m = compute_metrics(build_sample_inputs())
        assert m.rent_to_price_ratio == pytest.approx(0.020571, abs=1e-4)
        assert m.monthly_payment_wan > 0
        assert m.dti_ratio > 0.3
        assert m.building_age == 12
