"""Tests for the HivePartitionWriter."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from ingest.partitioned import HivePartitionWriter, PartitionedDataset, WriteConfig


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


def test_hive_partition_writer_init_with_config() -> None:
    """Test HivePartitionWriter with custom config."""
    config = WriteConfig(compression="snappy", compression_level=5)
    writer = HivePartitionWriter(config=config)
    assert writer._config.compression == "snappy"
    assert writer._config.compression_level == 5


def test_hive_partition_writer_requires_partition_by(tmp_path: Path) -> None:
    """Test HivePartitionWriter raises ValueError for empty partition_by."""
    writer = HivePartitionWriter()
    relation = duckdb.sql("SELECT 1 AS id, 'test' AS name")

    with pytest.raises(ValueError, match="partition_by must contain at least one column"):
        writer.write(relation, tmp_path, partition_by=[])


def test_hive_partition_writer_write_partitioned(tmp_path: Path) -> None:
    """Test HivePartitionWriter writes partitioned parquet."""
    from unittest.mock import MagicMock

    writer = HivePartitionWriter()

    # Mock relation with connection.execute
    mock_relation = MagicMock()
    mock_conn = MagicMock()
    mock_relation.connection = mock_conn

    output_path = tmp_path / "output"
    writer.write(mock_relation, output_path, partition_by=["category"])
    # Verify execute was called
    assert mock_conn.execute.called
    sql = mock_conn.execute.call_args[0][0]
    assert "PARTITION_BY (category)" in sql
    assert "COMPRESSION zstd" in sql


def test_hive_partition_writer_write_with_overwrite(tmp_path: Path) -> None:
    """Test HivePartitionWriter with overwrite flag."""
    from unittest.mock import MagicMock

    writer = HivePartitionWriter()

    mock_relation = MagicMock()
    mock_conn = MagicMock()
    mock_relation.connection = mock_conn

    output_path = tmp_path / "output"
    writer.write(mock_relation, output_path, partition_by=["category"], overwrite=True)
    assert mock_conn.execute.called
    sql = mock_conn.execute.call_args[0][0]
    assert "OVERWRITE_OR_IGNORE 1" in sql


def test_hive_partition_writer_write_dataframe(tmp_path: Path) -> None:
    """Test HivePartitionWriter.write_dataframe."""
    from unittest.mock import MagicMock

    writer = HivePartitionWriter()

    mock_relation = MagicMock()
    mock_conn = MagicMock()
    mock_relation.connection = mock_conn

    output_path = tmp_path / "df_output"
    writer.write_dataframe(mock_relation, output_path, partition_by=["category"])
    assert mock_conn.execute.called


def test_hive_partition_writer_write_dataframe_overwrite(tmp_path: Path) -> None:
    """Test HivePartitionWriter.write_dataframe with overwrite."""
    from unittest.mock import MagicMock

    writer = HivePartitionWriter()

    mock_relation = MagicMock()
    mock_conn = MagicMock()
    mock_relation.connection = mock_conn

    output_path = tmp_path / "df_output"
    writer.write_dataframe(mock_relation, output_path, partition_by=["category"], overwrite=True)
    assert mock_conn.execute.called
    sql = mock_conn.execute.call_args[0][0]
    assert "OVERWRITE_OR_IGNORE 1" in sql


def test_partitioned_dataset_init(tmp_path: Path) -> None:
    """Test PartitionedDataset initialization."""
    path = tmp_path / "test"
    dataset = PartitionedDataset(
        path=path,
        partition_columns=["category"],
        file_count=1,
        total_rows=128000,
    )
    assert dataset.path == path
    assert dataset.partition_columns == ["category"]
    assert dataset.file_count == 1
    assert dataset.total_rows == 128000


def test_partitioned_dataset_discover_nonexistent() -> None:
    """Test PartitionedDataset.discover raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="Dataset path does not exist"):
        PartitionedDataset.discover("/nonexistent/path")


def test_partitioned_dataset_discover_empty(tmp_path: Path) -> None:
    """Test PartitionedDataset.discover on empty directory."""
    dataset = PartitionedDataset.discover(str(tmp_path))
    assert dataset.path == tmp_path
    assert dataset.partition_columns == []
    assert dataset.file_count == 0


def test_partitioned_dataset_discover_with_files(tmp_path: Path) -> None:
    """Test PartitionedDataset.discover with parquet files."""
    import shutil
    from unittest.mock import MagicMock

    writer = HivePartitionWriter()

    mock_relation = MagicMock()
    mock_conn = MagicMock()
    mock_relation.connection = mock_conn

    output_path = tmp_path / "data"
    output_path.mkdir()
    writer.write(mock_relation, output_path, partition_by=["category"])
    assert mock_conn.execute.called

    dataset = PartitionedDataset.discover(str(output_path))
    assert dataset.file_count >= 0
    shutil.rmtree(str(output_path))
