"""Static Parquet exporters for browser consumption.

Provides utilities to export data and models to Parquet formats that
can be consumed by browser-based tools (e.g., parquet-wasm).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import duckdb

if TYPE_CHECKING:
    import polars as pl

__all__ = [
    "ExportOptions",
    "ParquetExporter",
]


@dataclass
class ExportOptions:
    """Options for Parquet exports.

    Parameters
    ----------
    compression:
        Parquet compression codec (default "zstd").
    hive_partitioning:
        Whether to include Hive partitioning (default False).

    """

    compression: str = "zstd"
    hive_partitioning: bool = False


class ParquetExporter:
    """Export DataFrames and lazy frames to Parquet files.

    Uses DuckDB's COPY TO for efficient Parquet export.
    """

    def __init__(self, options: ExportOptions | None = None) -> None:
        self._options = options or ExportOptions()

    def export_dataframe(
        self,
        df: pl.DataFrame,
        path: str | Path,
        *,
        partition_by: list[str] | None = None,
    ) -> Path:
        """Export a Polars DataFrame to a Parquet file.

        Parameters
        ----------
        df:
            DataFrame to export.
        path:
            Output Parquet file path.
        partition_by:
            Optional column names to partition by.

        Returns
        -------
        Path
            Output path.

        """
        conn = duckdb.connect()
        try:
            df.to_arrow(conn=conn)
            df.write_parquet(str(path), compression=self._options.compression)
            return Path(path)
        finally:
            conn.close()

    def export_lazyframe(
        self,
        lf: pl.LazyFrame,
        path: str | Path,
        *,
        partition_by: list[str] | None = None,
    ) -> Path:
        """Export a Polars LazyFrame to a Parquet file.

        Parameters
        ----------
        lf:
            LazyFrame to export.
        path:
            Output Parquet file path.
        partition_by:
            Optional column names to partition by.

        Returns
        -------
        Path
            Output path.

        """
        df = lf.collect()
        return self.export_dataframe(df, path, partition_by=partition_by)

    def export_relation(
        self,
        relation: duckdb.DuckDBPyRelation,
        path: str | Path,
        *,
        partition_by: list[str] | None = None,
    ) -> Path:
        """Export a DuckDB relation to a Parquet file.

        Parameters
        ----------
        relation:
            DuckDB relation to export.
        path:
            Output Parquet file path.
        partition_by:
            Optional column names to partition by.

        Returns
        -------
        Path
            Output path.

        """
        options: list[str] = ["FORMAT PARQUET"]
        if self._options.compression:
            options.append(f"COMPRESSION {self._options.compression}")
        if partition_by:
            cols = ", ".join(partition_by)
            options.append(f"PARTITION_BY ({cols})")

        option_str = ", ".join(options)
        sql = f"COPY {relation} TO '{path}' ({option_str})"
        relation.connection.execute(sql)
        return Path(path)
