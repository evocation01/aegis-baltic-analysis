"""Core utilities for the Aegis Baltic Analysis monorepo.

Provides device selection (MPS/CUDA/CPU), finite-loss assertions,
DuckDB bounded-memory connections, typed configuration loaders,
MPS NaN-guard utilities, and Pandera DataFrameModel schemas.
"""

from .config import AppSettings
from .device import DeviceSpec, detect_device, get_device, resolve_device
from .duckdb import DuckDBConnection, bounded_memory_duckdb
from .loss import assert_finite_loss
from .nan_guard import assert_finite_tensor, guard_training_step
from .schemas import FeatureRow, VesselRecord

__all__ = [
    "AppSettings",
    "DeviceSpec",
    "DuckDBConnection",
    "FeatureRow",
    "VesselRecord",
    "assert_finite_loss",
    "assert_finite_tensor",
    "bounded_memory_duckdb",
    "detect_device",
    "get_device",
    "guard_training_step",
    "resolve_device",
]
