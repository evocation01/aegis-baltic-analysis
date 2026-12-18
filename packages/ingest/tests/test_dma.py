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
