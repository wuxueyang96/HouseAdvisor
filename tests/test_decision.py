"""综合决策与硬性否决测试。"""

from __future__ import annotations

from dataclasses import replace

import pytest

from house_advisor.decision import DEFAULT_WEIGHTS, HARD_OVERRIDE_CAP, Weights, evaluate
from house_advisor.models import (
    FinanceInputs,
    HouseInputs,
    PreferenceInputs,
    UserInputs,
    build_sample_inputs,
)


class TestWeights:
    def test_default_sums_to_one(self):
        w = DEFAULT_WEIGHTS
        total = (
            w.capital_efficiency
            + w.cashflow_safety
            + w.depreciation_horizon
            + w.liquidity_risk
            + w.life_rigidity
        )
        assert total == pytest.approx(1.0)

    def test_invalid_weights_raise(self):
        with pytest.raises(ValueError):
            Weights(
                capital_efficiency=0.5,
                cashflow_safety=0.3,
                depreciation_horizon=0.2,
                liquidity_risk=0.2,
                life_rigidity=0.2,
            )

    def test_from_dict(self):
        w = Weights.from_dict(
            {
                "capital_efficiency": 0.4,
                "cashflow_safety": 0.25,
                "depreciation_horizon": 0.15,
                "liquidity_risk": 0.1,
                "life_rigidity": 0.1,
            }
        )
        assert w.capital_efficiency == 0.4


class TestSampleEvaluation:
    def test_sample_score_range(self):
        report = evaluate(build_sample_inputs())
        assert 55 <= report.total_score <= 70
        assert report.conclusion == "偏向买房"
        assert report.triggered_overrides == []

    def test_all_five_dimensions(self):
        report = evaluate(build_sample_inputs())
        names = [d.name for d in report.dimensions]
        assert len(names) == 5
        assert len(set(names)) == 5

    def test_weighted_total_equals_sum(self):
        report = evaluate(build_sample_inputs())
        manual = sum(d.weighted_score for d in report.dimensions)
        assert report.raw_total_score == pytest.approx(manual)


class TestThresholds:
    @pytest.mark.parametrize(
        "score,expected",
        [
            (95, "强烈建议买房"),
            (75, "偏向买房"),
            (50, "中立 / 个性化决策"),
            (30, "偏向租房"),
            (10, "强烈建议租房"),
        ],
    )
    def test_conclusion_mapping(self, score, expected):
        from house_advisor.decision import _conclusion

        assert _conclusion(score) == expected


class TestHardOverrides:
    def test_high_dti_override(self):
        inputs = build_sample_inputs()
        bad_finance = replace(
            inputs.finance,
            household_annual_income_wan=12.0,
            down_payment_wan=20.0,
        )
        report = evaluate(replace(inputs, finance=bad_finance))
        assert report.total_score <= HARD_OVERRIDE_CAP
        assert any("月供收入比" in r for r in report.triggered_overrides)

    def test_insufficient_down_payment_override(self):
        inputs = build_sample_inputs()
        bad_finance = replace(
            inputs.finance,
            liquid_assets_wan=50.0,
            down_payment_wan=120.0,
        )
        report = evaluate(replace(inputs, finance=bad_finance))
        assert report.total_score <= HARD_OVERRIDE_CAP
        assert any("首付不足" in r for r in report.triggered_overrides)

    def test_low_rent_short_holding_override(self):
        inputs = build_sample_inputs()
        bad_house = replace(inputs.house, annual_rent_wan=3.0, holding_years=3)
        report = evaluate(replace(inputs, house=bad_house))
        assert report.total_score <= HARD_OVERRIDE_CAP
        assert any("租售比" in r for r in report.triggered_overrides)

    def test_old_no_elevator_weak_demand_override(self):
        """楼龄>30 + 无电梯 + 租售比<2% 三个客观条件齐备 → 触发硬否决。"""

        inputs = build_sample_inputs()
        bad_house = replace(
            inputs.house,
            built_year=1980,
            has_elevator=False,
            annual_rent_wan=5.0,  # 5/350 ≈ 1.43% < 2%
            holding_years=10,  # 拉长持有，避开"短持有"硬否决
        )
        report = evaluate(replace(inputs, house=bad_house))
        assert report.total_score <= HARD_OVERRIDE_CAP
        assert any(
            "楼龄" in r and "无电梯" in r and "租售比" in r
            for r in report.triggered_overrides
        )

    def test_old_no_elevator_strong_demand_no_override(self):
        """楼龄>30 + 无电梯 但 租金水平高（说明地段有需求） → 不触发硬否决。"""

        inputs = build_sample_inputs()
        h = replace(
            inputs.house,
            built_year=1980,
            has_elevator=False,
            annual_rent_wan=10.0,  # 10/350 ≈ 2.86% > 2%
            holding_years=10,
        )
        report = evaluate(replace(inputs, house=h))
        assert not any(
            "楼龄" in r and "无电梯" in r and "租售比" in r
            for r in report.triggered_overrides
        )


class TestCustomWeights:
    def test_investor_weights_changes_total(self):
        inputs = build_sample_inputs()
        default_report = evaluate(inputs)
        investor = Weights(
            capital_efficiency=0.40,
            cashflow_safety=0.25,
            depreciation_horizon=0.15,
            liquidity_risk=0.10,
            life_rigidity=0.10,
        )
        investor_report = evaluate(inputs, weights=investor)
        # 不同权重下总分一般会发生变化（除非各维度分数完全相同）
        assert default_report.total_score != pytest.approx(
            investor_report.total_score, abs=0.01
        )
