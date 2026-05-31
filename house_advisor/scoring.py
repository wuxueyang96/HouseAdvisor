"""五个维度的独立评分函数（设计文档第四节）。

每个函数返回 :class:`DimensionScore`，包含分值、权重以及该维度内部的提示信息。
颜色由 :func:`models.color_for_score` 统一计算。
"""

from __future__ import annotations

from house_advisor.models import (
    DerivedMetrics,
    DimensionScore,
    FinanceInputs,
    HouseInputs,
    PreferenceInputs,
)

DIM1_NAME = "资金效率（租售比）"
DIM2_NAME = "现金流安全"
DIM3_NAME = "折旧与期限"
DIM4_NAME = "流动性风险"
DIM5_NAME = "生活刚性"


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def score_capital_efficiency(
    metrics: DerivedMetrics,
    preference: PreferenceInputs,
    weight: float,
) -> DimensionScore:
    """维度 1：租售比 vs 无风险利率 + 物业费惩罚。

    主公式（设计文档第 84 行）：
        score = min(100, max(0, (租售比 / (无风险利率 + 1.5%)) × 100))

    若年物业费占房价 > 0.5%，再扣 `物业费年率(%) × 20` 分。
    """

    rfr = preference.risk_free_rate
    denom = rfr + 0.015
    notes: list[str] = []
    if denom <= 0:
        base = 0.0
    else:
        base = (metrics.rent_to_price_ratio / denom) * 100
    raw = _clamp(base)

    penalty = 0.0
    if metrics.annual_property_fee_ratio > 0.005:
        penalty = metrics.annual_property_fee_ratio * 100 * 20
        notes.append(
            f"物业费偏高（年化 {metrics.annual_property_fee_ratio * 100:.2f}% 房价），扣 {penalty:.1f} 分"
        )

    final = _clamp(raw - penalty)
    notes.insert(
        0,
        f"租售比 {metrics.rent_to_price_ratio * 100:.2f}%，无风险利率 {rfr * 100:.1f}%",
    )
    return DimensionScore(name=DIM1_NAME, score=final, weight=weight, notes=notes)


def score_cashflow_safety(
    metrics: DerivedMetrics,
    weight: float,
) -> DimensionScore:
    """维度 2：月供收入比 + 流动性月数。

    公式（设计文档第 106 行）：
        score = ((1 - dti/0.7) × 0.6 + (min(月数, 24)/24) × 0.4) × 100
    其中 dti 截断到 [0, 0.7]。
    """

    dti = max(0.0, min(0.7, metrics.dti_ratio))
    months = max(0.0, metrics.liquidity_safety_months)
    months_clamped = min(months, 24.0)
    score = ((1 - dti / 0.7) * 0.6 + (months_clamped / 24.0) * 0.4) * 100
    score = _clamp(score)

    notes = [
        f"月供收入比 {metrics.dti_ratio * 100:.1f}%（含其它负债）",
        f"流动性可覆盖 {metrics.liquidity_safety_months:.1f} 个月支出",
    ]
    if metrics.dti_ratio >= 0.5:
        notes.append("月供占比偏高，需警惕收入波动风险")
    if metrics.liquidity_safety_months < 6:
        notes.append("应急现金不足 6 个月，建议提高储备")
    return DimensionScore(name=DIM2_NAME, score=score, weight=weight, notes=notes)


def score_depreciation_and_horizon(
    house: HouseInputs,
    metrics: DerivedMetrics,
    weight: float,
) -> DimensionScore:
    """维度 3：持有年限基准分 - 楼龄/电梯/土地年限扣分（设计文档第 113-126 行）。

    - 基准 = min(100, 持有年限 × 8)
    - 每 10 年楼龄扣 5 分（线性，例：12 年扣 6.0 分）
    - 无电梯扣 15
    - 土地剩余 < 40 年，每少 5 年扣 3 分
    """

    base = min(100.0, house.holding_years * 8.0)

    age_penalty = (metrics.building_age / 10.0) * 5.0
    elevator_penalty = 0.0 if house.has_elevator else 15.0
    land_shortfall = max(0.0, 40 - house.land_years_remaining)
    land_penalty = (land_shortfall / 5.0) * 3.0

    score = _clamp(base - age_penalty - elevator_penalty - land_penalty)

    notes = [
        f"持有 {house.holding_years} 年，基础分 {base:.1f}",
    ]
    if age_penalty > 0:
        notes.append(f"楼龄 {metrics.building_age} 年，扣 {age_penalty:.1f} 分")
    if elevator_penalty > 0:
        notes.append(f"无电梯，扣 {elevator_penalty:.0f} 分")
    if land_penalty > 0:
        notes.append(
            f"土地剩余 {house.land_years_remaining} 年 (<40)，扣 {land_penalty:.1f} 分"
        )
    return DimensionScore(name=DIM3_NAME, score=score, weight=weight, notes=notes)


