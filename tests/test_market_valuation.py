"""Tests for valuation.py - fair price estimation."""

from datetime import date

import pytest

pytest.importorskip("numpy")
pytest.importorskip("pydantic")

import numpy as np

from house_advisor import market_schemas as schemas, market_valuation as valuation


class TestWeightedStats:
    def test_weighted_median_simple(self):
        values = np.array([1, 2, 3, 4, 5], dtype=float)
        weights = np.array([1, 1, 1, 1, 1], dtype=float)
        result = valuation.weighted_median(values, weights)
        assert result == 3.0

    def test_weighted_median_with_skewed_weights(self):
        values = np.array([10, 20, 30], dtype=float)
        weights = np.array([9, 1, 1], dtype=float)
        result = valuation.weighted_median(values, weights)
        assert result == 10.0

    def test_weighted_median_empty(self):
        result = valuation.weighted_median(np.array([]), np.array([]))
        assert result == 0.0

    def test_weighted_quantile_basic(self):
        values = np.array([10, 20, 30, 40, 50], dtype=float)
        weights = np.array([1, 1, 1, 1, 1], dtype=float)
        q25, q50, q75 = valuation.weighted_quantile(values, weights, [0.25, 0.50, 0.75])
        assert q50 == 30.0

    def test_weighted_quantile_empty(self):
        results = valuation.weighted_quantile(np.array([]), np.array([]), [0.25, 0.50])
        assert results == [0.0, 0.0]


def make_sample(**overrides) -> schemas.CleanedListing:
    defaults = {
        "record_id": "T001",
        "record_date": date(2025, 12, 15),
        "city": "上海",
        "district": "闵行",
        "area": "古美",
        "community": "XX花园",
        "source": "beike",
        "status": schemas.ListingStatus.SOLD,
        "data_grade": schemas.DataGrade.A,
        "total_price_wan": 600,
        "area_sqm": 89,
        "unit_price_yuan": 67415,
        "bedrooms": 2,
        "livingrooms": 2,
        "floor_type": schemas.FloorType.MIDDLE,
        "total_floors": 18,
        "orientation": "南北",
        "build_year": 2008,
        "has_elevator": True,
        "decoration": schemas.Decoration.NORMAL,
        "listing_date": date(2025, 9, 1),
        "sold_date": date(2025, 12, 15),
        "last_price_cut_wan": None,
        "price_cut_count": None,
        "tax_status": schemas.TaxStatus.MANWU_UNIQUE,
        "defects": [],
        "advantages": ["near_subway"],
        "notes": "",
        "outlier_tag": "normal",
    }
    defaults.update(overrides)
    return schemas.CleanedListing(**defaults)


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


def make_community() -> schemas.CommunityRecord:
    return schemas.CommunityRecord(
        community="XX花园", city="上海", district="闵行", area="古美",
        quality_score=4, scarcity_score=1,
    )


BASIC_CONFIG = {
    "valuation": {
        "min_core_samples": 3,
        "min_sold_samples": 2,
        "core_min_weight": 0.15,
        "listing_discount_pct": 0.0,
    },
    "adjustments": {
        "total_adjustment_exclude_pct": 0.15,
        "floor": {
            "top_vs_non_top": 0.03,
            "bottom_vs_non_bottom": 0.03,
            "middle_vs_extreme": -0.03,
        },
        "decoration": {
            "level_to_index": {"rough": 0, "simple": 1, "normal": 2, "good": 3, "luxury": 4, "unknown": 2},
            "per_level_pct": 0.01,
            "max_adjustment_pct": 0.03,
        },
        "tax": {"manwu_unique_discount": 0.01},
        "defect": {"adjustments": {"street_noise": 0.03, "poor_lighting": 0.03, "bad_layout": 0.02, "no_elevator": 0.05}},
        "advantage": {"adjustments": {"good_view": -0.02, "rare_layout": -0.02, "near_subway": -0.02}},
    },
    "weights": {
        "data_reliability": {"A": 1.0, "B": 0.8, "C": 0.4, "D": 0.2},
        "freshness": {"days_30": 1.0, "days_90": 0.8, "days_180": 0.6, "days_365": 0.4, "days_older": 0.2},
        "similarity": {"same_community_close": 1.0, "same_community_near": 0.8, "same_area_diff_community": 0.6, "same_district": 0.3, "other": 0.1},
        "status": {"sold": 1.0, "price_cut_listing": 0.5, "active_listing": 0.3, "delisted": 0.2, "rumor": 0.1},
        "outlier": {"normal": 1.0, "too_low_outlier": 0.3, "too_high_outlier": 0.3},
    },
}


