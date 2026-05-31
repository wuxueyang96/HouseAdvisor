"""Pydantic schemas for HouseAdvisor market analysis."""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class DataGrade(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class ListingStatus(str, Enum):
    SOLD = "sold"
    ACTIVE_LISTING = "active_listing"
    PRICE_CUT_LISTING = "price_cut_listing"
    DELISTED = "delisted"
    RUMOR = "rumor"


class FloorType(str, Enum):
    LOW = "low"
    MIDDLE = "middle"
    HIGH = "high"
    TOP = "top"
    BOTTOM = "bottom"
    UNKNOWN = "unknown"


class Decoration(str, Enum):
    ROUGH = "rough"
    SIMPLE = "simple"
    NORMAL = "normal"
    GOOD = "good"
    LUXURY = "luxury"
    UNKNOWN = "unknown"


class TaxStatus(str, Enum):
    MANWU_UNIQUE = "manwu_unique"
    MANWU_NOT_UNIQUE = "manwu_not_unique"
    NOT_MANWU = "not_manwu"
    UNKNOWN = "unknown"


# --- Raw listing record ---
class ListingRecord(BaseModel):
    record_id: str
    record_date: date
    city: str
    district: str
    area: str
    community: str
    source: str
    status: ListingStatus
    data_grade: DataGrade = DataGrade.C
    total_price_wan: float
    area_sqm: float
    unit_price_yuan: Optional[float] = None
    bedrooms: int
    livingrooms: int
    floor_type: FloorType = FloorType.UNKNOWN
    total_floors: Optional[int] = None
    orientation: str = ""
    build_year: Optional[int] = None
    has_elevator: bool = False
    decoration: Decoration = Decoration.UNKNOWN
    listing_date: Optional[date] = None
    sold_date: Optional[date] = None
    last_price_cut_wan: Optional[float] = None
    price_cut_count: Optional[int] = None
    tax_status: TaxStatus = TaxStatus.UNKNOWN
    defects: list[str] = Field(default_factory=list)
    advantages: list[str] = Field(default_factory=list)
    notes: str = ""


# --- Cleaned listing with computed fields ---
class CleanedListing(ListingRecord):
    """Listing after cleaning, with guaranteed unit_price_yuan and outlier tag."""
    unit_price_yuan: float  # guaranteed after cleaning
    outlier_tag: str = "normal"  # normal, too_low_outlier, too_high_outlier


# --- Community record ---
class CommunityRecord(BaseModel):
    community: str
    city: str
    district: str
    area: str
    build_year: Optional[int] = None
    households: Optional[int] = None
    property_fee: Optional[float] = None
    plot_ratio: Optional[float] = None
    green_ratio: Optional[float] = None
    distance_to_subway_m: Optional[float] = None
    school_tag: Optional[str] = None
    quality_score: int = 3
    scarcity_score: int = 0
    known_defects: str = ""


# --- Weekly tracking record ---
class WeeklyTracking(BaseModel):
    week_start: date
    community: str
    active_listing_count: int
    same_type_listing_count: int
    new_listing_count: int
    delisted_count: int
    price_cut_count: int
    avg_price_cut_pct: float = 0.0
    lowest_unit_price_yuan: float
    median_listing_unit_price_yuan: float
    notes: str = ""


# --- Monthly market record ---
class MonthlyMarket(BaseModel):
    month: date
    city: str
    district: str = ""
    area: str = ""
    city_secondary_price_index: Optional[float] = None
    city_secondary_mom_pct: Optional[float] = None
    district_transaction_count: Optional[int] = None
    area_transaction_count: Optional[int] = None
    district_transaction_area_sqm: Optional[float] = None
    lpr_5y_pct: Optional[float] = None
    policy_score: int = 0
    notes: str = ""


# --- Target property ---
class TargetProperty(BaseModel):
    city: str
    district: str
    area: str
    community: str
    total_price_wan: float
    area_sqm: float
    unit_price_yuan: float
    bedrooms: int
    livingrooms: int
    floor_type: FloorType
    total_floors: Optional[int] = None
    orientation: str
    build_year: Optional[int] = None
    has_elevator: bool
    decoration: Decoration
    tax_status: TaxStatus
    defects: list[str] = Field(default_factory=list)
    advantages: list[str] = Field(default_factory=list)
    holding_years: int = 5
    self_use: bool = True


class TargetConfig(BaseModel):
    target: TargetProperty


# --- Adjustment result ---
class AdjustmentResult(BaseModel):
    original_unit_price_yuan: float
    adjusted_unit_price_yuan: float
    total_adjustment_pct: float
    reasons: list[str] = Field(default_factory=list)


# --- Weight breakdown ---
class WeightBreakdown(BaseModel):
    data_reliability_weight: float
    freshness_weight: float
    similarity_weight: float
    status_weight: float
    outlier_weight: float
    final_weight: float
    valuation_date: date
    days_old: int
    similarity_level: str = "other"
    excluded: bool = False
    exclusion_reason: str = ""


# --- Valuation result ---
class ComparableSample(BaseModel):
    record_id: str
    community: str
    status: str
    original_unit_price_yuan: float
    adjusted_unit_price_yuan: float
    weight: float
    reasons: str


class ValuationResult(BaseModel):
    p25_unit_price_yuan: float
    p50_unit_price_yuan: float
    p75_unit_price_yuan: float
    fair_unit_price_range_yuan: list[float]  # [p25, p75]
    fair_total_price_range_wan: list[float]  # [p25*area/10000, p75*area/10000]
    median_fair_total_price_wan: float
    target_unit_price_yuan: float
    target_total_price_wan: float
    overpricing_pct_vs_p50: float
    sample_count_total: int
    sample_count_core: int
    sample_count_sold: int
    sample_count_active: int
    warnings: list[str] = Field(default_factory=list)
    top_comparable_samples: list[ComparableSample] = Field(default_factory=list)


# --- Trend score result ---
class TrendScoreResult(BaseModel):
    city_trend_score: float = 0.0
    regional_heat_score: float = 0.0
    community_supply_score: float = 0.0
    price_momentum_score: float = 0.0
    product_scarcity_score: float = 0.0
    policy_finance_score: float = 0.0
    total_score: float = 0.0
    explanation: list[str] = Field(default_factory=list)


# --- Strategy result ---
class StrategyResult(BaseModel):
    market_view: str
    safety_margin_pct: float
    first_offer_price_wan: float
    highest_acceptable_price_wan: float
    negotiation_advice: str = ""
    give_up_condition: str = ""
    risk_notes: list[str] = Field(default_factory=list)
