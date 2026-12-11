"""Finite-loss assertion utility for PyTorch training loops.

Provides a lightweight assertion that a scalar loss tensor is finite,
detaching before inspection to prevent computation graph memory leaks.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from torch import Tensor

__all__ = ["assert_finite_loss"]

_LOSS_NAME: Final[str] = "loss"


def assert_finite_loss(loss: Tensor, *, label: str = _LOSS_NAME) -> None:
    """Assert that a scalar loss tensor is finite.

    Detach and move the loss to CPU before inspection so the computation
    graph is not retained for metric logging.

    Parameters
    ----------
    loss:
        Scalar loss tensor to check.
    label:
        Human-readable label for error messages.

    Raises
    ------
    ValueError
        If the loss is NaN or infinite.
    TypeError
        If the loss tensor is not scalar (0-dimensional).

    """
    if loss.dim() != 0:
        msg = f"{label} must be a scalar (0-dim) tensor, got shape {tuple(loss.shape)}"
        raise TypeError(msg)

    value = loss.detach().cpu().item()

    if math.isnan(value) or value in (float("inf"), float("-inf")):
        msg = f"{label} is not finite: {value!r}"
        raise ValueError(msg)
