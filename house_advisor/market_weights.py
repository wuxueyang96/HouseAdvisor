"""Evidence weight calculation for listing samples."""

from __future__ import annotations

from datetime import date
from typing import Any

from . import market_schemas as schemas


def calculate_evidence_weight(
    sample: schemas.CleanedListing,
    target: schemas.TargetProperty,
    communities: list[schemas.CommunityRecord],
    valuation_date: date,
    config: dict[str, Any],
) -> schemas.WeightBreakdown:
    """Calculate evidence weight for a listing sample.

    final_weight = data_reliability * freshness * similarity * status * outlier
    """
    w_cfg = config.get("weights", {})

    # --- Data reliability weight ---
    dr_cfg = w_cfg.get("data_reliability", {})
    dr_weight = dr_cfg.get(sample.data_grade.value, 0.4)

    # --- Freshness weight ---
    fresh_cfg = w_cfg.get("freshness", {})
    sample_date = sample.sold_date or sample.record_date
    days_old = (valuation_date - sample_date).days
    if days_old <= 30:
        fresh_weight = fresh_cfg.get("days_30", 1.0)
    elif days_old <= 90:
        fresh_weight = fresh_cfg.get("days_90", 0.8)
    elif days_old <= 180:
        fresh_weight = fresh_cfg.get("days_180", 0.6)
    elif days_old <= 365:
        fresh_weight = fresh_cfg.get("days_365", 0.4)
    else:
        fresh_weight = fresh_cfg.get("days_older", 0.2)

    # --- Similarity weight ---
    sim_cfg = w_cfg.get("similarity", {})
    sim_weight, sim_level = _calculate_similarity(sample, target, communities, sim_cfg)

    # --- Status weight ---
    status_cfg = w_cfg.get("status", {})
    status_weight = status_cfg.get(sample.status.value, 0.3)

    # --- Outlier weight ---
    outlier_cfg = w_cfg.get("outlier", {})
    outlier_weight = outlier_cfg.get(sample.outlier_tag, 1.0)

    final_weight = dr_weight * fresh_weight * sim_weight * status_weight * outlier_weight
    final_weight = round(final_weight, 4)

    return schemas.WeightBreakdown(
        data_reliability_weight=dr_weight,
        freshness_weight=fresh_weight,
        similarity_weight=sim_weight,
        status_weight=status_weight,
        outlier_weight=outlier_weight,
        final_weight=final_weight,
        valuation_date=valuation_date,
        days_old=days_old,
        similarity_level=sim_level,
        excluded=False,
        exclusion_reason="",
    )


def _calculate_similarity(
    sample: schemas.CleanedListing,
    target: schemas.TargetProperty,
    communities: list[schemas.CommunityRecord],
    sim_cfg: dict[str, float],
) -> tuple[float, str]:
    """Calculate similarity weight based on spatial/temporal proximity."""

    same_community = sample.community == target.community
    same_area = sample.area == target.area
    same_district = sample.district == target.district

    if same_community:
        area_diff_pct = abs(sample.area_sqm - target.area_sqm) / max(target.area_sqm, 1)
        if area_diff_pct <= 0.10 and sample.bedrooms == target.bedrooms:
            return sim_cfg.get("same_community_close", 1.0), "same_community_close"
        if area_diff_pct <= 0.20:
            return sim_cfg.get("same_community_near", 0.8), "same_community_near"

        return sim_cfg.get("same_community_near", 0.8), "same_community_near"

    # Different community, check if same area and quality score difference
    if same_area:
        sample_quality = _get_community_quality(sample.community, communities, 3)
        target_quality = _get_community_quality(target.community, communities, 3)
        if abs(sample_quality - target_quality) <= 1:
            return sim_cfg.get("same_area_diff_community", 0.6), "same_area_diff_community"

    if same_district:
        return sim_cfg.get("same_district", 0.3), "same_district"

    return sim_cfg.get("other", 0.1), "other"


def _get_community_quality(
    community_name: str,
    communities: list[schemas.CommunityRecord],
    default: int,
) -> int:
    """Get quality_score for a community by name."""
    for c in communities:
        if c.community == community_name:
            return c.quality_score
    return default
