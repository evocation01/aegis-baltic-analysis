"""Bounded-memory DMA historical AIS ingestion.

Streams multi-gigabyte historical Danish Maritime Authority (DMA)
AIS archives into unified Hive-partitioned Parquet datasets under a
strict memory ceiling, auto-detecting all three historical DMA CSV
dialects.
"""

from __future__ import annotations

import tempfile
import zipfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import duckdb
import pandas as pd
from core.duckdb import bounded_memory_duckdb
from core.schemas import AISPingSchema, BalticBounds

from ingest.partitioned import WriteConfig

if TYPE_CHECKING:
    from pandas import DataFrame

__all__ = [
    "AISIngestResult",
    "DMADialect",
    "DMADialectError",
    "DMAIngester",
    "build_validation_dataframe",
    "detect_dialect",
]


class DMADialect(str, Enum):
    """Supported DMA CSV dialects."""

    MODERN_26 = "modern_26_comma"
    LEGACY_22 = "legacy_22_comma"
    SEMICOLON_22 = "unlabeled_22_semicolon"


class DMADialectError(Exception):
    """Raised when a DMA file dialect cannot be determined."""

    def __init__(self, message: str, path: Path | None = None) -> None:
        super().__init__(message)
        self.path = path


@dataclass(frozen=True)
class AISIngestResult:
    """Result of ingesting a single DMA CSV file."""

    source: Path
    dialect: DMADialect
    rows_read: int
    rows_dropped_invalid_mmsi: int
    rows_dropped_duplicate: int
    rows_dropped_out_of_bounds: int
    rows_written: int
    kinematic_spoof_count: int
    output: Path


AIS_COLUMNS = [
    "timestamp_utc",
    "mmsi",
    "imo",
    "lat",
    "lon",
    "sog",
    "cog",
    "heading",
    "nav_status",
    "ship_type",
    "is_kinematic_spoof",
]

SEMI_COLUMNS = [
    "c00",
    "c01",
    "c02",
    "c03",
    "c04",
    "c05",
    "c06",
    "c07",
    "c08",
    "c09",
    "c10",
    "c11",
    "c12",
    "c13",
    "c14",
    "c15",
    "c16",
    "c17",
    "c18",
    "c19",
    "c20",
    "c21",
]

NAV_STATUS_SENTINELS = {"", "Unknown value", "Unknown"}
SHIP_TYPE_SENTINELS = {"", "Unknown", "Undefined"}
IMO_SENTINELS = {"", "Unknown", "Unknown value"}


_EMPTY_FILE_MSG = "Empty file"
_UNKNOWN_DIALECT_PREFIX = "Unknown dialect for "


def _q(path: Path | str) -> str:
    """Quote a path for safe SQL embedding."""
    return "'" + str(path).replace("'", "''") + "'"


def _set_duckdb_session(con: duckdb.DuckDBPyConnection, temp_dir: Path | None) -> None:
    con.execute("SET preserve_insertion_order=false")
    if temp_dir:
        con.execute(f"SET temp_directory={_q(temp_dir)}")


def detect_dialect(path: Path) -> DMADialect:
    """Heuristically determine the DMA CSV dialect from the first line."""
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        first = f.readline()
    if not first:
        raise DMADialectError(_EMPTY_FILE_MSG, path)
    first = first.strip()
    if first.startswith("# Timestamp"):
        n_cols = first.count(",") + 1
        if n_cols >= 26:
            return DMADialect.MODERN_26
        return DMADialect.LEGACY_22
    if ";" in first:
        return DMADialect.SEMICOLON_22
    msg = f"{_UNKNOWN_DIALECT_PREFIX}{path}: first line={first[:80]!r}"
    raise DMADialectError(msg)


