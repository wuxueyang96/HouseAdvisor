"""Streamlit local UI for HouseAdvisor market analysis.

The module is importable without Streamlit installed so regular unit tests and
CLI usage do not gain an optional UI dependency. Streamlit is imported only when
main() is executed.
"""

from __future__ import annotations

import json
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from . import (
    market_adjustments as adjustments,
    market_charts as charts,
    market_cleaning as cleaning,
    market_io as io,
    market_report as report,
    market_schemas as schemas,
    market_scoring as scoring,
    market_strategy as strategy,
    market_utils as utils,
    market_valuation as valuation,
)


UPLOAD_SPECS: dict[str, tuple[str, str]] = {
    "listings": ("listings.csv", ".csv"),
    "communities": ("communities.csv", ".csv"),
    "weekly": ("weekly_tracking.csv", ".csv"),
    "monthly": ("monthly_market.csv", ".csv"),
    "target": ("target_property.yaml", ".yaml"),
    "config": ("config.yaml", ".yaml"),
}


def _require_streamlit() -> Any:
    try:
        import streamlit as st
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Streamlit is not installed. Install it with: pip install -e \".[app]\""
        ) from exc
    return st


def _uploaded_suffix(uploaded_file: Any, fallback_suffix: str) -> str:
    suffix = Path(getattr(uploaded_file, "name", "")).suffix.lower()
    return suffix or fallback_suffix


def _save_uploaded_files(uploaded_files: Mapping[str, Any], input_dir: Path) -> dict[str, Path]:
    input_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, Path] = {}
    for key, uploaded_file in uploaded_files.items():
        _, fallback_suffix = UPLOAD_SPECS[key]
        path = input_dir / f"{key}{_uploaded_suffix(uploaded_file, fallback_suffix)}"
        path.write_bytes(uploaded_file.getvalue())
        saved[key] = path
    return saved


def run_analysis_from_paths(
    paths: Mapping[str, Path],
    output_dir: Path,
    valuation_date: date,
) -> dict[str, Any]:
    """Run the existing core pipeline and return UI-ready results."""
    config = utils.load_yaml(paths["config"])
    raw_listings = io.read_listings_csv(paths["listings"])
    communities = io.read_communities_csv(paths["communities"])
    weekly_tracking = io.read_weekly_tracking_csv(paths["weekly"])
    monthly_market = io.read_monthly_market_csv(paths["monthly"])
    target = io.read_target_yaml(paths["target"])

    listings = cleaning.clean_listings(raw_listings, config)
    valuation_result = valuation.estimate_fair_price(
        listings, target, communities, config, valuation_date
    )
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
    strategy_result = strategy.generate_strategy(valuation_result, trend_result, target, config)

    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.md"
    charts_dir = output_dir / "charts"
    report.generate_markdown_report(
        target, valuation_result, trend_result, strategy_result, report_path
    )
    charts.plot_target_vs_fair_range(valuation_result, charts_dir)
    charts.plot_weekly_inventory(weekly_tracking, target.community, charts_dir)
    charts.plot_trend_score_breakdown(trend_result, charts_dir)

    combined_result = {
        "valuation": valuation_result.model_dump(mode="json"),
        "trend_score": trend_result.model_dump(mode="json"),
        "strategy": strategy_result.model_dump(mode="json"),
    }
    result_json = json.dumps(combined_result, ensure_ascii=False, indent=2)

    chart_bytes = {
        "target_vs_fair_range.png": (charts_dir / "target_vs_fair_range.png").read_bytes(),
        "weekly_inventory.png": (charts_dir / "weekly_inventory.png").read_bytes(),
        "trend_score_breakdown.png": (charts_dir / "trend_score_breakdown.png").read_bytes(),
    }

    return {
        "target": target,
        "valuation": valuation_result,
        "trend": trend_result,
        "strategy": strategy_result,
        "listings_count_raw": len(raw_listings),
        "listings_count_cleaned": len(listings),
        "report_md": report_path.read_text(encoding="utf-8"),
        "result_json": result_json,
        "charts": chart_bytes,
        "comparable_samples": comparable_samples_dataframe(valuation_result),
    }


def comparable_samples_dataframe(
    valuation_result: schemas.ValuationResult,
) -> pd.DataFrame:
    """Return top comparable samples as a display-friendly DataFrame."""
    rows = [
        {
            "样本ID": sample.record_id,
            "小区": sample.community,
            "状态": sample.status,
            "原始单价": round(sample.original_unit_price_yuan, 0),
            "调整后单价": round(sample.adjusted_unit_price_yuan, 0),
            "权重": round(sample.weight, 3),
            "调整理由": sample.reasons,
        }
        for sample in valuation_result.top_comparable_samples
    ]
    return pd.DataFrame(rows)


def run_analysis_from_uploads(
    uploaded_files: Mapping[str, Any],
    valuation_date: date,
) -> dict[str, Any]:
    """Persist Streamlit uploads temporarily, then run the core pipeline."""
    with tempfile.TemporaryDirectory(prefix="house_advisor_market_") as tmp:
        tmp_dir = Path(tmp)
        paths = _save_uploaded_files(uploaded_files, tmp_dir / "input")
        return run_analysis_from_paths(paths, tmp_dir / "output", valuation_date)


