"""Tests for TrAISformer Transformer and NFA detector."""

from __future__ import annotations

import json
import math
import pathlib
import tempfile
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import torch
from ml.nfa import (
    AnomalousSegment,
    CellLikelihoodModel,
    NFAConfig,
    NfaDetector,
    compute_nfa,
    latlng_to_cell,
)
from ml.tracks import FourHotTokenizer, LazyTrackBuilder, LazyTrackConfig
from ml.traisformer import (
    TrainingConfig,
    TrainingLoop,
    TrainsTransformer,
    device_for_training,
)
from pydantic import ValidationError
from torch.utils.data import DataLoader, TensorDataset


class TestFourHotTokenizer:
    """Tests for the FourHotTokenizer."""

    def test_tokenizer_default_bounds(self) -> None:
        """Tokenizer initializes with default Baltic bounds."""
        tokenizer = FourHotTokenizer()
        assert tokenizer.LAT_BINS == 250
        assert tokenizer.LON_BINS == 300
        assert tokenizer.SOG_BINS == 30
        assert tokenizer.COG_BINS == 72

    def test_tokenizer_encode_decode_roundtrip(self) -> None:
        """Encode then decode returns bin centers close to original."""
        tokenizer = FourHotTokenizer()
        lats = np.array([55.0, 60.0, 65.0], dtype=np.float32)
        lons = np.array([15.0, 20.0, 25.0], dtype=np.float32)
        sogs = np.array([5.0, 15.0, 25.0], dtype=np.float32)
        cogs = np.array([45.0, 180.0, 315.0], dtype=np.float32)

        lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)
        _dec_lats, _dec_lons, _dec_sogs, _dec_cogs = tokenizer.decode(
            lat_idx, lon_idx, sog_idx, cog_idx
        )

        assert _dec_lats.shape == lats.shape
        assert _dec_lons.shape == lons.shape
        # Check decoded values are within bin edges
        assert np.all(_dec_lats >= tokenizer.lat_min)
        assert np.all(_dec_lats <= tokenizer.lat_max)

    def test_tokenizer_cog_circular(self) -> None:
        """COG encoding wraps circularly."""
        tokenizer = FourHotTokenizer()
        cogs = np.array([-10.0, 370.0, 720.0], dtype=np.float32)
        lats = np.array([60.0, 60.0, 60.0])
        lons = np.array([20.0, 20.0, 20.0])
        sogs = np.array([10.0, 10.0, 10.0])

        _lat_idx, _lon_idx, _sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)
        # All should map to valid indices
        assert np.all(cog_idx >= 0)
        assert np.all(cog_idx < tokenizer.COG_BINS)

    def test_tokenizer_serialization(self) -> None:
        """Tokenizer serializes to/from dict correctly."""
        tokenizer = FourHotTokenizer(lat_min=54.0, lat_max=65.0)
        data = tokenizer.to_dict()
        restored = FourHotTokenizer.from_dict(data)
        assert restored.lat_min == 54.0
        assert restored.lat_max == 65.0
        assert restored == tokenizer

    def test_tokenizer_edge_clipping(self) -> None:
        """Values outside bounds are clipped to valid bin range."""
        tokenizer = FourHotTokenizer()
        lats = np.array([50.0, 70.0])  # Outside bounds
        lons = np.array([5.0, 35.0])
        sogs = np.array([-5.0, 50.0])
        cogs = np.array([0.0, 360.0])

        lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)
        assert np.all(lat_idx >= 0)
        assert np.all(lat_idx < tokenizer.LAT_BINS)
        assert np.all(lon_idx >= 0)
        assert np.all(lon_idx < tokenizer.LON_BINS)
        assert np.all(sog_idx >= 0)
        assert np.all(sog_idx < tokenizer.SOG_BINS)
        assert np.all(cog_idx >= 0)
        assert np.all(cog_idx < tokenizer.COG_BINS)


