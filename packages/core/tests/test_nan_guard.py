"""Tests for MPS NaN-guard utilities."""

from __future__ import annotations

import pytest
import torch
from core.nan_guard import assert_finite_tensor, guard_training_step


def test_assert_finite_tensor_valid() -> None:
    """Test assert_finite_tensor passes for valid tensor."""
    tensor = torch.tensor([1.0, 2.0, 3.0])
    assert_finite_tensor(tensor)


def test_assert_finite_tensor_nan_raises() -> None:
    """Test assert_finite_tensor raises ValueError for NaN."""
    tensor = torch.tensor([1.0, float("nan"), 3.0])
    with pytest.raises(ValueError, match="contains 1 non-finite value"):
        assert_finite_tensor(tensor)


def test_assert_finite_tensor_inf_raises() -> None:
    """Test assert_finite_tensor raises ValueError for infinity."""
    tensor = torch.tensor([1.0, float("inf"), 3.0])
    with pytest.raises(ValueError, match="contains 1 non-finite value"):
        assert_finite_tensor(tensor)


def test_assert_finite_tensor_custom_label() -> None:
    """Test assert_finite_tensor uses custom label in error message."""
    tensor = torch.tensor([float("nan")])
    with pytest.raises(ValueError, match="loss contains"):
        assert_finite_tensor(tensor, label="loss")


def test_guard_training_step_valid() -> None:
    """Test guard_training_step passes for valid scalar loss."""
    loss = torch.tensor(1.0)
    guard_training_step(loss, step=1)


def test_guard_training_step_nan_raises() -> None:
    """Test guard_training_step raises ValueError for NaN loss."""
    loss = torch.tensor(float("nan"))
    with pytest.raises(ValueError, match="training step 1: loss is not finite"):
        guard_training_step(loss, step=1)


def test_guard_training_step_inf_raises() -> None:
    """Test guard_training_step raises ValueError for infinity loss."""
    loss = torch.tensor(float("inf"))
    with pytest.raises(ValueError, match="training step 1: loss is not finite"):
        guard_training_step(loss, step=1)


def test_guard_training_step_non_scalar_raises() -> None:
    """Test guard_training_step raises TypeError for non-scalar loss."""
    loss = torch.tensor([1.0, 2.0])
    with pytest.raises(TypeError, match="training step 1: loss must be a scalar"):
        guard_training_step(loss, step=1)
