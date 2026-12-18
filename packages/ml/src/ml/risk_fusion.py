"""Composite SAR risk scorer with provenance tracking.

Combines behavior flags (anchor drag, STS rendezvous, blackout),
CFAR SAR detections, sanctions/LEI risk, and NFA anomaly scores
into a 0-100 composite risk score with full provenance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class RiskConfig:
    """Weights for composite risk score components (sums to 100).

    Blueprint: NFA 30%, behavioral 25%, unmatched-SAR 25%, sanctions 20%.
    """

    behavior_weight: float = 25.0
    sar_weight: float = 25.0
    sanctions_weight: float = 20.0
    nfa_weight: float = 30.0


@dataclass(frozen=True)
class RiskEvidenceItem:
    """Structural provenance link: one contributing factor and its source.

    Blueprint: every factor that moves the composite score must be
    traceable to the structural system that produced it (AIS behaviors,
    CFAR detections, sanctions/LEI graph, or NFA anomalies).
    """

    source_system: str
    evidence_type: str
    reference_id: str
    observed_at: str | None = None
    weight: float = 0.0
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RiskProvenance:
    """Per-component contribution to the composite risk score."""

    behavior_score: float = 0.0
    sar_score: float = 0.0
    sanctions_score: float = 0.0
    nfa_score: float = 0.0
    behavior_flags: list[str] = field(default_factory=list)
    sar_detections: int = 0
    sanctions_matches: list[str] = field(default_factory=list)
    nfa_anomalies: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    evidence: list[RiskEvidenceItem] = field(default_factory=list)

    def component_breakdown(self) -> dict[str, float]:
        """Return per-component score breakdown."""
        return {
            "behavior": self.behavior_score,
            "sar": self.sar_score,
            "sanctions": self.sanctions_score,
            "nfa": self.nfa_score,
        }


@dataclass(frozen=True)
class RiskAssessment:
    """Composite risk assessment result."""

    mmsi: int
    score: float
    level: str
    provenance: RiskProvenance
    computed_at: str


def _score_behavior(flags: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Score behavior flags: each flag adds up to 10 pts, capped at the behavior weight (25)."""
    max_score = 25.0
    per_flag = 10.0
    flag_types: list[str] = []
    n = len(flags)
    for f in flags:
        ft = f.get("flag_type", "unknown")
        if ft not in flag_types:
            flag_types.append(ft)
    score = min(per_flag * n, max_score)
    return score, flag_types


def _score_sar(detections: list[dict[str, Any]]) -> tuple[float, int]:
    """Score SAR detections.

    Each detection adds up to 7.5 pts, capped at the SAR weight (25).
    """
    max_score = 25.0
    per_det = 7.5
    n = len(detections)
    score = min(per_det * n, max_score)
    return score, n


