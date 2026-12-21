"""Tests for PyTorch 2.15 model utilities."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from ml.models import BaseModel, ModelCheckpoint, ModelExporter, deterministic_init

pytestmark = pytest.mark.filterwarnings("ignore::FutureWarning")


def test_deterministic_init_sets_torch_seed() -> None:
    """Test deterministic_init sets torch seed correctly."""
    deterministic_init(seed=42)
    r1 = torch.rand(1).item()
    deterministic_init(seed=42)
    r2 = torch.rand(1).item()
    assert r1 == r2


def test_deterministic_init_mps_deterministic() -> None:
    """Test deterministic_init sets MPS deterministic flag."""
    deterministic_init(seed=123)
    if hasattr(torch.backends, "mps"):
        mps = torch.backends.mps
        if hasattr(mps, "deterministic"):
            assert mps.deterministic is True
        if hasattr(mps, "allow_tf32"):
            assert mps.allow_tf32 is False


def test_base_model_initialization() -> None:
    """Test BaseModel initializes with default parameters."""
    model = BaseModel(seed=42, device=None)
    assert model.device is None


def test_base_model_with_device() -> None:
    """Test BaseModel with explicit device."""
    model = BaseModel(seed=42, device="cpu")
    assert model.device == "cpu"


def test_model_checkpoint_init() -> None:
    """Test ModelCheckpoint initializes with default parameters."""
    checkpoint = ModelCheckpoint(dirpath="models", monitor="val_loss", save_top_k=3)
    assert checkpoint.dirpath.name == "models"
    assert checkpoint.monitor == "val_loss"
    assert checkpoint.save_top_k == 3


def test_model_checkpoint_save_method(tmp_path: Path) -> None:
    """Test ModelCheckpoint.save creates checkpoint file path."""
    checkpoint = ModelCheckpoint(dirpath=str(tmp_path / "checkpoints"))

    model = torch.nn.Linear(10, 1)

    path = checkpoint.save(model, metric=0.5, step=1)
    assert path is not None
    assert "step=000001" in str(path)
    assert path.exists()


def test_model_checkpoint_save_no_step(tmp_path: Path) -> None:
    """Test ModelCheckpoint.save without explicit step uses internal counter."""
    checkpoint = ModelCheckpoint(dirpath=str(tmp_path / "checkpoints"))

    model = torch.nn.Linear(10, 1)

    path = checkpoint.save(model, metric=0.5)
    assert path is not None
    assert "step=000000" in str(path)
    assert path.exists()


def test_model_checkpoint_best_checkpoint(tmp_path: Path) -> None:
    """Test ModelCheckpoint tracks best checkpoint."""
    checkpoint = ModelCheckpoint(
        dirpath=str(tmp_path / "checkpoints"), monitor="val_loss", save_top_k=2
    )

    model = torch.nn.Linear(10, 1)

    checkpoint.save(model, metric=0.8, step=1)
    checkpoint.save(model, metric=0.5, step=2)
    checkpoint.save(model, metric=0.9, step=3)

    best = checkpoint.best_checkpoint()
    assert best is not None
    _step, metric, best_path = best
    assert metric == 0.5
    assert "step=000002_monitor=0.5000" in str(best_path)


def test_model_exporter_to_torchscript(tmp_path: Path) -> None:
    """Test ModelExporter.to_torchscript exports a model."""
    model = torch.nn.Linear(10, 1)
    example_input = torch.randn(1, 10)
    output_path = tmp_path / "test_script.pt"

    ModelExporter.to_torchscript(model, example_input, output_path)
    assert output_path.exists()

    loaded = torch.jit.load(str(output_path))
    assert loaded is not None


def _onnx_available() -> bool:
    try:
        import onnx  # noqa: F401
    except ModuleNotFoundError:
        return False
    return True


@pytest.mark.skipif(not _onnx_available(), reason="onnx not installed")
def test_model_exporter_to_onnx(tmp_path: Path) -> None:
    """Test ModelExporter.to_onnx exports a model to ONNX."""
    model = torch.nn.Linear(10, 1).eval()
    example_input = torch.randn(1, 10)
    output_path = tmp_path / "test.onnx"

    ModelExporter.to_onnx(model, example_input, output_path)
    assert output_path.exists()


@pytest.mark.skipif(not _onnx_available(), reason="onnx not installed")
def test_model_exporter_to_onnx_custom_names(tmp_path: Path) -> None:
    """Test ModelExporter.to_onnx with custom input/output names."""
    model = torch.nn.Linear(10, 1).eval()
    example_input = torch.randn(1, 10)
    output_path = tmp_path / "test_custom.onnx"

    ModelExporter.to_onnx(
        model,
        example_input,
        output_path,
        input_names=["custom_input"],
        output_names=["custom_output"],
    )
    assert output_path.exists()


def test_model_checkpoint_best_checkpoint_none(tmp_path: Path) -> None:
    """Test best_checkpoint returns None when no checkpoints saved."""
    checkpoint = ModelCheckpoint(dirpath=str(tmp_path / "checkpoints"), monitor="val_loss")

    best = checkpoint.best_checkpoint()
    assert best is None
