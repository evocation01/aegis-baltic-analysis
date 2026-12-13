"""Tests for the DuckDB bounded-memory connection helper."""

from __future__ import annotations

from core.duckdb import DEFAULT_MEMORY_LIMIT, DuckDBConnection, bounded_memory_duckdb

__all__ = [
    "test_bounded_memory_duckdb_context_manager",
    "test_close_idempotent",
    "test_default_memory_limit_is_6gb",
    "test_duckdb_connection_context_manager",
    "test_duckdb_connection_execute_and_close",
    "test_memory_limit_property",
]


def test_default_memory_limit_is_6gb() -> None:
    assert DEFAULT_MEMORY_LIMIT == "6GB"


def test_duckdb_connection_execute_and_close() -> None:
    conn = DuckDBConnection(memory_limit="6GB")
    try:
        conn.execute("CREATE TABLE t AS SELECT 42 AS a")
        result = conn.execute("SELECT * FROM t")
        rows = result.fetchall()
        assert rows == [(42,)]
    finally:
        conn.close()


def test_bounded_memory_duckdb_context_manager() -> None:
    with bounded_memory_duckdb(memory_limit="6GB") as db:
        result = db.execute("SELECT 1 AS x")
        rows = result.fetchall()
        assert rows == [(1,)]


def test_memory_limit_property() -> None:
    conn = DuckDBConnection(memory_limit="4GB")
    assert conn.memory_limit == "4GB"
    conn.close()


def test_close_idempotent() -> None:
    conn = DuckDBConnection(memory_limit="6GB")
    conn.close()
    conn.close()  # should not raise


def test_duckdb_connection_context_manager() -> None:
    # Use DuckDBConnection directly as context manager to cover __enter__/__exit__ (lines 93, 102)
    with DuckDBConnection(memory_limit="6GB") as conn:
        result = conn.execute("SELECT 1 AS x")
        rows = result.fetchall()
        assert rows == [(1,)]
    # Connection should be closed automatically on exit
