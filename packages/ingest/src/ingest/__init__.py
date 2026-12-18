"""Data ingestion package for the Aegis Baltic Analysis monorepo.

Provides rate-limited async HTTP clients, DuckDB out-of-core streaming
pipelines, Hive-partitioned Parquet writers, DMA AIS historical
ingestion, Digitraffic live AIS clients, OpenSanctions maritime
providers, GLEIF LEI client with corporate traversal, EMODnet
submarine infrastructure corridor buffering, and CDSE Sentinel-1
GRD product fetching with quota enforcement.
"""

from .cdse_sar import (
    CDSEConfig,
    CDSEError,
    ProductMetadata,
    QuotaConfig,
    QuotaExceededError,
    QuotaLedger,
    Sentinel1GRDFetcher,
    product_from_odata,
)
from .client import IngestClient, IngestClientError, RateLimiter
from .digitraffic import DigitrafficClient, DigitrafficError, VesselMetadata
from .dma import AISIngestResult, DMADialect, DMADialectError, DMAIngester
from .emodnet import (
    BUFFER_METERS,
    CHOKEPOINTS,
    CRS_METRIC,
    CRS_WGS84,
    DEFAULT_OUTPUT,
    EMODNET_DATA_DIR,
    NMI_PER_METER,
    CorridorRecord,
    EMODnetError,
    InfrastructureAsset,
    buffer_infrastructure,
    build_corridor_records,
    load_emodnet_features,
    project_to_metric,
    reproject_to_wgs84,
    write_infrastructure_parquet,
)
from .gleif import (
    BASE_URL,
    GLEIFClient,
    GLEIFError,
    LEIRecord,
    LEIRelation,
    ValidationResult,
    lei_record_from_api,
    relation_from_api,
    validate_lei_record,
)
from .partitioned import HivePartitionWriter, PartitionedDataset, WriteConfig
from .sanctions import (
    OpenSanctionsMaritimeLoader,
    extract_company_names,
    is_flag_volatile,
    sanitize_entity,
)
from .streaming import PipelineConfig, StreamingPipeline

__all__ = [
    "BASE_URL",
    "BUFFER_METERS",
    "CHOKEPOINTS",
    "CRS_METRIC",
    "CRS_WGS84",
    "DEFAULT_OUTPUT",
    "EMODNET_DATA_DIR",
    "NMI_PER_METER",
    "AISIngestResult",
    "CDSEConfig",
    "CDSEError",
    "CorridorRecord",
    "DMADialect",
    "DMADialectError",
    "DMAIngester",
    "DigitrafficClient",
    "DigitrafficError",
    "EMODnetError",
    "GLEIFClient",
    "GLEIFError",
    "HivePartitionWriter",
    "InfrastructureAsset",
    "IngestClient",
    "IngestClientError",
    "LEIRecord",
    "LEIRelation",
    "OpenSanctionsMaritimeLoader",
    "PartitionedDataset",
    "PipelineConfig",
    "ProductMetadata",
    "QuotaConfig",
    "QuotaExceededError",
    "QuotaLedger",
    "RateLimiter",
    "Sentinel1GRDFetcher",
    "StreamingPipeline",
    "ValidationResult",
    "VesselMetadata",
    "WriteConfig",
    "buffer_infrastructure",
    "build_corridor_records",
    "extract_company_names",
    "is_flag_volatile",
    "lei_record_from_api",
    "load_emodnet_features",
    "product_from_odata",
    "project_to_metric",
    "relation_from_api",
    "reproject_to_wgs84",
    "sanitize_entity",
    "validate_lei_record",
    "write_infrastructure_parquet",
]
