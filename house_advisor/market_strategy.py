"""Bidding strategy generation based on valuation and trend score."""

from __future__ import annotations

from typing import Any

from . import market_schemas as schemas


def generate_strategy(
    valuation: schemas.ValuationResult,
    trend: schemas.TrendScoreResult,
    target: schemas.TargetProperty,
    config: dict[str, Any],
) -> schemas.StrategyResult:
    """Generate bidding strategy based on valuation and trend scores.

    Returns StrategyResult with recommended prices and advice.
    """
    strategy_cfg = config.get("strategy", {})
    sm_cfg = strategy_cfg.get("safety_margin", {})

    total_score = trend.total_score

    # Determine market view and safety margin
    if total_score >= 6:
        market_view = "明显偏强"
        tier = sm_cfg.get("strong_bullish", {})
    elif total_score >= 2:
        market_view = "略偏强"
        tier = sm_cfg.get("mild_bullish", {})
    elif total_score >= -1:
        market_view = "横盘"
        tier = sm_cfg.get("neutral", {})
    elif total_score >= -5:
        market_view = "偏弱"
        tier = sm_cfg.get("mild_bearish", {})
    else:
        market_view = "明显偏弱"
        tier = sm_cfg.get("strong_bearish", {})

    safety_margin = tier.get("default", 0.06)
    first_offer_ratio = strategy_cfg.get("first_offer_ratio", 0.97)

    highest_acceptable = round(
        valuation.median_fair_total_price_wan * (1 - safety_margin), 2
    )
    first_offer = round(highest_acceptable * first_offer_ratio, 2)

    # Negotiation advice
    if total_score >= 6:
        negotiation_advice = "市场明显偏强，卖方议价空间小。建议以合理价格中枢附近出价，配合快速决策争取优势。"
    elif total_score >= 2:
        negotiation_advice = "市场略偏强，可适当谈判但空间有限。关注房源挂牌时间，挂牌久的可尝试压价。"
    elif total_score >= -1:
        negotiation_advice = "市场横盘，可从容谈判。利用买方的选择权优势，争取 3-5% 的议价空间。"
    elif total_score >= -5:
        negotiation_advice = "市场偏弱，买方强势。建议从首轮出价开始耐心谈判，不急于成交，等待价格进一步回调。"
    else:
        negotiation_advice = "市场明显偏弱，有较大下行风险。建议首轮出价保守，留足安全边际，可考虑等待更优时机。"

    # Give up condition
    give_up = f"业主坚持的价格超过 {valuation.median_fair_total_price_wan:.1f} 万元（合理价 P50）时建议放弃"

    # Risk notes
    risk_notes: list[str] = []
    if target.total_price_wan > valuation.p75_unit_price_yuan * target.area_sqm / 10000:
        risk_notes.append("报价偏高，除非房源稀缺，否则不建议追价")
    if target.total_price_wan < valuation.p25_unit_price_yuan * target.area_sqm / 10000:
        risk_notes.append("价格有吸引力，但需要核查是否存在未披露的硬伤")
    if total_score < -3:
        risk_notes.append("趋势评分偏负，若自用需求不急可观望等待")
    if valuation.sample_count_core < 8:
        risk_notes.append("核心可比样本不足，估值不确定性较大")
    if not risk_notes:
        risk_notes.append("当前无显著风险提示")

    risk_notes.append("本工具不构成投资建议，请结合个人实际情况决策")
    risk_notes.append("学区、贷款资格、税费具体金额需另行核验")

    return schemas.StrategyResult(
        market_view=market_view,
        safety_margin_pct=round(safety_margin * 100, 1),
        first_offer_price_wan=first_offer,
        highest_acceptable_price_wan=highest_acceptable,
        negotiation_advice=negotiation_advice,
        give_up_condition=give_up,
        risk_notes=risk_notes,
    )
