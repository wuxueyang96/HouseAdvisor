"""Tests for scoring.py - trend scoring."""

from datetime import date

import pytest

pytest.importorskip("numpy")
pytest.importorskip("pydantic")

from house_advisor import market_schemas as schemas, market_scoring as scoring


def make_monthly(city="上海", district="闵行", area="古美", month=date(2025, 12, 1),
                 mom=None, txn=None, policy=0):
    return schemas.MonthlyMarket(
        month=month,
        city=city,
        district=district,
        area=area,
        city_secondary_mom_pct=mom,
        area_transaction_count=txn,
        policy_score=policy,
    )


def make_weekly(community="XX花园", week=date(2025, 12, 15), active=10, price_cut=2,
                lowest=67000, median_p=70000):
    return schemas.WeeklyTracking(
        week_start=week,
        community=community,
        active_listing_count=active,
        same_type_listing_count=5,
        new_listing_count=1,
        delisted_count=1,
        price_cut_count=price_cut,
        avg_price_cut_pct=3.0,
        lowest_unit_price_yuan=lowest,
        median_listing_unit_price_yuan=median_p,
    )


def make_target():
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
    "scoring": {
        "city_trend": {"recent_months": 3},
        "regional_heat": {"recent_months": 3, "baseline_months": 12,
                          "heat_ratio_high": 1.3, "heat_ratio_medium_high": 1.1,
                          "heat_ratio_medium_low": 0.9, "heat_ratio_low": 0.7},
        "community_supply": {"weeks": 4,
                             "months_to_clear": {"lt_3": 2, "g3_l6": 1, "g6_l9": 0, "g9_l12": -1, "gt_12": -2},
                             "price_cut_ratio": {"lt_15": 1, "g15_l30": 0, "g30_l50": -1, "gt_50": -2},
                             "lowest_price_trend": {"decreasing": -1, "stable": 0, "increasing": 1}},
        "price_momentum": {"recent_months": 3, "baseline_months": 6,
                           "up_gt_3": 2, "up_1_to_3": 1, "flat": 0,
                           "down_1_to_3": -1, "down_gt_3": -2},
    },
}


class TestCityTrend:
    def test_continuous_decline_gives_negative(self):
        monthly = [
            make_monthly(mom=-0.002, month=date(2025, 10, 1)),
            make_monthly(mom=-0.003, month=date(2025, 11, 1)),
            make_monthly(mom=-0.005, month=date(2025, 12, 1)),  # expanding decline
        ]
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], monthly, [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.city_trend_score < 0

    def test_positive_trend_gives_positive(self):
        monthly = [
            make_monthly(mom=0.001, month=date(2025, 10, 1)),
            make_monthly(mom=0.002, month=date(2025, 11, 1)),
            make_monthly(mom=0.003, month=date(2025, 12, 1)),
        ]
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], monthly, [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.city_trend_score > 0

    def test_no_data_returns_zero(self):
        monthly = []
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], monthly, [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.city_trend_score == 0.0


class TestRegionalHeat:
    def test_heat_ratio_above_1_3_gives_plus_2(self):
        monthly = [
            make_monthly(txn=30, month=date(2025, i + 1, 1)) for i in range(12)
        ]
        # Recent 3 months have higher txn
        for m in monthly[-3:]:
            m.area_transaction_count = 60
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], monthly, [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.regional_heat_score == 2.0

    def test_no_transaction_data_returns_zero(self):
        monthly = []
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], monthly, [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.regional_heat_score == 0.0


class TestCommunitySupply:
    def test_high_months_to_clear_gives_negative(self):
        weekly = [
            make_weekly(active=20, price_cut=0, lowest=67000, week=date(2025, 12, i * 7 + 1))
            for i in range(4)
        ]
        target = make_target()
        # No sold listings -> months_to_clear = inf
        result = scoring.compute_trend_score(
            target, weekly, [], [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.community_supply_score <= 0

    def test_high_price_cut_ratio_gives_negative(self):
        weekly = [
            make_weekly(active=5, price_cut=4, lowest=67000, week=date(2025, 12, i * 7 + 1))
            for i in range(4)
        ]
        target = make_target()
        result = scoring.compute_trend_score(
            target, weekly, [], [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        # High price cut ratio
        assert result.community_supply_score < 0

    def test_decreasing_lowest_price_gives_negative(self):
        weekly = [
            make_weekly(active=10, price_cut=0, lowest=70000, week=date(2025, 12, 1)),
            make_weekly(active=10, price_cut=0, lowest=69000, week=date(2025, 12, 8)),
            make_weekly(active=10, price_cut=0, lowest=68000, week=date(2025, 12, 15)),
            make_weekly(active=10, price_cut=0, lowest=67000, week=date(2025, 12, 22)),
        ]
        target = make_target()
        result = scoring.compute_trend_score(
            target, weekly, [], [], [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.community_supply_score < 0


class TestProductScarcity:
    def test_positive_scarcity_gives_positive_score(self):
        communities = [
            schemas.CommunityRecord(
                community="XX花园", city="上海", district="闵行", area="古美",
                scarcity_score=2,
            )
        ]
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], [], communities, [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.product_scarcity_score == 2.0

    def test_negative_scarcity_gives_negative_score(self):
        communities = [
            schemas.CommunityRecord(
                community="XX花园", city="上海", district="闵行", area="古美",
                scarcity_score=-2,
            )
        ]
        target = make_target()
        result = scoring.compute_trend_score(
            target, [], [], communities, [], None, date(2026, 1, 15), BASIC_CONFIG
        )
        assert result.product_scarcity_score == -2.0
