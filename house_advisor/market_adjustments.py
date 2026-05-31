"""Unit price adjustments to bring sample listings to target property comparable basis."""

from __future__ import annotations

from typing import Any

from . import market_schemas as schemas
from .market_utils import clamp


def adjust_unit_price(
    sample: schemas.CleanedListing,
    target: schemas.TargetProperty,
    config: dict[str, Any],
) -> schemas.AdjustmentResult:
    """Adjust sample unit price to be comparable with target property.

    Returns AdjustmentResult with adjusted price and reasons.
    """
    adj_cfg = config.get("adjustments", {})
    floor_cfg = adj_cfg.get("floor", {})
    deco_cfg = adj_cfg.get("decoration", {})
    tax_cfg = adj_cfg.get("tax", {})
    defect_cfg = adj_cfg.get("defect", {}).get("adjustments", {})
    advantage_cfg = adj_cfg.get("advantage", {}).get("adjustments", {})

    original = sample.unit_price_yuan
    total_pct = 0.0
    reasons: list[str] = []

    # --- Floor adjustment ---
    top_vs = floor_cfg.get("top_vs_non_top", 0.03)
    bottom_vs = floor_cfg.get("bottom_vs_non_bottom", 0.03)
    middle_vs = floor_cfg.get("middle_vs_extreme", -0.03)

    s_floor = sample.floor_type
    t_floor = target.floor_type
    if s_floor != schemas.FloorType.UNKNOWN and t_floor != schemas.FloorType.UNKNOWN:
        if s_floor == schemas.FloorType.TOP and t_floor != schemas.FloorType.TOP:
            total_pct += top_vs
            reasons.append(f"顶层样本相对非顶层目标上调 {top_vs*100:+.0f}%")
        elif s_floor == schemas.FloorType.BOTTOM and t_floor != schemas.FloorType.BOTTOM:
            total_pct += bottom_vs
            reasons.append(f"底层样本相对非底层目标上调 {bottom_vs*100:+.0f}%")
        elif s_floor == schemas.FloorType.MIDDLE and t_floor in (
            schemas.FloorType.TOP, schemas.FloorType.BOTTOM
        ):
            total_pct += middle_vs
            reasons.append(f"中间层样本相对顶/底层目标下调 {abs(middle_vs)*100:.0f}%")

    # --- Decoration adjustment ---
    level_map = deco_cfg.get("level_to_index", {})
    per_level = deco_cfg.get("per_level_pct", 0.01)
    max_deco = deco_cfg.get("max_adjustment_pct", 0.03)

    s_deco_level = level_map.get(sample.decoration.value, 2)
    t_deco_level = level_map.get(target.decoration.value, 2)
    deco_diff = s_deco_level - t_deco_level
    if deco_diff != 0:
        deco_adj = clamp(deco_diff * per_level, -max_deco, max_deco)
        if deco_adj != 0:
            total_pct -= deco_adj  # sample better -> lower price (negative adjustment)
            if deco_adj > 0:
                reasons.append(f"装修更好下调 {deco_adj*100:.0f}%")
            else:
                reasons.append(f"装修更差上调 {abs(deco_adj)*100:.0f}%")

    # --- Tax adjustment ---
    tax_discount = tax_cfg.get("manwu_unique_discount", 0.01)
    s_tax = sample.tax_status
    t_tax = target.tax_status
    if s_tax == schemas.TaxStatus.MANWU_UNIQUE and t_tax != schemas.TaxStatus.MANWU_UNIQUE:
        total_pct -= tax_discount
        reasons.append(f"满五唯一样本相对非满五唯一目标下调 {tax_discount*100:.0f}%")
    elif t_tax == schemas.TaxStatus.MANWU_UNIQUE and s_tax != schemas.TaxStatus.MANWU_UNIQUE:
        total_pct += tax_discount
        reasons.append(f"非满五唯一样本相对满五唯一目标上调 {tax_discount*100:.0f}%")

    # --- Defect adjustment (sample has defect, target doesn't -> sample should be cheaper -> negative adjustment on total_pct -> positive for adjusted price) ---
    for defect, adj_val in defect_cfg.items():
        if _has_defect(sample, defect) and not _has_defect_target(target, defect):
            total_pct += adj_val
            reasons.append(f"样本有 {defect} 缺陷而上调 {adj_val*100:.0f}%")

    # Special: no_elevator vs has_elevator
    if _has_defect(sample, "no_elevator") and target.has_elevator:
        # handled by the general loop, but ensure it's applied
        pass

    # --- Advantage adjustment (sample has advantage, target doesn't -> sample better -> negative on total_pct) ---
    for adv, adj_val in advantage_cfg.items():
        if adv in sample.advantages and adv not in target.advantages:
            total_pct += adj_val
            reasons.append(f"样本有 {adv} 优势而下调 {abs(adj_val)*100:.0f}%")

    # Clamp total adjustment
    total_pct = clamp(total_pct, -0.30, 0.30)
    warning_pct = adj_cfg.get("total_adjustment_warning_pct", 0.10)
    exclude_pct = adj_cfg.get("total_adjustment_exclude_pct", 0.15)
    if abs(total_pct) > exclude_pct:
        reasons.append(f"总调整幅度超过 {exclude_pct*100:.0f}%，默认仅作参考样本")
    elif abs(total_pct) > warning_pct:
        reasons.append(f"总调整幅度超过 {warning_pct*100:.0f}%，需谨慎解释")

    adjusted_price = original * (1 + total_pct)

    return schemas.AdjustmentResult(
        original_unit_price_yuan=original,
        adjusted_unit_price_yuan=round(adjusted_price, 2),
        total_adjustment_pct=round(total_pct, 4),
        reasons=reasons,
    )


def _has_defect(sample: schemas.CleanedListing, defect: str) -> bool:
    return defect in sample.defects


def _has_defect_target(target: schemas.TargetProperty, defect: str) -> bool:
    return defect in target.defects
