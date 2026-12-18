"""Pandera DataFrameModel schemas for typed data validation.

Defines typed DataFrame schemas for the Aegis Baltic Analysis data
pipeline. All data is synthetic; no real vessel or member data appears
in these schemas.
"""

from __future__ import annotations

import pandera as pa
from pandera.pandas import DataFrameModel
from pandera.typing import Series
from pydantic import BaseModel

__all__ = [
    "AISPingSchema",
    "BalticBounds",
    "FeatureRow",
    "VesselRecord",
]


class BalticBounds(BaseModel):
    """Pydantic v2 configuration model for Baltic Sea geographic bounds.

    Defines the latitude/longitude bounding box used to clip AIS pings
    to the Baltic Sea and Danish Straits operating area.
    """

    lat_min: float = 53.5
    lat_max: float = 66.0
    lon_min: float = 7.5
    lon_max: float = 30.5


class VesselRecord(DataFrameModel):
    """Synthetic vessel position record schema (made-up data only)."""

    vessel_id: Series[str] = pa.Field(unique=True)
    latitude: Series[float] = pa.Field(ge=-90, le=90)
    longitude: Series[float] = pa.Field(ge=-180, le=180)
    speed_knots: Series[float] = pa.Field(ge=0, le=100)
    heading_deg: Series[float] = pa.Field(ge=0, le=360)


class FeatureRow(DataFrameModel):
    """Typed feature row schema for ML pipelines (made-up data only)."""

    entity_id: Series[str] = pa.Field()
    feature_a: Series[float] = pa.Field(ge=-1e6, le=1e6)
    feature_b: Series[float] = pa.Field(ge=-1e6, le=1e6)
    label: Series[float] = pa.Field(ge=-1e6, le=1e6)


class AISPingSchema(DataFrameModel):
    """Pandera DataFrameModel for normalized AIS ping records.

    Validates every transformed partition chunk before finalizing writes
    to storage, enforcing column types, ranges, and nullability rules.
    """

    timestamp_utc: Series[pa.DateTime]
    mmsi: Series[int] = pa.Field(ge=0, le=999999999)
    imo: Series[int] = pa.Field(ge=1000000, le=9999999, nullable=True)
    lat: Series[float] = pa.Field(ge=-90, le=90, nullable=True)
    lon: Series[float] = pa.Field(ge=-180, le=180, nullable=True)
    sog: Series[float] = pa.Field(ge=0, le=300, nullable=True)
    cog: Series[float] = pa.Field(ge=0, le=360, nullable=True)
    heading: Series[float] = pa.Field(ge=0, le=360, nullable=True)
    nav_status: str | None = pa.Field(nullable=True)
    ship_type: str | None = pa.Field(nullable=True)
    is_kinematic_spoof: Series[bool]
