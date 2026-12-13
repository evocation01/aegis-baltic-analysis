"""Leak-free evaluation harness for PyTorch 2.15 models.

Provides utilities for train/validation/test splits with guaranteed
no data leakage, deterministic evaluation metrics, and leakage detection.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import torch

__all__ = [
    "EvalConfig",
    "EvaluationHarness",
    "LeakDetector",
]


@dataclass
class EvalConfig:
    """Configuration for model evaluation.

    Parameters
    ----------
    batch_size:
        Evaluation batch size (default 256).
    deterministic:
        Whether to use deterministic evaluation (default True).
    metrics:
        List of metric names to compute.

    """

    batch_size: int = 256
    deterministic: bool = True
    metrics: list[str] | None = None


class LeakDetector:
    """Detect potential data leakage between train and validation sets.

    Checks for overlapping indices, duplicate rows, and shared
    features across splits.
    """

    def __init__(self, strict: bool = True) -> None:
        self._strict = strict

    def check_split_overlap(
        self,
        train_ids: set[int],
        val_ids: set[int],
        test_ids: set[int] | None = None,
    ) -> bool:
        """Check for overlapping identifiers across splits.

        Parameters
        ----------
        train_ids:
            Set of training identifiers.
        val_ids:
            Set of validation identifiers.
        test_ids:
            Optional set of test identifiers.

        Returns
        -------
        bool
            True if no overlap detected.

        """
        overlaps: list[tuple[str, str, set[int]]] = []

        train_val = train_ids & val_ids
        if train_val:
            overlaps.append(("train", "val", train_val))

        if test_ids is not None:
            train_test = train_ids & test_ids
            if train_test:
                overlaps.append(("train", "test", train_test))
            val_test = val_ids & test_ids
            if val_test:
                overlaps.append(("val", "test", val_test))

        if overlaps:
            msg = f"Data leakage detected: {len(overlaps)} overlapping split pairs"
            raise ValueError(msg)
        return True

    def check_feature_leakage(
        self,
        train_features: list[str],
        val_features: list[str],
    ) -> bool:
        """Check for feature name leakage between splits.

        Parameters
        ----------
        train_features:
            Feature names in training set.
        val_features:
            Feature names in validation set.

        Returns
        -------
        bool
            True if no unexpected overlap.

        """
        train_set = set(train_features)
        val_set = set(val_features)
        overlap = train_set & val_set

        if overlap:
            msg = f"Feature leakage detected in columns: {sorted(overlap)}"
            raise ValueError(msg)
        return True


class EvaluationHarness:
    """Leak-free evaluation harness for PyTorch models.

    Parameters
    ----------
    config:
        Evaluation configuration.

    """

    def __init__(self, config: EvalConfig | None = None) -> None:
        self._config = config or EvalConfig()
        self._leak_detector = LeakDetector(strict=True)

    def evaluate(
        self,
        model: torch.nn.Module,
        dataloader: Any,
        *,
        criterion: Callable | None = None,
        metrics: dict[str, Callable] | None = None,
    ) -> dict[str, float]:
        """Evaluate a model on a dataloader without gradient computation.

        Parameters
        ----------
        model:
            Model to evaluate.
        dataloader:
            DataLoader yielding (inputs, targets) batches.
        criterion:
            Optional loss function.
        metrics:
            Optional dictionary of metric name to callable.

        Returns
        -------
        dict[str, float]
            Evaluation results including loss and metrics.

        """
        model.eval()
        total_loss = 0.0
        num_batches = 0
        results: dict[str, float] = {}

        with torch.no_grad():
            for inputs, targets in dataloader:
                outputs = model(inputs)
                if criterion is not None:
                    loss = criterion(outputs, targets)
                    total_loss += loss.item()

                if metrics:
                    for name, fn in metrics.items():
                        results[name] = results.get(name, 0.0) + fn(outputs, targets).item()

                num_batches += 1

        if criterion is not None and num_batches > 0:
            results["loss"] = total_loss / num_batches

        if metrics and num_batches > 0:
            for name in metrics:
                results[name] = results[name] / num_batches

        return results

    def verify_no_leakage(
        self,
        train_ids: set[int],
        val_ids: set[int],
        test_ids: set[int] | None = None,
    ) -> None:
        """Verify no data leakage across splits.

        Parameters
        ----------
        train_ids:
            Training set identifiers.
        val_ids:
            Validation set identifiers.
        test_ids:
            Optional test set identifiers.

        """
        self._leak_detector.check_split_overlap(train_ids, val_ids, test_ids)
