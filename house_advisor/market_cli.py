"""CLI helpers for the market-comparable analysis command."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from . import market_adjustments as adjustments
from . import market_charts as charts
from . import market_cleaning as cleaning
from . import market_io as io
from . import market_report as report
from . import market_scoring as scoring
from . import market_strategy as strategy
from . import market_utils as utils
from . import market_valuation as valuation


def add_market_analyze_arguments(parser: argparse.ArgumentParser) -> None:
    """Attach market-analysis arguments to an argparse parser."""

    parser.add_argument(
        "--listings", type=str, required=True, help="房源样本 CSV/Excel 文件路径"
    )
    parser.add_argument(
        "--communities", type=str, required=True, help="小区基础表 CSV/Excel 文件路径"
    )
    parser.add_argument(
        "--weekly", type=str, required=True, help="每周挂牌跟踪 CSV/Excel 文件路径"
    )
    parser.add_argument(
        "--monthly", type=str, required=True, help="月度市场 CSV/Excel 文件路径"
    )
    parser.add_argument(
        "--target", type=str, required=True, help="目标房源 YAML 文件路径"
    )
    parser.add_argument(
        "--config", type=str, default="examples/market_config.yaml", help="配置文件路径"
    )
    parser.add_argument("--output", type=str, default="output/market", help="输出目录")
    parser.add_argument("--date", type=str, default=None, help="估值日期 (YYYY-MM-DD)")


def main(argv: list[str] | None = None) -> int:
    """Standalone entry point for direct module execution."""

    parser = argparse.ArgumentParser(
        prog="house-advisor market-analyze",
        description="基于手工维护数据的本地房源估值、趋势和出价分析",
    )
    add_market_analyze_arguments(parser)
    return run_analyze(parser.parse_args(argv))


def run_analyze(args) -> int:
    print("=" * 60)
    print("  HouseAdvisor 市场估值与出价分析")
    print("=" * 60)
    print()

    # Load config
    config_path = Path(args.config)
    print(f"[1/8] 加载配置: {config_path}")
    config = utils.load_yaml(config_path)

    # Load data
    print(f"[2/8] 加载数据...")
    raw_listings = io.read_listings_csv(Path(args.listings))
    communities = io.read_communities_csv(Path(args.communities))
    weekly_tracking = io.read_weekly_tracking_csv(Path(args.weekly))
    monthly_market = io.read_monthly_market_csv(Path(args.monthly))
    target = io.read_target_yaml(Path(args.target))
    print(f"      - 房源样本: {len(raw_listings)} 条")
    print(f"      - 小区记录: {len(communities)} 条")
    print(f"      - 周度跟踪: {len(weekly_tracking)} 条")
    print(f"      - 月度市场: {len(monthly_market)} 条")
    print(f"      - 目标: {target.community} {target.total_price_wan}万")

    # Clean
    print(f"[3/8] 数据清洗...")
    listings = cleaning.clean_listings(raw_listings, config)
    print(f"      - 有效样本: {len(listings)} 条")
    low_out = sum(1 for l in listings if l.outlier_tag == "too_low_outlier")
    high_out = sum(1 for l in listings if l.outlier_tag == "too_high_outlier")
    print(f"      - 异常标记: 偏低{low_out}条, 偏高{high_out}条")

    # Set valuation date
    if args.date:
        valuation_date = date.fromisoformat(args.date)
    else:
        from datetime import date as dt_date
        valuation_date = dt_date.today()

    # Valuation
    print(f"[4/8] 估值计算...")
    val_result = valuation.estimate_fair_price(
        listings, target, communities, config, valuation_date
    )
    print(f"      - P50 合理单价: {val_result.p50_unit_price_yuan:,.0f} 元/㎡")
    print(f"      - P50 合理总价: {val_result.median_fair_total_price_wan:.1f} 万元")
    print(f"      - 核心样本: {val_result.sample_count_core}")
    for w in val_result.warnings:
        print(f"      - ⚠ {w}")

    # Scoring
    print(f"[5/8] 趋势评分...")
    adjusted_prices = [
        adjustments.adjust_unit_price(sample, target, config).adjusted_unit_price_yuan
        for sample in listings
    ]
    trend_result = scoring.compute_trend_score(
        target,
        weekly_tracking,
        monthly_market,
        communities,
        listings,
        adjusted_prices,
        valuation_date,
        config,
    )
    print(f"      - 趋势总分: {trend_result.total_score:+.1f}")

    # Strategy
    print(f"[6/8] 出价策略...")
    strat_result = strategy.generate_strategy(val_result, trend_result, target, config)
    print(f"      - 市场判断: {strat_result.market_view}")
    print(f"      - 首轮出价: {strat_result.first_offer_price_wan:.1f} 万")
    print(f"      - 最高接受价: {strat_result.highest_acceptable_price_wan:.1f} 万")

    # Output
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"[7/8] 生成报告 & 图表 -> {output_dir}")

    # Report
    report.generate_markdown_report(
        target, val_result, trend_result, strat_result, output_dir / "report.md"
    )

    # JSON outputs
    utils.save_json(val_result.model_dump(), output_dir / "valuation_result.json")
    utils.save_json(trend_result.model_dump(), output_dir / "trend_score.json")
    utils.save_json(strat_result.model_dump(), output_dir / "strategy_result.json")

    # Charts
    charts_dir = output_dir / "charts"
    charts.plot_target_vs_fair_range(val_result, charts_dir)
    charts.plot_weekly_inventory(weekly_tracking, target.community, charts_dir)
    charts.plot_trend_score_breakdown(trend_result, charts_dir)

    print(f"[8/8] 完成!")
    print()
    print(f"输出文件:")
    print(f"  - {output_dir / 'report.md'}")
    print(f"  - {output_dir / 'valuation_result.json'}")
    print(f"  - {output_dir / 'trend_score.json'}")
    print(f"  - {output_dir / 'strategy_result.json'}")
    print(f"  - {output_dir / 'charts' / 'target_vs_fair_range.png'}")
    print(f"  - {output_dir / 'charts' / 'weekly_inventory.png'}")
    print(f"  - {output_dir / 'charts' / 'trend_score_breakdown.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
