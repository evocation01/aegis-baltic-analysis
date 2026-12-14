"""Pandera DataFrameModel schemas for typed data validation.

Defines typed DataFrame schemas for the Aegis Baltic Analysis data
pipeline. All data is synthetic; no real vessel or member data appears
in these schemas.
"""

from __future__ import annotations

import pandera as pa
from pandera.pandas import DataFrameModel
from pandera.typing import Series

__all__ = ["FeatureRow", "VesselRecord"]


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
