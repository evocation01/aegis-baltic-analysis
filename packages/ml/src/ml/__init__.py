"""Machine learning models and training utilities for the Aegis Baltic Analysis monorepo.

Provides Polars 2.1 lazy feature loaders, PyTorch 2.15 models,
leak-free evaluation harnesses, static browser Parquet exporters,
four-hot trajectory track builders, TrAISformer causal Transformers,
GeoTrackNet-style NFA detectors, behavioral heuristics, SAR CFAR detection,
and composite risk fusion.
"""

from .adversarial import quantify_degradation, run_adversarial_robustness_test
from .behaviors import (
    AnchorDragConfig,
    BehaviorHit,
    BlackoutConfig,
    STSConfig,
    circular_angular_diff,
    detect_anchor_drag,
    detect_blackout,
    detect_sts_rendezvous,
)
from .benchmark import BenchmarkResult, Tier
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
from .risk_fusion import (
    RiskAssessment,
    RiskConfig,
    RiskEvidenceItem,
    RiskProvenance,
    compute_behavior_score,
    compute_nfa_score,
    compute_risk,
    compute_sanctions_score,
    compute_sar_score,
    fuse_behavior_hits,
    level_for_score,
)
from .sar_cfar import (
    AssociationConfig,
    AssociationResult,
    CFARConfig,
    CFARDetection,
    DarkVesselCandidate,
    SARCFARDetector,
    associate_detections_to_tracks,
    extrapolate_track_to_epoch,
    identify_dark_vessels,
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
    "AnchorDragConfig",
    "AnomalousSegment",
    "AssociationConfig",
    "AssociationResult",
    "BalticBounds",
    "BaseModel",
    "BehaviorHit",
    "BenchmarkResult",
    "BlackoutConfig",
    "CFARConfig",
    "CFARDetection",
    "CellLikelihoodModel",
    "DarkVesselCandidate",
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
    "RiskAssessment",
    "RiskConfig",
    "RiskEvidenceItem",
    "RiskProvenance",
    "SARCFARDetector",
    "STSConfig",
    "Tier",
    "TrainingConfig",
    "TrainingLoop",
    "TrainsTransformer",
    "TransformerModelCheckpoint",
    "associate_detections_to_tracks",
    "circular_angular_diff",
    "compute_behavior_score",
    "compute_nfa",
    "compute_nfa_score",
    "compute_risk",
    "compute_sanctions_score",
    "compute_sar_score",
    "detect_anchor_drag",
    "detect_blackout",
    "detect_sts_rendezvous",
    "deterministic_init",
    "device_for_training",
    "extrapolate_track_to_epoch",
    "fuse_behavior_hits",
    "identify_dark_vessels",
    "level_for_score",
    "quantify_degradation",
    "run_adversarial_robustness_test",
]
