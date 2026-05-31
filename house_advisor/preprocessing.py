"""派生指标计算（设计文档第三节）。

提供 6 项中间指标：
  1. 租售比
  2. 等额本息月供
  3. 月供收入比 (DTI)
  4. 机会成本差额
  5. 年折旧率
  6. 流动性安全系数
"""

from __future__ import annotations

from house_advisor.models import DerivedMetrics, FinanceInputs, HouseInputs, UserInputs


def equal_installment_monthly_payment(principal_wan: float, annual_rate: float, years: int) -> float:
    """等额本息月供（单位：万元/月）。

    principal_wan 为贷款本金（万元）；
    annual_rate 为年化利率（小数，如 0.041）；
    years 为贷款年限。
    """

    if principal_wan <= 0 or years <= 0:
        return 0.0
    n = years * 12
    if annual_rate <= 0:
        return principal_wan / n
    r = annual_rate / 12
    factor = (1 + r) ** n
    return principal_wan * r * factor / (factor - 1)


def rent_to_price_ratio(house: HouseInputs) -> float:
    """租售比 = 年租金 / 房屋总价。"""

    if house.total_price_wan <= 0:
        return 0.0
    return house.annual_rent_wan / house.total_price_wan


def annual_depreciation_rate(house: HouseInputs, current_year: int) -> float:
    """年折旧率（设计文档第三节第 5 项）。

    阶梯规则：
      - 0-5 年新房：0.5%
      - 5-15 年：1%
      - 15-25 年：1.5%
      - 25 年以上：2.5%
      - 无电梯额外加 0.5%
    """

    age = house.building_age(current_year)
    if age < 5:
        base = 0.005
    elif age < 15:
        base = 0.01
    elif age < 25:
        base = 0.015
    else:
        base = 0.025
    if not house.has_elevator:
        base += 0.005
    return base


def opportunity_cost_diff_wan(
    finance: FinanceInputs,
    house: HouseInputs,
    expected_investment_return: float,
    annual_depreciation_rate_value: float,
) -> float:
    """机会成本差额 = 首付 × 投资收益率 − (年租金 − 年物业费 − 年折旧成本)。

    正数表示「租房 + 把首付拿去投资」更划算。
    """

    invest_gain = finance.down_payment_wan * expected_investment_return
    annual_property_fee = house.annual_property_fee_wan()
    annual_depreciation_cost = house.total_price_wan * annual_depreciation_rate_value
    rent_side_cost = house.annual_rent_wan - annual_property_fee - annual_depreciation_cost
    return invest_gain - rent_side_cost


def liquidity_safety_months(finance: FinanceInputs) -> float:
    """流动性安全系数 = (流动性资产 − 首付) / 6 个月家庭支出。

    返回值单位为「6 个月支出」的倍数；为了便于评分时直接以「月数」对比，
    我们返回的是「剩余流动性能覆盖几个月支出」。
    """

    monthly_expense = finance.monthly_expense_wan()
    if monthly_expense <= 0:
        return float("inf")
    remaining = finance.liquid_assets_wan - finance.down_payment_wan
    return remaining / monthly_expense


def compute_metrics(inputs: UserInputs) -> DerivedMetrics:
    """从用户输入计算全部派生指标。"""

    house = inputs.house
    finance = inputs.finance
    pref = inputs.preference

    rtpr = rent_to_price_ratio(house)
    loan_principal = finance.loan_principal_wan(house.total_price_wan)
    monthly_payment = equal_installment_monthly_payment(
        loan_principal, finance.mortgage_rate, finance.mortgage_years
    )
    monthly_income = finance.household_monthly_income_wan()
    if monthly_income <= 0:
        dti = float("inf")
    else:
        dti = (monthly_payment + finance.other_monthly_debt_wan) / monthly_income

    depreciation = annual_depreciation_rate(house, inputs.current_year)
    opportunity_cost = opportunity_cost_diff_wan(
        finance, house, pref.expected_investment_return, depreciation
    )
    safety_months = liquidity_safety_months(finance)

    annual_property_fee = house.annual_property_fee_wan()
    fee_ratio = annual_property_fee / house.total_price_wan if house.total_price_wan > 0 else 0.0

    remaining_after_down = finance.liquid_assets_wan - finance.down_payment_wan

    return DerivedMetrics(
        rent_to_price_ratio=rtpr,
        monthly_payment_wan=monthly_payment,
        dti_ratio=dti,
        opportunity_cost_diff_wan=opportunity_cost,
        annual_depreciation_rate=depreciation,
        liquidity_safety_months=safety_months,
        building_age=house.building_age(inputs.current_year),
        annual_property_fee_ratio=fee_ratio,
        remaining_liquidity_after_down_payment_wan=remaining_after_down,
    )