def _create_parsed_view(
    con: duckdb.DuckDBPyConnection, csv_path: Path, dialect: DMADialect
) -> None:
    """Create the ais_parsed view from the CSV file according to dialect."""
    if dialect in (DMADialect.MODERN_26, DMADialect.LEGACY_22):
        sql = f"""
        CREATE OR REPLACE VIEW ais_parsed AS
        SELECT
            COALESCE(
                try_strptime("# Timestamp", '%d/%m/%Y %H:%M:%S'),
                try_strptime("# Timestamp", '%d-%m-%Y %H:%M:%S'),
                try_strptime("# Timestamp", '%Y-%m-%d %H:%M:%S')
            ) AS timestamp_utc,
            TRY_CAST(MMSI AS BIGINT) AS mmsi,
            CASE
                WHEN TRIM(IMO) IN ('', 'Unknown', 'Unknown value') THEN NULL
                WHEN TRY_CAST(IMO AS BIGINT) < 1000000 THEN NULL
                WHEN TRY_CAST(IMO AS BIGINT) > 9999999 THEN NULL
                ELSE TRY_CAST(IMO AS BIGINT)
            END AS imo,
            TRY_CAST(Latitude AS DOUBLE) AS lat,
            TRY_CAST(Longitude AS DOUBLE) AS lon,
            CASE
                WHEN TRY_CAST(SOG AS DOUBLE) = 102.3 THEN NULL
                ELSE TRY_CAST(SOG AS DOUBLE)
            END AS sog,
            CASE
                WHEN TRY_CAST(COG AS DOUBLE) = 360.0 THEN NULL
                ELSE TRY_CAST(COG AS DOUBLE)
            END AS cog,
            CASE
                WHEN TRY_CAST(Heading AS DOUBLE) = 511.0 THEN NULL
                WHEN TRY_CAST(Heading AS DOUBLE) > 360.0 THEN NULL
                ELSE TRY_CAST(Heading AS DOUBLE)
            END AS heading,
            CASE
                WHEN TRIM("Navigational status") IN ('', 'Unknown value') THEN NULL
                ELSE "Navigational status"
            END AS nav_status,
            CASE
                WHEN TRIM("Ship type") IN ('', 'Unknown', 'Undefined') THEN NULL
                ELSE "Ship type"
            END AS ship_type
        FROM read_csv({_q(csv_path)}, header=true, delim=',', all_varchar=true, null_padding=true)
        """
    else:  # SEMICOLON_22
        col_defs = ", ".join(f"{name} VARCHAR" for name in SEMI_COLUMNS)
        sql = f"""
        CREATE OR REPLACE VIEW ais_parsed AS
        SELECT
            COALESCE(
                try_strptime(c00, '%d/%m/%Y %H:%M:%S'),
                try_strptime(c00, '%d-%m-%Y %H:%M:%S'),
                try_strptime(c00, '%Y-%m-%d %H:%M:%S')
            ) AS timestamp_utc,
            TRY_CAST(c02 AS BIGINT) AS mmsi,
            CASE
                WHEN TRIM(c10) IN ('', 'Unknown', 'Unknown value') THEN NULL
                WHEN TRY_CAST(c10 AS BIGINT) < 1000000 THEN NULL
                WHEN TRY_CAST(c10 AS BIGINT) > 9999999 THEN NULL
                ELSE TRY_CAST(c10 AS BIGINT)
            END AS imo,
            TRY_CAST(replace(c03, ',', '.') AS DOUBLE) AS lat,
            TRY_CAST(replace(c04, ',', '.') AS DOUBLE) AS lon,
            CASE
                WHEN TRY_CAST(replace(c07, ',', '.') AS DOUBLE) = 102.3 THEN NULL
                ELSE TRY_CAST(replace(c07, ',', '.') AS DOUBLE)
            END AS sog,
            CASE
                WHEN TRY_CAST(replace(c08, ',', '.') AS DOUBLE) = 360.0 THEN NULL
                ELSE TRY_CAST(replace(c08, ',', '.') AS DOUBLE)
            END AS cog,
            CASE
                WHEN TRIM(c09) IN ('', '511') THEN NULL
                WHEN TRY_CAST(replace(c09, ',', '.') AS DOUBLE) > 360.0 THEN NULL
                ELSE TRY_CAST(replace(c09, ',', '.') AS DOUBLE)
            END AS heading,
            CASE
                WHEN TRIM(c05) IN ('', 'Unknown value') THEN NULL
                ELSE c05
            END AS nav_status,
            CASE
                WHEN TRIM(c13) IN ('', 'Unknown', 'Undefined') THEN NULL
                ELSE c13
            END AS ship_type
        FROM read_csv(
            {_q(csv_path)},
            header=false,
            delim=';',
            all_varchar=true,
            null_padding=true,
            columns={{{col_defs}}}
        )
        """
    con.execute(sql)


