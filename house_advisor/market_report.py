"""Markdown report generation."""

from __future__ import annotations

from pathlib import Path

from . import market_schemas as schemas


def generate_markdown_report(
    target: schemas.TargetProperty,
    valuation: schemas.ValuationResult,
    trend: schemas.TrendScoreResult,
    strategy: schemas.StrategyResult,
    output_path: Path,
) -> None:
    """Generate a comprehensive Markdown report and save to output_path."""
    lines: list[str] = []

    lines.append("# 购房判断报告")
    lines.append("")
    lines.append(f"*报告生成日期：自动生成*")
    lines.append("")

    # 1. Target property
    lines.append("## 1. 目标房源")
    lines.append("")
    lines.append(f"| 项目 | 详情 |")
    lines.append(f"|------|------|")
    lines.append(f"| 城市 | {target.city} |")
    lines.append(f"| 行政区 | {target.district} |")
    lines.append(f"| 板块 | {target.area} |")
    lines.append(f"| 小区 | {target.community} |")
    lines.append(f"| 面积 | {target.area_sqm} ㎡ |")
    lines.append(f"| 户型 | {target.bedrooms} 室 {target.livingrooms} 厅 |")
    lines.append(f"| 报价 | {target.total_price_wan:.1f} 万元 |")
    lines.append(f"| 报价单价 | {target.unit_price_yuan:,.0f} 元/㎡ |")
    lines.append(f"| 楼层 | {_floor_str(target.floor_type)} |")
    lines.append(f"| 总楼层 | {target.total_floors or '未知'} |")
    lines.append(f"| 朝向 | {target.orientation} |")
    lines.append(f"| 建成年份 | {target.build_year or '未知'} |")
    lines.append(f"| 电梯 | {'有' if target.has_elevator else '无'} |")
    lines.append(f"| 装修 | {_deco_str(target.decoration)} |")
    lines.append(f"| 税费 | {_tax_str(target.tax_status)} |")
    lines.append(f"| 缺陷 | {', '.join(target.defects) if target.defects else '无'} |")
    lines.append(f"| 优势 | {', '.join(target.advantages) if target.advantages else '无'} |")
    lines.append("")

    # 2. Fair price
    lines.append("## 2. 当前合理价格区间")
    lines.append("")
    lines.append(f"| 指标 | 数值 |")
    lines.append(f"|------|------|")
    lines.append(f"| P25 单价 | {valuation.p25_unit_price_yuan:,.0f} 元/㎡ |")
    lines.append(f"| P50 单价（中位数） | {valuation.p50_unit_price_yuan:,.0f} 元/㎡ |")
    lines.append(f"| P75 单价 | {valuation.p75_unit_price_yuan:,.0f} 元/㎡ |")
    lines.append(f"| 合理单价区间 | {valuation.p25_unit_price_yuan:,.0f} - {valuation.p75_unit_price_yuan:,.0f} 元/㎡ |")
    lines.append(f"| 合理总价区间 | {valuation.fair_total_price_range_wan[0]:.1f} - {valuation.fair_total_price_range_wan[1]:.1f} 万元 |")
    lines.append(f"| 合理总价中位数 | {valuation.median_fair_total_price_wan:.1f} 万元 |")
    lines.append(f"| 目标报价相对 P50 | {valuation.overpricing_pct_vs_p50 * 100:+.1f}% |")
    lines.append(f"| 总样本数 | {valuation.sample_count_total} |")
    lines.append(f"| 核心样本数 | {valuation.sample_count_core} |")
    lines.append(f"| 成交样本数 | {valuation.sample_count_sold} |")
    lines.append(f"| 挂牌在售样本数 | {valuation.sample_count_active} |")
    lines.append("")

    for w in valuation.warnings:
        lines.append(f"> **⚠️ 警告**: {w}")
        lines.append("")

    # 3. Trend score
    lines.append("## 3. 趋势评分")
    lines.append("")
    lines.append(f"| 分项 | 得分 | 范围 |")
    lines.append(f"|------|------|------|")
    lines.append(f"| 城市趋势 | {trend.city_trend_score:+.0f} | -2 ~ +2 |")
    lines.append(f"| 区域成交热度 | {trend.regional_heat_score:+.0f} | -2 ~ +2 |")
    lines.append(f"| 小区供需压力 | {trend.community_supply_score:+.0f} | -3 ~ +3 |")
    lines.append(f"| 价格动量 | {trend.price_momentum_score:+.0f} | -2 ~ +2 |")
    lines.append(f"| 产品稀缺性 | {trend.product_scarcity_score:+.0f} | -2 ~ +2 |")
    lines.append(f"| 政策金融环境 | {trend.policy_finance_score:+.0f} | -1 ~ +1 |")
    lines.append(f"| **总分** | **{trend.total_score:+.1f}** | **-10 ~ +10** |")
    lines.append("")

    lines.append("### 详细解释")
    for exp in trend.explanation:
        lines.append(f"- {exp}")
    lines.append("")

    # 4. Strategy
    lines.append("## 4. 出价建议")
    lines.append("")
    lines.append(f"| 项目 | 建议 |")
    lines.append(f"|------|------|")
    lines.append(f"| 市场判断 | {strategy.market_view} |")
    lines.append(f"| 安全边际 | {strategy.safety_margin_pct:.1f}% |")
    lines.append(f"| 建议首轮出价 | {strategy.first_offer_price_wan:.1f} 万元 |")
    lines.append(f"| 最高可接受价 | {strategy.highest_acceptable_price_wan:.1f} 万元 |")
    lines.append(f"| 放弃条件 | {strategy.give_up_condition} |")
    lines.append("")

    lines.append("### 谈判建议")
    lines.append(f"{strategy.negotiation_advice}")
    lines.append("")

    lines.append("### 风险提示")
    for rn in strategy.risk_notes:
        lines.append(f"- {rn}")
    lines.append("")

    # 5. Top comparable samples
    lines.append("## 5. 核心可比样本（前 10）")
    lines.append("")
    if valuation.top_comparable_samples:
        lines.append(f"| 样本ID | 小区 | 状态 | 原始单价 | 调整后单价 | 权重 | 调整理由 |")
        lines.append(f"|--------|------|------|----------|-----------|------|----------|")
        for s in valuation.top_comparable_samples:
            lines.append(
                f"| {s.record_id} | {s.community} | {s.status} | "
                f"{s.original_unit_price_yuan:,.0f} | {s.adjusted_unit_price_yuan:,.0f} | "
                f"{s.weight:.3f} | {s.reasons} |"
            )
    else:
        lines.append("*无可比样本*")
    lines.append("")

    # 6. Risk disclaimer
    lines.append("## 6. 风险提示与免责声明")
    lines.append("")
    lines.append("- **本工具不是投资建议**：所有分析仅基于用户手工维护的数据，不构成任何买卖建议。")
    lines.append("- **输入数据可能存在偏差**：数据来源为人工记录，可能存在遗漏、错误或时效性问题。")
    lines.append("- **挂牌价不等于成交价**：在售挂牌价通常高于实际成交价，尤其在买方市场。")
    lines.append("- **样本不足时结论应保守**：核心样本或成交样本不足时，估值结果的置信度降低。")
    lines.append("- **学区、政策、税费、贷款资格需要用户另行核验**：本工具不涵盖上述因素的实时查询。")
    lines.append("- **历史数据不代表未来**：趋势评分基于历史数据的统计规律，不能预测突发事件（政策突变、小区重大变故等）。")
    lines.append("")

    report = "\n".join(lines)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)


