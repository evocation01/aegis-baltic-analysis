"""Machine learning models and training utilities for the Aegis Baltic Analysis monorepo.

Provides Polars 2.1 lazy feature loaders, PyTorch 2.15 models,
leak-free evaluation harnesses, static browser Parquet exporters,
four-hot trajectory track builders, TrAISformer causal Transformers,
and GeoTrackNet-style NFA detectors.
"""

from .evaluation import EvalConfig, EvaluationHarness, LeakDetector
from .exporter import ExportOptions, ParquetExporter
from .features import FeatureLoader, LazyFeatureConfig, LazyScanError
from .models import BaseModel, ModelCheckpoint, ModelExporter, deterministic_init
from .nfa import (
    AnomalousSegment,
    CellLikelihoodModel,
    NFAConfig,
    NfaDetector,
    compute_nfa,
)
from .tracks import BalticBounds, FourHotTokenizer, LazyTrackBuilder, LazyTrackConfig
from .traisformer import (
    ModelCheckpoint as TransformerModelCheckpoint,
)
from .traisformer import (
    PredictionHeads,
    TrainingConfig,
    TrainingLoop,
    TrainsTransformer,
    device_for_training,
)

__all__ = [
    "AnomalousSegment",
    "BalticBounds",
    "BaseModel",
    "CellLikelihoodModel",
    "EvalConfig",
    "EvaluationHarness",
    "ExportOptions",
    "FeatureLoader",
    "FourHotTokenizer",
    "LazyFeatureConfig",
    "LazyScanError",
    "LazyTrackBuilder",
    "LazyTrackConfig",
    "LeakDetector",
    "ModelCheckpoint",
    "ModelExporter",
    "NFAConfig",
    "NfaDetector",
    "ParquetExporter",
    "PredictionHeads",
    "TrainingConfig",
    "TrainingLoop",
    "TrainsTransformer",
    "TransformerModelCheckpoint",
    "compute_nfa",
    "deterministic_init",
    "device_for_training",
]