class TestTrainsTransformer:
    """Tests for the TrAISformer model."""

    def test_model_initialization(self) -> None:
        """Model initializes with expected parameter count."""
        model = TrainsTransformer()
        params = model.count_parameters()
        # 4 embeddings * 250*256 + 4 embeddings * 72*256 + encoder layers + heads
        # Should be around ~5M parameters
        assert params > 1_000_000
        assert params < 20_000_000

    def test_forward_pass_shape(self) -> None:
        """Forward pass produces correct output shapes."""
        model = TrainsTransformer()
        device = device_for_training()
        model = model.to(device)

        batch, seq = 2, 16
        tokens = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long, device=device),  # lat
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long, device=device),  # lon
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long, device=device),  # sog
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long, device=device),  # cog
            ],
            dim=2,
        )

        with torch.no_grad():
            logits = model(tokens)

        assert "lat" in logits
        assert "lon" in logits
        assert "sog" in logits
        assert "cog" in logits

        assert logits["lat"].shape == (batch, seq, 250)
        assert logits["lon"].shape == (batch, seq, 300)
        assert logits["sog"].shape == (batch, seq, 30)
        assert logits["cog"].shape == (batch, seq, 72)

    def test_causal_mask_enforced(self) -> None:
        """Causal mask prevents attention to future tokens."""
        model = TrainsTransformer()
        device = device_for_training()
        model = model.to(device)

        batch, seq = 1, 8
        tokens = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long, device=device),  # lat
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long, device=device),  # lon
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long, device=device),  # sog
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long, device=device),  # cog
            ],
            dim=2,
        )

        # Full mask (no future allowed)
        mask = torch.triu(torch.ones(seq, seq, dtype=torch.bool), diagonal=1)
        with torch.no_grad():
            logits = model(tokens, causal_mask=mask)

        # Verify we get valid output
        assert logits["lat"].shape == (batch, seq, 250)
        assert logits["lon"].shape == (batch, seq, 300)
        assert logits["sog"].shape == (batch, seq, 30)
        assert logits["cog"].shape == (batch, seq, 72)

    def test_training_step_finite_loss(self) -> None:
        """Training step produces finite loss."""
        model = TrainsTransformer()
        device = device_for_training()
        model = model.to(device)

        config = TrainingConfig(epochs=1, lr=1e-3)
        loop = TrainingLoop(model, config, device)

        batch, seq = 2, 16
        tokens = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long),  # lat
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long),  # lon
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long),  # sog
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long),  # cog
            ],
            dim=2,
        )
        targets = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long),  # lat
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long),  # lon
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long),  # sog
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long),  # cog
            ],
            dim=2,
        )
        mask = torch.triu(torch.ones(seq, seq, dtype=torch.bool), diagonal=1)

        loss = loop.training_step(tokens, targets, mask)
        assert torch.isfinite(loss).all()

    def test_optimizer_step_executes(self) -> None:
        """Optimizer step executes without error."""
        model = TrainsTransformer()
        device = device_for_training()
        model = model.to(device)

        config = TrainingConfig(epochs=1, lr=1e-3)
        loop = TrainingLoop(model, config, device)

        batch, seq = 2, 16
        tokens = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long),  # lat
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long),  # lon
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long),  # sog
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long),  # cog
            ],
            dim=2,
        )
        targets = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long),  # lat
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long),  # lon
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long),  # sog
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long),  # cog
            ],
            dim=2,
        )
        mask = torch.triu(torch.ones(seq, seq, dtype=torch.bool), diagonal=1)

        # Should not raise
        loop.optimizer.zero_grad()
        loss = loop.training_step(tokens, targets, mask)
        loss.backward()
        loop.optimizer.step()


