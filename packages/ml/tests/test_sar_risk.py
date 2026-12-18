"""Unit tests for Phase 4 SAR risk modules: quota ledger, CFAR, risk fusion."""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import polars as pl
import pytest
from ingest.cdse_sar import (
    CDSEConfig,
    ProductMetadata,
    QuotaConfig,
    QuotaExceededError,
    QuotaLedger,
    Sentinel1GRDFetcher,
)
from ml.behaviors import (
    AnchorDragConfig,
    BehaviorHit,
    BlackoutConfig,
    detect_anchor_drag,
    detect_blackout,
    detect_sts_rendezvous,
)
from ml.risk_fusion import (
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
from ml.sar_cfar import (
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
from shapely.geometry import Point


class TestQuotaLedger:
    """Tests for the DuckDB-backed quota ledger."""

    def test_init_creates_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = QuotaLedger(Path(tmp) / "quota.duckdb")
            assert ledger.check_quota(10, 100) is True
            ledger.close()

    def test_increment_and_get_usage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = QuotaLedger(Path(tmp) / "quota.duckdb")
            ledger.increment(1024)
            usage = ledger.get_usage()
            assert usage["daily_calls"] == 1
            assert usage["daily_bytes"] == 1024
            assert usage["monthly_calls"] == 1
            assert usage["monthly_bytes"] == 1024
            ledger.close()

    def test_daily_limit_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = QuotaLedger(Path(tmp) / "quota.duckdb")
            cfg = QuotaConfig(daily_limit=2, monthly_limit=100)
            assert ledger.check_quota(cfg.daily_limit, cfg.monthly_limit) is True
            ledger.increment()
            assert ledger.check_quota(cfg.daily_limit, cfg.monthly_limit) is True
            ledger.increment()
            assert ledger.check_quota(cfg.daily_limit, cfg.monthly_limit) is False
            ledger.close()

    def test_monthly_limit_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = QuotaLedger(Path(tmp) / "quota.duckdb")
            cfg = QuotaConfig(daily_limit=100, monthly_limit=2)
            ledger.increment()
            ledger.increment()
            assert ledger.check_quota(cfg.daily_limit, cfg.monthly_limit) is False
            ledger.close()

    def test_separate_instances_share_db(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "quota.duckdb"
            ledger1 = QuotaLedger(db_path)
            ledger1.increment()
            ledger1.close()
            ledger2 = QuotaLedger(db_path)
            usage = ledger2.get_usage()
            assert usage["daily_calls"] == 1
            ledger2.close()


class TestProductMetadata:
    """Tests for ProductMetadata construction."""

    def test_product_from_odata(self) -> None:
        item = {
            "Id": "test-id",
            "Name": "S1A_IW_GRDH_1SDV_20250101T000000_20250101T000005_050000_060000_1234",
            "ContentDate": {"Start": "2025-01-01T00:00:00.000Z", "End": "2025-01-01T00:00:05.000Z"},
            "GeoFootprint": {"type": "Polygon", "coordinates": []},
            "Size": 123456789,
            "Attributes": [
                {"Name": "polarisationMode", "Value": "VV VH"},
                {"Name": "orbitDirection", "Value": "ASCENDING"},
                {"Name": "productType", "Value": "GRD"},
                {"Name": "checksum", "Value": "abc123"},
            ],
        }
        product = ProductMetadata(
            id=item["Id"],
            name=item["Name"],
            sensing_start=datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC),
            sensing_stop=datetime(2025, 1, 1, 0, 0, 5, tzinfo=UTC),
            geometry=item["GeoFootprint"],
            size_bytes=item["Size"],
            polarisation="VV VH",
            orbit_direction="ASCENDING",
            product_type="GRD",
            checksum="abc123",
        )
        assert product.id == "test-id"
        assert product.checksum == "abc123"


class TestSentinel1GRDFetcher:
    """Tests for the CDSE Sentinel-1 fetcher (mocked network)."""

    @pytest.mark.asyncio
    async def test_quota_exceeded_on_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = CDSEConfig(
                client_id="test",
                client_secret="test",
                quota_db_path=Path(tmp) / "quota.duckdb",
                quota=QuotaConfig(daily_limit=1, monthly_limit=100),
            )
            fetcher = Sentinel1GRDFetcher(config)
            fetcher._quota.increment()  # Use up the daily quota

            with pytest.raises(QuotaExceededError):
                await fetcher.search_products(
                    bbox=(0, 0, 1, 1),
                    start_date=datetime.now(UTC),
                    end_date=datetime.now(UTC) + timedelta(days=1),
                )
            await fetcher.close()

    @pytest.mark.asyncio
    async def test_token_caching(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = CDSEConfig(
                client_id="test",
                client_secret="test",
                quota_db_path=Path(tmp) / "quota.duckdb",
            )
            fetcher = Sentinel1GRDFetcher(config)

            mock_resp = AsyncMock()
            mock_resp.status_code = 200
            mock_resp.json = MagicMock(
                return_value={"access_token": "token123", "expires_in": 3600}
            )

            with patch.object(
                fetcher,
                "_get_client",
                return_value=AsyncMock(post=AsyncMock(return_value=mock_resp)),
            ):
                token1 = await fetcher._get_token()
                token2 = await fetcher._get_token()
                assert token1 == token2 == "token123"
            await fetcher.close()


class TestCFARDetector:
    """Tests for 2D CA-CFAR detection."""

    def test_detector_initialization(self) -> None:
        config = CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-5)
        detector = SARCFARDetector(config)
        assert detector._config.guard_size == (2, 2)
        assert detector._config.window_size == (10, 10)
        assert detector._config.pfa == 1e-5

    def test_detect_returns_empty_on_uniform_noise(self) -> None:
        detector = SARCFARDetector(CFARConfig(guard_size=(1, 1), window_size=(5, 5), pfa=1e-3))
        image = np.random.normal(0, 1, (50, 50)).astype(np.float32)
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        detections = detector.detect(image, georef, "2025-01-01T00:00:00Z")
        assert len(detections) < 5  # Very few false alarms at Pfa=1e-3

    def test_detect_finds_bright_target(self) -> None:
        detector = SARCFARDetector(CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-6))
        image = np.zeros((50, 50), dtype=np.float32)
        image[25, 25] = 30.0  # Strong target in dB
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        detections = detector.detect(image, georef, "2025-01-01T00:00:00Z")
        assert len(detections) == 1
        det = detections[0]
        assert det.row == 25
        assert det.col == 25
        assert det.snr_db > 20.0

    def test_threshold_factor_computation(self) -> None:
        # n_ref cells, Pfa -> T = n * (Pfa^(-1/n) - 1)
        from ml.sar_cfar import _compute_threshold_factor

        T = _compute_threshold_factor(1e-6, 100)
        assert T > 0
        # For large n and small Pfa, T ≈ -ln(Pfa) = 13.8
        assert 10 < T < 20


class TestAssociation:
    """Tests for Hungarian track association."""

    def test_empty_inputs(self) -> None:
        result = associate_detections_to_tracks([], [])
        assert result.matched_pairs == []
        assert result.unmatched_detections == []
        assert result.unmatched_tracks == []

    def test_perfect_match(self) -> None:
        detections = [
            CFARDetection(0, 0, 60.0, 25.0, 20.0, "2025-01-01T00:00:00Z"),
            CFARDetection(10, 10, 60.1, 25.1, 25.0, "2025-01-01T00:00:00Z"),
        ]
        tracks = [
            {"lat": 60.0, "lon": 25.0, "timestamp": "2025-01-01T00:00:00Z"},
            {"lat": 60.1, "lon": 25.1, "timestamp": "2025-01-01T00:00:00Z"},
        ]
        result = associate_detections_to_tracks(
            detections, tracks, AssociationConfig(max_distance_km=10.0)
        )
        assert len(result.matched_pairs) == 2
        assert result.unmatched_detections == []
        assert result.unmatched_tracks == []

    def test_distance_gating(self) -> None:
        detections = [CFARDetection(0, 0, 60.0, 25.0, 20.0, "2025-01-01T00:00:00Z")]
        tracks = [{"lat": 61.0, "lon": 25.0, "timestamp": "2025-01-01T00:00:00Z"}]  # ~111 km away
        result = associate_detections_to_tracks(
            detections, tracks, AssociationConfig(max_distance_km=5.0)
        )
        assert len(result.matched_pairs) == 0
        assert result.unmatched_detections == [0]
        assert result.unmatched_tracks == [0]

    def test_time_gating(self) -> None:
        detections = [CFARDetection(0, 0, 60.0, 25.0, 20.0, "2025-01-01T00:00:00Z")]
        tracks = [{"lat": 60.0, "lon": 25.0, "timestamp": "2025-01-01T02:00:00Z"}]  # 2 hours later
        result = associate_detections_to_tracks(
            detections, tracks, AssociationConfig(max_time_diff_seconds=3600.0)
        )
        assert len(result.matched_pairs) == 0


class TestRiskFusion:
    """Tests for composite risk scoring with provenance."""

    def test_compute_behavior_score(self) -> None:
        flags = [
            {"flag_type": "anchor_drag", "mmsi": 123, "detail": {}},
            {"flag_type": "sts_rendezvous", "mmsi": 123, "detail": {}},
        ]
        score, types = compute_behavior_score(flags)
        assert score == 20.0
        assert set(types) == {"anchor_drag", "sts_rendezvous"}

    def test_compute_behavior_score_capped(self) -> None:
        flags = [{"flag_type": "anchor_drag", "detail": {}} for _ in range(10)]
        score, types = compute_behavior_score(flags)
        assert score == 25.0  # Capped at max 25
        assert types == ["anchor_drag"]

    def test_compute_sar_score(self) -> None:
        detections = [{"snr_db": 20}, {"snr_db": 25}, {"snr_db": 15}]
        score, count = compute_sar_score(detections)
        assert score == 22.5  # 3 * 7.5
        assert count == 3

    def test_compute_sar_score_capped(self) -> None:
        detections = [{"snr_db": 20} for _ in range(10)]
        score, count = compute_sar_score(detections)
        assert score == 25.0  # Capped at max 25
        assert count == 10

    def test_compute_sanctions_score(self) -> None:
        matches = [
            {"entity_id": "sanction-1", "name": "Vessel A"},
            {"entity_id": "sanction-2", "name": "Vessel B"},
        ]
        score, ids = compute_sanctions_score(matches)
        assert score == 20.0
        assert set(ids) == {"sanction-1", "sanction-2"}

    def test_compute_nfa_score(self) -> None:
        anomalies = [
            {"cell_id": "cell1", "nfa": 1e-10},
            {"cell_id": "cell2", "nfa": 1e-8},
        ]
        score, ids = compute_nfa_score(anomalies)
        assert score == 20.0
        assert set(ids) == {"cell1", "cell2"}

    def test_compute_risk_full(self) -> None:
        behavior_flags = [{"flag_type": "anchor_drag", "detail": {}}]
        sar_detections = [{"snr_db": 20}]
        sanctions_matches = [{"entity_id": "sanction-1"}]
        nfa_anomalies = [{"cell_id": "cell1"}]

        assessment = compute_risk(
            mmsi=123456789,
            behavior_flags=behavior_flags,
            sar_detections=sar_detections,
            sanctions_matches=sanctions_matches,
            nfa_anomalies=nfa_anomalies,
            config=RiskConfig(
                behavior_weight=30, sar_weight=30, sanctions_weight=20, nfa_weight=20
            ),
        )

        assert isinstance(assessment, RiskAssessment)
        assert assessment.mmsi == 123456789
        assert 0 <= assessment.score <= 100
        assert assessment.level in {"low", "medium", "high", "critical"}
        assert assessment.provenance.behavior_score == 10.0
        assert assessment.provenance.sar_score == 7.5
        assert assessment.provenance.sanctions_score == 10.0
        assert assessment.provenance.nfa_score == 10.0

    def test_fuse_behavior_hits(self) -> None:
        hits = [
            BehaviorHit(flag_type="anchor_drag", mmsi=1, start_index=0, end_index=5),
            BehaviorHit(flag_type="ais_blackout", mmsi=1, start_index=10, end_index=11),
        ]
        flags = fuse_behavior_hits(hits)
        assert len(flags) == 2
        assert flags[0]["flag_type"] == "anchor_drag"
        assert flags[1]["flag_type"] == "ais_blackout"

    def test_level_for_score(self) -> None:
        assert level_for_score(80) == "critical"
        assert level_for_score(60) == "high"
        assert level_for_score(30) == "medium"
        assert level_for_score(10) == "low"


class TestBehaviors:
    """Unit tests for behavioral detection heuristics (anchor drag, STS, blackout)."""

    def test_anchor_drag_angular_divergence(self) -> None:
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        df = pl.DataFrame({
            "timestamp_utc": [ts + timedelta(minutes=i * 5) for i in range(5)],
            "mmsi": [1, 1, 1, 1, 1],
            "lat": [60.0] * 5,
            "lon": [25.0] * 5,
            "sog": [2.0] * 5,
            "cog": [90.0] * 5,
            "heading": [200.0] * 5,  # |90-200|=110 > 15 deg
        })
        hits = detect_anchor_drag(df, corridor_buffers=(Point(25.0, 60.0).buffer(0.1),))
        assert len(hits) >= 1
        assert hits[0].flag_type == "anchor_drag"

    def test_anchor_drag_no_angular_divergence(self) -> None:
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        df = pl.DataFrame({
            "timestamp_utc": [ts + timedelta(minutes=i * 5) for i in range(5)],
            "mmsi": [1, 1, 1, 1, 1],
            "lat": [60.0] * 5,
            "lon": [25.0] * 5,
            "sog": [2.0] * 5,
            "cog": [90.0] * 5,
            "heading": [90.0] * 5,  # no angular divergence
        })
        hits = detect_anchor_drag(df, corridor_buffers=(Point(25.0, 60.0).buffer(0.1),))
        # Should be no hits without angular divergence
        assert len(hits) == 0

    def test_sts_rendezvous_with_pair(self) -> None:
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        # 20 synchronized timestamps for two vessels at same position
        timestamps = [ts + timedelta(minutes=i * 10) for i in range(20)]
        data = {
            "timestamp_utc": timestamps * 2,
            "mmsi": [1] * 20 + [2] * 20,
            "lat": [60.0] * 40,
            "lon": [25.0] * 40,
            "sog": [2.0] * 40,
            "cog": [90.0] * 40,
            "heading": [90.0] * 40,
        }
        df = pl.DataFrame(data)
        hits = detect_sts_rendezvous(df)
        # With vessels at identical position for 200 min, expect rendezvous hit
        assert len(hits) >= 1

    def test_blackout_with_gap(self) -> None:
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        # Two pings with 3h gap, same cell
        df = pl.DataFrame({
            "timestamp_utc": [ts, ts + timedelta(hours=3)],
            "mmsi": [1, 1],
            "lat": [60.0, 60.0],
            "lon": [25.0, 25.0],
            "sog": [2.0, 2.0],
            "cog": [90.0, 90.0],
            "heading": [90.0, 90.0],
        })
        # With min_gap_hours=2.0 and cells meeting threshold
        hits = detect_blackout(df, config=BlackoutConfig(min_gap_hours=2.0, min_cell_points=1))
        assert len(hits) >= 1

    def test_blackout_no_gap(self) -> None:
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        # Consecutive pings with 30 min gap — below min_gap_hours
        df = pl.DataFrame({
            "timestamp_utc": [ts + timedelta(minutes=i * 30) for i in range(5)],
            "mmsi": [1, 1, 1, 1, 1],
            "lat": [60.0] * 5,
            "lon": [25.0] * 5,
            "sog": [2.0] * 5,
            "cog": [90.0] * 5,
            "heading": [90.0] * 5,
        })
        hits = detect_blackout(df, config=BlackoutConfig(min_gap_hours=2.0, min_cell_points=1))
        # 30 min gap < 2h min_gap_hours, should not trigger
        assert len(hits) == 0


class TestEndToEnd:
    """End-to-end integration tests."""

    def test_cfar_to_risk_pipeline(self) -> None:
        detector = SARCFARDetector(CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-6))
        image = np.zeros((50, 50), dtype=np.float32)
        image[25, 25] = 30.0
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        detections = detector.detect(image, georef, "2025-01-01T00:00:00Z")

        sar_dicts = [{"snr_db": d.snr_db, "lat": d.lat, "lon": d.lon} for d in detections]
        assessment = compute_risk(
            mmsi=999999999,
            sar_detections=sar_dicts,
        )

        assert assessment.score > 0
        assert assessment.provenance.sar_detections == 1

    def test_behavior_to_risk_pipeline(self) -> None:
        hits = [
            BehaviorHit(flag_type="anchor_drag", mmsi=1, start_index=0, end_index=5),
            BehaviorHit(flag_type="sts_rendezvous", mmsi=1, start_index=10, end_index=20),
            BehaviorHit(flag_type="ais_blackout", mmsi=1, start_index=30, end_index=31),
        ]
        flags = fuse_behavior_hits(hits)
        assessment = compute_risk(mmsi=1, behavior_flags=flags)

        assert assessment.provenance.behavior_score == 25.0  # 3 flags * 10, capped at 25
        assert set(assessment.provenance.behavior_flags) == {
            "anchor_drag",
            "sts_rendezvous",
            "ais_blackout",
        }


