"""Tests for weights.py - evidence weight calculations."""

from datetime import date

import pytest

pytest.importorskip("pydantic")

from house_advisor import market_schemas as schemas, market_weights as weights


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
        city="上海",
        district="闵行",
        area="古美",
        community="XX花园",
        total_price_wan=620,
        area_sqm=89.3,
        unit_price_yuan=69429,
        bedrooms=2,
        livingrooms=2,
        floor_type=schemas.FloorType.MIDDLE,
        total_floors=18,
        orientation="南北",
        build_year=2008,
        has_elevator=True,
        decoration=schemas.Decoration.NORMAL,
        tax_status=schemas.TaxStatus.MANWU_UNIQUE,
        defects=[],
        advantages=["near_subway"],
    )


def make_communities() -> list[schemas.CommunityRecord]:
    return [
        schemas.CommunityRecord(
            community="XX花园", city="上海", district="闵行", area="古美",
            quality_score=4, scarcity_score=1,
        ),
        schemas.CommunityRecord(
            community="XX公寓", city="上海", district="闵行", area="古美",
            quality_score=5, scarcity_score=1,
        ),
        schemas.CommunityRecord(
            community="YY花园", city="上海", district="闵行", area="古美",
            quality_score=3, scarcity_score=-1,
        ),
        schemas.CommunityRecord(
            community="BB名苑", city="上海", district="闵行", area="梅陇",
            quality_score=4, scarcity_score=0,
        ),
    ]


BASIC_CONFIG = {
    "weights": {
        "data_reliability": {"A": 1.0, "B": 0.8, "C": 0.4, "D": 0.2},
        "freshness": {"days_30": 1.0, "days_90": 0.8, "days_180": 0.6, "days_365": 0.4, "days_older": 0.2},
        "similarity": {"same_community_close": 1.0, "same_community_near": 0.8, "same_area_diff_community": 0.6, "same_district": 0.3, "other": 0.1},
        "status": {"sold": 1.0, "price_cut_listing": 0.5, "active_listing": 0.3, "delisted": 0.2, "rumor": 0.1},
        "outlier": {"normal": 1.0, "too_low_outlier": 0.3, "too_high_outlier": 0.3},
    },
}


class TestWeights:
    def test_data_reliability_a(self):
        sample = make_sample(data_grade=schemas.DataGrade.A)
        target = make_target()
        communities = make_communities()
        wb = weights.calculate_evidence_weight(sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        assert wb.data_reliability_weight == 1.0

    def test_data_reliability_d(self):
        sample = make_sample(data_grade=schemas.DataGrade.D)
        target = make_target()
        communities = make_communities()
        wb = weights.calculate_evidence_weight(sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        assert wb.data_reliability_weight == 0.2

    def test_sold_weight_greater_than_active(self):
        sold_sample = make_sample(status=schemas.ListingStatus.SOLD)
        active_sample = make_sample(status=schemas.ListingStatus.ACTIVE_LISTING)
        target = make_target()
        communities = make_communities()

        wb_sold = weights.calculate_evidence_weight(sold_sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        wb_active = weights.calculate_evidence_weight(active_sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)

        assert wb_sold.status_weight > wb_active.status_weight

    def test_recent_sample_greater_than_old(self):
        recent = make_sample(sold_date=date(2026, 1, 10))
        old = make_sample(sold_date=date(2024, 1, 1))
        target = make_target()
        communities = make_communities()

        wb_recent = weights.calculate_evidence_weight(recent, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        wb_old = weights.calculate_evidence_weight(old, target, communities, date(2026, 1, 15), BASIC_CONFIG)

        assert wb_recent.freshness_weight > wb_old.freshness_weight

    def test_same_community_greater_than_different_area(self):
        same_comm = make_sample(community="XX花园", area="古美")
        diff_area = make_sample(community="BB名苑", area="梅陇")
        target = make_target()
        communities = make_communities()

        wb_same = weights.calculate_evidence_weight(same_comm, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        wb_diff = weights.calculate_evidence_weight(diff_area, target, communities, date(2026, 1, 15), BASIC_CONFIG)

        assert wb_same.similarity_weight > wb_diff.similarity_weight

    def test_outlier_reduces_weight(self):
        normal = make_sample()
        outlier = make_sample(outlier_tag="too_low_outlier")
        target = make_target()
        communities = make_communities()

        wb_norm = weights.calculate_evidence_weight(normal, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        wb_out = weights.calculate_evidence_weight(outlier, target, communities, date(2026, 1, 15), BASIC_CONFIG)

        assert wb_out.final_weight < wb_norm.final_weight

    def test_rumor_lowest_status_weight(self):
        rumor_sample = make_sample(status=schemas.ListingStatus.RUMOR, data_grade=schemas.DataGrade.D, sold_date=None)
        target = make_target()
        communities = make_communities()

        wb = weights.calculate_evidence_weight(rumor_sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        assert wb.status_weight == 0.1

    def test_freshness_days_30(self):
        sample = make_sample(sold_date=date(2026, 1, 1))
        target = make_target()
        communities = make_communities()

        wb = weights.calculate_evidence_weight(sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        assert wb.freshness_weight == 1.0

    def test_freshness_days_older_than_365(self):
        sample = make_sample(sold_date=date(2023, 12, 1))
        target = make_target()
        communities = make_communities()

        wb = weights.calculate_evidence_weight(sample, target, communities, date(2026, 1, 15), BASIC_CONFIG)
        assert wb.freshness_weight == 0.2