def score_liquidity_risk(
    finance: FinanceInputs,
    metrics: DerivedMetrics,
    weight: float,
) -> DimensionScore:
    """维度 4：剩余流动性资产占年支出的倍数（设计文档第 130-144 行）。

    阶梯映射：
        ≥2 倍 → 100，1-2 → 70，0.5-1 → 40，0-0.5 → 10，<0 → 0
    若亲友借款 > 首付的 20%，得分再减半。
    """

    annual_expense = finance.annual_expense_wan()
    notes: list[str] = []
    if annual_expense <= 0:
        ratio = float("inf")
    else:
        ratio = metrics.remaining_liquidity_after_down_payment_wan / annual_expense

    if metrics.remaining_liquidity_after_down_payment_wan < 0:
        score = 0.0
    elif ratio >= 2.0:
        score = 100.0
    elif ratio >= 1.0:
        score = 70.0
    elif ratio >= 0.5:
        score = 40.0
    else:
        score = 10.0

    notes.append(
        f"首付后剩余流动性 {metrics.remaining_liquidity_after_down_payment_wan:.1f} 万，"
        f"约覆盖 {ratio if ratio != float('inf') else 0:.2f} 倍年支出"
    )

    if finance.down_payment_wan > 0:
        borrow_ratio = finance.borrowed_for_down_payment_wan / finance.down_payment_wan
        if borrow_ratio > 0.2:
            score = score / 2
            notes.append(
                f"亲友借款占首付 {borrow_ratio * 100:.0f}%（>20%），得分减半"
            )

    return DimensionScore(name=DIM4_NAME, score=_clamp(score), weight=weight, notes=notes)


COMMUTE_THRESHOLD_MINUTES = 30.0
COMMUTE_INTOLERABLE_MINUTES = 90.0

STABILITY_PER_PERSON = 20.0
STABILITY_SCHOOL_LOCK = 40.0


def _stability_score(preference: PreferenceInputs) -> float:
    """客观稳定性需求：家庭人口 + 学区锁定。

    - 每多 1 个家庭成员贡献 20 分（搬家时受影响的人数越多，成本越大）
    - 学区锁定额外 +40 分（学龄期间搬家几乎不可承受）

    示例：
      - 单身、无学区          → 0
      - 夫妻、无学区          → 20
      - 三口之家、无学区      → 40
      - 三口之家 + 学龄孩子   → 80
      - 四口之家 + 学龄孩子   → 100（上限）
    """

    size_part = max(0, preference.household_size - 1) * STABILITY_PER_PERSON
    school_part = STABILITY_SCHOOL_LOCK if preference.locked_in_school_district else 0.0
    return min(100.0, size_part + school_part)


def _commute_score(new_commute_minutes: float) -> float:
    """通勤绝对阈值评分：≤30 分钟满分，30-90 线性递减至 0，>90 直接 0 分。

    这样设计的理由：通勤体感是绝对的——20 分钟很舒服、60 分钟很累、
    90 分钟无法长期承受。原算法基于"相对于原通勤的改善"导致"原本
    住公司楼下"的人无论搬到哪里都拿低分，不符合实际感受。
    """

    if new_commute_minutes <= COMMUTE_THRESHOLD_MINUTES:
        return 100.0
    if new_commute_minutes >= COMMUTE_INTOLERABLE_MINUTES:
        return 0.0
    span = COMMUTE_INTOLERABLE_MINUTES - COMMUTE_THRESHOLD_MINUTES
    over = new_commute_minutes - COMMUTE_THRESHOLD_MINUTES
    return _clamp(100.0 * (1 - over / span))


def score_life_rigidity(
    preference: PreferenceInputs,
    weight: float,
) -> DimensionScore:
    """维度 5：稳定性需求（客观） + 通勤体感（绝对阈值）。

    相比设计文档第 148-156 行做了客观化改造：
      - 稳定性：用「家庭人口 + 是否锁学区」替代主观 1-5 分（详见
        :func:`_stability_score`）
      - 通勤：用「新通勤绝对值阈值」替代「原通勤 vs 新通勤的相对节省」
        （详见 :func:`_commute_score`）

    最终得分 = 0.6 × 稳定性 + 0.4 × 通勤
    """

    stability = _stability_score(preference)
    commute = _commute_score(preference.new_commute_minutes)
    score = 0.6 * stability + 0.4 * commute

    notes = [
        f"家庭 {preference.household_size} 人"
        + ("，锁学区" if preference.locked_in_school_district else "，不锁学区")
        + f" → 稳定性 {stability:.0f} 分",
        f"通勤 {preference.new_commute_minutes:.0f} 分钟 → {commute:.0f} 分"
        f"（≤{COMMUTE_THRESHOLD_MINUTES:.0f} 分满分，≥{COMMUTE_INTOLERABLE_MINUTES:.0f} 分钟得 0）",
    ]
    return DimensionScore(name=DIM5_NAME, score=_clamp(score), weight=weight, notes=notes)
