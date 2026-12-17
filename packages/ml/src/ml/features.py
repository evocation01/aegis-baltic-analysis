"""Polars 2.1 lazy feature loaders for efficient data processing.

Provides lazy scanning and feature engineering utilities using Polars
lazy frames for memory-efficient data transformations.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import polars as pl

__all__ = [
    "FeatureLoader",
    "LazyFeatureConfig",
    "LazyScanError",
]


class LazyScanError(Exception):
    """Raised when a lazy scan or feature transformation fails."""


@dataclass
class LazyFeatureConfig:
    """Configuration for lazy feature loading.

    Parameters
    ----------
    batch_size:
        Rows per batch for materialization (default 128_000).
    parallel:
        Whether to use parallel execution (default True).

    """

    batch_size: int = 128_000
    parallel: bool = True


class FeatureLoader:
    """Lazy feature loader using Polars lazy frames.

    Parameters
    ----------
    config:
        Configuration for lazy scanning and batching.

    """

    def __init__(self, config: LazyFeatureConfig | None = None) -> None:
        self._config = config or LazyFeatureConfig()
        self._lf: pl.LazyFrame | None = None

    @property
    def lazy_frame(self) -> pl.LazyFrame | None:
        """Return the current lazy frame if loaded."""
        return self._lf

    def scan_parquet(
        self,
        path: str | Path,
        *,
        hive_partitioning: bool = True,
        glob: bool = False,
    ) -> FeatureLoader:
        """Scan a Parquet file or directory lazily.

        Parameters
        ----------
        path:
            Path to Parquet file or directory.
        hive_partitioning:
            Whether to use Hive partitioning (default True).
        glob:
            Whether to treat path as a glob pattern (default False).

        Returns
        -------
        FeatureLoader
            Self for method chaining.

        """
        scan_path = str(path)
        if glob:
            self._lf = pl.scan_parquet(scan_path, hive_partitioning=hive_partitioning)
        else:
            self._lf = pl.scan_parquet(scan_path, hive_partitioning=hive_partitioning)
        return self

    def scan_csv(
        self,
        path: str | Path,
        *,
        has_header: bool = True,
        separator: str = ",",
        glob: bool = False,
    ) -> FeatureLoader:
        """Scan a CSV file lazily.

        Parameters
        ----------
        path:
            Path to CSV file.
        has_header:
            Whether the CSV has a header row.
        separator:
            CSV separator.
        glob:
            Whether to treat path as a glob pattern.

        Returns
        -------
        FeatureLoader
            Self for method chaining.

        """
        scan_path = str(path)
        if glob:
            self._lf = pl.scan_csv(scan_path, has_header=has_header, separator=separator)
        else:
            self._lf = pl.scan_csv(scan_path, has_header=has_header, separator=separator)
        return self

    def with_columns(self, *exprs: pl.Expr) -> FeatureLoader:
        """Add or replace columns with expressions.

        Parameters
        ----------
        exprs:
            Polars expressions defining new columns.

        Returns
        -------
        FeatureLoader
            Self for method chaining.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        self._lf = self._lf.with_columns(*exprs)
        return self

    def filter(self, predicate: pl.Expr) -> FeatureLoader:
        """Filter rows using a predicate expression.

        Parameters
        ----------
        predicate:
            Polars expression returning boolean.

        Returns
        -------
        FeatureLoader
            Self for method chaining.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        self._lf = self._lf.filter(predicate)
        return self

    def select(self, *columns: str | pl.Expr) -> FeatureLoader:
        """Select specific columns.

        Parameters
        ----------
        columns:
            Column names or expressions to select.

        Returns
        -------
        FeatureLoader
            Self for method chaining.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        self._lf = self._lf.select(*columns)
        return self

    def collect(self) -> pl.DataFrame:
        """Materialize the lazy frame into a DataFrame.

        Returns
        -------
        pl.DataFrame
            Materialized DataFrame.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        return self._lf.collect()

    def collect_streaming(self) -> pl.DataFrame:
        """Materialize using streaming engine for out-of-core processing.

        Returns
        -------
        pl.DataFrame
            Materialized DataFrame.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        return self._lf.collect(engine="streaming")

    def fetch(self, n: int = 10) -> pl.DataFrame:
        """Fetch the first n rows for inspection.

        Parameters
        ----------
        n:
            Number of rows to fetch.

        Returns
        -------
        pl.DataFrame
            First n rows.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        return self._lf.collect().head(n)

    def get_schema(self) -> dict[str, pl.DataType]:
        """Get the schema of the lazy frame without materializing.

        Returns
        -------
        dict[str, pl.DataType]
            Column name to data type mapping.

        """
        if self._lf is None:
            msg = "No lazy frame loaded. Call scan_parquet or scan_csv first."
            raise LazyScanError(msg)
        return self._lf.collect_schema()