def _create_cleaning_views(con: duckdb.DuckDBPyConnection, bounds: BalticBounds) -> None:
    """Create the cleaning pipeline views: valid -> deduped -> bounded -> final."""
    lat_min, lat_max = bounds.lat_min, bounds.lat_max
    lon_min, lon_max = bounds.lon_min, bounds.lon_max

    # Step 1: valid mmsi + parseable timestamp
    con.execute("""
        CREATE OR REPLACE VIEW ais_valid AS
        SELECT * FROM ais_parsed
        WHERE mmsi IS NOT NULL
          AND mmsi != 0
          AND length(CAST(mmsi AS VARCHAR)) = 9
          AND timestamp_utc IS NOT NULL
    """)

    # Step 2: dedup on (timestamp_utc, mmsi)
    con.execute("""
        CREATE OR REPLACE VIEW ais_deduped AS
        SELECT DISTINCT ON (timestamp_utc, mmsi) * FROM ais_valid
    """)

    # Step 3: bbox clip
    con.execute(f"""
        CREATE OR REPLACE VIEW ais_bounded AS
        SELECT * FROM ais_deduped
        WHERE lat BETWEEN {lat_min} AND {lat_max}
          AND lon BETWEEN {lon_min} AND {lon_max}
    """)

    # Step 4: haversine implied speed + kinematic spoof flag
    con.execute(f"""
        CREATE OR REPLACE VIEW ais_final AS
        WITH ordered AS (
            SELECT
                *,
                LAG(lat) OVER w AS prev_lat,
                LAG(lon) OVER w AS prev_lon,
                LAG(timestamp_utc) OVER w AS prev_ts
            FROM ais_bounded
            WINDOW w AS (PARTITION BY mmsi ORDER BY timestamp_utc)
        )
        SELECT
            timestamp_utc, mmsi, imo, lat, lon, sog, cog, heading,
            nav_status, ship_type,
            COALESCE(
                CASE
                    WHEN prev_ts IS NULL THEN FALSE
                    WHEN epoch(timestamp_utc) - epoch(prev_ts) <= 0 THEN FALSE
                    ELSE (
                        2 * 6371.0088 * asin(sqrt(
                            power(sin(radians(lat - prev_lat) / 2), 2) +
                            cos(radians(prev_lat)) * cos(radians(lat)) *
                            power(sin(radians(lon - prev_lon) / 2), 2)
                        ))
                    ) / (epoch(timestamp_utc) - epoch(prev_ts)) * 3600.0 / 1.852
                    > {40.0}
                END,
                FALSE
            ) AS is_kinematic_spoof
        FROM ordered
    """)


