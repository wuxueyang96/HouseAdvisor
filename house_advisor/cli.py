"""命令行入口。

支持四种使用方式：
- ``--sample``               跑设计文档示例案例
- ``--input <file.json>``    从 JSON 文件读取参数
- ``--interactive``          逐项交互输入
- ``--simulate <param>``     在加载的参数上做 what-if 扫描
- ``--weights <file.json>``  覆盖默认五维权重
- ``market-analyze``         基于本地房源样本做市场估值、趋势和出价分析

任意时刻可加 ``--verbose`` 输出维度计算明细。
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from house_advisor.decision import DEFAULT_WEIGHTS, Weights, evaluate
from house_advisor.models import (
    FinanceInputs,
    HouseInputs,
    PreferenceInputs,
    UserInputs,
    build_sample_inputs,
)
from house_advisor.report import render, render_dimensions_detail
from house_advisor.simulator import SUPPORTED_PARAMS, render_table, run


def _load_inputs_from_json(path: Path) -> UserInputs:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return UserInputs.from_dict(data)


def _load_weights(path: Path) -> Weights:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return Weights.from_dict(data)


def _ask(prompt: str, default: Any, cast=float) -> Any:
    raw = input(f"{prompt} [默认 {default}]: ").strip()
    if not raw:
        return default
    if cast is bool:
        return raw.lower() in {"y", "yes", "true", "1", "是"}
    return cast(raw)


def _interactive_inputs() -> UserInputs:
    """逐项交互输入，所有字段都有合理默认。"""

    print("=== HouseAdvisor 交互式输入（直接回车使用默认值） ===\n")

    print("[房屋与市场]")
    total_price = _ask("房屋总价 (万元)", 350.0)
    annual_rent = _ask("同地段年租金 (万元)", 7.2)
    land_remaining = _ask("土地使用年限剩余 (年)", 58, cast=int)
    built_year = _ask("房屋建成年份", 2014, cast=int)
    has_elevator = _ask("是否带电梯 (y/n)", True, cast=bool)
    fee = _ask("物业费 (元/平米/月)", 2.5)
    area = _ask("建筑面积 (平米)", 90.0)
    holding = _ask("预计持有年限", 8, cast=int)

    print("\n[个人财务]")
    income = _ask("家庭年税后收入 (万元)", 36.0)
    liquid = _ask("现有流动性资产 (万元)", 140.0)
    down = _ask("首付金额 (万元)", 105.0)
    rate = _ask("房贷年化利率 (小数，如 0.041)", 0.041)
    years = _ask("贷款年限", 30, cast=int)
    other = _ask("其它月供 (万元)", 0.0)
    borrowed = _ask("首付中亲友借款 (万元)", 0.0)
    annual_exp = _ask("家庭年支出 (万元)", 21.6)

    print("\n[机会成本与生活]")
    rfr = _ask("无风险利率 (小数)", 0.028)
    er = _ask("个人投资年化收益率预期", 0.05)
    dti = _ask("月供占收入可接受上限", 0.40)
    new_com = _ask("目标房通勤单程 (分钟)", 20.0)
    household = _ask("家庭常驻人口", 3, cast=int)
    school_lock = _ask("是否锁定学区房 (有学龄/即将上学子女) (y/n)", True, cast=bool)

    house = HouseInputs(
        total_price_wan=total_price,
        annual_rent_wan=annual_rent,
        land_years_remaining=land_remaining,
        built_year=built_year,
        has_elevator=has_elevator,
        property_fee_per_sqm_month=fee,
        area_sqm=area,
        holding_years=holding,
    )
    finance = FinanceInputs(
        household_annual_income_wan=income,
        liquid_assets_wan=liquid,
        down_payment_wan=down,
        mortgage_rate=rate,
        mortgage_years=years,
        other_monthly_debt_wan=other,
        borrowed_for_down_payment_wan=borrowed,
        annual_household_expense_wan=annual_exp,
    )
    pref = PreferenceInputs(
        risk_free_rate=rfr,
        expected_investment_return=er,
        max_dti_acceptable=dti,
        new_commute_minutes=new_com,
        household_size=household,
        locked_in_school_district=school_lock,
    )
    return UserInputs(house=house, finance=finance, preference=pref)


def _serialize_inputs(inputs: UserInputs) -> dict[str, Any]:
    return {
        "house": asdict(inputs.house),
        "finance": asdict(inputs.finance),
        "preference": asdict(inputs.preference),
        "current_year": inputs.current_year,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="house-advisor",
        description="买房决策评估：五维租买评分 + 本地市场估值分析",
    )
    subparsers = p.add_subparsers(dest="command")
    market = subparsers.add_parser(
        "market-analyze",
        help="基于手工维护的房源样本做估值、趋势和出价分析",
        description=(
            "读取本地 CSV/Excel/YAML 数据，输出合理价区间、趋势评分、"
            "出价建议和报告"
        ),
    )
    market.add_argument(
        "--listings", type=str, required=True, help="房源样本 CSV/Excel 文件路径"
    )
    market.add_argument(
        "--communities", type=str, required=True, help="小区基础表 CSV/Excel 文件路径"
    )
    market.add_argument(
        "--weekly", type=str, required=True, help="每周挂牌跟踪 CSV/Excel 文件路径"
    )
    market.add_argument(
        "--monthly", type=str, required=True, help="月度市场 CSV/Excel 文件路径"
    )
    market.add_argument(
        "--target", type=str, required=True, help="目标房源 YAML 文件路径"
    )
    market.add_argument(
        "--config", type=str, default="examples/market_config.yaml", help="配置文件路径"
    )
    market.add_argument("--output", type=str, default="output/market", help="输出目录")
    market.add_argument("--date", type=str, default=None, help="估值日期 (YYYY-MM-DD)")

    src = p.add_mutually_exclusive_group()
    src.add_argument("--sample", action="store_true", help="使用内置示例案例")
    src.add_argument("--input", type=Path, help="从 JSON 文件加载输入参数")
    src.add_argument("--interactive", action="store_true", help="交互式输入参数")
    p.add_argument("--weights", type=Path, help="自定义五维权重 JSON 文件")
    p.add_argument(
        "--simulate",
        choices=SUPPORTED_PARAMS,
        help=f"参数扫描：{', '.join(SUPPORTED_PARAMS)}",
    )
    p.add_argument(
        "--no-emoji",
        action="store_true",
        help="不使用 emoji 颜色标记（用 [绿]/[黄]/[红] 文本代替）",
    )
    p.add_argument(
        "--verbose", action="store_true", help="输出每个维度的计算明细"
    )
    p.add_argument(
        "--dump-sample",
        type=Path,
        help="将示例输入写入指定 JSON 文件后退出（便于编辑）",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "market-analyze":
        try:
            from house_advisor.market_cli import run_analyze
        except ModuleNotFoundError as exc:
            optional_deps = {
                "matplotlib",
                "numpy",
                "openpyxl",
                "pandas",
                "pydantic",
                "yaml",
            }
            if exc.name in optional_deps:
                print(
                    "market-analyze 需要市场分析依赖。请先安装："
                    'pip install -e ".[market]"'
                )
                return 2
            raise
        return run_analyze(args)

    if args.dump_sample is not None:
        with args.dump_sample.open("w", encoding="utf-8") as f:
            json.dump(
                _serialize_inputs(build_sample_inputs()),
                f,
                ensure_ascii=False,
                indent=2,
            )
        print(f"已写入示例输入到 {args.dump_sample}")
        return 0

    if args.input:
        inputs = _load_inputs_from_json(args.input)
    elif args.interactive:
        inputs = _interactive_inputs()
    else:
        inputs = build_sample_inputs()

    weights = _load_weights(args.weights) if args.weights else DEFAULT_WEIGHTS

    if args.simulate:
        rows = run(inputs, args.simulate, weights=weights)
        print(render_table(rows, args.simulate))
        return 0

    report = evaluate(inputs, weights)
    print(render(report, use_emoji=not args.no_emoji))
    if args.verbose:
        print()
        print(render_dimensions_detail(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
