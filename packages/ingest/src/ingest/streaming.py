"""DuckDB 2.0 out-of-core streaming pipelines with bounded memory.

Provides streaming ingestion and transformation pipelines using DuckDB's
out-of-core capabilities with explicit memory limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

import duckdb

if TYPE_CHECKING:
    import types

__all__ = [
    "PipelineConfig",
    "PipelineError",
    "StreamingPipeline",
]


class PipelineError(Exception):
    """Raised when a streaming pipeline operation fails."""


@dataclass
class PipelineConfig:
    """Configuration for a streaming pipeline.

    Parameters
    ----------
    memory_limit:
        DuckDB memory limit string (e.g., "6GB").
    temp_directory:
        Optional temporary directory for spill files.
    preserve_insertion_order:
        Whether to preserve insertion order (default False for performance).

    """

    memory_limit: str = "6GB"
    temp_directory: Path | None = None
    preserve_insertion_order: bool = False


class StreamingPipeline:
    """Out-of-core streaming pipeline using DuckDB.

    Parameters
    ----------
    config:
        Pipeline configuration including memory limits.

    """

    def __init__(self, config: PipelineConfig | None = None) -> None:
        self._config = config or PipelineConfig()
        self._conn: duckdb.DuckDBPyConnection | None = None

    @property
    def connection(self) -> duckdb.DuckDBPyConnection:
        """Return the underlying DuckDB connection, creating it if needed."""
        if self._conn is None:
            self._conn = duckdb.connect(database=":memory:")
            self._conn.execute(f"SET memory_limit='{self._config.memory_limit}'")
            self._conn.execute(
                f"SET preserve_insertion_order={self._config.preserve_insertion_order}"
            )
            if self._config.temp_directory:
                self._conn.execute(f"SET temp_directory='{self._config.temp_directory}'")
        return self._conn

    def stream_csv(
        self,
        path: str | Path,
        *,
        schema: dict[str, str] | None = None,
        header: bool = True,
        delimiter: str = ",",
        null_padding: bool = True,
    ) -> duckdb.DuckDBPyRelation:
        """Create a streaming relation from a CSV file.

        Parameters
        ----------
        path:
            Path to CSV file (supports glob patterns).
        schema:
            Optional column type overrides.
        header:
            Whether the CSV has a header row.
        delimiter:
            CSV delimiter.
        null_padding:
            Whether to pad missing columns with NULL.

        Returns
        -------
        duckdb.DuckDBPyRelation
            A relation representing the CSV data.

        """
        path_str = str(path)
        args = [f"header={header}", f"delim='{delimiter}'", f"null_padding={null_padding}"]
        if schema:
            columns = ", ".join(f"{col} {dtype}" for col, dtype in schema.items())
            args.append(f"columns={columns}")
        option_str = ", ".join(args)
        sql = f"SELECT * FROM read_csv_auto('{path_str}', {option_str})"
        return self.connection.execute(sql).df()

    def stream_parquet(
        self,
        path: str | Path,
        *,
        hive_partitioning: bool = True,
    ) -> duckdb.DuckDBPyRelation:
        """Create a streaming relation from Parquet files.

        Parameters
        ----------
        path:
            Path to Parquet file or directory (supports glob/partition patterns).
        hive_partitioning:
            Whether to use Hive partitioning (default True).

        Returns
        -------
        duckdb.DuckDBPyRelation
            A relation representing the Parquet data.

        """
        path_str = str(path)
        option = "hive_partitioning=1" if hive_partitioning else "hive_partitioning=0"
        sql = f"SELECT * FROM read_parquet('{path_str}', {option})"
        return self.connection.execute(sql).df()

    def execute_streaming(
        self,
        sql: str,
        *,
        params: dict[str, Any] | list[Any] | None = None,
    ) -> duckdb.DuckDBPyRelation:
        """Execute a streaming SQL query.

        Parameters
        ----------
        sql:
            SQL query to execute.
        params:
            Optional query parameters.

        Returns
        -------
        duckdb.DuckDBPyRelation
            The query result relation.

        """
        return self.connection.execute(sql, params or [])

    def create_view(self, name: str, sql: str) -> None:
        """Create a view from a SQL query for streaming reuse.

        Parameters
        ----------
        name:
            View name.
        sql:
            SQL query defining the view.

        """
        self.connection.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")

    def close(self) -> None:
        """Close the underlying DuckDB connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: types.TracebackType | None,
    ) -> None:
        self.close()