def _compute_stats(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Compute drop statistics in a single round-trip over the cleaning views."""
    row = con.execute("""
        SELECT
            (SELECT count(*) FROM ais_parsed) AS rows_read,
            (SELECT count(*) FROM ais_valid) AS rows_valid,
            (SELECT count(*) FROM ais_deduped) AS rows_deduped,
            (SELECT count(*) FROM ais_bounded) AS rows_bounded
    """).fetchone()
    rows_read, rows_valid, rows_deduped, rows_bounded = cast("tuple[int, int, int, int]", row)
    return {
        "rows_read": rows_read,
        "rows_dropped_invalid_mmsi": rows_read - rows_valid,
        "rows_dropped_duplicate": rows_valid - rows_deduped,
        "rows_dropped_out_of_bounds": rows_deduped - rows_bounded,
        "rows_bounded": rows_bounded,
    }


def build_validation_dataframe(rows: list[tuple[Any, ...]], columns: list[str]) -> DataFrame:
    """Build a validated pandas DataFrame from DuckDB result tuples."""
    df = pd.DataFrame(rows, columns=columns)
    if "imo" in df.columns:
        df["imo"] = df["imo"].astype("Int64")
    return df


def _validate_streaming(con: duckdb.DuckDBPyConnection, batch_rows: int) -> tuple[int, int]:
    """Stream-validate ais_final via Pandera, return (spoof_count, rows_written)."""
    cursor = con.execute(f"SELECT {', '.join(AIS_COLUMNS)} FROM ais_final")
    spoof_count = 0
    rows_written = 0
    while True:
        batch = cursor.fetchmany(batch_rows)
        if not batch:
            break
        df = build_validation_dataframe(batch, AIS_COLUMNS)
        AISPingSchema.validate(df, lazy=True)
        rows_written += len(batch)
        spoof_count += int(df["is_kinematic_spoof"].sum())
    return spoof_count, rows_written


def _write_parquet(
    con: duckdb.DuckDBPyConnection,
    output_dir: Path,
    write_config: WriteConfig,
) -> None:
    """Write ais_final to Hive-partitioned Parquet with year/month/day partitions."""
    partition_cols = "year, month, day"
    sql = f"""
    COPY (
        SELECT *,
            CAST(EXTRACT(year FROM timestamp_utc) AS INTEGER) AS year,
            CAST(EXTRACT(month FROM timestamp_utc) AS INTEGER) AS month,
            CAST(EXTRACT(day FROM timestamp_utc) AS INTEGER) AS day
        FROM ais_final
    ) TO {_q(output_dir)} (
        FORMAT PARQUET,
        PARTITION_BY ({partition_cols}),
        OVERWRITE_OR_IGNORE 1,
        COMPRESSION {write_config.compression},
        COMPRESSION_LEVEL {write_config.compression_level},
        ROW_GROUP_SIZE {write_config.row_group_size},
        FILENAME_PATTERN 'part'
    )
    """
    con.execute(sql)


_SUSPICIOUS_PATH_PREFIX = "Suspicious path in archive: "


class DMAIngester:
    """Bounded-memory ingester for DMA historical AIS archives."""

    def __init__(
        self,
        *,
        memory_limit: str = "6GB",
        bounds: BalticBounds | None = None,
        spoof_speed_knots: float = 40.0,
        validation_batch_rows: int = 250_000,
        temp_directory: Path | None = None,
        write_config: WriteConfig | None = None,
    ) -> None:
        self._memory_limit = memory_limit
        self._bounds = bounds or BalticBounds()
        self._spoof_speed_knots = spoof_speed_knots
        self._validation_batch_rows = validation_batch_rows
        self._temp_directory = temp_directory
        self._write_config = write_config or WriteConfig()

    def ingest_csv(self, csv_path: Path, output_dir: Path) -> AISIngestResult:
        """Ingest a single DMA CSV file into the partitioned dataset."""
        dialect = detect_dialect(csv_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        with bounded_memory_duckdb(memory_limit=self._memory_limit) as db:
            con = db.connection
            _set_duckdb_session(con, self._temp_directory)

            _create_parsed_view(con, csv_path, dialect)
            _create_cleaning_views(con, self._bounds)
            stats = _compute_stats(con)
            spoof_count, rows_written = _validate_streaming(con, self._validation_batch_rows)
            _write_parquet(con, output_dir, self._write_config)

        return AISIngestResult(
            source=csv_path,
            dialect=dialect,
            rows_read=stats["rows_read"],
            rows_dropped_invalid_mmsi=stats["rows_dropped_invalid_mmsi"],
            rows_dropped_duplicate=stats["rows_dropped_duplicate"],
            rows_dropped_out_of_bounds=stats["rows_dropped_out_of_bounds"],
            rows_written=rows_written,
            kinematic_spoof_count=spoof_count,
            output=output_dir,
        )

    def ingest_zip(self, zip_path: Path, output_dir: Path) -> list[AISIngestResult]:
        """Extract a DMA zip archive and ingest all CSV files within."""
        with tempfile.TemporaryDirectory(prefix="aegis_dma_") as tmp:
            tmp_path = Path(tmp)
            with zipfile.ZipFile(zip_path) as zf:
                for member in zf.namelist():
                    if ".." in member or member.startswith("/"):
                        msg = f"{_SUSPICIOUS_PATH_PREFIX}{member}"
                        raise zipfile.BadZipFile(msg)
                zf.extractall(tmp_path)

            csv_files = sorted(tmp_path.rglob("*.csv"))
            return [self.ingest_csv(csv, output_dir) for csv in csv_files]

    def ingest_all(
        self, source_dir: Path, output_dir: Path, pattern: str = "*"
    ) -> list[AISIngestResult]:
        """Ingest all .zip and .csv files in a directory (sorted)."""
        files = sorted(source_dir.glob(pattern))
        results = []
        for f in files:
            if f.suffix.lower() == ".zip":
                results.extend(self.ingest_zip(f, output_dir))
            elif f.suffix.lower() == ".csv":
                results.append(self.ingest_csv(f, output_dir))
        return results
