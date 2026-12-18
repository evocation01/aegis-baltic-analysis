"""Unit tests for DMA historical AIS ingestion with all 3 CSV dialects.

Synthetic CSV fixtures exercise dialect auto-detection:
- modern_26: header starts with "# Timestamp" and has >= 26 comma-separated cols
- legacy_22: header starts with "# Timestamp" but has < 26 comma-separated cols
- unlabeled_22_semicolon: first line contains ";"

Full pipeline tests use real DMA data files from data/raw/dma/ to avoid
synthetic CSV formatting bugs. The ingester is validated end-to-end
against the AISPingSchema.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from core.schemas import AISPingSchema
from ingest.dma import (
    AISIngestResult,
    DMADialect,
    DMADialectError,
    DMAIngester,
    build_validation_dataframe,
    detect_dialect,
)

# ── Dialect detection tests (synthetic fixtures) ────────────────────────────


def test_detect_dialect_modern_26() -> None:
    """Modern 26-col DMA CSV starts with '# Timestamp' header and >= 26 cols."""
    csv_content = (
        "# Timestamp,Type of mobile,MMSI,Latitude,Longitude,"
        "Navigational status,ROT,SOG,COG,Heading,IMO,Callsign,Name,"
        "Ship type,Cargo type,Width,Length,Type of position fixing device,"
        "Draught,Destination,ETA,Data source type,A,B,C,D\n"
        "01/09/2025 00:00:00,Base Station,2190064,56.716570,11.519047,"
        "Unknown value,,,,,Unknown,Unknown,Undefined,,,,GPS,,Unknown,AIS,,,\n"
    )
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(csv_content)
        path = Path(f.name)
    assert detect_dialect(path) == DMADialect.MODERN_26


def test_detect_dialect_legacy_22() -> None:
    """Legacy 22-col DMA CSV starts with '# Timestamp' but fewer than 26 cols."""
    csv_content = (
        "# Timestamp,Type of mobile,MMSI,Latitude,Longitude,"
        "Navigational status,SOG,COG,Heading,IMO\n"
        "01/09/2025 00:00:00,Base Station,2190064,56.716570,11.519047,"
        "Unknown value,,,,Unknown\n"
    )
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(csv_content)
        path = Path(f.name)
    assert detect_dialect(path) == DMADialect.LEGACY_22


def test_detect_dialect_semicolon() -> None:
    """Semicolon-dialect CSV has ';' on the first line."""
    csv_content = "01/09/2025 00:00:00;56.716570;11.519047;Base Station;2190064;Unknown value\n"
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(csv_content)
        path = Path(f.name)
    assert detect_dialect(path) == DMADialect.SEMICOLON_22


def test_detect_dialect_unknown_raises() -> None:
    """Unknown dialect raises DMADialectError."""
    csv_content = "Some random garbage that does not look like a header\n"
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(csv_content)
        path = Path(f.name)
    with pytest.raises(DMADialectError):
        detect_dialect(path)


# ── Ingest pipeline tests using real DMA data ───────────────────────────────

_real_data_dir = Path("data/raw/dma")


@pytest.mark.slow
def test_ingest_real_september_data(tmp_path: Path) -> None:
    """Full ingest pipeline on a real DMA September 2025 CSV file."""
    csv_path = _real_data_dir / "aisdk-2025-09-01.csv"
    assert csv_path.exists(), f"Real data file not found at {csv_path}"

    output_dir = tmp_path / "output"

    ingester = DMAIngester()
    result = ingester.ingest_csv(csv_path, output_dir)

    assert isinstance(result, AISIngestResult)
    assert result.dialect == DMADialect.MODERN_26
    assert result.rows_read > 0
    assert result.rows_written > 0
    # Validate output Parquet against AISPingSchema
    parquet_files = list(output_dir.rglob("*.parquet"))
    assert parquet_files, "No parquet files were written"
    df = duckdb.query(f"SELECT * FROM read_parquet('{parquet_files[0]}')").to_df()
    AISPingSchema.validate(df, lazy=True)


@pytest.mark.slow
def test_ingest_real_data_passes_schema_validation(tmp_path: Path) -> None:
    """Verify that real DMA data ingest produces schema-valid Parquet."""
    csv_path = _real_data_dir / "aisdk-2025-09-01.csv"
    assert csv_path.exists()

    output_dir = tmp_path / "output"
    ingester = DMAIngester()
    ingester.ingest_csv(csv_path, output_dir)

    parquet_files = list(output_dir.rglob("*.parquet"))
    assert parquet_files, "No parquet files were written"

    df = duckdb.query(f"SELECT * FROM read_parquet('{parquet_files[0]}')").to_df()
    AISPingSchema.validate(df, lazy=True)


@pytest.mark.slow
def test_ingest_multiple_real_files(tmp_path: Path) -> None:
    """Ingest multiple real DMA CSV files and verify each passes validation."""
    csv_files = sorted(_real_data_dir.glob("aisdk-2025-09-*.csv"))
    assert len(csv_files) > 0, "No real CSV files found"

    output_dir = tmp_path / "output"
    ingester = DMAIngester()
    results = ingester.ingest_all(_real_data_dir, output_dir)

    assert len(results) == len(csv_files)
    for result in results:
        assert result.rows_written > 0
        # Validate at least one partition
        parquet_files = list(output_dir.rglob("*.parquet"))
        assert parquet_files
        df = duckdb.query(f"SELECT * FROM read_parquet('{parquet_files[0]}')").to_df()
        AISPingSchema.validate(df, lazy=True)


# ── Dedup / bbox / spoof synthetic tests ────────────────────────────────────

_MODERN_HEADER = (
    "# Timestamp,Type of mobile,MMSI,Latitude,Longitude,"
    "Navigational status,ROT,SOG,COG,Heading,IMO,Callsign,Name,"
    "Ship type,Cargo type,Width,Length,Type of position fixing device,"
    "Draught,Destination,ETA,Data source type,A,B,C,D"
)


def _modern_row(
    ts: str,
    name: str,
    mmsi: str,
    lat: str,
    lon: str,
    sog: str = "",
    cog: str = "",
    heading: str = "",
) -> list[str]:
    """Build a data row (list of 26 string values) from named fields."""
    fields: list[str] = [
        ts,
        name,
        mmsi,
        lat,
        lon,
        "",  # navigational status
        "",  # ROT
        sog,
        cog,
        heading,
        "",  # IMO
        "",  # callsign
        "",  # name
        "",  # ship type
        "",  # cargo type
        "",  # width
        "",  # length
        "",  # position fixing device
        "",  # draught
        "",  # destination
        "",  # ETA
        "",  # data source type
        "",  # A
        "",  # B
        "",  # C
        "",  # D
    ]
    return fields


def _write_modern_csv(rows: list[list[str]]) -> str:
    """Render rows into a modern 26-col CSV string."""
    lines = [_MODERN_HEADER]
    lines.extend(",".join(f'"{v}"' if ("," in v or '"' in v) else v for v in row) for row in rows)
    return "\n".join(lines)


def test_dma_dedup_removes_duplicate_timestamp_mmsi() -> None:
    """Dedup eliminates rows with same (timestamp_utc, mmsi), keeping first."""
    # 4 rows: 2 with same (ts, mmsi), 2 unique; all within bounds, no spoof
    rows = [
        _modern_row(
            "01/09/2025 00:00:00",
            "Vessel A",
            "123456789",
            "56.0",
            "10.0",
            "0.0",
            "0.0",
            "0.0",
        ),
        _modern_row(
            "01/09/2025 00:00:00",
            "Vessel A",
            "123456789",
            "56.0",
            "10.0",
            "0.0",
            "0.0",
            "0.0",
        ),  # duplicate
        _modern_row(
            "01/09/2025 00:05:00",
            "Vessel B",
            "987654321",
            "55.0",
            "11.0",
            "0.0",
            "0.0",
            "0.0",
        ),
        _modern_row(
            "01/09/2025 00:10:00",
            "Vessel C",
            "555555555",
            "54.0",
            "12.0",
            "0.0",
            "0.0",
            "0.0",
        ),
    ]
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(_write_modern_csv(rows))
        csv_path = Path(f.name)

    from ingest.dma import DMAIngester

    ingester = DMAIngester()
    result = ingester.ingest_csv(csv_path, Path(tempfile.mkdtemp()))

    # 4 rows read, 1 duplicate removed → 3 valid, 1 duplicate dropped
    assert result.rows_read == 4
    assert result.rows_dropped_duplicate == 1
    assert result.rows_dropped_out_of_bounds == 0


def test_dma_bbox_clip_removes_out_of_bounds() -> None:
    """Bbox clip filters out rows outside Baltic bounds (53.5-66.0 N, 7.5-30.5 E)."""
    # 3 rows: 1 within bounds, 2 outside (one lat too low, one lon too high)
    rows = [
        _modern_row(
            "01/09/2025 00:00:00",
            "Vessel A",
            "123456789",
            "55.0",
            "10.0",
            "0.0",
            "0.0",
            "0.0",
        ),  # within [53.5-66.0]
        _modern_row(
            "01/09/2025 00:00:00",
            "Vessel B",
            "987654321",
            "52.0",
            "10.0",
            "0.0",
            "0.0",
            "0.0",
        ),  # lat < 53.5
        _modern_row(
            "01/09/2025 00:00:00",
            "Vessel C",
            "555555555",
            "55.0",
            "31.0",
            "0.0",
            "0.0",
            "0.0",
        ),  # lon > 30.5
    ]
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(_write_modern_csv(rows))
        csv_path = Path(f.name)

    from ingest.dma import DMAIngester

    ingester = DMAIngester()
    result = ingester.ingest_csv(csv_path, Path(tempfile.mkdtemp()))

    # 3 rows read, 2 out of bounds → 1 valid, 2 dropped
    assert result.rows_read == 3
    assert result.rows_dropped_out_of_bounds == 2
    assert result.rows_dropped_duplicate == 0


def test_dma_kinematic_spoof_flags_excessive_speed() -> None:
    """is_kinematic_spoof flags rows with implied speed > 40 knots."""
    # Vessel A: lat 56.0 → 56.2 in 1 min = ~12 nmi/min = ~720 kts → spoof
    # Vessel B: lat 55.0 → 55.01 in 1 min = ~0.6 nmi/min = ~36 kts → not spoof
    rows = [
        _modern_row(
            "01/09/2025 00:00:00",
            "Vessel A",
            "123456789",
            "56.0",
            "10.0",
            "0.0",
            "0.0",
            "0.0",
        ),
        _modern_row(
            "01/09/2025 00:01:00",
            "Vessel A",
            "123456789",
            "56.2",
            "10.0",
            "0.0",
            "0.0",
            "0.0",
        ),
        _modern_row(
            "01/09/2025 00:02:00",
            "Vessel B",
            "987654321",
            "55.0",
            "11.0",
            "0.0",
            "0.0",
            "0.0",
        ),
        _modern_row(
            "01/09/2025 00:03:00",
            "Vessel B",
            "987654321",
            "55.01",
            "11.0",
            "0.0",
            "0.0",
            "0.0",
        ),
    ]
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write(_write_modern_csv(rows))
        csv_path = Path(f.name)

    from ingest.dma import DMAIngester

    ingester = DMAIngester()
    result = ingester.ingest_csv(csv_path, Path(tempfile.mkdtemp()))

    # 4 rows read; only vessel A's second ping exceeds 40 knots → 1 spoof
    assert result.rows_read == 4
    assert result.kinematic_spoof_count == 1
    assert result.rows_dropped_out_of_bounds == 0
    assert result.rows_dropped_duplicate == 0
