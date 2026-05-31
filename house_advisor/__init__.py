"""HouseAdvisor: 基于第一性原理的五维买房决策量化评估工具。

模块入口示例：

    from house_advisor import evaluate
    from house_advisor.models import build_sample_inputs

    inputs = build_sample_inputs()
    report = evaluate(inputs)
    print(report.total_score, report.conclusion)
"""

from house_advisor.decision import DEFAULT_WEIGHTS, evaluate
from house_advisor.models import (
    DecisionReport,
    DerivedMetrics,
    DimensionScore,
    FinanceInputs,
    HouseInputs,
    PreferenceInputs,
    UserInputs,
    build_sample_inputs,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_WEIGHTS",
    "DecisionReport",
    "DerivedMetrics",
    "DimensionScore",
    "FinanceInputs",
    "HouseInputs",
    "PreferenceInputs",
    "UserInputs",
    "build_sample_inputs",
    "evaluate",
]