def _score_sanctions(matches: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Score sanctions/LEI risk.

    Each match adds up to 10 pts, capped at the sanctions weight (20).
    """
    max_score = 20.0
    per_match = 10.0
    match_ids: list[str] = []
    n = len(matches)
    for m in matches:
        mid = m.get("entity_id") or m.get("name") or str(m)
        if mid not in match_ids:
            match_ids.append(mid)
    score = min(per_match * n, max_score)
    return score, match_ids


def _score_nfa(anomalies: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Score NFA anomalies: each anomaly adds up to 10 pts, capped at the NFA weight (30)."""
    max_score = 30.0
    per_anomaly = 10.0
    anomaly_ids: list[str] = []
    n = len(anomalies)
    for a in anomalies:
        aid = a.get("cell_id") or a.get("segment_id") or str(a)
        if aid not in anomaly_ids:
            anomaly_ids.append(aid)
    score = min(per_anomaly * n, max_score)
    return score, anomaly_ids


def _level_for_score(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def compute_risk(
    mmsi: int,
    behavior_flags: list[dict[str, Any]] | None = None,
    sar_detections: list[dict[str, Any]] | None = None,
    sanctions_matches: list[dict[str, Any]] | None = None,
    nfa_anomalies: list[dict[str, Any]] | None = None,
    config: RiskConfig | None = None,
    sources: list[str] | None = None,
    computed_at: str | None = None,
) -> RiskAssessment:
    """Compute composite 0-100 risk score with full provenance."""
    cfg = config or RiskConfig()
    behavior_flags = behavior_flags or []
    sar_detections = sar_detections or []
    sanctions_matches = sanctions_matches or []
    nfa_anomalies = nfa_anomalies or []

    behavior_score, behavior_flag_types = _score_behavior(behavior_flags)
    sar_score, sar_count = _score_sar(sar_detections)
    sanctions_score, sanctions_ids = _score_sanctions(sanctions_matches)
    nfa_score, nfa_ids = _score_nfa(nfa_anomalies)

    evidence: list[RiskEvidenceItem] = []
    now = computed_at or datetime.now(UTC).isoformat()

    evidence.extend(
        RiskEvidenceItem(
            source_system="ais_behavior",
            evidence_type=f.get("flag_type", "unknown"),
            reference_id=str(f.get("mmsi", mmsi)),
            observed_at=f.get("timestamp") or now,
            weight=f.get("weight", 0.0),
            detail=f.get("detail", {}),
        )
        for f in behavior_flags
    )
    evidence.extend(
        RiskEvidenceItem(
            source_system="sar_cfar",
            evidence_type="sar_detection",
            reference_id=str(d.get("snr_db", "unknown")),
            observed_at=d.get("timestamp") or now,
            weight=float(d.get("snr_db", 0.0)),
            detail=d,
        )
        for d in sar_detections
    )
    evidence.extend(
        RiskEvidenceItem(
            source_system="sanctions",
            evidence_type="sanction_match",
            reference_id=str(m.get("entity_id") or m.get("name") or m),
            observed_at=m.get("observed_at") or now,
            weight=m.get("weight", 0.0),
            detail=m,
        )
        for m in sanctions_matches
    )
    evidence.extend(
        RiskEvidenceItem(
            source_system="nfa",
            evidence_type="nfa_anomaly",
            reference_id=str(a.get("cell_id") or a.get("segment_id") or a),
            observed_at=a.get("observed_at") or now,
            weight=float(a.get("weight", 0.0)),
            detail=a,
        )
        for a in nfa_anomalies
    )

    provenance = RiskProvenance(
        behavior_score=behavior_score,
        sar_score=sar_score,
        sanctions_score=sanctions_score,
        nfa_score=nfa_score,
        behavior_flags=behavior_flag_types,
        sar_detections=sar_count,
        sanctions_matches=sanctions_ids,
        nfa_anomalies=nfa_ids,
        sources=sources or [],
        evidence=evidence,
    )

    total = round(
        (behavior_score / 100.0) * cfg.behavior_weight
        + (sar_score / 100.0) * cfg.sar_weight
        + (sanctions_score / 100.0) * cfg.sanctions_weight
        + (nfa_score / 100.0) * cfg.nfa_weight,
        2,
    )
    total = min(max(total, 0.0), 100.0)

    return RiskAssessment(
        mmsi=int(mmsi),
        score=total,
        level=_level_for_score(total),
        provenance=provenance,
        computed_at=computed_at or datetime.now(UTC).isoformat(),
    )


def fuse_behavior_hits(
    hits: list[Any],
) -> list[dict[str, Any]]:
    """Convert BehaviorHit dataclass list into risk-fusion flag dicts."""
    return [
        {
            "flag_type": getattr(
                hit, "flag_type", hit.get("flag_type") if isinstance(hit, dict) else "unknown"
            ),
            "mmsi": getattr(hit, "mmsi", hit.get("mmsi") if isinstance(hit, dict) else None),
            "start_index": getattr(
                hit, "start_index", hit.get("start_index") if isinstance(hit, dict) else None
            ),
            "end_index": getattr(
                hit, "end_index", hit.get("end_index") if isinstance(hit, dict) else None
            ),
            "detail": getattr(hit, "detail", hit.get("detail") if isinstance(hit, dict) else {}),
        }
        for hit in hits
    ]


__all__ = [
    "RiskAssessment",
    "RiskConfig",
    "RiskEvidenceItem",
    "RiskProvenance",
    "compute_behavior_score",
    "compute_nfa_score",
    "compute_risk",
    "compute_sanctions_score",
    "compute_sar_score",
    "fuse_behavior_hits",
    "level_for_score",
]


def compute_behavior_score(flags: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Public wrapper for behavior scoring."""
    return _score_behavior(flags)


def compute_sar_score(detections: list[dict[str, Any]]) -> tuple[float, int]:
    """Public wrapper for SAR scoring."""
    return _score_sar(detections)


def compute_sanctions_score(matches: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Public wrapper for sanctions scoring."""
    return _score_sanctions(matches)


def compute_nfa_score(anomalies: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Public wrapper for NFA scoring."""
    return _score_nfa(anomalies)


def level_for_score(score: float) -> str:
    """Public wrapper for risk level mapping."""
    return _level_for_score(score)
