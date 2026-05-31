"""5 个维度评分函数测试。"""

from __future__ import annotations

import pytest

from house_advisor.models import (
    DerivedMetrics,
    FinanceInputs,
    HouseInputs,
    PreferenceInputs,
    color_for_score,
)
from house_advisor.scoring import (
    score_capital_efficiency,
    score_cashflow_safety,
    score_depreciation_and_horizon,
    score_life_rigidity,
    score_liquidity_risk,
)


def _metrics(**overrides) -> DerivedMetrics:
    defaults = dict(
        rent_to_price_ratio=0.03,
        monthly_payment_wan=1.0,
        dti_ratio=0.35,
        opportunity_cost_diff_wan=0.0,
        annual_depreciation_rate=0.01,
        liquidity_safety_months=12.0,
        building_age=10,
        annual_property_fee_ratio=0.003,
        remaining_liquidity_after_down_payment_wan=30.0,
    )
    defaults.update(overrides)
    return DerivedMetrics(**defaults)


class TestColorThreshold:
    @pytest.mark.parametrize(
        "score,color",
        [(0, "red"), (39.9, "red"), (40, "yellow"), (69.9, "yellow"), (70, "green"), (100, "green")],
    )
    def test_color(self, score, color):
        assert color_for_score(score) == color


class TestDim1CapitalEfficiency:
    def test_high_yield_house_scores_high(self):
        m = _metrics(rent_to_price_ratio=0.05, annual_property_fee_ratio=0.001)
        pref = PreferenceInputs(risk_free_rate=0.025)
        s = score_capital_efficiency(m, pref, 0.25)
        assert s.score >= 90

    def test_low_yield_scores_low(self):
        m = _metrics(rent_to_price_ratio=0.005, annual_property_fee_ratio=0.001)
        pref = PreferenceInputs(risk_free_rate=0.028)
        s = score_capital_efficiency(m, pref, 0.25)
        assert s.score < 20

    def test_property_fee_penalty(self):
        pref = PreferenceInputs(risk_free_rate=0.025)
        low_fee = score_capital_efficiency(
            _metrics(rent_to_price_ratio=0.03, annual_property_fee_ratio=0.001),
            pref,
            0.25,
        )
        high_fee = score_capital_efficiency(
            _metrics(rent_to_price_ratio=0.03, annual_property_fee_ratio=0.01),
            pref,
            0.25,
        )
        assert high_fee.score < low_fee.score


class TestDim2CashflowSafety:
    def test_perfect_case(self):
        m = _metrics(dti_ratio=0.1, liquidity_safety_months=36)
        s = score_cashflow_safety(m, 0.30)
        assert s.score >= 90

    def test_overload(self):
        m = _metrics(dti_ratio=0.65, liquidity_safety_months=1)
        s = score_cashflow_safety(m, 0.30)
        assert s.score < 30

    def test_dti_clamped_at_70(self):
        m_a = _metrics(dti_ratio=0.7, liquidity_safety_months=0)
        m_b = _metrics(dti_ratio=1.0, liquidity_safety_months=0)
        s_a = score_cashflow_safety(m_a, 0.30)
        s_b = score_cashflow_safety(m_b, 0.30)
        assert s_a.score == s_b.score == pytest.approx(0.0)

    def test_formula_known_value(self):
        m = _metrics(dti_ratio=0.4, liquidity_safety_months=24)
        s = score_cashflow_safety(m, 0.30)
        expected = ((1 - 0.4 / 0.7) * 0.6 + 1.0 * 0.4) * 100
        assert s.score == pytest.approx(expected, abs=0.1)


def _house(**overrides) -> HouseInputs:
    defaults = dict(
        total_price_wan=300,
        annual_rent_wan=6,
        land_years_remaining=60,
        built_year=2014,
        has_elevator=True,
        property_fee_per_sqm_month=2,
        area_sqm=80,
        holding_years=8,
    )
    defaults.update(overrides)
    return HouseInputs(**defaults)


class TestDim3Depreciation:
    def test_long_horizon_full_score(self):
        h = _house(holding_years=20, built_year=2024)
        m = _metrics(building_age=2)
        s = score_depreciation_and_horizon(h, m, 0.15)
        assert s.score >= 95

    def test_short_horizon_penalized(self):
        h = _house(holding_years=3, built_year=2024)
        m = _metrics(building_age=2)
        s = score_depreciation_and_horizon(h, m, 0.15)
        assert s.score <= 24 + 1

    def test_no_elevator_penalty(self):
        h_yes = _house(holding_years=12, has_elevator=True)
        h_no = _house(holding_years=12, has_elevator=False)
        m = _metrics(building_age=12)
        sa = score_depreciation_and_horizon(h_yes, m, 0.15)
        sb = score_depreciation_and_horizon(h_no, m, 0.15)
        assert sa.score - sb.score == pytest.approx(15, abs=0.01)

    def test_land_shortfall_penalty(self):
        h = _house(holding_years=12, land_years_remaining=30)
        m = _metrics(building_age=12)
        s = score_depreciation_and_horizon(h, m, 0.15)
        base = min(100.0, 12 * 8)
        age_pen = (12 / 10.0) * 5
        land_pen = (40 - 30) / 5.0 * 3
        assert s.score == pytest.approx(base - age_pen - land_pen, abs=0.01)


