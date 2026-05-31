"""Data cleaning: validate, compute missing fields, tag outliers."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

from . import market_schemas as schemas


def clean_listings(
    raw: list[schemas.ListingRecord],
    config: dict[str, Any],
) -> list[schemas.CleanedListing]:
    """Clean and validate listing records.

    Steps:
    1. Remove invalid records (area <= 0 or total_price <= 0)
    2. Compute missing unit_price_yuan
    3. Tag outliers based on city-level price distribution
    4. Return CleanedListing objects with guaranteed unit_price_yuan
    """
    outlier_cfg = config.get("cleaning", {}).get("outlier", {})
    low_mult = outlier_cfg.get("too_low_multiplier", 0.5)
    high_mult = outlier_cfg.get("too_high_multiplier", 1.5)

    valid: list[schemas.ListingRecord] = []
    for rec in raw:
        if rec.area_sqm <= 0 or rec.total_price_wan <= 0:
            continue
        if rec.area_sqm > 1000:  # unrealistic
            continue
        if rec.total_price_wan > 100000:  # unrealistic
            continue
        valid.append(rec)

    # Compute per-city price thresholds for outlier detection
    city_prices: dict[str, list[float]] = {}
    for rec in valid:
        up = rec.unit_price_yuan
        if up is None and rec.area_sqm > 0:
            up = (rec.total_price_wan * 10000) / rec.area_sqm
        if up is not None and up > 0:
            city_prices.setdefault(rec.city, []).append(up)

    city_thresholds: dict[str, tuple[float, float]] = {}
    for city, prices in city_prices.items():
        arr = np.array(prices)
        p1 = float(np.percentile(arr, 1))
        p99 = float(np.percentile(arr, 99))
        city_thresholds[city] = (p1 * low_mult, p99 * high_mult)

    cleaned: list[schemas.CleanedListing] = []
    for rec in valid:
        # Compute unit_price if missing
        unit_price = rec.unit_price_yuan
        if unit_price is None and rec.area_sqm > 0:
            unit_price = (rec.total_price_wan * 10000) / rec.area_sqm
        if unit_price is None or unit_price <= 0:
            continue

        # Tag outliers
        outlier_tag = "normal"
        if rec.city in city_thresholds:
            low_thresh, high_thresh = city_thresholds[rec.city]
            if unit_price < low_thresh:
                outlier_tag = "too_low_outlier"
            elif unit_price > high_thresh:
                outlier_tag = "too_high_outlier"

        rec_dict = rec.model_dump()
        rec_dict.pop("unit_price_yuan", None)
        cleaned.append(
            schemas.CleanedListing(
                **rec_dict,
                unit_price_yuan=unit_price,
                outlier_tag=outlier_tag,
            )
        )

    return cleaned
