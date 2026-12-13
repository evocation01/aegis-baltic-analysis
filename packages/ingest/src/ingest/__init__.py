"""Data ingestion package for the Aegis Baltic Analysis monorepo.

Provides rate-limited async HTTP clients, DuckDB out-of-core streaming
pipelines, and Hive-partitioned Parquet writers.
"""

from .client import IngestClient, IngestClientError, RateLimiter
from .partitioned import HivePartitionWriter, PartitionedDataset, WriteConfig
from .streaming import PipelineConfig, StreamingPipeline

__all__ = [
    "HivePartitionWriter",
    "IngestClient",
    "IngestClientError",
    "PartitionedDataset",
    "PipelineConfig",
    "RateLimiter",
    "StreamingPipeline",
    "WriteConfig",
]