def _finance(**overrides) -> FinanceInputs:
    defaults = dict(
        household_annual_income_wan=36.0,
        liquid_assets_wan=150.0,
        down_payment_wan=80.0,
        mortgage_rate=0.04,
        mortgage_years=30,
        annual_household_expense_wan=24.0,
    )
    defaults.update(overrides)
    return FinanceInputs(**defaults)


class TestDim4Liquidity:
    @pytest.mark.parametrize(
        "remaining,annual,expected",
        [
            (60, 20, 100),  # >=2倍
            (30, 20, 70),   # 1-2倍
            (12, 20, 40),   # 0.5-1倍
            (3, 20, 10),    # 0-0.5倍
        ],
    )
    def test_ladder(self, remaining, annual, expected):
        f = _finance(annual_household_expense_wan=annual)
        m = _metrics(remaining_liquidity_after_down_payment_wan=remaining)
        s = score_liquidity_risk(f, m, 0.10)
        assert s.score == pytest.approx(expected)

    def test_negative_zero(self):
        f = _finance()
        m = _metrics(remaining_liquidity_after_down_payment_wan=-10)
        s = score_liquidity_risk(f, m, 0.10)
        assert s.score == 0

    def test_borrowed_halves(self):
        f = _finance(borrowed_for_down_payment_wan=30)  # 30/80 = 37.5%
        m = _metrics(remaining_liquidity_after_down_payment_wan=60)
        s = score_liquidity_risk(f, m, 0.10)
        assert s.score == pytest.approx(50)


class TestDim5LifeRigidity:
    def test_single_person_short_commute(self):
        """单身 + 20 分钟通勤：稳定性 0，通勤满分 → 0.6*0 + 0.4*100 = 40。"""

        pref = PreferenceInputs(
            household_size=1,
            locked_in_school_district=False,
            new_commute_minutes=20,
        )
        s = score_life_rigidity(pref, 0.20)
        assert s.score == pytest.approx(40)

    def test_family_with_school_high_score(self):
        """三口之家 + 锁学区 + 通勤 25 分钟：稳定性 80，通勤 100 → 0.6*80+0.4*100=88。"""

        pref = PreferenceInputs(
            household_size=3,
            locked_in_school_district=True,
            new_commute_minutes=25,
        )
        s = score_life_rigidity(pref, 0.20)
        assert s.score == pytest.approx(88)

    def test_four_member_family_with_school_max_score(self):
        """四口之家 + 锁学区 + 短通勤：稳定性 100，通勤 100 → 100 满分。"""

        pref = PreferenceInputs(
            household_size=4,
            locked_in_school_district=True,
            new_commute_minutes=25,
        )
        s = score_life_rigidity(pref, 0.20)
        assert s.score == pytest.approx(100)

    def test_couple_long_commute(self):
        """夫妻 + 60 分钟通勤：稳定性 20，通勤 50 → 0.6*20+0.4*50 = 32。"""

        pref = PreferenceInputs(
            household_size=2,
            locked_in_school_district=False,
            new_commute_minutes=60,
        )
        s = score_life_rigidity(pref, 0.20)
        assert s.score == pytest.approx(0.6 * 20 + 0.4 * 50)

    def test_commute_threshold_full_score(self):
        """30 分钟整：仍是满分（≤30 阈值之内）。"""

        from house_advisor.scoring import _commute_score

        assert _commute_score(0) == 100
        assert _commute_score(15) == 100
        assert _commute_score(30) == 100

    def test_commute_linear_decay(self):
        """30-90 分钟线性递减到 0：60 分钟应为 50 分。"""

        from house_advisor.scoring import _commute_score

        assert _commute_score(60) == pytest.approx(50.0)
        assert _commute_score(45) == pytest.approx(75.0)
        assert _commute_score(75) == pytest.approx(25.0)

    def test_commute_intolerable_zero(self):
        """≥90 分钟直接 0 分。"""

        from house_advisor.scoring import _commute_score

        assert _commute_score(90) == 0
        assert _commute_score(120) == 0

    def test_short_new_commute_still_high_even_if_longer_than_current(self):
        """关键回归：新通勤 20 分钟（在阈值内）不应因为"比原通勤长"而扣分。"""

        pref_short_new = PreferenceInputs(
            household_size=1,
            locked_in_school_district=False,
            new_commute_minutes=20,
        )
        s = score_life_rigidity(pref_short_new, 0.20)
        # 通勤分应满分 100（≤30），生活刚性 = 0.6*0 + 0.4*100 = 40
        assert s.score == pytest.approx(40)

    def test_stability_school_lock_dominates(self):
        """学区锁定单独贡献 40 分，比加 2 人还重要。"""

        from house_advisor.scoring import _stability_score

        pref_a = PreferenceInputs(household_size=1, locked_in_school_district=True)
        pref_b = PreferenceInputs(household_size=3, locked_in_school_district=False)
        # A：1人 + 学区 = 0 + 40 = 40； B：3人 + 无学区 = 40
        assert _stability_score(pref_a) == pytest.approx(40)
        assert _stability_score(pref_b) == pytest.approx(40)

    def test_stability_capped_at_100(self):
        from house_advisor.scoring import _stability_score

        pref = PreferenceInputs(household_size=10, locked_in_school_district=True)
        assert _stability_score(pref) == 100

    def test_invalid_household_size(self):
        with pytest.raises(ValueError):
            PreferenceInputs(household_size=0)