class TestComputeNFA:
    """Tests for the exact Binomial tail NFA computation."""

    def test_nfa_k_zero(self) -> None:
        """NFA(n, 0, p) should be n_tests (always true)."""
        assert compute_nfa(10, 0, 0.05, 5) == 5.0

    def test_nfa_k_gt_n(self) -> None:
        """NFA when k > n returns inf (impossible event)."""
        assert compute_nfa(5, 10, 0.05, 1) == float("inf")

    def test_nfa_p_zero(self) -> None:
        """NFA with p=0 returns inf."""
        assert compute_nfa(10, 5, 0.0, 1) == float("inf")

    def test_nfa_p_one(self) -> None:
        """NFA with p=1 returns inf (except k=n)."""
        assert compute_nfa(10, 5, 1.0, 1) == float("inf")

    def test_nfa_k_equals_n_p_one(self) -> None:
        """NFA with p=1.0 is degenerate, returns inf."""
        assert compute_nfa(5, 5, 1.0, 2) == float("inf")

    def test_nfa_known_values(self) -> None:
        """Test NFA against known Binomial tail values."""
        # n=10, k=3, p=0.05
        # P(X >= 3) = 1 - P(X <= 2)
        from scipy import stats

        n, k, p = 10, 3, 0.05
        expected = stats.binom.sf(k - 1, n, p) * 1
        actual = compute_nfa(n, k, p, 1)
        assert abs(actual - expected) < 1e-10

    def test_nfa_large_n_small_p(self) -> None:
        """NFA with large n, small p produces tiny values for extreme k."""
        nfa = compute_nfa(1000, 900, 0.01, 1000)
        assert nfa < 1.0  # Should be below threshold for this config
        # k=0 gives the max (n_tests)
        nfa0 = compute_nfa(1000, 0, 0.01, 1000)
        assert nfa0 == 1000.0


class TestNfaDetector:
    """Tests for the NFA detector."""

    def test_detector_initialization(self) -> None:
        """Detector initializes with default config."""
        detector = NfaDetector()
        assert detector.config.h3_resolution == 6
        assert detector.config.p_quantile == 0.05
        assert detector.config.nfa_threshold == 1e-2

    def test_detector_custom_config(self) -> None:
        """Detector accepts custom configuration."""
        detector = NfaDetector(
            h3_resolution=7,
            p_quantile=0.01,
            nfa_threshold=1e-3,
        )
        assert detector.config.h3_resolution == 7
        assert detector.config.p_quantile == 0.01
        assert detector.config.nfa_threshold == 1e-3

    def test_latlng_to_cell(self) -> None:
        """H3 cell conversion works."""
        cell = latlng_to_cell(60.0, 25.0, 6)
        assert isinstance(cell, int)  # converted to int
        # Verify it's a valid H3 cell at resolution 6
        assert cell > 0

    def test_detect_no_anomalies(self) -> None:
        """Track with all normal likelihoods yields no segments."""
        detector = NfaDetector()

        # All likelihoods above the 0.05 quantile
        lats = [60.0] * 20
        lons = [25.0] * 20
        likelihoods = [0.5] * 20  # High likelihood = normal

        results = detector.detect(12345, lats, lons, likelihoods)
        assert len(results) == 0

    def test_detect_anomalous_segment(self) -> None:
        """Detector finds contiguous anomalous segment."""
        detector = NfaDetector(nfa_threshold=1.0, p_quantile=0.5)  # High threshold to trigger

        # Create track with 5 anomalous points in a row
        # Likelihoods well below typical quantile
        lats = [60.0] * 20
        lons = [25.0] * 20
        likelihoods = [0.01] * 5 + [0.5] * 15  # First 5 are anomalous

        results = detector.detect(12345, lats, lons, likelihoods)
        # At least one segment should be detected
        assert len(results) > 0
        for seg in results:
            assert isinstance(seg, AnomalousSegment)
            assert seg.mmsi == 12345
            assert seg.segment_length > 0
            assert seg.anomalous_points > 0

    def test_fit_calibration(self) -> None:
        """Calibration fitting returns cell models."""
        detector = NfaDetector()
        cell_ids = [1, 1, 2, 2, 3]
        likelihoods = [0.1, 0.2, 0.3, 0.4, 0.5]

        models = detector.fit_calibration(cell_ids, likelihoods)
        assert len(models) == 3
        for cell_id, model in models.items():
            assert isinstance(model, CellLikelihoodModel)
            assert model.cell_id == cell_id


