"""加权汇总 + 硬性否决 + 结论阈值映射（设计文档第五节）。"""

from __future__ import annotations

from dataclasses import dataclass

from house_advisor.models import DecisionReport, DimensionScore, UserInputs
from house_advisor.preprocessing import compute_metrics
from house_advisor.scoring import (
    DIM1_NAME,
    DIM2_NAME,
    DIM3_NAME,
    DIM4_NAME,
    DIM5_NAME,
    score_capital_efficiency,
    score_cashflow_safety,
    score_depreciation_and_horizon,
    score_life_rigidity,
    score_liquidity_risk,
)


@dataclass(frozen=True)
class Weights:
    """五个维度的权重，必须和为 1。"""

    capital_efficiency: float = 0.25
    cashflow_safety: float = 0.30
    depreciation_horizon: float = 0.15
    liquidity_risk: float = 0.10
    life_rigidity: float = 0.20

    def __post_init__(self) -> None:
        total = sum(
            (
                self.capital_efficiency,
                self.cashflow_safety,
                self.depreciation_horizon,
                self.liquidity_risk,
                self.life_rigidity,
            )
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"权重之和必须为 1，当前为 {total:.4f}")

    @classmethod
    def from_dict(cls, data: dict[str, float]) -> "Weights":
        return cls(
            capital_efficiency=float(data.get("capital_efficiency", 0.25)),
            cashflow_safety=float(data.get("cashflow_safety", 0.30)),
            depreciation_horizon=float(data.get("depreciation_horizon", 0.15)),
            liquidity_risk=float(data.get("liquidity_risk", 0.10)),
            life_rigidity=float(data.get("life_rigidity", 0.20)),
        )


DEFAULT_WEIGHTS = Weights()

HARD_OVERRIDE_CAP = 20.0


WEAK_DEMAND_RENT_RATIO = 0.02


def _check_hard_overrides(inputs: UserInputs, metrics) -> list[str]:
    """检查 4 条硬性否决（基于设计文档第 174-178 行）。

    任意一条触发，将总分强制 clamp 到 HARD_OVERRIDE_CAP。

    注：第 4 条相对原设计做了客观化改造——原文用"是否在核心地段"
    （主观二元标签）作为流动性极差的判据；我们改用"租售比 < 2%"
    作为客观代理。理由：地段需求最终会反映为租金水平，租金是市场
    用真金白银投出的票，符合第一性原理。当楼龄 > 30 年、无电梯，
    且市场连合理租金都给不出来时，二手流动性几乎为零。
    """

    triggered: list[str] = []
    if metrics.dti_ratio > 0.6:
        triggered.append(
            f"月供收入比 {metrics.dti_ratio * 100:.1f}% 超过 60%，现金流崩溃风险"
        )
    if metrics.remaining_liquidity_after_down_payment_wan < 0:
        triggered.append(
            f"首付不足，缺口 {-metrics.remaining_liquidity_after_down_payment_wan:.1f} 万"
        )
    if (
        metrics.rent_to_price_ratio < 0.012
        and inputs.house.holding_years < 5
    ):
        triggered.append(
            f"租售比 {metrics.rent_to_price_ratio * 100:.2f}% (<1.2%) 且持有 "
            f"{inputs.house.holding_years} 年 (<5)，短期持有经济性极差"
        )
    if (
        metrics.building_age > 30
        and not inputs.house.has_elevator
        and metrics.rent_to_price_ratio < WEAK_DEMAND_RENT_RATIO
    ):
        triggered.append(
            f"楼龄 {metrics.building_age} 年、无电梯、且租售比 "
            f"{metrics.rent_to_price_ratio * 100:.2f}% (<{WEAK_DEMAND_RENT_RATIO * 100:.0f}%) "
            "→ 市场租金已表明地段需求弱，二手流动性极差"
        )
    return triggered


def _conclusion(score: float) -> str:
    """按设计文档第 166-172 行映射到 5 档结论。"""

    if score >= 80:
        return "强烈建议买房"
    if score >= 60:
        return "偏向买房"
    if score >= 40:
        return "中立 / 个性化决策"
    if score >= 20:
        return "偏向租房"
    return "强烈建议租房"