def _render_valuation(st: Any, result: dict[str, Any]) -> None:
    valuation_result = result["valuation"]
    st.subheader("估值结果")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("P50 合理总价", f"{valuation_result.median_fair_total_price_wan:.1f} 万")
    col2.metric("合理总价区间", _format_range(valuation_result.fair_total_price_range_wan, "万"))
    col3.metric("目标报价", f"{valuation_result.target_total_price_wan:.1f} 万")
    col4.metric("相对 P50", f"{valuation_result.overpricing_pct_vs_p50 * 100:+.1f}%")

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "P25单价": valuation_result.p25_unit_price_yuan,
                    "P50单价": valuation_result.p50_unit_price_yuan,
                    "P75单价": valuation_result.p75_unit_price_yuan,
                    "总样本数": valuation_result.sample_count_total,
                    "核心样本数": valuation_result.sample_count_core,
                    "成交样本数": valuation_result.sample_count_sold,
                    "挂牌样本数": valuation_result.sample_count_active,
                }
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )
    for warning in valuation_result.warnings:
        st.warning(warning)


def _render_trend(st: Any, result: dict[str, Any]) -> None:
    trend_result = result["trend"]
    st.subheader("趋势评分")
    cols = st.columns(7)
    cols[0].metric("总分", f"{trend_result.total_score:+.1f}")
    cols[1].metric("城市", f"{trend_result.city_trend_score:+.0f}")
    cols[2].metric("区域", f"{trend_result.regional_heat_score:+.0f}")
    cols[3].metric("供需", f"{trend_result.community_supply_score:+.0f}")
    cols[4].metric("动量", f"{trend_result.price_momentum_score:+.0f}")
    cols[5].metric("稀缺", f"{trend_result.product_scarcity_score:+.0f}")
    cols[6].metric("政策", f"{trend_result.policy_finance_score:+.0f}")

    with st.expander("评分解释", expanded=True):
        for item in trend_result.explanation:
            st.write(f"- {item}")


def _render_strategy(st: Any, result: dict[str, Any]) -> None:
    strategy_result = result["strategy"]
    st.subheader("出价建议")
    col1, col2, col3 = st.columns(3)
    col1.metric("市场判断", strategy_result.market_view)
    col2.metric("首轮出价", f"{strategy_result.first_offer_price_wan:.1f} 万")
    col3.metric("最高接受价", f"{strategy_result.highest_acceptable_price_wan:.1f} 万")
    st.info(strategy_result.negotiation_advice)
    st.write(f"**安全边际：** {strategy_result.safety_margin_pct:.1f}%")
    st.write(f"**放弃条件：** {strategy_result.give_up_condition}")
    for note in strategy_result.risk_notes:
        st.write(f"- {note}")


def _render_comparables(st: Any, result: dict[str, Any]) -> None:
    st.subheader("核心可比样本")
    df = result["comparable_samples"]
    if df.empty:
        st.info("无可比样本。")
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)


def _render_charts(st: Any, result: dict[str, Any]) -> None:
    st.subheader("图表")
    col1, col2 = st.columns(2)
    col1.image(result["charts"]["target_vs_fair_range.png"], caption="目标单价 vs 合理区间")
    col2.image(result["charts"]["trend_score_breakdown.png"], caption="趋势评分分项")
    st.image(result["charts"]["weekly_inventory.png"], caption="周度挂牌量和最低挂牌单价")


def _render_downloads(st: Any, result: dict[str, Any]) -> None:
    st.subheader("下载")
    col1, col2 = st.columns(2)
    col1.download_button(
        "下载 report.md",
        data=result["report_md"],
        file_name="report.md",
        mime="text/markdown",
    )
    col2.download_button(
        "下载 result.json",
        data=result["result_json"],
        file_name="result.json",
        mime="application/json",
    )


def _format_range(values: list[float], suffix: str) -> str:
    return f"{values[0]:.1f}-{values[1]:.1f} {suffix}"


def main() -> None:
    st = _require_streamlit()
    st.set_page_config(page_title="个人购房判断工具", layout="wide")
    st.title("个人购房判断工具")
    st.caption("本地运行，只读取你上传的 CSV/Excel/YAML 文件。")

    uploaded_files: dict[str, Any] = {}
    with st.sidebar:
        st.header("输入文件")
        for key, (label, _) in UPLOAD_SPECS.items():
            file_types = (
                ["csv", "xlsx", "xls"]
                if key in {"listings", "communities", "weekly", "monthly"}
                else ["yaml", "yml"]
            )
            uploaded_files[key] = st.file_uploader(
                label, type=file_types, key=f"upload_{key}"
            )
        valuation_date = st.date_input("估值日期", value=date.today())
        missing = [label for key, (label, _) in UPLOAD_SPECS.items() if uploaded_files[key] is None]
        run_clicked = st.button("运行分析", type="primary", disabled=bool(missing))

    if missing:
        st.info("请上传全部 6 个输入文件后运行分析。")
        st.write("缺少文件：" + "、".join(missing))

    if run_clicked:
        try:
            with st.spinner("正在计算估值、趋势评分和出价策略..."):
                st.session_state["analysis_result"] = run_analysis_from_uploads(
                    {key: file for key, file in uploaded_files.items() if file is not None},
                    valuation_date,
                )
        except Exception as exc:
            st.error(f"分析失败：{exc}")
            return

    result = st.session_state.get("analysis_result")
    if not result:
        return

    target = result["target"]
    st.success(
        f"已完成：{target.city}{target.district}{target.area} {target.community}，"
        f"清洗后样本 {result['listings_count_cleaned']} 条。"
    )
    _render_valuation(st, result)
    _render_trend(st, result)
    _render_strategy(st, result)
    _render_comparables(st, result)
    _render_charts(st, result)
    _render_downloads(st, result)


if __name__ == "__main__":
    main()
