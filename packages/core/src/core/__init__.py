"""Core utilities for the Aegis Baltic Analysis monorepo.

Provides device selection (MPS/CUDA/CPU), finite-loss assertions,
and DuckDB bounded-memory connections.
"""

from .device import DeviceSpec, detect_device, get_device, resolve_device
from .duckdb import DuckDBConnection, bounded_memory_duckdb
from .loss import assert_finite_loss

__all__ = [
    "DeviceSpec",
    "DuckDBConnection",
    "assert_finite_loss",
    "bounded_memory_duckdb",
    "detect_device",
    "get_device",
    "resolve_device",
]
