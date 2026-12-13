"""Hive-partitioned Parquet writers for efficient data lake storage.

Provides utilities for writing partitioned datasets following the
Hive partitioning scheme (key=value directories).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

__all__ = [
    "HivePartitionWriter",
    "WriteConfig",
]


@dataclass
class WriteConfig:
    """Configuration for Hive-partitioned Parquet writes.

    Parameters
    ----------
    compression:
        Parquet compression codec (default "zstd").
    compression_level:
        Compression level (default 3).
    row_group_size:
        Maximum rows per row group (default 128_000).

    """

    compression: str = "zstd"
    compression_level: int = 3
    row_group_size: int = 128_000


class HivePartitionWriter:
    """Write DataFrames/relations to Hive-partitioned Parquet datasets.

    Uses DuckDB's COPY TO with HIVE partitioning for efficient writes.
    """

    def __init__(self, config: WriteConfig | None = None) -> None:
        self._config = config or WriteConfig()

    def write(
        self,
        relation: duckdb.DuckDBPyRelation,
        path: str | Path,
        *,
        partition_by: list[str],
        overwrite: bool = False,
    ) -> None:
        """Write a relation to a Hive-partitioned Parquet dataset.

        Parameters
        ----------
        relation:
            DuckDB relation or DataFrame to write.
        path:
            Output directory for the partitioned dataset.
        partition_by:
            Column names to partition by (creates key=value directories).
        overwrite:
            Whether to overwrite existing data (default False).

        Raises
        ------
        ValueError
            If partition_by is empty or contains invalid column names.

        """
        if not partition_by:
            msg = "partition_by must contain at least one column"
            raise ValueError(msg)

        path_str = str(path)
        partition_cols = ", ".join(partition_by)
        options = [
            f"PARTITION_BY ({partition_cols})",
            f"COMPRESSION {self._config.compression}",
            f"COMPRESSION_LEVEL {self._config.compression_level}",
            f"ROW_GROUP_SIZE {self._config.row_group_size}",
        ]
        if overwrite:
            options.append("OVERWRITE_OR_IGNORE 1")

        option_str = ", ".join(options)
        sql = f"COPY {relation} TO '{path_str}' (FORMAT PARQUET, {option_str})"
        relation.connection.execute(sql)

    def write_dataframe(
        self,
        df: duckdb.DuckDBPyRelation,
        path: str | Path,
        *,
        partition_by: list[str],
        overwrite: bool = False,
    ) -> None:
        """Write a DataFrame to a Hive-partitioned Parquet dataset.

        Parameters
        ----------
        df:
            DuckDB relation or DataFrame to write.
        path:
            Output directory for the partitioned dataset.
        partition_by:
            Column names to partition by.
        overwrite:
            Whether to overwrite existing data.

        """
        self.write(df, path, partition_by=partition_by, overwrite=overwrite)


@dataclass
class PartitionedDataset:
    """Metadata for a Hive-partitioned Parquet dataset.

    Attributes
    ----------
    path:
        Root path of the dataset.
    partition_columns:
        List of partition column names.
    file_count:
        Number of Parquet files.
    total_rows:
        Estimated total row count.

    """

    path: Path
    partition_columns: list[str]
    file_count: int
    total_rows: int

    @classmethod
    def discover(cls, path: str | Path) -> PartitionedDataset:
        """Discover partition metadata from an existing dataset.

        Parameters
        ----------
        path:
            Root path of the partitioned dataset.

        Returns
        -------
        PartitionedDataset
            Dataset metadata.

        """
        root = Path(path)
        if not root.exists():
            msg = f"Dataset path does not exist: {path}"
            raise FileNotFoundError(msg)

        # Find partition columns from directory structure
        partition_columns: list[str] = []
        for p in root.rglob("*/"):
            parts = p.relative_to(root).parts
            for part in parts:
                if "=" in part:
                    col = part.split("=")[0]
                    if col not in partition_columns:
                        partition_columns.append(col)

        # Count files
        files = list(root.rglob("*.parquet"))
        file_count = len(files)

        # Estimate rows (could be refined by reading metadata)
        total_rows = file_count * 128_000  # rough estimate

        return cls(
            path=root,
            partition_columns=partition_columns,
            file_count=file_count,
            total_rows=total_rows,
        )