def _floor_str(ft: schemas.FloorType) -> str:
    mapping = {
        schemas.FloorType.LOW: "低层",
        schemas.FloorType.MIDDLE: "中层",
        schemas.FloorType.HIGH: "高层",
        schemas.FloorType.TOP: "顶层",
        schemas.FloorType.BOTTOM: "底层",
        schemas.FloorType.UNKNOWN: "未知",
    }
    return mapping.get(ft, "未知")


def _deco_str(d: schemas.Decoration) -> str:
    mapping = {
        schemas.Decoration.ROUGH: "毛坯",
        schemas.Decoration.SIMPLE: "简装",
        schemas.Decoration.NORMAL: "普通装修",
        schemas.Decoration.GOOD: "精装",
        schemas.Decoration.LUXURY: "豪装",
        schemas.Decoration.UNKNOWN: "未知",
    }
    return mapping.get(d, "未知")


def _tax_str(t: schemas.TaxStatus) -> str:
    mapping = {
        schemas.TaxStatus.MANWU_UNIQUE: "满五唯一",
        schemas.TaxStatus.MANWU_NOT_UNIQUE: "满五不唯一",
        schemas.TaxStatus.NOT_MANWU: "不满五",
        schemas.TaxStatus.UNKNOWN: "未知",
    }
    return mapping.get(t, "未知")
