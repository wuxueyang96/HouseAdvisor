"""报告渲染与端到端测试。"""

from __future__ import annotations

from dataclasses import replace

from house_advisor.decision import evaluate
from house_advisor.models import build_sample_inputs
from house_advisor.report import render, render_dimensions_detail
from house_advisor.simulator import render_table, run


class TestRender:
    def test_sample_report_contains_expected_sections(self):
        report = evaluate(build_sample_inputs())
        text = render(report)
        for keyword in [
            "买房决策量化报告",
            "房屋信息",
            "财务状况",
            "各维度评分",
            "综合得分",
            "关键派生指标",
            "风险提示",
            "个性化建议",
        ]:
            assert keyword in text

    def test_no_emoji_fallback(self):
        report = evaluate(build_sample_inputs())
        text = render(report, use_emoji=False)
        assert "🟢" not in text and "🟡" not in text and "🔴" not in text
        assert "[绿]" in text or "[黄]" in text or "[红]" in text

    def test_dimensions_detail(self):
        report = evaluate(build_sample_inputs())
        detail = render_dimensions_detail(report)
        for d in report.dimensions:
            assert d.name in detail

    def test_override_annotation_shows(self):
        inputs = build_sample_inputs()
        bad_finance = replace(
            inputs.finance,
            household_annual_income_wan=10.0,
            down_payment_wan=20.0,
        )
        report = evaluate(replace(inputs, finance=bad_finance))
        text = render(report)
        assert "硬性否决" in text


class TestSimulator:
    def test_holding_years_monotonic(self):
        rows = run(build_sample_inputs(), "holding_years", values=[3, 5, 8, 12, 20])
        scores = [r.total_score for r in rows]
        # 持有年限越长，维度3 分越高，整体总分非递减
        assert scores == sorted(scores)

    def test_down_payment_ratio_affects_score(self):
        rows = run(
            build_sample_inputs(),
            "down_payment_ratio",
            values=[0.30, 0.50, 0.70],
        )
        scores = [r.total_score for r in rows]
        # 三个不同首付比例应产生 ≥2 个不同总分
        assert len(set(round(s, 2) for s in scores)) >= 2

    def test_render_table_contains_header(self):
        rows = run(build_sample_inputs(), "holding_years", values=[5, 10, 15])
        text = render_table(rows, "holding_years")
        assert "持有年限" in text
        assert "总分" in text
        assert "结论" in text