class TestEstimateFairPrice:
    def test_returns_valuation_result(self):
        listings = [
            make_sample(record_id="L1", unit_price_yuan=67000),
            make_sample(record_id="L2", unit_price_yuan=68000),
            make_sample(record_id="L3", unit_price_yuan=69000),
        ]
        target = make_target()
        communities = [make_community()]
        result = valuation.estimate_fair_price(listings, target, communities, BASIC_CONFIG)
        assert isinstance(result, schemas.ValuationResult)
        assert result.sample_count_total == 3
        assert result.p25_unit_price_yuan > 0

    def test_sold_price_has_higher_weight(self):
        listings = [
            make_sample(record_id="L1", unit_price_yuan=60000, status=schemas.ListingStatus.ACTIVE_LISTING, data_grade=schemas.DataGrade.B),
            make_sample(record_id="L2", unit_price_yuan=68000, status=schemas.ListingStatus.SOLD, data_grade=schemas.DataGrade.A),
            make_sample(record_id="L3", unit_price_yuan=70000, status=schemas.ListingStatus.SOLD, data_grade=schemas.DataGrade.A),
        ]
        target = make_target()
        communities = [make_community()]
        result = valuation.estimate_fair_price(listings, target, communities, BASIC_CONFIG)
        # With two strong sold samples at 68000/70000, median should be close to sell prices
        assert result.p50_unit_price_yuan >= 68000

    def test_warning_when_core_samples_insufficient(self):
        listings = [
            make_sample(record_id="L1", unit_price_yuan=67000),
        ]
        target = make_target()
        communities = [make_community()]
        result = valuation.estimate_fair_price(listings, target, communities, BASIC_CONFIG)
        assert len(result.warnings) > 0
        assert any("核心样本不足" in w for w in result.warnings)

    def test_warning_when_sold_samples_insufficient(self):
        listings = [
            make_sample(record_id="L1", unit_price_yuan=67000, status=schemas.ListingStatus.ACTIVE_LISTING),
            make_sample(record_id="L2", unit_price_yuan=68000, status=schemas.ListingStatus.ACTIVE_LISTING),
            make_sample(record_id="L3", unit_price_yuan=69000, status=schemas.ListingStatus.PRICE_CUT_LISTING),
        ]
        target = make_target()
        communities = [make_community()]
        result = valuation.estimate_fair_price(listings, target, communities, BASIC_CONFIG)
        assert any("成交样本不足" in w for w in result.warnings)

    def test_overpricing_pct_correct(self):
        listings = [
            make_sample(record_id="L1", unit_price_yuan=65000, data_grade=schemas.DataGrade.A),
            make_sample(record_id="L2", unit_price_yuan=66000, data_grade=schemas.DataGrade.A),
            make_sample(record_id="L3", unit_price_yuan=67000, data_grade=schemas.DataGrade.A),
        ]
        target = make_target()
        target.unit_price_yuan = 75000  # Overpriced
        communities = [make_community()]
        result = valuation.estimate_fair_price(listings, target, communities, BASIC_CONFIG)
        assert result.overpricing_pct_vs_p50 > 0

    def test_top_comparable_samples_returned(self):
        listings = [
            make_sample(record_id="L1", unit_price_yuan=67000),
            make_sample(record_id="L2", unit_price_yuan=68000),
            make_sample(record_id="L3", unit_price_yuan=69000),
        ]
        target = make_target()
        communities = [make_community()]
        result = valuation.estimate_fair_price(listings, target, communities, BASIC_CONFIG)
        assert len(result.top_comparable_samples) > 0
        assert isinstance(result.top_comparable_samples[0], schemas.ComparableSample)
