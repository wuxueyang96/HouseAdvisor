"""参数扫描模拟器（设计文档第七节）。

支持对「持有年限」和「首付比例」两个最常见的变量做 what-if 分析，
观察总分与各维度分数的变化。
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from house_advisor.decision import DEFAULT_WEIGHTS, Weights, evaluate
from house_advisor.models import DecisionReport, UserInputs


@dataclass
class SimulationRow:
    """一次扫描的结果（一行）。"""

    label: str
    parameter_value: float
    total_score: float
    conclusion: str
    dimension_scores: dict[str, float]


SUPPORTED_PARAMS = ("holding_years", "down_payment_ratio")


def _default_values(param: str) -> list[float]:
    if param == "holding_years":
        return [3, 5, 8, 10, 15, 20, 30]
    if param == "down_payment_ratio":
        return [0.30, 0.40, 0.50, 0.60, 0.70]
    raise ValueError(f"未知参数 {param}")


def _apply_param(inputs: UserInputs, param: str, value: float) -> UserInputs:
    """生成一个新的 UserInputs，修改指定参数为新值。"""

    if param == "holding_years":
        new_house = replace(inputs.house, holding_years=int(value))
        return replace(inputs, house=new_house)
    if param == "down_payment_ratio":
        new_down = inputs.house.total_price_wan * value
        new_finance = replace(inputs.finance, down_payment_wan=new_down)
        return replace(inputs, finance=new_finance)
    raise ValueError(f"未知参数 {param}")


def _format_label(param: str, value: float) -> str:
    if param == "holding_years":
        return f"{int(value)} 年"
    if param == "down_payment_ratio":
        return f"{value * 100:.0f}%"
    return str(value)


def run(
    inputs: UserInputs,
    param: str,
    values: list[float] | None = None,
    weights: Weights | None = None,
) -> list[SimulationRow]:
    """对参数 ``param`` 在 ``values`` 上扫描，返回每个取值的报告摘要。"""

    if param not in SUPPORTED_PARAMS:
        raise ValueError(
            f"不支持扫描 {param}，可选：{', '.join(SUPPORTED_PARAMS)}"
        )
    if values is None:
        values = _default_values(param)
    w = weights or DEFAULT_WEIGHTS

    rows: list[SimulationRow] = []
    for v in values:
        new_inputs = _apply_param(inputs, param, v)
        report: DecisionReport = evaluate(new_inputs, w)
        rows.append(
            SimulationRow(
                label=_format_label(param, v),
                parameter_value=v,
                total_score=report.total_score,
                conclusion=report.conclusion,
                dimension_scores={d.name: d.score for d in report.dimensions},
            )
        )
    return rows


def render_table(rows: list[SimulationRow], param: str) -> str:
    """把扫描结果渲染成等宽中文表格。"""

    param_zh = {
        "holding_years": "持有年限",
        "down_payment_ratio": "首付比例",
    }.get(param, param)

    if not rows:
        return f"（{param_zh}: 无扫描结果）"

    dim_names = list(rows[0].dimension_scores.keys())

    header = (
        ["参数"]
        + ["总分", "结论"]
        + [name for name in dim_names]
    )
    col_widths = [max(_visual_width(h), 8) for h in header]
    for row in rows:
        values = (
            [row.label]
            + [f"{row.total_score:.1f}", row.conclusion]
            + [f"{row.dimension_scores[n]:.1f}" for n in dim_names]
        )
        for i, v in enumerate(values):
            col_widths[i] = max(col_widths[i], _visual_width(v))

    def fmt_row(cells: list[str]) -> str:
        out = []
        for i, c in enumerate(cells):
            pad = col_widths[i] - _visual_width(c)
            out.append(c + " " * pad)
        return " | ".join(out)

    sep = "-+-".join("-" * w for w in col_widths)
    lines = [f"【参数扫描：{param_zh}】", fmt_row(header), sep]
    for row in rows:
        cells = (
            [row.label]
            + [f"{row.total_score:.1f}", row.conclusion]
            + [f"{row.dimension_scores[n]:.1f}" for n in dim_names]
        )
        lines.append(fmt_row(cells))
    return "\n".join(lines)


def _visual_width(s: str) -> int:
    return sum(2 if ord(ch) > 127 else 1 for ch in s)


__all__ = ["SimulationRow", "SUPPORTED_PARAMS", "render_table", "run"]
