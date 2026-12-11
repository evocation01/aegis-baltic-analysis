"""Tests for the finite-loss assertion utility."""

from __future__ import annotations

import pytest
import torch
from core.loss import assert_finite_loss

__all__ = [
    "test_assert_finite_loss_accepts_finite_scalar",
    "test_assert_finite_loss_rejects_inf",
    "test_assert_finite_loss_rejects_nan",
    "test_assert_finite_loss_rejects_negative_inf",
    "test_assert_finite_loss_rejects_non_scalar",
]


def test_assert_finite_loss_accepts_finite_scalar() -> None:
    loss = torch.tensor(0.42)
    assert_finite_loss(loss)


def test_assert_finite_loss_rejects_nan() -> None:
    loss = torch.tensor(float("nan"))
    with pytest.raises(ValueError, match="not finite"):
        assert_finite_loss(loss)


def test_assert_finite_loss_rejects_inf() -> None:
    loss = torch.tensor(float("inf"))
    with pytest.raises(ValueError, match="not finite"):
        assert_finite_loss(loss)


def test_assert_finite_loss_rejects_negative_inf() -> None:
    loss = torch.tensor(float("-inf"))
    with pytest.raises(ValueError, match="not finite"):
        assert_finite_loss(loss)


def test_assert_finite_loss_rejects_non_scalar() -> None:
    loss = torch.tensor([0.1, 0.2])
    with pytest.raises(TypeError, match="scalar"):
        assert_finite_loss(loss)