class TestRiskEvidenceItem:
    """Tests for structural provenance evidence items."""

    def test_evidence_item_construction(self) -> None:
        item = RiskEvidenceItem(
            source_system="sar_cfar",
            evidence_type="sar_detection",
            reference_id="det-001",
            observed_at="2025-01-01T00:00:00Z",
            weight=25.0,
            detail={"snr_db": 20.0},
        )
        assert item.source_system == "sar_cfar"
        assert item.evidence_type == "sar_detection"
        assert item.reference_id == "det-001"
        assert item.weight == 25.0
        assert item.detail == {"snr_db": 20.0}

    def test_compute_risk_builds_evidence(self) -> None:
        assessment = compute_risk(
            mmsi=123456789,
            behavior_flags=[{"flag_type": "anchor_drag", "mmsi": 123456789, "detail": {}}],
            sar_detections=[{"snr_db": 20.0, "timestamp": "2025-01-01T00:00:00Z"}],
            sanctions_matches=[{"entity_id": "sanction-1"}],
            nfa_anomalies=[{"cell_id": "cell-1"}],
        )
        evidence = assessment.provenance.evidence
        assert len(evidence) == 4
        sources = {e.source_system for e in evidence}
        assert sources == {"ais_behavior", "sar_cfar", "sanctions", "nfa"}
        types = {e.evidence_type for e in evidence}
        assert types == {"anchor_drag", "sar_detection", "sanction_match", "nfa_anomaly"}
        ids = {e.reference_id for e in evidence}
        assert ids == {"123456789", "20.0", "sanction-1", "cell-1"}


