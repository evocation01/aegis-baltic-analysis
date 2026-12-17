"""Tests for evaluation harness and leak detection."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from ml.evaluation import EvalConfig, EvaluationHarness, LeakDetector


def test_eval_config_defaults() -> None:
    """Test EvalConfig default values."""
    config = EvalConfig()
    assert config.batch_size == 256
    assert config.deterministic is True
    assert config.metrics is None


def test_eval_config_custom() -> None:
    """Test EvalConfig with custom values."""
    config = EvalConfig(batch_size=128, deterministic=False, metrics=["accuracy"])
    assert config.batch_size == 128
    assert config.deterministic is False
    assert config.metrics == ["accuracy"]


def test_leak_detector_init_default() -> None:
    """Test LeakDetector default initialization."""
    detector = LeakDetector()
    assert detector._strict is True


def test_leak_detector_init_strict_false() -> None:
    """Test LeakDetector with strict=False."""
    detector = LeakDetector(strict=False)
    assert detector._strict is False


def test_leak_detector_check_split_overlap_no_overlap() -> None:
    """Test LeakDetector detects no overlap."""
    detector = LeakDetector()
    assert detector.check_split_overlap({1, 2, 3}, {4, 5, 6}) is True


def test_leak_detector_check_split_overlap_with_overlap() -> None:
    """Test LeakDetector raises ValueError on overlap."""
    detector = LeakDetector()
    with pytest.raises(ValueError, match="Data leakage detected"):
        detector.check_split_overlap({1, 2, 3}, {3, 4, 5})


def test_leak_detector_check_split_overlap_with_test() -> None:
    """Test LeakDetector with test IDs overlap."""
    detector = LeakDetector()
    with pytest.raises(ValueError, match="Data leakage detected"):
        detector.check_split_overlap({1, 2}, {3, 4}, {1, 5})


def test_leak_detector_check_feature_leakage_no_overlap() -> None:
    """Test LeakDetector detects no feature overlap."""
    detector = LeakDetector()
    assert detector.check_feature_leakage(["a", "b"], ["c", "d"]) is True


def test_leak_detector_check_feature_leakage_with_overlap() -> None:
    """Test LeakDetector raises ValueError on feature overlap."""
    detector = LeakDetector()
    with pytest.raises(ValueError, match="Feature leakage detected"):
        detector.check_feature_leakage(["a", "b"], ["b", "c"])


def test_evaluation_harness_init_default() -> None:
    """Test EvaluationHarness default initialization."""
    harness = EvaluationHarness()
    assert harness._config is not None


def test_evaluation_harness_init_custom() -> None:
    """Test EvaluationHarness with custom config."""
    config = EvalConfig(batch_size=128)
    harness = EvaluationHarness(config=config)
    assert harness._config.batch_size == 128


def test_evaluation_harness_evaluate() -> None:
    """Test EvaluationHarness.evaluate runs evaluation."""
    model = torch.nn.Linear(10, 1)

    class DummyDataset(torch.utils.data.Dataset):
        def __len__(self) -> int:
            return 4

        def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
            return torch.randn(10), torch.randn(1)

    dataloader = torch.utils.data.DataLoader(DummyDataset(), batch_size=2)
    harness = EvaluationHarness()
    results = harness.evaluate(model, dataloader)
    assert "loss" not in results  # no criterion provided


def test_evaluation_harness_evaluate_with_criterion() -> None:
    """Test EvaluationHarness.evaluate with criterion."""
    model = torch.nn.Linear(10, 1)

    class DummyDataset(torch.utils.data.Dataset):
        def __len__(self) -> int:
            return 4

        def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
            return torch.randn(10), torch.randn(1)

    dataloader = torch.utils.data.DataLoader(DummyDataset(), batch_size=2)
    harness = EvaluationHarness()
    criterion = torch.nn.MSELoss()
    results = harness.evaluate(model, dataloader, criterion=criterion)
    assert "loss" in results


def test_evaluation_harness_verify_no_leakage() -> None:
    """Test EvaluationHarness.verify_no_leakage."""
    harness = EvaluationHarness()
    harness.verify_no_leakage({1, 2}, {3, 4})
