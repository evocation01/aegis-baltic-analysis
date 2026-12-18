"""Data ingestion package for the Aegis Baltic Analysis monorepo.

Provides rate-limited async HTTP clients, DuckDB out-of-core streaming
pipelines, Hive-partitioned Parquet writers, DMA AIS historical
ingestion, and Digitraffic live AIS clients.
"""

from .client import IngestClient, IngestClientError, RateLimiter
from .digitraffic import DigitrafficClient, DigitrafficError, VesselMetadata
from .dma import AISIngestResult, DMADialect, DMADialectError, DMAIngester
from .partitioned import HivePartitionWriter, PartitionedDataset, WriteConfig
from .streaming import PipelineConfig, StreamingPipeline

__all__ = [
    "AISIngestResult",
    "DMADialect",
    "DMADialectError",
    "DMAIngester",
    "DigitrafficClient",
    "DigitrafficError",
    "HivePartitionWriter",
    "IngestClient",
    "IngestClientError",
    "PartitionedDataset",
    "PipelineConfig",
    "RateLimiter",
    "StreamingPipeline",
    "VesselMetadata",
    "WriteConfig",
]
