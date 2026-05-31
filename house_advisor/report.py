"""中文报告渲染（与设计文档第六节示例对齐）。"""

from __future__ import annotations

from house_advisor.models import DecisionReport

COLOR_EMOJI = {
    "green": "🟢",
    "yellow": "🟡",
    "red": "🔴",
}

COLOR_TEXT = {
    "green": "绿",
    "yellow": "黄",
    "red": "红",
}


def _pad_dimension_name(name: str, width: int = 12) -> str:
    """中文宽字符按 2 计算的等宽填充。"""

    visual = sum(2 if ord(ch) > 127 else 1 for ch in name)
    return name + " " * max(0, width - visual)


def render(report: DecisionReport, use_emoji: bool = True) -> str:
    """生成完整的中文文本报告。"""

    lines: list[str] = []
    lines.append("========== 买房决策量化报告 ==========")
    lines.append("")

    house = report.inputs.house
    finance = report.inputs.finance
    metrics = report.metrics

    monthly_income = finance.household_monthly_income_wan()
    lines.append(
        f"【房屋信息】总价 {house.total_price_wan:.0f} 万，"
        f"年租金 {house.annual_rent_wan:.1f} 万，"
        f"租售比 {metrics.rent_to_price_ratio * 100:.2f}%"
    )
    lines.append(
        f"【财务状况】月供 {metrics.monthly_payment_wan:.2f} 万，"
        f"月收入 {monthly_income:.2f} 万，"
        f"月供比 {metrics.dti_ratio * 100:.1f}%"
    )
    elevator_str = "有电梯" if house.has_elevator else "无电梯"
    lines.append(
        f"【持有计划】拟住 {house.holding_years} 年，"
        f"楼龄 {metrics.building_age} 年，{elevator_str}"
    )
    lines.append("")

    lines.append("【各维度评分】")
    for idx, dim in enumerate(report.dimensions, start=1):
        marker = COLOR_EMOJI[dim.color] if use_emoji else f"[{COLOR_TEXT[dim.color]}]"
        lines.append(
            f"{idx}. {_pad_dimension_name(dim.name)}: {dim.score:5.1f} 分 {marker}"
            f"   （权重 {dim.weight * 100:.0f}%）"
        )
    lines.append("")

    lines.append(
        f"【综合得分】{report.total_score:.1f} 分 → {report.conclusion}"
    )
    if report.triggered_overrides:
        lines.append(
            f"（原始加权分 {report.raw_total_score:.1f}，触发硬性否决，已强制降档至 ≤ 20）"
        )
    lines.append("")

    lines.append("【关键派生指标】")
    lines.append(f"- 租售比                   : {metrics.rent_to_price_ratio * 100:.2f}%")
    lines.append(f"- 月供（等额本息）         : {metrics.monthly_payment_wan:.2f} 万 / 月")
    lines.append(f"- 月供收入比               : {metrics.dti_ratio * 100:.1f}%")
    lines.append(
        f"- 机会成本差额（租+投 vs 买）: {metrics.opportunity_cost_diff_wan:+.2f} 万 / 年"
    )
    lines.append(f"- 年折旧率（含电梯惩罚）    : {metrics.annual_depreciation_rate * 100:.2f}%")
    lines.append(
        f"- 首付后剩余流动性          : {metrics.remaining_liquidity_after_down_payment_wan:.1f} 万，"
        f"覆盖 {metrics.liquidity_safety_months:.1f} 个月支出"
    )
    lines.append("")

    if report.risks:
        lines.append("【风险提示】")
        for risk in report.risks:
            lines.append(f"- {risk}")
        lines.append("")

    if report.suggestions:
        lines.append("【个性化建议】")
        for suggestion in report.suggestions:
            lines.append(f"- {suggestion}")
        lines.append("")

    lines.append("=====================================")
    return "\n".join(lines)


def render_dimensions_detail(report: DecisionReport) -> str:
    """每个维度的内部 notes 详情，供 --verbose 输出。"""

    lines: list[str] = ["【维度计算明细】"]
    for idx, dim in enumerate(report.dimensions, start=1):
        lines.append(
            f"{idx}. {dim.name}（{dim.score:.1f} 分 × {dim.weight * 100:.0f}% "
            f"= {dim.weighted_score:.2f}）"
        )
        for note in dim.notes:
            lines.append(f"   · {note}")
    return "\n".join(lines)
