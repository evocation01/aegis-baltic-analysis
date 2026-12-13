"""Machine learning models and training utilities for the Aegis Baltic Analysis monorepo.

Provides Polars 2.1 lazy feature loaders, PyTorch 2.15 models,
leak-free evaluation harnesses, and static browser Parquet exporters.
"""

from .evaluation import EvalConfig, EvaluationHarness, LeakDetector
from .exporter import ExportOptions, ParquetExporter
from .features import FeatureLoader, LazyFeatureConfig, LazyScanError
from .models import BaseModel, ModelCheckpoint, ModelExporter, deterministic_init

__all__ = [
    "BaseModel",
    "EvalConfig",
    "EvaluationHarness",
    "ExportOptions",
    "FeatureLoader",
    "LazyFeatureConfig",
    "LazyScanError",
    "LeakDetector",
    "ModelCheckpoint",
    "ModelExporter",
    "ParquetExporter",
    "deterministic_init",
]
