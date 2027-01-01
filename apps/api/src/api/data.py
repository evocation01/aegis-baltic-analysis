"""Access to the generated static data bundle for API routers."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb

__all__ = ["data_dir", "load_sar_chips", "query_json", "query_parquet"]


def data_dir() -> Path:
    """Locate the generated web data bundle directory.

    Checks ``AEGIS_DATA_DIR`` first, then walks up from the working directory
    looking for ``apps/web/public/data``.
    """
    env = os.environ.get("AEGIS_DATA_DIR")
    if env:
        candidate = Path(env)
        if candidate.is_dir():
            return candidate
    cwd = Path.cwd()
    for parent in (cwd, *cwd.parents):
        candidate = parent / "apps" / "web" / "public" / "data"
        if candidate.is_dir():
            return candidate
    msg = "Data bundle directory not found; set AEGIS_DATA_DIR"
    raise FileNotFoundError(msg)


@lru_cache(maxsize=1)
def _connection() -> duckdb.DuckDBPyConnection:
    return duckdb.connect()


def query_parquet(name: str, sql: str) -> list[dict[str, Any]]:
    """Run a SQL query replacing ``{source}`` with the parquet file path."""
    path = (data_dir() / f"{name}.parquet").as_posix().replace("'", "''")
    query = sql.replace("{source}", f"read_parquet('{path}')")
    result = _connection().execute(query)
    columns = [d[0] for d in result.description] if result.description else []
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def query_json(name: str, sql: str) -> list[dict[str, Any]]:
    """Run a SQL query replacing ``{source}`` with the JSON file path."""
    path = (data_dir() / name).as_posix().replace("'", "''")
    query = sql.replace("{source}", f"read_json_auto('{path}')")
    result = _connection().execute(query)
    columns = [d[0] for d in result.description] if result.description else []
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def load_sar_chips() -> list[dict[str, Any]]:
    """Load every SAR chip metadata file from the bundle."""
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((data_dir() / "sar_chips").glob("*.json"))
    ]