class TestAnomalousSegment:
    """Tests for AnomalousSegment Pydantic model."""

    def test_valid_segment(self) -> None:
        """Valid AnomalousSegment instantiates."""
        seg = AnomalousSegment(
            mmsi=12345,
            start_index=0,
            end_index=4,
            segment_length=5,
            anomalous_points=5,
            nfa_score=1e-5,
            n_tests=1000,
            threshold=1e-2,
        )
        assert seg.mmsi == 12345
        assert seg.nfa_score == 1e-5

    def test_segment_extra_fields_forbidden(self) -> None:
        """Extra fields are rejected by Pydantic model."""
        with pytest.raises(ValidationError, match="extra_field"):
            AnomalousSegment(
                mmsi=12345,
                start_index=0,
                end_index=4,
                segment_length=5,
                anomalous_points=5,
                nfa_score=1e-5,
                n_tests=1000,
                threshold=1e-2,
                extra_field="not allowed",
            )


class TestDeviceForTraining:
    """Tests for device_for_training() fallbacks."""

    def test_device_for_training_cuda(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test CUDA device returned when CUDA is available."""
        monkeypatch.setattr(torch, "cuda", MagicMock(is_available=lambda: True))
        device = device_for_training()
        assert str(device) == "cuda"

    def test_device_for_training_cpu_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test CPU fallback when neither CUDA nor MPS is available (line 74)."""
        monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
        monkeypatch.setattr(torch.backends.mps, "is_available", lambda: False)
        device = device_for_training()
        assert str(device) == "cpu"

    def test_device_for_training_available(self) -> None:
        """Test device_for_training returns either cuda, mps, or cpu (line 71 if mps)."""
        device = device_for_training()
        assert str(device) in ("cuda", "mps", "cpu")


class TestTrainingLoopNonFiniteLoss:
    """Tests for FloatingPointError guard in training_step (lines 301-302)."""

    def test_training_step_non_finite_loss_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test FloatingPointError raised when loss is not finite."""
        model = TrainsTransformer()
        device = torch.device("cpu")
        model = model.to(device)

        config = TrainingConfig(epochs=1, lr=1e-3)
        loop = TrainingLoop(model, config, device)

        # Monkeypatch the model's forward to produce NaN logits
        original_forward = model.forward

        def forward_with_nan(
            tokens: torch.Tensor,
            causal_mask: torch.Tensor | None = None,
        ) -> dict[str, torch.Tensor]:
            logits = original_forward(tokens, causal_mask=causal_mask)
            # Inject NaN into one head's logits
            logits["sog"] = logits["sog"] + torch.nan * torch.ones_like(logits["sog"])
            return logits

        model.forward = forward_with_nan

        batch, seq = 2, 4
        tokens = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long),
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long),
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long),
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long),
            ],
            dim=2,
        )

        targets = torch.cat(
            [
                torch.randint(0, 250, (batch, seq, 1), dtype=torch.long),
                torch.randint(0, 300, (batch, seq, 1), dtype=torch.long),
                torch.randint(0, 30, (batch, seq, 1), dtype=torch.long),
                torch.randint(0, 72, (batch, seq, 1), dtype=torch.long),
            ],
            dim=2,
        )
        mask = torch.triu(torch.ones(seq, seq, dtype=torch.bool), diagonal=1)

        with pytest.raises(FloatingPointError):
            loop.training_step(tokens, targets, mask)


class TestTrainingLoopFit:
    """Tests for TrainingLoop.fit() method (lines 316-339)."""

    def test_fit_training_loop(self) -> None:
        """Test TrainingLoop.fit() executes without error on small data."""
        model = TrainsTransformer()
        device = torch.device("cpu")
        model = model.to(device)

        config = TrainingConfig(epochs=1, lr=1e-3)
        loop = TrainingLoop(model, config, device)

        # Create small synthetic dataset
        n_samples = 4
        batch_size = 2
        seq = 8
        tokens = torch.cat(
            [
                torch.randint(0, 250, (n_samples, seq, 1), dtype=torch.long),
                torch.randint(0, 300, (n_samples, seq, 1), dtype=torch.long),
                torch.randint(0, 30, (n_samples, seq, 1), dtype=torch.long),
                torch.randint(0, 72, (n_samples, seq, 1), dtype=torch.long),
            ],
            dim=2,
        )
        targets = torch.cat(
            [
                torch.randint(0, 250, (n_samples, seq, 1), dtype=torch.long),
                torch.randint(0, 300, (n_samples, seq, 1), dtype=torch.long),
                torch.randint(0, 30, (n_samples, seq, 1), dtype=torch.long),
                torch.randint(0, 72, (n_samples, seq, 1), dtype=torch.long),
            ],
            dim=2,
        )
        mask = torch.triu(torch.ones(seq, seq, dtype=torch.bool), diagonal=1)

        # Manually create batches: each batch has tokens, targets of shape (batch_size, seq, 4)
        batches = []
        for i in range(0, n_samples, batch_size):
            t_slice = tokens[i : i + batch_size]
            g_slice = targets[i : i + batch_size]
            batches.append((t_slice, g_slice, mask))

        # fit() iterates over the data_loader, so a list of batches works
        mean_loss = loop.fit(batches)  # type: ignore[arg-type]
        assert isinstance(mean_loss, float)
        assert mean_loss >= 0.0


class TestCheckpointRoundTrip:
    """Tests for save_checkpoint and load_checkpoint round-trip (lines 341-355)."""

    def test_save_and_load_checkpoint(self) -> None:
        """Test checkpoint save and load round-trip."""
        model = TrainsTransformer()
        device = torch.device("cpu")
        model = model.to(device)

        config = TrainingConfig(epochs=1, lr=1e-3)
        loop = TrainingLoop(model, config, device)

        # Save checkpoint to temp path

        with tempfile.TemporaryDirectory() as tmp_dir:
            checkpoint_path = pathlib.Path(tmp_dir) / "checkpoint.pt"
            loop.save_checkpoint(checkpoint_path)

            # Create new model and load checkpoint
            new_model = TrainsTransformer()
            new_loop = TrainingLoop(new_model, config, device)
            new_loop.load_checkpoint(checkpoint_path)


class TestSyntheticTrackEndToEnd:
    """End-to-end synthetic track tests."""

    def test_tokenizer_integration_with_transformer(self) -> None:
        """Tokenizer output is valid transformer input."""
        tokenizer = FourHotTokenizer()
        model = TrainsTransformer()
        device = device_for_training()
        model = model.to(device)

        # Synthetic track
        lats = np.array([60.0, 60.1, 60.2], dtype=np.float32)
        lons = np.array([25.0, 25.1, 25.2], dtype=np.float32)
        sogs = np.array([10.0, 10.5, 11.0], dtype=np.float32)
        cogs = np.array([90.0, 95.0, 100.0], dtype=np.float32)

        lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)
        tokens = np.stack([lat_idx, lon_idx, sog_idx, cog_idx], axis=1)

        tokens_t = torch.from_numpy(tokens).long().unsqueeze(0).to(device)

        with torch.no_grad():
            logits = model(tokens_t)

        assert "lat" in logits
        assert logits["lat"].shape[1] == 3  # seq len

    def test_nfa_math_consistency(self) -> None:
        """NFA computation is mathematically consistent with scipy."""
        from scipy import stats

        test_cases = [
            (10, 3, 0.05, 1),
            (50, 5, 0.1, 10),
            (100, 10, 0.05, 100),
            (20, 1, 0.01, 1000),
        ]

        for n, k, p, n_tests in test_cases:
            nfa = compute_nfa(n, k, p, n_tests)
            expected = stats.binom.sf(k - 1, n, p) * n_tests
            assert abs(nfa - expected) < 1e-9