class TestDarkVesselCandidate:
    """Tests for dark vessel candidate identification."""

    def test_identify_dark_vessels_from_unmatched(self) -> None:
        detections = [
            CFARDetection(0, 0, 60.0, 25.0, 20.0, "2025-01-01T00:00:00Z"),
            CFARDetection(10, 10, 60.1, 25.1, 25.0, "2025-01-01T00:00:00Z"),
            CFARDetection(20, 20, 60.2, 25.2, 15.0, "2025-01-01T00:00:00Z"),
        ]
        result = AssociationResult(
            matched_pairs=[(0, 0)],
            unmatched_detections=[1, 2],
            unmatched_tracks=[],
            cost_matrix=np.full((3, 1), 1e9),
        )
        candidates = identify_dark_vessels(detections, result)
        assert len(candidates) == 2
        assert all(c.mmsi is None for c in candidates)
        assert all(not c.matched for c in candidates)
        assert candidates[0].detection.row == 10
        assert candidates[1].detection.row == 20

    def test_no_dark_vessels_when_all_matched(self) -> None:
        detections = [
            CFARDetection(0, 0, 60.0, 25.0, 20.0, "2025-01-01T00:00:00Z"),
        ]
        result = AssociationResult(
            matched_pairs=[(0, 0)],
            unmatched_detections=[],
            unmatched_tracks=[],
            cost_matrix=np.full((1, 1), 1e9),
        )
        candidates = identify_dark_vessels(detections, result)
        assert candidates == []


