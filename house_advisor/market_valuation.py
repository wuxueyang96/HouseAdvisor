"""Fair price estimation using weighted quantiles of adjusted comparable listings."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

from . import market_schemas as schemas
from .market_adjustments import adjust_unit_price
from .market_weights import calculate_evidence_weight


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    """Compute weighted median."""
    if len(values) == 0 or np.sum(weights) == 0:
        return 0.0

    idx = np.argsort(values)
    values_sorted = values[idx]
    weights_sorted = weights[idx]

    cumsum = np.cumsum(weights_sorted)
    midpoint = cumsum[-1] / 2.0

    median_idx = np.searchsorted(cumsum, midpoint)
    if median_idx >= len(values_sorted):
        median_idx = len(values_sorted) - 1

    return float(values_sorted[median_idx])


def weighted_quantile(
    values: np.ndarray, weights: np.ndarray, quantiles: list[float]
) -> list[float]:
    """Compute weighted quantiles. quantiles in [0, 1]."""
    if len(values) == 0 or np.sum(weights) == 0:
        return [0.0] * len(quantiles)

    idx = np.argsort(values)
    values_sorted = values[idx]
    weights_sorted = weights[idx]
    cumsum = np.cumsum(weights_sorted)
    total = cumsum[-1]

    results = []
    for q in quantiles:
        target = q * total
        qi = np.searchsorted(cumsum, target)
        if qi >= len(values_sorted):
            qi = len(values_sorted) - 1
        results.append(float(values_sorted[qi]))

    return results


def estimate_fair_price(
    listings: list[schemas.CleanedListing],
    target: schemas.TargetProperty,
    communities: list[schemas.CommunityRecord],
    config: dict[str, Any],
    valuation_date: date | None = None,
) -> schemas.ValuationResult:
    """Estimate fair price range for target property using comparable listings.

    Steps:
    1. For each listing, adjust unit price to target comparable basis
    2. Calculate evidence weight
    3. Filter core samples (weight >= threshold, adjustment within bounds)
    4. Compute weighted P25/P50/P75
    """
    if valuation_date is None:
        valuation_date = date.today()

    val_cfg = config.get("valuation", {})
    core_min_weight = val_cfg.get("core_min_weight", 0.15)
    min_core_samples = val_cfg.get("min_core_samples", 8)
    min_sold_samples = val_cfg.get("min_sold_samples", 3)
    listing_discount_pct = val_cfg.get("listing_discount_pct", 0.0)
    adj_cfg = config.get("adjustments", {})
    max_adj_pct = adj_cfg.get("total_adjustment_exclude_pct", 0.15)

    adjusted_prices: list[float] = []
    weights: list[float] = []
    samples_info: list[dict] = []
    core_count = 0
    sold_count = 0
    active_count = 0

    for sample in listings:
        adj_result = adjust_unit_price(sample, target, config)
        wb = calculate_evidence_weight(sample, target, communities, valuation_date, config)
        adjusted_price = adj_result.adjusted_unit_price_yuan
        reasons = list(adj_result.reasons)

        if (
            listing_discount_pct
            and sample.status
            in (schemas.ListingStatus.ACTIVE_LISTING, schemas.ListingStatus.PRICE_CUT_LISTING)
        ):
            adjusted_price = round(adjusted_price * (1 - listing_discount_pct), 2)
            reasons.append(f"挂牌样本按配置额外折扣 {listing_discount_pct*100:.1f}%")

        # Determine if core
        is_core = (
            wb.final_weight >= core_min_weight
            and abs(adj_result.total_adjustment_pct) <= max_adj_pct
            and sample.status != schemas.ListingStatus.RUMOR
        )

        # If no core samples exist, allow rumor samples
        if not is_core and sample.status == schemas.ListingStatus.RUMOR:
            is_core = wb.final_weight >= core_min_weight and abs(adj_result.total_adjustment_pct) <= max_adj_pct

        if is_core:
            core_count += 1

        if sample.status == schemas.ListingStatus.SOLD:
            sold_count += 1
        elif sample.status in (
            schemas.ListingStatus.ACTIVE_LISTING,
            schemas.ListingStatus.PRICE_CUT_LISTING,
        ):
            active_count += 1

        adjusted_prices.append(adjusted_price)
        weights.append(wb.final_weight)

        samples_info.append({
            "record_id": sample.record_id,
            "community": sample.community,
            "status": sample.status.value,
            "original_unit_price_yuan": adj_result.original_unit_price_yuan,
            "adjusted_unit_price_yuan": adjusted_price,
            "weight": wb.final_weight,
            "reasons": "; ".join(reasons) if reasons else "无调整",
            "is_core": is_core,
        })

    total_count = len(adjusted_prices)

    warnings: list[str] = []
    if core_count < min_core_samples:
        warnings.append(f"核心样本不足 ({core_count} < {min_core_samples})，结论应保守")
    if sold_count < min_sold_samples:
        warnings.append(f"成交样本不足 ({sold_count} < {min_sold_samples})，挂牌价影响较大")

    # Filter to core samples for valuation
    core_mask = np.array([s["is_core"] for s in samples_info])
    if np.sum(core_mask) == 0:
        # Fallback: use all samples
        core_mask = np.ones(len(samples_info), dtype=bool)
        warnings.append("无核心样本，使用全部样本")

    core_prices = np.array(adjusted_prices)[core_mask]
    core_weights = np.array(weights)[core_mask]

    q25, q50, q75 = weighted_quantile(core_prices, core_weights, [0.25, 0.50, 0.75])

    area = target.area_sqm
    fair_total_low = round(q25 * area / 10000, 2)
    fair_total_high = round(q75 * area / 10000, 2)
    median_total = round(q50 * area / 10000, 2)

    overpricing = round((target.unit_price_yuan - q50) / q50, 4) if q50 else 0.0

    # Top comparable samples
    comparable_source = [s for s in samples_info if s["is_core"]] or samples_info
    top_samples = sorted(comparable_source, key=lambda x: x["weight"], reverse=True)[:10]
    comparable_list = [
        schemas.ComparableSample(
            record_id=s["record_id"],
            community=s["community"],
            status=s["status"],
            original_unit_price_yuan=s["original_unit_price_yuan"],
            adjusted_unit_price_yuan=s["adjusted_unit_price_yuan"],
            weight=s["weight"],
            reasons=s["reasons"],
        )
        for s in top_samples
    ]

    return schemas.ValuationResult(
        p25_unit_price_yuan=round(q25, 2),
        p50_unit_price_yuan=round(q50, 2),
        p75_unit_price_yuan=round(q75, 2),
        fair_unit_price_range_yuan=[round(q25, 2), round(q75, 2)],
        fair_total_price_range_wan=[fair_total_low, fair_total_high],
        median_fair_total_price_wan=median_total,
        target_unit_price_yuan=target.unit_price_yuan,
        target_total_price_wan=target.total_price_wan,
        overpricing_pct_vs_p50=round(overpricing, 4),
        sample_count_total=total_count,
        sample_count_core=core_count,
        sample_count_sold=sold_count,
        sample_count_active=active_count,
        warnings=warnings,
        top_comparable_samples=comparable_list,
    )
