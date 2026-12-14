"""Tests for the MPS NaN-guard utilities."""

from __future__ import annotations

import pytest
import torch
from core.nan_guard import assert_finite_tensor, guard_training_step


def test_assert_finite_tensor_finite() -> None:
    """Test assert_finite_tensor passes for finite tensor (covers lines 39-42)."""
    tensor = torch.tensor(1.0)
    assert_finite_tensor(tensor, label="test")


def test_assert_finite_tensor_nan() -> None:
    """Test assert_finite_tensor raises ValueError for NaN (covers lines 39-42)."""
    tensor = torch.tensor(float("nan"))
    with pytest.raises(ValueError, match="test contains"):
        assert_finite_tensor(tensor, label="test")


def test_assert_finite_tensor_inf() -> None:
    """Test assert_finite_tensor raises ValueError for inf (covers lines 39-42)."""
    tensor = torch.tensor(float("inf"))
    with pytest.raises(ValueError, match="test contains"):
        assert_finite_tensor(tensor, label="test")


def test_guard_training_step_scalar() -> None:
    """Test guard_training_step passes for scalar loss (covers lines 67-75)."""
    loss = torch.tensor(0.5)
    guard_training_step(loss, step=1)


def test_guard_training_step_nonscalar() -> None:
    """Test guard_training_step raises TypeError for non-scalar (covers lines 67-75)."""
    loss = torch.tensor([0.5])
    with pytest.raises(TypeError, match="training step 1"):
        guard_training_step(loss, step=1)


def test_guard_training_step_nan() -> None:
    """Test guard_training_step raises ValueError for NaN loss (covers lines 67-75)."""
    loss = torch.tensor(float("nan"))
    with pytest.raises(ValueError, match="training step 1"):
        guard_training_step(loss, step=1)


def test_guard_training_step_inf() -> None:
    """Test guard_training_step raises ValueError for inf loss (covers lines 67-75)."""
    loss = torch.tensor(float("inf"))
    with pytest.raises(ValueError, match="training step 1"):
        guard_training_step(loss, step=1)
