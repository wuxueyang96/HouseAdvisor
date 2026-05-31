"""Utility functions for HouseAdvisor market analysis."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML file and return its contents as a dict."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def save_json(data: Any, path: Path) -> None:
    """Save data as JSON to the given path."""
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)


def ensure_dir(path: Path) -> Path:
    """Ensure directory exists and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def month_diff(d1: date, d2: date) -> int:
    """Return the difference in months between two dates."""
    return (d1.year - d2.year) * 12 + (d1.month - d2.month)


def format_money_wan(val: float) -> str:
    """Format a value in 万元 as a human-readable string."""
    return f"{val:,.1f} 万元"


def format_pct(val: float) -> str:
    """Format a float as a percentage string."""
    return f"{val * 100:+.1f}%"


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a value between low and high."""
    return max(low, min(high, value))
