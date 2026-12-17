"""Tests for the HivePartitionWriter."""

from __future__ import annotations

from pathlib import Path

import pytest
from ingest.partitioned import HivePartitionWriter, WriteConfig


def test_write_config_defaults() -> None:
    """Test WriteConfig default values."""
    config = WriteConfig()
    assert config.compression == "zstd"
    assert config.compression_level == 3
    assert config.row_group_size == 128_000


def test_write_config_custom() -> None:
    """Test WriteConfig with custom values."""
    config = WriteConfig(compression="snappy", compression_level=5, row_group_size=64_000)
    assert config.compression == "snappy"
    assert config.compression_level == 5
    assert config.row_group_size == 64_000


def test_hive_partition_writer_init() -> None:
    """Test HivePartitionWriter initialization."""
    writer = HivePartitionWriter()
    assert writer._config is not None


def test_hive_partition_writer_requires_partition_by(tmp_path: Path) -> None:
    """Test HivePartitionWriter raises ValueError for empty partition_by."""
    import duckdb

    writer = HivePartitionWriter()
    relation = duckdb.sql("SELECT 1 AS id, 'test' AS name")

    with pytest.raises(ValueError, match="partition_by must contain at least one column"):
        writer.write(relation, tmp_path, partition_by=[])
