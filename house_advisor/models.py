"""所有输入/中间/输出的数据结构定义。

- 输入分为三组：房屋与市场、个人财务、机会成本与偏好
- 中间层：派生指标
- 输出层：每个维度的评分 + 综合报告
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass
class HouseInputs:
    """房屋与市场参数（设计文档 2.1 节）。

    注：我们刻意没有引入"是否核心地段"这种主观二元标签。
    地段需求的客观代理是租金水平本身（参见 decision._check_hard_overrides）。
    """

    total_price_wan: float
    annual_rent_wan: float
    land_years_remaining: int
    built_year: int
    has_elevator: bool
    property_fee_per_sqm_month: float
    area_sqm: float
    holding_years: int

    def building_age(self, current_year: int) -> int:
        return max(0, current_year - self.built_year)

    def annual_property_fee_wan(self) -> float:
        return self.property_fee_per_sqm_month * self.area_sqm * 12 / 10_000


@dataclass
class FinanceInputs:
    """个人财务参数（设计文档 2.2 节）。"""

    household_annual_income_wan: float
    liquid_assets_wan: float
    down_payment_wan: float
    mortgage_rate: float
    mortgage_years: int
    other_monthly_debt_wan: float = 0.0
    borrowed_for_down_payment_wan: float = 0.0
    annual_household_expense_wan: float | None = None

    def household_monthly_income_wan(self) -> float:
        return self.household_annual_income_wan / 12

    def loan_principal_wan(self, total_price_wan: float) -> float:
        return max(0.0, total_price_wan - self.down_payment_wan)

    def annual_expense_wan(self) -> float:
        if self.annual_household_expense_wan is not None:
            return self.annual_household_expense_wan
        return self.household_annual_income_wan * 0.6

    def monthly_expense_wan(self) -> float:
        return self.annual_expense_wan() / 12


@dataclass
class PreferenceInputs:
    """机会成本与生活参数。

    相对设计文档 2.3 节做了客观化改造：
      - 用 ``household_size`` + ``locked_in_school_district`` 替代主观的
        "稳定性偏好 1-5 分"。家庭人数与是否锁学区都是可数事实，且与
        搬家成本直接挂钩，是稳定性需求最强的客观代理。
      - 通勤由"原通勤 vs 新通勤"改为"新通勤绝对值阈值"评分。详见
        ``scoring.score_life_rigidity``。
    """

    risk_free_rate: float = 0.028
    expected_investment_return: float = 0.05
    max_dti_acceptable: float = 0.4
    new_commute_minutes: float = 30.0
    household_size: int = 1
    locked_in_school_district: bool = False

    def __post_init__(self) -> None:
        if self.household_size < 1:
            raise ValueError("household_size 不能小于 1")
        if self.new_commute_minutes < 0:
            raise ValueError("new_commute_minutes 不能为负数")


@dataclass
class UserInputs:
    """完整输入：房屋 + 财务 + 偏好。"""

    house: HouseInputs
    finance: FinanceInputs
    preference: PreferenceInputs
    current_year: int = 2026

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UserInputs":
        return cls(
            house=HouseInputs(**data["house"]),
            finance=FinanceInputs(**data["finance"]),
            preference=PreferenceInputs(**data.get("preference", {})),
            current_year=data.get("current_year", 2026),
        )


@dataclass
class DerivedMetrics:
    """预处理派生指标（设计文档第三节）。"""

    rent_to_price_ratio: float
    monthly_payment_wan: float
    dti_ratio: float
    opportunity_cost_diff_wan: float
    annual_depreciation_rate: float
    liquidity_safety_months: float
    building_age: int
    annual_property_fee_ratio: float
    remaining_liquidity_after_down_payment_wan: float


_COLOR_GREEN = "green"
_COLOR_YELLOW = "yellow"
_COLOR_RED = "red"


def color_for_score(score: float) -> str:
    """按设计文档统一阈值：≥70 绿，40-69 黄，<40 红。"""

    if score >= 70:
        return _COLOR_GREEN
    if score >= 40:
        return _COLOR_YELLOW
    return _COLOR_RED


@dataclass
class DimensionScore:
    """单个维度的评分结果。"""

    name: str
    score: float
    weight: float
    notes: list[str] = field(default_factory=list)

    @property
    def color(self) -> str:
        return color_for_score(self.score)

    @property
    def weighted_score(self) -> float:
        return self.score * self.weight


@dataclass
class DecisionReport:
    """综合决策报告（输出层）。"""

    inputs: UserInputs
    metrics: DerivedMetrics
    dimensions: list[DimensionScore]
    raw_total_score: float
    total_score: float
    conclusion: str
    triggered_overrides: list[str]
    risks: list[str]
    suggestions: list[str]

    def dimension(self, name: str) -> DimensionScore:
        for dim in self.dimensions:
            if dim.name == name:
                return dim
        raise KeyError(name)


def build_sample_inputs() -> UserInputs:
    """构造 design.md 第六节的示例案例：350 万房，3 万月收入，8 年持有。"""

    house = HouseInputs(
        total_price_wan=350.0,
        annual_rent_wan=7.2,
        land_years_remaining=58,
        built_year=2014,
        has_elevator=True,
        property_fee_per_sqm_month=2.5,
        area_sqm=90.0,
        holding_years=8,
    )
    finance = FinanceInputs(
        household_annual_income_wan=36.0,
        liquid_assets_wan=140.0,
        down_payment_wan=105.0,
        mortgage_rate=0.041,
        mortgage_years=30,
        other_monthly_debt_wan=0.0,
        borrowed_for_down_payment_wan=0.0,
        annual_household_expense_wan=21.6,
    )
    preference = PreferenceInputs(
        risk_free_rate=0.028,
        expected_investment_return=0.05,
        max_dti_acceptable=0.4,
        new_commute_minutes=20.0,
        household_size=3,
        locked_in_school_district=True,
    )
    return UserInputs(house=house, finance=finance, preference=preference, current_year=2026)


def iter_dataclass_fields(obj: Any) -> Iterable[tuple[str, Any]]:
    """遍历 dataclass 字段（供 CLI / 报告使用）。"""

    from dataclasses import fields

    for f in fields(obj):
        yield f.name, getattr(obj, f.name)
