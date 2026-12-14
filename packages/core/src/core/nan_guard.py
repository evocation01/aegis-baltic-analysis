"""MPS NaN-guard utilities for PyTorch training loops.

Provides fast failure detection when a loss (or any intermediate tensor)
contains NaN or infinite values, preventing silent divergence during
MPS/CPU training steps. Implements the guardrail of checking
``torch.isfinite(loss).all()`` every training step as required by the
Aegis Baltic Analysis MPS training discipline.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import torch

if TYPE_CHECKING:
    from torch import Tensor

__all__ = ["assert_finite_tensor", "guard_training_step"]


def assert_finite_tensor(tensor: Tensor, label: str = "tensor") -> None:
    """Assert every element of *tensor* is finite.

    Parameters
    ----------
    tensor:
        Tensor to inspect.
    label:
        Human-readable label for error messages.

    Raises
    ------
    ValueError
        If any element is NaN or infinite.

    """
    if not torch.isfinite(tensor).all():
        bad = int((~torch.isfinite(tensor)).sum().item())
        msg = f"{label} contains {bad} non-finite value(s)"
        raise ValueError(msg)


def guard_training_step(loss: Tensor, step: int) -> None:
    """Fast-fail NaN guard for each training step.

    Detaches and moves the loss to CPU before inspection so the
    computation graph is not retained for metric logging, matching the
    MPS training guardrail rule of checking finite loss every step.

    Parameters
    ----------
    loss:
        Scalar loss tensor to check.
    step:
        Current training step index (for error reporting).

    Raises
    ------
    ValueError
        If the loss is NaN or infinite.
    TypeError
        If the loss tensor is not scalar (0-dimensional).

    """
    if loss.dim() != 0:
        msg = f"training step {step}: loss must be a scalar, got shape {tuple(loss.shape)}"
        raise TypeError(msg)

    value = loss.detach().cpu().item()

    if math.isnan(value) or value in (float("inf"), float("-inf")):
        msg = f"training step {step}: loss is not finite: {value!r}"
        raise ValueError(msg)
