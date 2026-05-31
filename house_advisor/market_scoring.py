"""Trend scoring: evaluate market trends for the target property area."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

from . import market_schemas as schemas
from .market_utils import clamp


def _subtract_months(d: date, n: int) -> date:
    """Subtract n months from a date, clamping day to valid range."""
    total_months = d.year * 12 + d.month - 1 - n
    y, m = divmod(total_months, 12)
    m += 1
    import calendar
    max_day = calendar.monthrange(y, m)[1]
    return date(y, m, min(d.day, max_day))


def compute_trend_score(
    target: schemas.TargetProperty,
    weekly_tracking: list[schemas.WeeklyTracking],
    monthly_market: list[schemas.MonthlyMarket],
    communities: list[schemas.CommunityRecord],
    listings: list[schemas.CleanedListing],
    adjusted_prices: list[float] | None,
    valuation_date: date,
    config: dict[str, Any],
) -> schemas.TrendScoreResult:
    """Compute the trend score (-10 to +10) for the target property.

    Components:
      A. city_trend_score: -2 to +2
      B. regional_heat_score: -2 to +2
      C. community_supply_score: -3 to +3
      D. price_momentum_score: -2 to +2
      E. product_scarcity_score: -2 to +2
      F. policy_finance_score: -1 to +1
    """
    scoring_cfg = config.get("scoring", {})
    explanation: list[str] = []

    # A. City trend
    cts, cts_expl = _city_trend(target, monthly_market, scoring_cfg, valuation_date)
    explanation.extend(cts_expl)

    # B. Regional heat
    rhs, rhs_expl = _regional_heat(target, monthly_market, scoring_cfg, valuation_date)
    explanation.extend(rhs_expl)

    # C. Community supply
    css, css_expl = _community_supply(target, weekly_tracking, listings, scoring_cfg, valuation_date)
    explanation.extend(css_expl)

    # D. Price momentum
    pms, pms_expl = _price_momentum(target, listings, adjusted_prices, scoring_cfg, valuation_date)
    explanation.extend(pms_expl)

    # E. Product scarcity
    pss, pss_expl = _product_scarcity(target, communities)
    explanation.extend(pss_expl)

    # F. Policy finance
    pfs, pfs_expl = _policy_finance(target, monthly_market, valuation_date)
    explanation.extend(pfs_expl)

    total = cts + rhs + css + pms + pss + pfs
    total = round(total, 1)

    return schemas.TrendScoreResult(
        city_trend_score=cts,
        regional_heat_score=rhs,
        community_supply_score=css,
        price_momentum_score=pms,
        product_scarcity_score=pss,
        policy_finance_score=pfs,
        total_score=total,
        explanation=explanation,
    )


def _city_trend(
    target: schemas.TargetProperty,
    monthly_market: list[schemas.MonthlyMarket],
    scoring_cfg: dict[str, Any],
    valuation_date: date,
) -> tuple[float, list[str]]:
    recent_n = scoring_cfg.get("city_trend", {}).get("recent_months", 3)

    # Filter relevant months for target city
    city_data = [
        m for m in monthly_market
        if m.city == target.city
        and m.month <= valuation_date
        and m.city_secondary_mom_pct is not None
    ]
    city_data.sort(key=lambda m: m.month)

    if not city_data:
        return 0.0, ["城市趋势: 数据不足，得 0 分"]

    # Get last N months relative to valuation_date
    recent = city_data[-recent_n:] if len(city_data) >= recent_n else city_data

    if len(recent) < 2:
        return 0.0, ["城市趋势: 数据不足（少于2个月），得 0 分"]

    mom_values = [m.city_secondary_mom_pct for m in recent if m.city_secondary_mom_pct is not None]
    if not mom_values:
        return 0.0, ["城市趋势: 数据不足，得 0 分"]

    avg_mom = sum(mom_values) / len(mom_values)

    if len(mom_values) >= 3:
        all_positive = all(v > 0 for v in mom_values)
        all_negative = all(v < 0 for v in mom_values)
        expanding_up = all_positive and mom_values[-1] >= mom_values[-2]
        expanding_down = all_negative and mom_values[-1] <= mom_values[-2]

        if expanding_up:
            return 2.0, [f"城市趋势: 近{len(mom_values)}个月环比连续为正且末月不弱于前月，+2 (月均 {avg_mom:.2f}%)"]
        if expanding_down:
            return -2.0, [f"城市趋势: 近{len(mom_values)}个月环比连续为负且跌幅扩大，-2 (月均 {avg_mom:.2f}%)"]

    if avg_mom > 0:
        return 1.0, [f"城市趋势: 近{len(mom_values)}个月环比均值 > 0，+1 (月均 {avg_mom:.2f}%)"]
    elif avg_mom < 0:
        return -1.0, [f"城市趋势: 近{len(mom_values)}个月环比均值 < 0，-1 (月均 {avg_mom:.2f}%)"]
    else:
        return 0.0, [f"城市趋势: 近{len(mom_values)}个月环比均值 ≈ 0，0 (月均 {avg_mom:.2f}%)"]


def _regional_heat(
    target: schemas.TargetProperty,
    monthly_market: list[schemas.MonthlyMarket],
    scoring_cfg: dict[str, Any],
    valuation_date: date,
) -> tuple[float, list[str]]:
    heat_cfg = scoring_cfg.get("regional_heat", {})
    recent_n = heat_cfg.get("recent_months", 3)
    baseline_n = heat_cfg.get("baseline_months", 12)

    area_data = sorted(
        [
            m for m in monthly_market
            if m.area == target.area and m.city == target.city and m.month <= valuation_date
        ],
        key=lambda m: m.month,
    )
    district_data = sorted(
        [
            m for m in monthly_market
            if m.district == target.district and m.city == target.city and m.month <= valuation_date
        ],
        key=lambda m: m.month,
    )

    # Prefer area transaction count
    source_data = area_data if area_data else district_data
    label = target.area if area_data else target.district

    if not source_data:
        return 0.0, ["区域热度: 数据不足，得 0 分"]

    txn_key = "area_transaction_count" if area_data else "district_transaction_count"
    txns = [
        (m.month, getattr(m, txn_key))
        for m in source_data
        if getattr(m, txn_key) is not None
    ]
    if len(txns) < recent_n:
        return 0.0, [f"区域热度: {label} 成交数据不足，得 0 分"]

    recent_txns = txns[-recent_n:]
    all_txns = txns[-baseline_n:] if len(txns) >= baseline_n else txns

    recent_avg = sum(t for _, t in recent_txns) / len(recent_txns)
    baseline_avg = sum(t for _, t in all_txns) / len(all_txns)

    if baseline_avg == 0:
        if recent_avg > 0:
            return 2.0, [f"区域热度: {label} 从无到有成交活跃，+2"]
        return 0.0, [f"区域热度: {label} 无成交数据，得 0 分"]

    heat_ratio = recent_avg / baseline_avg

    if heat_ratio > heat_cfg.get("heat_ratio_high", 1.3):
        return 2.0, [f"区域热度: {label} 近期成交热度比 {heat_ratio:.2f} > 1.3，+2"]
    elif heat_ratio > heat_cfg.get("heat_ratio_medium_high", 1.1):
        return 1.0, [f"区域热度: {label} 近期成交热度比 {heat_ratio:.2f}，+1"]
    elif heat_ratio >= heat_cfg.get("heat_ratio_medium_low", 0.9):
        return 0.0, [f"区域热度: {label} 近期成交热度比 {heat_ratio:.2f}，0"]
    elif heat_ratio >= heat_cfg.get("heat_ratio_low", 0.7):
        return -1.0, [f"区域热度: {label} 近期成交热度比 {heat_ratio:.2f}，-1"]
    else:
        return -2.0, [f"区域热度: {label} 近期成交热度比 {heat_ratio:.2f} < 0.7，-2"]


def _community_supply(
    target: schemas.TargetProperty,
    weekly_tracking: list[schemas.WeeklyTracking],
    listings: list[schemas.CleanedListing],
    scoring_cfg: dict[str, Any],
    valuation_date: date,
) -> tuple[float, list[str]]:
    supply_cfg = scoring_cfg.get("community_supply", {})
    weeks_n = supply_cfg.get("weeks", 4)
    mtc_cfg = supply_cfg.get("months_to_clear", {})
    pcr_cfg = supply_cfg.get("price_cut_ratio", {})
    lpt_cfg = supply_cfg.get("lowest_price_trend", {})
    stable_range_pct = lpt_cfg.get("stable_range_pct", 0.01)

    community_wt = sorted(
        [
            w for w in weekly_tracking
            if w.community == target.community and w.week_start <= valuation_date
        ],
        key=lambda w: w.week_start,
    )

    if not community_wt:
        return 0.0, ["小区供需: 无跟踪数据，得 0 分"]

    explanation: list[str] = []

    # Months to clear
    recent_wt = community_wt[-weeks_n:] if len(community_wt) >= weeks_n else community_wt
    current_active = recent_wt[-1].active_listing_count if recent_wt else 0

    # Monthly sold average from listings in last 6 months
    six_months_ago = date(valuation_date.year, valuation_date.month, 1)
    # Adjust 6 months back
    for _ in range(5):
        if six_months_ago.month == 1:
            six_months_ago = date(six_months_ago.year - 1, 12, 1)
        else:
            six_months_ago = date(six_months_ago.year, six_months_ago.month - 1, 1)

    sold_in_period = [
        l for l in listings
        if l.community == target.community
        and l.status == schemas.ListingStatus.SOLD
        and l.sold_date is not None
        and l.sold_date >= six_months_ago
    ]
    monthly_sold_avg = len(sold_in_period) / 6.0

    mtc_score = 0
    if monthly_sold_avg == 0:
        months_to_clear = float("inf")
        mtc_score = mtc_cfg.get("gt_12", -2)
        explanation.append(f"小区去化: 近6个月无成交，月均 0 套，得 {mtc_score}")
    else:
        months_to_clear = current_active / monthly_sold_avg
        if months_to_clear < 3:
            mtc_score = mtc_cfg.get("lt_3", 2)
        elif months_to_clear <= 6:
            mtc_score = mtc_cfg.get("g3_l6", 1)
        elif months_to_clear <= 9:
            mtc_score = mtc_cfg.get("g6_l9", 0)
        elif months_to_clear <= 12:
            mtc_score = mtc_cfg.get("g9_l12", -1)
        else:
            mtc_score = mtc_cfg.get("gt_12", -2)
        explanation.append(f"小区去化: 月均成交 {monthly_sold_avg:.1f} 套，挂牌 {current_active} 套，去化 {months_to_clear:.1f} 月，得 {mtc_score}")

    # Price cut ratio
    pc_total = sum(w.price_cut_count for w in recent_wt)
    pc_ratio = pc_total / max(current_active, 1)

    if pc_ratio < 0.15:
        pc_score = pcr_cfg.get("lt_15", 1)
    elif pc_ratio <= 0.30:
        pc_score = pcr_cfg.get("g15_l30", 0)
    elif pc_ratio <= 0.50:
        pc_score = pcr_cfg.get("g30_l50", -1)
    else:
        pc_score = pcr_cfg.get("gt_50", -2)
    explanation.append(f"小区降价比例: {pc_ratio*100:.0f}%，得 {pc_score}")

    # Lowest price trend
    lowest_prices = [w.lowest_unit_price_yuan for w in recent_wt if w.lowest_unit_price_yuan > 0]
    if len(lowest_prices) >= 3:
        first_price = lowest_prices[0]
        range_pct = (max(lowest_prices) - min(lowest_prices)) / first_price if first_price else 0.0
        if all(lowest_prices[i] < lowest_prices[i - 1] for i in range(1, len(lowest_prices))):
            lp_score = lpt_cfg.get("decreasing", -1)
            explanation.append(f"最低挂牌价连续下降，得 {lp_score}")
        elif all(lowest_prices[i] > lowest_prices[i - 1] for i in range(1, len(lowest_prices))):
            lp_score = lpt_cfg.get("increasing", 1)
            explanation.append(f"最低挂牌价连续上升，得 {lp_score}")
        elif range_pct <= stable_range_pct:
            lp_score = lpt_cfg.get("stable", 0)
            explanation.append(f"最低挂牌价基本稳定，得 {lp_score}")
        else:
            lp_score = 0
            explanation.append("最低挂牌价震荡，得 0")
    else:
        lp_score = 0
        explanation.append("最低挂牌价趋势: 数据不足，得 0")

    total = mtc_score + pc_score + lp_score
    total = clamp(total, -3.0, 3.0)
    return float(total), explanation


def _price_momentum(
    target: schemas.TargetProperty,
    listings: list[schemas.CleanedListing],
    adjusted_prices: list[float] | None,
    scoring_cfg: dict[str, Any],
    valuation_date: date,
) -> tuple[float, list[str]]:
    mom_cfg = scoring_cfg.get("price_momentum", {})
    recent_n = mom_cfg.get("recent_months", 3)
    baseline_n = mom_cfg.get("baseline_months", 6)

    if adjusted_prices is None:
        return 0.0, ["价格动量: 无调整价格数据，得 0 分"]
    if len(adjusted_prices) != len(listings):
        return 0.0, ["价格动量: 调整价格与样本数量不匹配，得 0 分"]

    # Get listings with dates for community
    community_samples = [
        (l, ap) for l, ap in zip(listings, adjusted_prices)
        if l.community == target.community
    ]
    if len(community_samples) < 5:
        # Try same area
        community_samples = [
            (l, ap) for l, ap in zip(listings, adjusted_prices)
            if l.area == target.area
        ]

    if len(community_samples) < 5:
        return 0.0, ["价格动量: 可比样本不足（<5），得 0 分"]

    # Split by date
    recent_cutoff = _subtract_months(valuation_date, recent_n)
    baseline_cutoff = _subtract_months(valuation_date, recent_n + baseline_n)

    recent_prices = []
    baseline_prices = []
    for l, ap in community_samples:
        sample_date = l.sold_date or l.record_date
        if sample_date >= recent_cutoff:
            recent_prices.append(ap)
        elif sample_date >= baseline_cutoff:
            baseline_prices.append(ap)

    if len(recent_prices) < 2 or len(baseline_prices) < 2:
        return 0.0, ["价格动量: 分时段样本不足，得 0 分"]

    recent_median = float(np.median(recent_prices))
    baseline_median = float(np.median(baseline_prices))

    if baseline_median == 0:
        return 0.0, ["价格动量: 基线价格为0，得 0 分"]

    change_pct = (recent_median - baseline_median) / baseline_median

    if change_pct > 0.03:
        return 2.0, [f"价格动量: 近{recent_n}月 vs 前{baseline_n}月上 {change_pct*100:.1f}% > 3%，+2"]
    elif change_pct > 0.01:
        return 1.0, [f"价格动量: 近{recent_n}月 vs 前{baseline_n}月上 {change_pct*100:.1f}%，+1"]
    elif change_pct >= -0.01:
        return 0.0, [f"价格动量: 近{recent_n}月 vs 前{baseline_n}月变动 {change_pct*100:.1f}%，0"]
    elif change_pct >= -0.03:
        return -1.0, [f"价格动量: 近{recent_n}月 vs 前{baseline_n}月下降 {change_pct*100:.1f}%，-1"]
    else:
        return -2.0, [f"价格动量: 近{recent_n}月 vs 前{baseline_n}月下降 {change_pct*100:.1f}% > 3%，-2"]


def _product_scarcity(
    target: schemas.TargetProperty,
    communities: list[schemas.CommunityRecord],
) -> tuple[float, list[str]]:
    for c in communities:
        if c.community == target.community:
            score = clamp(float(c.scarcity_score), -2.0, 2.0)
            return score, [f"产品稀缺性: {target.community} scarcity_score={c.scarcity_score}，得 {score:.0f}"]
    return 0.0, ["产品稀缺性: 无小区数据，得 0"]


def _policy_finance(
    target: schemas.TargetProperty,
    monthly_market: list[schemas.MonthlyMarket],
    valuation_date: date,
) -> tuple[float, list[str]]:
    city_data = [
        m for m in monthly_market
        if m.city == target.city and m.month <= valuation_date
    ]
    city_data.sort(key=lambda m: m.month)

    if not city_data:
        return 0.0, ["政策金融: 无数据，得 0"]

    latest = city_data[-1]
    score = clamp(float(latest.policy_score), -1.0, 1.0)
    return score, [f"政策金融: 最新 policy_score={latest.policy_score}，得 {score:.0f}"]