def _collect_risks(dimensions: list[DimensionScore], inputs: UserInputs, metrics) -> list[str]:
    """整理跨维度的风险提示。"""

    risks: list[str] = []
    for dim in dimensions:
        if dim.color == "red":
            risks.append(f"[{dim.name}] 评分 {dim.score:.0f}，处于红灯区")
        elif dim.color == "yellow":
            risks.append(f"[{dim.name}] 评分 {dim.score:.0f}，处于黄灯区")

    if metrics.opportunity_cost_diff_wan > 0:
        risks.append(
            f"机会成本差额 {metrics.opportunity_cost_diff_wan:.1f} 万/年偏正，"
            "把首付拿去投资的预期回报高于房屋持有的净收益"
        )
    if metrics.annual_property_fee_ratio > 0.005:
        risks.append(
            f"物业费占房价 {metrics.annual_property_fee_ratio * 100:.2f}%/年，"
            "长期持有摩擦成本不可忽视"
        )
    return risks


def _personal_suggestions(
    inputs: UserInputs, metrics, dimensions: list[DimensionScore], conclusion: str
) -> list[str]:
    """生成个性化建议。"""

    suggestions: list[str] = []
    pref = inputs.preference
    high_stability_need = (
        pref.locked_in_school_district or pref.household_size >= 3
    )
    if high_stability_need and inputs.house.holding_years >= 5:
        reason = "锁定学区" if pref.locked_in_school_district else f"家庭 {pref.household_size} 人"
        suggestions.append(
            f"你的居住稳定性需求较强（{reason}）且预计长期持有，若财务允许可优先满足居住属性"
        )
    if metrics.dti_ratio > 0.4:
        suggestions.append(
            "月供比超过 40%，建议增加应急金或延长贷款年限以降低月供压力"
        )
    if metrics.opportunity_cost_diff_wan > 0:
        suggestions.append(
            "若你能稳定获得预期投资收益，继续租房 + 投资指数基金可能更划算"
        )
    if metrics.remaining_liquidity_after_down_payment_wan < inputs.finance.annual_expense_wan():
        suggestions.append(
            "首付后剩余流动性不足 1 年支出，建议预留更多缓冲再决策"
        )
    if conclusion == "中立 / 个性化决策":
        suggestions.append(
            "财务上租买接近，请按非财务偏好（如孩子学区、家人居住稳定）权衡"
        )
    if not suggestions:
        suggestions.append("各维度均较均衡，可按现有计划稳步执行")
    return suggestions


def evaluate(inputs: UserInputs, weights: Weights | None = None) -> DecisionReport:
    """端到端：输入 → 派生指标 → 5 维评分 → 加权 → 硬否决 → 结论。"""

    w = weights or DEFAULT_WEIGHTS
    metrics = compute_metrics(inputs)

    dimensions = [
        score_capital_efficiency(metrics, inputs.preference, w.capital_efficiency),
        score_cashflow_safety(metrics, w.cashflow_safety),
        score_depreciation_and_horizon(inputs.house, metrics, w.depreciation_horizon),
        score_liquidity_risk(inputs.finance, metrics, w.liquidity_risk),
        score_life_rigidity(inputs.preference, w.life_rigidity),
    ]

    raw_total = sum(d.weighted_score for d in dimensions)
    triggered = _check_hard_overrides(inputs, metrics)
    if triggered:
        total = min(raw_total, HARD_OVERRIDE_CAP)
    else:
        total = raw_total

    conclusion = _conclusion(total)
    risks = _collect_risks(dimensions, inputs, metrics)
    if triggered:
        risks = [f"硬性否决触发：{reason}" for reason in triggered] + risks
    suggestions = _personal_suggestions(inputs, metrics, dimensions, conclusion)

    return DecisionReport(
        inputs=inputs,
        metrics=metrics,
        dimensions=dimensions,
        raw_total_score=raw_total,
        total_score=total,
        conclusion=conclusion,
        triggered_overrides=triggered,
        risks=risks,
        suggestions=suggestions,
    )


__all__ = [
    "DEFAULT_WEIGHTS",
    "HARD_OVERRIDE_CAP",
    "Weights",
    "evaluate",
]
