"""Chart generation with matplotlib."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as ticker  # noqa: E402

from . import market_schemas as schemas
from . import market_utils as utils


def plot_target_vs_fair_range(
    valuation: schemas.ValuationResult,
    output_dir: Path,
) -> None:
    """Plot target unit price vs P25/P50/P75 fair range."""
    fig, ax = plt.subplots(figsize=(8, 5))

    labels = ["P25", "P50", "P75", "Target"]
    prices = [
        valuation.p25_unit_price_yuan,
        valuation.p50_unit_price_yuan,
        valuation.p75_unit_price_yuan,
        valuation.target_unit_price_yuan,
    ]

    bars = ax.bar(labels, prices, alpha=0.8)
    ax.set_ylabel("Unit price (yuan/sqm)")
    ax.set_title("Target Unit Price vs Fair Range")
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))

    for bar, price in zip(bars, prices):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 100,
                f"{price:,.0f}", ha="center", va="bottom", fontsize=10)

    plt.tight_layout()
    output_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_dir / "target_vs_fair_range.png", dpi=150)
    plt.close(fig)


def plot_weekly_inventory(
    weekly_tracking: list[schemas.WeeklyTracking],
    target_community: str,
    output_dir: Path,
) -> None:
    """Plot weekly active listing count and lowest unit price for target community."""
    community_data = sorted(
        [w for w in weekly_tracking if w.community == target_community],
        key=lambda w: w.week_start,
    )

    if not community_data:
        utils.ensure_dir(output_dir)
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.text(0.5, 0.5, "No weekly tracking data", ha="center", va="center")
        fig.savefig(output_dir / "weekly_inventory.png", dpi=150)
        plt.close(fig)
        return

    weeks = [w.week_start for w in community_data]
    active_counts = [w.active_listing_count for w in community_data]
    lowest_prices = [w.lowest_unit_price_yuan for w in community_data]

    fig, ax1 = plt.subplots(figsize=(10, 6))

    ax1.bar(weeks, active_counts, alpha=0.6, label="Active listings")
    ax1.set_ylabel("Active listings")
    ax1.set_xlabel("Week start")

    ax2 = ax1.twinx()
    ax2.plot(weeks, lowest_prices, marker="o", linewidth=2, markersize=6, label="Lowest unit price")
    ax2.set_ylabel("Lowest unit price (yuan/sqm)")
    ax2.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))

    ax1.set_title("Weekly Inventory and Lowest Listing Price")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

    fig.autofmt_xdate()
    plt.tight_layout()
    output_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_dir / "weekly_inventory.png", dpi=150)
    plt.close(fig)


def plot_trend_score_breakdown(
    trend: schemas.TrendScoreResult,
    output_dir: Path,
) -> None:
    """Plot trend score breakdown as a horizontal bar chart."""
    fig, ax = plt.subplots(figsize=(8, 6))

    categories = [
        ("City trend", trend.city_trend_score),
        ("Regional heat", trend.regional_heat_score),
        ("Supply pressure", trend.community_supply_score),
        ("Price momentum", trend.price_momentum_score),
        ("Scarcity", trend.product_scarcity_score),
        ("Policy finance", trend.policy_finance_score),
    ]

    names = [c[0] for c in categories]
    scores = [c[1] for c in categories]
    bars = ax.barh(names, scores, alpha=0.8)
    ax.axvline(x=0, linewidth=0.5)
    ax.set_xlabel("Score")
    ax.set_title(f"Trend Score Breakdown (Total: {trend.total_score:+.1f})")

    for bar, score in zip(bars, scores):
        x_pos = bar.get_x() + bar.get_width()
        offset = -0.3 if score < 0 else 0.1
        ax.text(x_pos + offset, bar.get_y() + bar.get_height() / 2,
                f"{score:+.0f}", va="center", fontsize=10)

    plt.tight_layout()
    output_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_dir / "trend_score_breakdown.png", dpi=150)
    plt.close(fig)