class TestCFARAdvanced:
    """Tests for land masking, GO-CFAR, multi-channel, and track extrapolation."""

    def test_land_mask_suppresses_land_detection(self) -> None:
        detector = SARCFARDetector(CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-6))
        image = np.zeros((50, 50), dtype=np.float32)
        image[25, 25] = 30.0  # bright target
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        # Land mask: mark the target cell as land
        land_mask = np.zeros((50, 50), dtype=bool)
        land_mask[25, 25] = True
        detections = detector.detect(image, georef, "2025-01-01T00:00:00Z", land_mask=land_mask)
        assert len(detections) == 0

    def test_land_mask_keeps_water_detection(self) -> None:
        detector = SARCFARDetector(CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-6))
        image = np.zeros((50, 50), dtype=np.float32)
        image[25, 25] = 30.0
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        land_mask = np.zeros((50, 50), dtype=bool)  # all water
        detections = detector.detect(image, georef, "2025-01-01T00:00:00Z", land_mask=land_mask)
        assert len(detections) == 1

    def test_go_method_runs(self) -> None:
        detector = SARCFARDetector(
            CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-6, method="GO")
        )
        image = np.zeros((50, 50), dtype=np.float32)
        image[25, 25] = 30.0
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        detections = detector.detect(image, georef, "2025-01-01T00:00:00Z")
        assert len(detections) == 1
        assert detections[0].row == 25

    def test_detect_channels_merges_vv_vh(self) -> None:
        detector = SARCFARDetector(CFARConfig(guard_size=(2, 2), window_size=(10, 10), pfa=1e-6))
        image = np.zeros((50, 50), dtype=np.float32)
        image[25, 25] = 30.0
        image2 = np.zeros((50, 50), dtype=np.float32)
        image2[30, 30] = 25.0
        georef = {"lat0": 60.0, "lon0": 25.0, "dlat": 0.001, "dlon": 0.001}
        detections = detector.detect_channels(
            {"VV": image, "VH": image2}, georef, "2025-01-01T00:00:00Z"
        )
        assert len(detections) == 2
        positions = {(d.row, d.col) for d in detections}
        assert (25, 25) in positions
        assert (30, 30) in positions

    def test_extrapolate_track_to_epoch(self) -> None:
        track = [
            {"lat": 60.0, "lon": 25.0, "timestamp": "2025-01-01T00:00:00Z"},
            {"lat": 60.0, "lon": 25.0, "timestamp": "2025-01-01T01:00:00Z"},
        ]
        # Extrapolate 30 min into the future
        result = extrapolate_track_to_epoch(track, "2025-01-01T01:30:00Z")
        assert result is not None
        assert abs(result["lat"] - 60.0) < 1e-6
        assert abs(result["lon"] - 25.0) < 1e-6
        assert result["timestamp"] == "2025-01-01T01:30:00Z"

    def test_extrapolate_track_needs_two_points(self) -> None:
        track = [{"lat": 60.0, "lon": 25.0, "timestamp": "2025-01-01T00:00:00Z"}]
        result = extrapolate_track_to_epoch(track, "2025-01-01T01:00:00Z")
        assert result is None
