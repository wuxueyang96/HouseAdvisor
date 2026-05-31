"""Tests for strategy.py - bidding strategy generation."""

import pytest

pytest.importorskip("pydantic")

from house_advisor import market_schemas as schemas, market_strategy as strategy


def make_valuation(**overrides) -> schemas.ValuationResult:
    defaults = {
        "p25_unit_price_yuan": 65000,
        "p50_unit_price_yuan": 68000,
        "p75_unit_price_yuan": 71000,
        "fair_unit_price_range_yuan": [65000, 71000],
        "fair_total_price_range_wan": [580.0, 634.0],
        "median_fair_total_price_wan": 607.0,
        "target_unit_price_yuan": 69429,
        "target_total_price_wan": 620.0,
        "overpricing_pct_vs_p50": 0.02,
        "sample_count_total": 15,
        "sample_count_core": 10,
        "sample_count_sold": 5,
        "sample_count_active": 5,
        "warnings": [],
        "top_comparable_samples": [],
    }
    defaults.update(overrides)
    return schemas.ValuationResult(**defaults)


def make_trend(total_score=0.0) -> schemas.TrendScoreResult:
    return schemas.TrendScoreResult(
        city_trend_score=0,
        regional_heat_score=0,
        community_supply_score=0,
        price_momentum_score=0,
        product_scarcity_score=0,
        policy_finance_score=0,
        total_score=total_score,
        explanation=[],
    )


def make_target() -> schemas.TargetProperty:
    return schemas.TargetProperty(
        city="上海", district="闵行", area="古美", community="XX花园",
        total_price_wan=620, area_sqm=89.3, unit_price_yuan=69429,
        bedrooms=2, livingrooms=2, floor_type=schemas.FloorType.MIDDLE,
        total_floors=18, orientation="南北", build_year=2008,
        has_elevator=True, decoration=schemas.Decoration.NORMAL,
        tax_status=schemas.TaxStatus.MANWU_UNIQUE,
        defects=[], advantages=["near_subway"],
    )


BASIC_CONFIG = {
    "strategy": {
        "safety_margin": {
            "strong_bullish": {"min": 0.00, "max": 0.03, "default": 0.02},
            "mild_bullish": {"min": 0.02, "max": 0.05, "default": 0.04},
            "neutral": {"min": 0.04, "max": 0.07, "default": 0.06},
            "mild_bearish": {"min": 0.07, "max": 0.10, "default": 0.09},
            "strong_bearish": {"min": 0.10, "max": 0.15, "default": 0.12},
        },
        "first_offer_ratio": 0.97,
    },
}


class TestStrategy:
    def test_negative_3_gives_safety_margin_around_9(self):
        val = make_valuation()
        trend = make_trend(total_score=-3)
        target = make_target()
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert 6.0 <= result.safety_margin_pct <= 12.0
        assert result.market_view == "偏弱"

    def test_positive_7_gives_safety_margin_around_2(self):
        val = make_valuation()
        trend = make_trend(total_score=7)
        target = make_target()
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert -1.0 <= result.safety_margin_pct <= 5.0
        assert "偏强" in result.market_view

    def test_price_above_p75_generates_warning(self):
        val = make_valuation(
            target_total_price_wan=700,  # Above p75 range
            fair_total_price_range_wan=[580.0, 634.0],
            median_fair_total_price_wan=607.0,
        )
        trend = make_trend(total_score=0)
        target = make_target()
        target.total_price_wan = 700
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert any("不建议追价" in rn for rn in result.risk_notes) or "偏高" in str(result.risk_notes)

    def test_strong_bearish_gives_high_safety_margin(self):
        val = make_valuation()
        trend = make_trend(total_score=-10)
        target = make_target()
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert result.safety_margin_pct >= 10.0

    def test_first_offer_less_than_highest_acceptable(self):
        val = make_valuation()
        trend = make_trend(total_score=0)
        target = make_target()
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert result.first_offer_price_wan < result.highest_acceptable_price_wan

    def test_negotiation_advice_nonempty(self):
        val = make_valuation()
        trend = make_trend(total_score=0)
        target = make_target()
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert len(result.negotiation_advice) > 0
        assert len(result.give_up_condition) > 0

    def test_low_valuation_gives_attractive_mark(self):
        val = make_valuation(
            target_total_price_wan=500,
            p25_unit_price_yuan=65000,
            fair_total_price_range_wan=[580.0, 634.0],
            median_fair_total_price_wan=607.0,
        )
        target = make_target()
        target.total_price_wan = 500
        trend = make_trend(total_score=0)
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert any("吸引力" in rn for rn in result.risk_notes)

    def test_few_core_samples_adds_risk(self):
        val = make_valuation(sample_count_core=3)
        trend = make_trend(total_score=0)
        target = make_target()
        result = strategy.generate_strategy(val, trend, target, BASIC_CONFIG)
        assert any("不足" in rn for rn in result.risk_notes)
