"""File I/O: read CSV/Excel/YAML files into structured data."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from . import market_schemas as schemas
from .market_utils import load_yaml


def _parse_date(val) -> Optional[date]:
    """Parse a date value from string or datetime."""
    if pd.isna(val):
        return None
    if isinstance(val, date):
        return val
    if isinstance(val, datetime):
        return val.date()
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_float(val) -> Optional[float]:
    """Parse a float value, returning None for invalid/missing."""
    if pd.isna(val):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _parse_int(val) -> Optional[int]:
    """Parse an int value, returning None for invalid/missing."""
    if pd.isna(val):
        return None
    try:
        f = float(val)
        if f != f:  # NaN
            return None
        return int(f)
    except (ValueError, TypeError):
        return None


def _parse_bool(val) -> bool:
    """Parse a boolean value."""
    if pd.isna(val):
        return False
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    return s in ("true", "1", "yes", "是")


def _parse_semicolon_list(val) -> list[str]:
    """Parse a semicolon-separated string into a list."""
    if pd.isna(val):
        return []
    s = str(val).strip()
    if not s:
        return []
    return [item.strip() for item in s.split(";") if item.strip()]


def _read_table(path: Path) -> pd.DataFrame:
    """Read a local CSV or Excel file and normalize column names."""
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        df = pd.read_excel(path, dtype=object)
    elif suffix == ".csv":
        df = pd.read_csv(path, dtype=object)
    else:
        raise ValueError(f"Unsupported input file type: {path.suffix}")

    df.columns = [
        str(col).strip().lower().replace(" ", "_").replace("-", "_")
        for col in df.columns
    ]
    return df


def read_listings_csv(path: Path) -> list[schemas.ListingRecord]:
    """Read listings data from CSV/Excel into ListingRecord objects."""
    df = _read_table(path)
    records: list[schemas.ListingRecord] = []

    for _, row in df.iterrows():
        try:
            unit_price = _parse_float(row.get("unit_price_yuan"))
            total_price = _parse_float(row.get("total_price_wan")) or 0.0
            area = _parse_float(row.get("area_sqm")) or 0.0

            # Compute unit_price if missing
            if unit_price is None and area > 0:
                unit_price = (total_price * 10000) / area

            rec = schemas.ListingRecord(
                record_id=str(row.get("record_id", "")).strip(),
                record_date=_parse_date(row.get("record_date")) or date.today(),
                city=str(row.get("city", "")).strip(),
                district=str(row.get("district", "")).strip(),
                area=str(row.get("area", "")).strip(),
                community=str(row.get("community", "")).strip(),
                source=str(row.get("source", "")).strip(),
                status=_safe_enum(row.get("status"), schemas.ListingStatus, "active_listing"),
                data_grade=_safe_enum(row.get("data_grade"), schemas.DataGrade, "C"),
                total_price_wan=total_price,
                area_sqm=area,
                unit_price_yuan=unit_price,
                bedrooms=_parse_int(row.get("bedrooms")) or 0,
                livingrooms=_parse_int(row.get("livingrooms")) or 0,
                floor_type=_safe_enum(row.get("floor_type"), schemas.FloorType, "unknown"),
                total_floors=_parse_int(row.get("total_floors")),
                orientation=str(row.get("orientation", "")).strip(),
                build_year=_parse_int(row.get("build_year")),
                has_elevator=_parse_bool(row.get("has_elevator")),
                decoration=_safe_enum(row.get("decoration"), schemas.Decoration, "unknown"),
                listing_date=_parse_date(row.get("listing_date")),
                sold_date=_parse_date(row.get("sold_date")),
                last_price_cut_wan=_parse_float(row.get("last_price_cut_wan")),
                price_cut_count=_parse_int(row.get("price_cut_count")),
                tax_status=_safe_enum(row.get("tax_status"), schemas.TaxStatus, "unknown"),
                defects=_parse_semicolon_list(row.get("defects")),
                advantages=_parse_semicolon_list(row.get("advantages")),
                notes=str(row.get("notes", "")).strip(),
            )
            records.append(rec)
        except Exception:
            continue

    return records


def read_communities_csv(path: Path) -> list[schemas.CommunityRecord]:
    """Read communities data from CSV/Excel into CommunityRecord objects."""
    df = _read_table(path)
    records: list[schemas.CommunityRecord] = []

    for _, row in df.iterrows():
        try:
            rec = schemas.CommunityRecord(
                community=str(row.get("community", "")).strip(),
                city=str(row.get("city", "")).strip(),
                district=str(row.get("district", "")).strip(),
                area=str(row.get("area", "")).strip(),
                build_year=_parse_int(row.get("build_year")),
                households=_parse_int(row.get("households")),
                property_fee=_parse_float(row.get("property_fee")),
                plot_ratio=_parse_float(row.get("plot_ratio")),
                green_ratio=_parse_float(row.get("green_ratio")),
                distance_to_subway_m=_parse_float(row.get("distance_to_subway_m")),
                school_tag=str(row.get("school_tag", "")).strip() if not pd.isna(row.get("school_tag")) else None,
                quality_score=_parse_int(row.get("quality_score")) or 3,
                scarcity_score=_parse_int(row.get("scarcity_score")) or 0,
                known_defects=str(row.get("known_defects", "")).strip(),
            )
            records.append(rec)
        except Exception:
            continue

    return records


def read_weekly_tracking_csv(path: Path) -> list[schemas.WeeklyTracking]:
    """Read weekly tracking data from CSV/Excel into WeeklyTracking objects."""
    df = _read_table(path)
    records: list[schemas.WeeklyTracking] = []

    for _, row in df.iterrows():
        try:
            rec = schemas.WeeklyTracking(
                week_start=_parse_date(row.get("week_start")) or date.today(),
                community=str(row.get("community", "")).strip(),
                active_listing_count=_parse_int(row.get("active_listing_count")) or 0,
                same_type_listing_count=_parse_int(row.get("same_type_listing_count")) or 0,
                new_listing_count=_parse_int(row.get("new_listing_count")) or 0,
                delisted_count=_parse_int(row.get("delisted_count")) or 0,
                price_cut_count=_parse_int(row.get("price_cut_count")) or 0,
                avg_price_cut_pct=_parse_float(row.get("avg_price_cut_pct")) or 0.0,
                lowest_unit_price_yuan=_parse_float(row.get("lowest_unit_price_yuan")) or 0.0,
                median_listing_unit_price_yuan=_parse_float(row.get("median_listing_unit_price_yuan")) or 0.0,
                notes=str(row.get("notes", "")).strip(),
            )
            records.append(rec)
        except Exception:
            continue

    return records


def read_monthly_market_csv(path: Path) -> list[schemas.MonthlyMarket]:
    """Read monthly market data from CSV/Excel into MonthlyMarket objects."""
    df = _read_table(path)
    records: list[schemas.MonthlyMarket] = []

    for _, row in df.iterrows():
        try:
            rec = schemas.MonthlyMarket(
                month=_parse_date(row.get("month")) or date.today(),
                city=str(row.get("city", "")).strip(),
                district=str(row.get("district", "")).strip(),
                area=str(row.get("area", "")).strip(),
                city_secondary_price_index=_parse_float(row.get("city_secondary_price_index")),
                city_secondary_mom_pct=_parse_float(row.get("city_secondary_mom_pct")),
                district_transaction_count=_parse_int(row.get("district_transaction_count")),
                area_transaction_count=_parse_int(row.get("area_transaction_count")),
                district_transaction_area_sqm=_parse_float(row.get("district_transaction_area_sqm")),
                lpr_5y_pct=_parse_float(row.get("lpr_5y_pct")),
                policy_score=_parse_int(row.get("policy_score")) or 0,
                notes=str(row.get("notes", "")).strip(),
            )
            records.append(rec)
        except Exception:
            continue

    return records


def read_target_yaml(path: Path) -> schemas.TargetProperty:
    """Read target_property.yaml and return TargetProperty."""
    data = load_yaml(path)
    target_data = data.get("target", data)
    return schemas.TargetProperty(**target_data)


def _safe_enum(val, enum_cls, default):
    """Safely parse an enum value, falling back to default."""
    if pd.isna(val):
        return enum_cls(default)
    s = str(val).strip().lower().replace("-", "_")
    try:
        return enum_cls(s)
    except ValueError:
        return enum_cls(default)
