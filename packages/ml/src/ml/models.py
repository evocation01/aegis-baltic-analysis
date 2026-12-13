"""PyTorch 2.15 models for Aegis Baltic Analysis.

Provides leak-free model definitions with deterministic initialization
and checkpoint utilities for training and inference on Apple Silicon
(MPS) and Linux CUDA platforms.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch

__all__ = [
    "BaseModel",
    "ModelCheckpoint",
    "ModelExporter",
    "deterministic_init",
]

DEFAULT_MODEL_DIR: str = "models"


class BaseModel:
    """Base class for PyTorch 2.15 models with deterministic init support.

    Provides a consistent interface for model creation, checkpointing,
    and device placement across MPS/CUDA/CPU platforms.
    """

    def __init__(self, *, seed: int = 42, device: str | None = None) -> None:
        """Initialize the base model.

        Parameters
        ----------
        seed:
            Random seed for deterministic initialization.
        device:
            Target device string (default: auto-detect).

        """
        deterministic_init(seed)
        self._device = device

    @property
    def device(self) -> str | None:
        """Return the target device string."""
        return self._device


def deterministic_init(seed: int = 42) -> None:
    """Set deterministic seeds for PyTorch 2.15 on MPS/CUDA/CPU.

    Parameters
    ----------
    seed:
        Random seed value. Default 42.

    """
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    if hasattr(torch.backends, "mps"):
        mps = torch.backends.mps
        if hasattr(mps, "deterministic"):
            mps.deterministic = True
        if hasattr(mps, "allow_tf32"):
            mps.allow_tf32 = False


class ModelCheckpoint:
    """Save and load model checkpoints with deterministic filenames.

    Parameters
    ----------
    dirpath:
        Directory to save checkpoints (default "models").
    monitor:
        Metric name to monitor for checkpoint selection.
    save_top_k:
        Number of top checkpoints to keep (default 3).

    """

    def __init__(
        self,
        *,
        dirpath: str = DEFAULT_MODEL_DIR,
        monitor: str | None = "val_loss",
        save_top_k: int = 3,
    ) -> None:
        self.dirpath = Path(dirpath)
        self.monitor = monitor
        self.save_top_k = save_top_k
        self.dirpath.mkdir(parents=True, exist_ok=True)
        self._step: int = 0
        self._best: float | None = float("inf") if monitor else None
        self._checkpoints: list[tuple[int, float, Path]] = []

    def state_dict(self, model: torch.nn.Module, step: int | None = None) -> dict[str, Any]:
        """Create a checkpoint state dict.

        Parameters
        ----------
        model:
            Model to checkpoint.
        step:
            Training step number.

        Returns
        -------
        dict[str, Any]
            Checkpoint state dict.

        """
        state: dict[str, Any] = {
            "step": step if step is not None else self._step,
            "model_state": model.state_dict(),
            "rng_state": {
                "python": __import__("random").getstate(),
                "numpy": None,
                "torch": torch.random.get_rng_state(),
            },
        }
        if self._best is not None:
            state["best_metric"] = self._best
        return state

    def save(
        self, model: torch.nn.Module, metric: float | None = None, step: int | None = None
    ) -> Path:
        """Save a model checkpoint.

        Parameters
        ----------
        model:
            Model to save.
        metric:
            Monitored metric value (used for selection logic).
        step:
            Training step number.

        Returns
        -------
        Path
            Path to the saved checkpoint file.

        """
        if step is None:
            step = self._step
        self._step += 1

        if (
            self.monitor is not None
            and metric is not None
            and (self._best is None or metric < self._best)
        ):
            self._best = metric
            self._checkpoints.append((
                step,
                metric,
                self.dirpath / f"step={step:06d}_monitor={metric:.4f}.pt",
            ))

        path = self.dirpath / f"step={step:06d}.pt"
        torch.save(self.state_dict(model, step), path)
        return path

    def best_checkpoint(self) -> tuple[int, float, Path] | None:
        """Return the best checkpoint found.

        Returns
        -------
        Optional[tuple[int, float, Path]]
            (step, metric, path) of best checkpoint, or None.

        """
        if not self._checkpoints:
            return None
        return min(self._checkpoints, key=lambda x: x[1])


class ModelExporter:
    """Export models to browser-consumable formats.

    Provides utilities for exporting PyTorch models to TorchScript,
    ONNX, or browser-compatible formats.
    """

    @staticmethod
    def to_torchscript(
        model: torch.nn.Module,
        example_input: torch.Tensor,
        filename: str | Path,
    ) -> None:
        """Export a model to TorchScript.

        Parameters
        ----------
        model:
            Model to export.
        example_input:
            Example input tensor for tracing.
        filename:
            Output file path.

        """
        scripted = torch.jit.script(model, example_input)
        torch.jit.save(scripted, str(filename))  # type: ignore[reportUnknownVariableType]

    @staticmethod
    def to_onnx(
        model: torch.nn.Module,
        example_input: torch.Tensor,
        filename: str | Path,
        input_names: list[str] | None = None,
        output_names: list[str] | None = None,
    ) -> None:
        """Export a model to ONNX format.

        Parameters
        ----------
        model:
            Model to export.
        example_input:
            Example input tensor for tracing.
        filename:
            Output file path.
        input_names:
            Names for model inputs (default ["input"]).
        output_names:
            Names for model outputs (default ["output"]).

        """
        if input_names is None:
            input_names = ["input"]
        if output_names is None:
            output_names = ["output"]
        torch.onnx.export(
            model,
            (example_input,),
            str(filename),
            input_names=input_names,
            output_names=output_names,
            opset_version=17,
        )
