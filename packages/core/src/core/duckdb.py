"""DuckDB bounded-memory connection helper.

Creates a DuckDB connection with a hard memory limit (default 6 GB) suitable
for Apple Silicon (16 GB RAM) and bounded cloud environments. Uses context
manager semantics for safe resource cleanup.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Self

import duckdb

if TYPE_CHECKING:
    import types
    from collections.abc import Generator

if TYPE_CHECKING:
    import types

__all__ = ["DuckDBConnection", "bounded_memory_duckdb"]

DEFAULT_MEMORY_LIMIT: str = "6GB"


class DuckDBConnection:
    """Wrapper around a DuckDB in-memory connection with a bounded memory limit."""

    def __init__(
        self,
        *,
        memory_limit: str = DEFAULT_MEMORY_LIMIT,
        read_only: bool = False,
    ) -> None:
        """Initialize the connection wrapper.

        Parameters
        ----------
        memory_limit:
            DuckDB memory limit string (e.g., "6GB").
        read_only:
            Open the in-memory database in read-only mode.

        """
        self._memory_limit = memory_limit
        self._read_only = read_only
        self._connection: duckdb.DuckDBPyConnection | None = None

    @property
    def memory_limit(self) -> str:
        """Return the configured memory limit string."""
        return self._memory_limit

    @property
    def connection(self) -> duckdb.DuckDBPyConnection:
        """Return the underlying DuckDB connection, opening it if needed."""
        if self._connection is None:
            self._connection = duckdb.connect(database=":memory:", read_only=self._read_only)
            self._connection.execute(f"SET memory_limit='{self._memory_limit}'")
        return self._connection

    def execute(
        self,
        sql: str,
        parameters: dict[str, object] | list[object] | None = None,
    ) -> duckdb.DuckDBPyConnection:
        """Execute a SQL statement and return the result relation.

        Parameters
        ----------
        sql:
            SQL statement to execute.
        parameters:
            Optional parameters for the SQL statement.

        Returns
        -------
        duckdb.DuckDBPyConnection
            The connection for the executed statement.

        """
        return self.connection.execute(sql, parameters or [])

    def close(self) -> None:
        """Close the underlying DuckDB connection if open."""
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> Self:
        """Enter the context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: types.TracebackType | None,
    ) -> None:
        """Exit the context manager, closing the connection."""
        self.close()

    def __del__(self) -> None:
        """Ensure the connection is closed if still open."""
        with contextlib.suppress(Exception):
            self.close()


@contextlib.contextmanager
def bounded_memory_duckdb(
    *,
    memory_limit: str = DEFAULT_MEMORY_LIMIT,
    read_only: bool = False,
) -> Generator[DuckDBConnection, None, None]:
    """Context manager yielding a bounded-memory DuckDB connection.

    Parameters
    ----------
    memory_limit:
        DuckDB memory limit string (e.g., "6GB").
    read_only:
        Open the in-memory database in read-only mode.

    Yields
    ------
    DuckDBConnection
        Configured DuckDB connection wrapper.

    Examples
    --------
    >>> with bounded_memory_duckdb(memory_limit="6GB") as db:
    ...     db.execute("CREATE TABLE t AS SELECT 1 AS a")
    ...     print(db.execute("SELECT * FROM t").fetchall())

    """
    conn = DuckDBConnection(memory_limit=memory_limit, read_only=read_only)
    try:
        yield conn
    finally:
        conn.close()
