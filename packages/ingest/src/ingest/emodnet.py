"""EMODnet submarine infrastructure ingestion.

Loads EMODnet submarine telecom cables, power cables, and hydrocarbon pipelines
(Shapefile / GeoJSON via shapely/pyproj), projects raw coordinates to EPSG:3035
(ETRS89-extended / LAEA Europe), builds exact 2-nautical-mile (3,704 m) corridor
buffer polygons, reprojects the outputs back to EPSG:4326, and exports both raw
geometries and buffers to GeoParquet at data/processed/infrastructure/cables.parquet.

CC BY 4.0: source attribution to the EMODnet Human Activities Portal and Cogea Srl
must appear in any downstream consumer of this data.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import geopandas as gpd
import numpy as np
import pyproj
import shapely
from shapely import transform
from shapely.geometry.base import BaseGeometry

__all__ = [
    "BUFFER_METERS",
    "CHOKEPOINTS",
    "CRS_METRIC",
    "CRS_WGS84",
    "DEFAULT_OUTPUT",
    "EMODNET_DATA_DIR",
    "NMI_PER_METER",
    "CorridorRecord",
    "EMODnetError",
    "InfrastructureAsset",
    "buffer_infrastructure",
    "build_corridor_records",
    "load_emodnet_features",
    "project_to_metric",
    "reproject_to_wgs84",
    "write_infrastructure_parquet",
    "build_chokepoint_corridors",
]

NMI_PER_METER = 1.0 / 1852.0
BUFFER_METERS = 3_704.0  # exactly 2 nautical miles

CRS_WGS84 = "EPSG:4326"
CRS_METRIC = "EPSG:3035"

EMODNET_DATA_DIR = Path("data/raw/emodnet")
DEFAULT_OUTPUT = Path("data/processed/infrastructure/cables.parquet")

CHOKEPOINTS: list[tuple[str, float, float]] = [
    ("Bornholm Basin", 15.0, 55.2),
    ("Gotland Deep", 19.0, 56.5),
    ("Gulf of Finland", 25.5, 60.0),
    ("Skagen passage", 10.6, 57.7),
    ("Fehmarn Belt", 11.0, 54.5),
]


class EMODnetError(Exception):
    """Raised when EMODnet ingestion fails."""


@dataclass(frozen=True)
class InfrastructureAsset:
    """A raw EMODnet infrastructure feature in EPSG:4326 coordinates."""

    name: str
    kind: str  # telecom | power | pipeline | other
    source: str
    geometry: BaseGeometry


@dataclass(frozen=True)
class CorridorRecord:
    """A processed EMODnet corridor record: raw geometry plus 2-nm buffer (EPSG:4326)."""

    name: str
    kind: str
    source: str
    raw: BaseGeometry
    buffer: BaseGeometry


def _transformer(src: str, dst: str) -> pyproj.Transformer:
    """Return a transformer from src CRS to dst CRS with lon/lat axis order."""
    return pyproj.Transformer.from_crs(src, dst, always_xy=True)


def _shapely_projecter(transformer: pyproj.Transformer) -> Any:
    """Wrap a pyproj Transformer into a shapely.transform callable.

    shapely.transform invokes the callable with a 2D array of coordinates
    (shape ``(n, 2)``), so the wrapper splits x/y and reassembles the result.
    """

    def _transform_coords(coords: Any) -> Any:
        result = transformer.transform(coords[:, 0], coords[:, 1])
        return np.column_stack(result)

    return _transform_coords


def project_to_metric(geometry: BaseGeometry) -> BaseGeometry:
    """Reproject a geometry from EPSG:4326 to EPSG:3035 (metric, metres)."""
    tf = _transformer(CRS_WGS84, CRS_METRIC)
    return transform(geometry, _shapely_projecter(tf))


def reproject_to_wgs84(geometry: BaseGeometry) -> BaseGeometry:
    """Reproject a geometry from EPSG:3035 back to EPSG:4326 (degrees)."""
    tf = _transformer(CRS_METRIC, CRS_WGS84)
    return transform(geometry, _shapely_projecter(tf))


def buffer_infrastructure(geometry: BaseGeometry, buffer_m: float = BUFFER_METERS) -> BaseGeometry:
    """Build an exact ``buffer_m`` corridor buffer around ``geometry``.

    The geometry is projected to EPSG:3035 (metric), buffered with
    ``buffer_m`` metres using a fine circular approximation (quad_segs=64),
    and reprojected back to EPSG:4326.
    """
    metric = project_to_metric(geometry)
    buffered = metric.buffer(buffer_m, quad_segs=64)
    return reproject_to_wgs84(buffered)


def _chokepoint_buffer(name: str, lon: float, lat: float, buffer_m: float = BUFFER_METERS) -> BaseGeometry:
    """Build a 2-nm buffer around a chokepoint (lon, lat in WGS84)."""
    from shapely.geometry import Point
    pt = Point(lon, lat)
    return buffer_infrastructure(pt, buffer_m)


def build_chokepoint_corridors(buffer_m: float = BUFFER_METERS) -> list[CorridorRecord]:
    """Build 2-nm buffers around all defined CHOKEPOINTS, returning CorridorRecords."""
    records: list[CorridorRecord] = []
    for name, lon, lat in CHOKEPOINTS:
        geom = _chokepoint_buffer(name, lon, lat, buffer_m)
        records.append(CorridorRecord(name=name, kind="chokepoint"))
    return records


def _pd_isna(value: Any) -> bool:
    return (
        value is None
        or (isinstance(value, float) and value != value)  # noqa: PLR0124
        or (isinstance(value, str) and value.lower() in {"nan", "none", ""})
    )


def _guess_kind(name: str, path: Path) -> str:
    """Heuristic kind classification from file name."""
    lower = f"{name} {path}".lower()
    if "pipeline" in lower or "conductor" in lower:
        return "pipeline"
    if "power" in lower or ("cable" in lower and "telecom" not in lower):
        return "power"
    if "telecom" in lower:
        return "telecom"
    return "other"


def _read_candidate(candidate: Path) -> gpd.GeoDataFrame:
    """Read a single EMODnet candidate file as GeoDataFrame in EPSG:4326."""
    try:
        gdf = gpd.read_file(candidate)
    except Exception as exc:  # noqa: BLE001
        msg = f"Failed to read {candidate}: {exc}"
        raise EMODnetError(msg) from exc
    if gdf.empty or "geometry" not in gdf.columns:
        return gpd.GeoDataFrame(geometry=[], crs=CRS_WGS84)
    if gdf.crs is None:
        gdf = gdf.set_crs(CRS_WGS84)
    elif gdf.crs != CRS_WGS84:
        gdf = gdf.to_crs(CRS_WGS84)
    return gdf


def _discover_candidates(root: Path) -> list[Path]:
    """Discover EMODnet candidate files under root."""
    if not root.exists():
        msg = f"EMODnet source path does not exist: {root}"
        raise EMODnetError(msg)

    candidates: list[Path] = []
    if root.is_dir():
        for pattern in ("*.shp", "*.geojson", "*.json"):
            candidates.extend(root.rglob(pattern))
    else:
        candidates = [root]
    return sorted(candidates)


def _filter_candidates(candidates: list[Path]) -> list[Path]:
    """Filter candidates to supported suffixes."""
    return [c for c in candidates if c.suffix.lower() in {".shp", ".geojson", ".json"}]


def _process_candidate(candidate: Path) -> list[InfrastructureAsset]:
    """Process a single candidate file into assets."""
    gdf = _read_candidate(candidate)
    if gdf.empty:
        return []
    return _build_assets(gdf, str(candidate))


def _build_assets(gdf: gpd.GeoDataFrame, source: str) -> list[InfrastructureAsset]:
    """Convert a GeoDataFrame into InfrastructureAsset records (EPSG:4326)."""
    assets: list[InfrastructureAsset] = []
    source_path = Path(source)
    kind = _guess_kind(source_path.stem, source_path)
    for _, row in gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        name = str(row.get("inspireid", row.get("name", source_path.stem)))
        if _pd_isna(name) or name.lower() in {"nan", "none"}:
            name = f"{source_path.stem} feature"
        assets.append(
            InfrastructureAsset(
                name=name,
                kind=kind,
                source=str(source_path),
                geometry=geom,
            )
        )
    return assets


def load_emodnet_features(path: Path | str) -> list[InfrastructureAsset]:
    """Load EMODnet features from a Shapefile or GeoJSON file/directory tree.

    Recursively discovers ``*.shp`` and ``*.geojson`` files under ``path``,
    reads each with GeoPandas, and converts every non-empty geometry into an
    InfrastructureAsset in EPSG:4326 coordinates.
    """
    root = Path(path)
    candidates = _discover_candidates(root)
    candidates = _filter_candidates(candidates)

    assets: list[InfrastructureAsset] = []
    for candidate in candidates:
        assets.extend(_process_candidate(candidate))

    if not assets:
        msg = f"No EMODnet infrastructure features found under {root}"
        raise EMODnetError(msg)
    return assets


def build_corridor_records(
    assets: list[InfrastructureAsset],
) -> list[CorridorRecord]:
    """Build raw + 2-nm corridor buffer records from infrastructure assets."""
    records: list[CorridorRecord] = []
    for asset in assets:
        raw = asset.geometry
        if not raw.is_valid:
            raw = shapely.make_valid(raw)
        buffer = buffer_infrastructure(raw)
        records.append(
            CorridorRecord(
                name=asset.name,
                kind=asset.kind,
                source=asset.source,
                raw=raw,
                buffer=buffer,
            )
        )
    return records


def write_infrastructure_parquet(
    records: list[CorridorRecord],
    path: Path | str = DEFAULT_OUTPUT,
) -> None:
    """Write raw geometries and corridor buffers to GeoParquet.

    The active geometry column holds the 2-nm corridor buffer in EPSG:4326; the
    raw geometry is stored as WKB in the ``raw_wkb`` column alongside name,
    kind, and source.
    """
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    rows = [
        {
            "name": rec.name,
            "kind": rec.kind,
            "source": rec.source,
            "raw_wkb": shapely.to_wkb(rec.raw, hex=True),
            "corridor_buffer": rec.buffer,
        }
        for rec in records
    ]

    gdf = gpd.GeoDataFrame(rows, geometry="corridor_buffer", crs=CRS_WGS84)
    gdf = gdf.set_geometry("corridor_buffer")
    gdf.to_parquet(out, engine="pyarrow")

    con = duckdb.connect()
    try:
        con.execute("INSTALL spatial; LOAD spatial;")
        con.execute(f"CREATE VIEW infra AS SELECT * FROM read_parquet('{out}')")
        row = con.execute("SELECT count(*) FROM infra").fetchone()
        if row is not None:
            count = row[0]
            assert count == len(records)
    finally:
        con.close()


def iter_records(records: list[CorridorRecord]) -> Iterator[CorridorRecord]:
    """Yield corridor records one at a time (bounded-memory traversal)."""
    yield from records
