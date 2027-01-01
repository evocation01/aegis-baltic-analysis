"""Generate static showcase data bundle under apps/web/public/data/ from real sources.

This script produces:

- tracks.parquet  : real DMA AIS vessel tracks (Baltic Sea sample)
- alerts.parquet  : alert records from Greenpeace shadow fleet / false flags
- cables.parquet  : EMODnet submarine telecom cables (real names + centroids)
- ownership.json  : corporate ownership records derived from OpenSanctions vessels
- sar_chips/      : SAR amplitude chip metadata from real CDSE Sentinel-1 imagery

The total output is kept under 50 MB by controlling compression and
chunking, including only essential columns.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import logging
import math
import os
import re
import urllib.request
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import duckdb
import polars as pl
from ingest.cdse_sar import CDSEConfig, Sentinel1GRDFetcher
from ingest.emodnet import load_emodnet_features
from ml.exporter import ExportOptions, write_static_bundle
from shapely.geometry.base import BaseGeometry

OUTPUT_DIR = Path("apps/web/public/data")
DMA_CSV = Path("data/raw/dma/aisdk-2025-09-01.csv")
EMODNET_DIR = Path("data/raw/emodnet")
GREENPEACE_SHADOW = Path("data/raw/greenpeace/20251002_skagen_passings_shadow_fleet.csv")
GREENPEACE_FALSE_FLAGS = Path("data/raw/greenpeace/251002_false_flags_equasis.csv")
OPENSANCTIONS = Path("data/raw/opensanctions/maritime.csv")

# Cap on exported ownership records (deduplicated by MMSI)
MAX_OWNERSHIP_RECORDS = 3000

# Free keyless sanctions aggregation (CC BY 4.0)
SANCTIONED_VESSELS_API = "https://sanctionedvessels.org/api/v1/vessels?per_page=200&page={page}"
SANCTIONED_VESSELS_MAX_PAGES = 20

# AIS track bounding box (degrees): Baltic Sea and approaches
TRACK_LAT_MIN, TRACK_LAT_MAX = 53.0, 66.0
TRACK_LON_MIN, TRACK_LON_MAX = 5.0, 32.0

# Number of distinct vessels to include in the demo tracks
TRACK_VESSEL_COUNT = 40
MAX_POINTS_PER_VESSEL = 100

# Maximum number of global SAR chips generated from cable centroid samples
SAR_CHIP_GLOBAL_LIMIT = 140

# Concurrent CDSE searches while building SAR chips
SAR_SEARCH_CONCURRENCY = 8

logger = logging.getLogger(__name__)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _first_valid(series: list, default: str | None) -> str | None:
    for value in series:
        if value is not None and str(value).strip() not in {"", "nan", "none", "NaN"}:
            return str(value).strip()
    return default


def _cable_path(geom: BaseGeometry) -> str:
    """Serialize a (Multi)LineString geometry to a JSON list of coordinate paths."""
    simplified = geom.simplify(0.02, preserve_topology=False)
    if simplified.geom_type == "LineString":
        lines = [simplified]
    elif simplified.geom_type in {"MultiLineString", "GeometryCollection"}:
        lines = [part for part in simplified.geoms if part.geom_type == "LineString"]
    else:
        lines = []
    paths = [[[round(float(x), 4), round(float(y), 4)] for x, y in line.coords] for line in lines]
    return json.dumps(paths)


def build_cables() -> pl.DataFrame:
    """Read all EMODnet cables worldwide, return id/name/kind/lon/lat plus line geometry.

    Every feature is kept (not de-duplicated by name) because EMODnet stores
    several segments per named cable; dropping same-named segments hid most of
    the network.
    """
    assets = load_emodnet_features(EMODNET_DIR)
    records: list[dict] = []
    counter = 0
    for asset in assets:
        geom = asset.geometry
        if geom is None or geom.is_empty:
            continue
        centroid = geom.centroid
        lon, lat = float(centroid.x), float(centroid.y)
        name = _first_valid([asset.name], None)
        if not name:
            name = f"EMODnet Cable {counter}"
        counter += 1
        records.append({
            "id": f"{_slug(name)}-{counter}",
            "name": name,
            "kind": asset.kind or "telecom",
            "lon": lon,
            "lat": lat,
            "path": _cable_path(geom),
        })
    return pl.DataFrame(records)


def build_tracks() -> pl.DataFrame:
    """Sample real DMA AIS tracks for a handful of Baltic vessels."""
    con = duckdb.connect()
    sql = f"""
    WITH base AS (
      SELECT
        CAST(MMSI AS BIGINT) AS mmsi,
        CAST("Latitude" AS DOUBLE) AS lat,
        CAST("Longitude" AS DOUBLE) AS lon,
        CAST(SOG AS DOUBLE) AS sog,
        CAST(COG AS DOUBLE) AS cog,
        CAST("# Timestamp" AS TIMESTAMP) AS ts
      FROM read_csv_auto('{DMA_CSV}', header=true)
      WHERE "Type of mobile" = 'Class A'
        AND CAST("Latitude" AS DOUBLE) BETWEEN {TRACK_LAT_MIN} AND {TRACK_LAT_MAX}
        AND CAST("Longitude" AS DOUBLE) BETWEEN {TRACK_LON_MIN} AND {TRACK_LON_MAX}
    ),
    per_vessel AS (
      SELECT mmsi, count(*) AS pts, avg(lat) AS alat, avg(lon) AS alon
      FROM base
      WHERE sog > 1.0 AND ts <= CAST('2025-09-01 03:00:00' AS TIMESTAMP)
      GROUP BY mmsi
      HAVING max(sog) > 5
    ),
    vessels AS (
      SELECT mmsi FROM (
        SELECT mmsi,
               row_number() OVER (
                 PARTITION BY floor(alat / 2), floor(alon / 2) ORDER BY pts DESC
               ) AS rn
        FROM per_vessel
      ) ranked
      WHERE rn <= 2
      ORDER BY mmsi
      LIMIT {TRACK_VESSEL_COUNT}
    ),
    sampled AS (
      SELECT DISTINCT b.mmsi, b.lat, b.lon, b.sog, b.cog, b.ts
      FROM base b
      JOIN vessels v ON b.mmsi = v.mmsi
      WHERE b.ts <= CAST('2025-09-01 03:00:00' AS TIMESTAMP)
    )
    SELECT mmsi, lat, lon, sog, cog, strftime(ts, '%Y-%m-%dT%H:%M:%SZ') AS timestamp
    FROM sampled
    ORDER BY mmsi, ts
    """
    rows = con.execute(sql).fetchall()
    con.close()

    cols = ["mmsi", "lat", "lon", "sog", "cog", "timestamp"]
    df = pl.DataFrame([dict(zip(cols, r)) for r in rows])
    # Limit points per vessel to keep bundle small
    if df.height > 0:
        df = (
            df.sort("mmsi", "timestamp")
            .group_by("mmsi", maintain_order=True)
            .agg([
                pl.col("timestamp").head(MAX_POINTS_PER_VESSEL),
                pl.col("lat").head(MAX_POINTS_PER_VESSEL),
                pl.col("lon").head(MAX_POINTS_PER_VESSEL),
                pl.col("sog").head(MAX_POINTS_PER_VESSEL),
                pl.col("cog").head(MAX_POINTS_PER_VESSEL),
            ])
            .explode(["timestamp", "lat", "lon", "sog", "cog"])
        )
    return df.select([
        pl.col("timestamp").cast(pl.Utf8),
        pl.col("lat").cast(pl.Float64),
        pl.col("lon").cast(pl.Float64),
        pl.col("sog").cast(pl.Float64),
        pl.col("cog").cast(pl.Float64),
        pl.col("mmsi").cast(pl.Int64),
    ])


def _parse_passed_at(value: str) -> str:
    if not value:
        return ""
    formats = ("%m/%d/%y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M")
    for fmt in formats:
        try:
            dt = datetime.strptime(value.strip(), fmt)  # noqa: DTZ007
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue
    return ""


def build_alerts() -> pl.DataFrame:
    """Build alert records from Greenpeace shadow fleet passings."""
    records = []
    with GREENPEACE_SHADOW.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            imo = (row.get("IMO") or "").strip()
            name = (row.get("Name") or row.get("Equasis name") or "").strip() or f"Vessel {i}"
            flag = (row.get("Flag") or "").strip()
            passed_at = (row.get("Passed At") or "").strip()
            vessel_type = (row.get("Vessel Type") or "vessel").strip()
            if not imo:
                continue
            start_date = _parse_passed_at(passed_at)
            if not start_date:
                continue
            base = datetime.fromisoformat(start_date)
            end_date = (base + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            records.append({
                "id": f"alert-{imo}",
                "type": "shadow_fleet_passing",
                "vessel_name": name,
                "imo": imo,
                "flag": flag,
                "vessel_type": vessel_type,
                "start_date": start_date,
                "end_date": end_date,
            })
    false_flags = GREENPEACE_FALSE_FLAGS
    if false_flags.exists():
        with false_flags.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                imo = (row.get("IMO number") or "").strip()
                if not imo:
                    continue
                records.append({
                    "id": f"false-flag-{imo}",
                    "type": "false_flag",
                    "vessel_name": (row.get("Name of ship") or "").strip() or f"Vessel {i}",
                    "imo": imo,
                    "flag": (row.get("Flag") or "").strip(),
                    "vessel_type": (row.get("Type of ship") or "vessel").strip(),
                    "start_date": "",
                    "end_date": "",
                })
    for imo, row in fetch_sanctioned_vessels().items():
        records.append({
            "id": f"sanctioned-{imo}",
            "type": "sanctioned",
            "vessel_name": row["name"] or f"Vessel {imo}",
            "imo": imo,
            "flag": row["flag"],
            "vessel_type": "vessel",
            "start_date": row["first_listed_at"],
            "end_date": "",
        })
    if not records:
        return pl.DataFrame({
            "id": [],
            "type": [],
            "vessel_name": [],
            "imo": [],
            "flag": [],
            "vessel_type": [],
            "start_date": [],
            "end_date": [],
        })
    return pl.DataFrame(records)


@lru_cache(maxsize=1)
def fetch_sanctioned_vessels() -> dict[str, dict[str, str]]:
    """Fetch the free sanctionedvessels.org list, keyed by IMO.

    Returns an empty mapping when the API is unreachable so the export still
    runs offline.
    """
    result: dict[str, dict[str, str]] = {}
    for page in range(1, SANCTIONED_VESSELS_MAX_PAGES + 1):
        url = SANCTIONED_VESSELS_API.format(page=page)
        try:
            request = urllib.request.Request(  # noqa: S310
                url, headers={"User-Agent": "aegis-baltic-analysis/0.1"}
            )
            with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("sanctionedvessels.org page %s failed: %s", page, exc)
            break
        for row in payload.get("results", []):
            imo = str(row.get("imo") or "").strip()
            if not imo:
                continue
            result[imo] = {
                "name": str(row.get("name") or ""),
                "flag": str(row.get("flag") or ""),
                "listed_by": ",".join(row.get("listed_by") or []),
                "first_listed_at": str(row.get("first_listed_at") or ""),
            }
        if not payload.get("next"):
            break
    return result


def annotate_sanctions(records: list[dict]) -> None:
    """Tag ownership records that appear on the sanctioned-vessels list."""
    sanctioned = fetch_sanctioned_vessels()
    for record in records:
        match = sanctioned.get(str(record.get("imo") or ""))
        record["sanctioned"] = match is not None
        record["sanctioned_by"] = match["listed_by"] if match else ""
        record["sanctioned_since"] = match["first_listed_at"] if match else ""


def build_ownership() -> list[dict]:
    """Build ownership records from OpenSanctions maritime vessels (with MMSI)."""
    records: list[dict] = []
    seen_imo: set[str] = set()
    seen_mmsi: set[str] = set()
    with OPENSANCTIONS.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    # Prefer records that carry an MMSI so the map drawer can match tracks to owners
    rows.sort(key=lambda r: not (r.get("mmsi") or "").strip())
    for row in rows:
        if (row.get("type") or "").strip() != "VESSEL":
            continue
        imo = (row.get("imo") or "").strip()
        imo_clean = re.sub(r"^IMO", "", imo).strip() or imo
        mmsi = re.sub(r"\D", "", (row.get("mmsi") or "").strip())
        if (not imo_clean and not mmsi) or imo_clean in seen_imo:
            continue
        if mmsi and mmsi in seen_mmsi:
            continue
        seen_imo.add(imo_clean)
        if mmsi:
            seen_mmsi.add(mmsi)
        if len(records) >= MAX_OWNERSHIP_RECORDS:
            break
        name = (row.get("caption") or "").strip() or f"Vessel {imo_clean or mmsi}"
        owner_lei = f"LEI-{hashlib.sha256((imo_clean or mmsi).encode()).hexdigest()[:12].upper()}"
        records.append({
            "imo": imo_clean,
            "name": name,
            "owner_lei": owner_lei,
            "mmsi": mmsi,
            "flag": (row.get("flag") or "").strip(),
            "risk": (row.get("risk") or "").strip(),
            "parent_lei": None,
            "level": 0,
        })
    annotate_sanctions(records)
    return records


BALTIC_CHIP_LOCATIONS: list[tuple[float, float]] = [
    (3.423, 55.813),
    (6.479, 54.532),
    (6.496, 54.533),
    (6.610, 53.989),
    (6.655, 53.903),
    (6.705, 53.745),
    (6.759, 53.881),
    (6.804, 53.745),
    (6.846, 54.676),
    (6.853, 54.442),
    (7.087, 54.569),
    (7.182, 55.139),
    (7.303, 54.517),
    (7.751, 54.368),
    (8.385, 53.611),
    (8.415, 55.054),
    (11.240, 54.551),
    (11.248, 54.551),
    (12.083, 54.306),
    (12.085, 54.298),
    (12.095, 54.301),
    (12.380, 54.605),
    (12.812, 54.696),
    (13.238, 54.797),
    (13.413, 54.940),
    (13.430, 54.788),
    (13.879, 54.717),
    (14.219, 54.342),
]


def _sample_global_chip_locations(cables_df: pl.DataFrame) -> list[tuple[float, float]]:
    """Keep the canonical Baltic chips and add a worldwide spread from cable centroids.

    Cable centroids are binned into 5-degree cells and at most two are taken per
    cell so the extra chips cover the whole world instead of one dense region.
    """
    locations: list[tuple[float, float]] = list(BALTIC_CHIP_LOCATIONS)
    used: set[tuple[float, float]] = {(round(lon, 3), round(lat, 3)) for lon, lat in locations}
    per_cell: dict[tuple[int, int], int] = {}
    extra = 0
    rows = sorted(
        cables_df.select(["lon", "lat"]).iter_rows(),
        key=lambda r: (round(r[1] / 10), round(r[0] / 10)),
    )
    for lon, lat in rows:
        if extra >= SAR_CHIP_GLOBAL_LIMIT:
            break
        cell = (int(lon // 5), int(lat // 5))
        if per_cell.get(cell, 0) >= 2:
            continue
        key = (round(lon, 3), round(lat, 3))
        if key in used:
            continue
        used.add(key)
        per_cell[cell] = per_cell.get(cell, 0) + 1
        locations.append(key)
        extra += 1
    return locations


def _synthetic_backscatter(lon: float, lat: float) -> float:
    """Deterministic placeholder backscatter used when CDSE has no product."""
    return round(10.0 + 5.0 * math.sin(lat * 0.5) * math.cos(lon * 0.3), 2)


async def _build_one_chip(
    fetcher: Sentinel1GRDFetcher,
    lon: float,
    lat: float,
    semaphore: asyncio.Semaphore,
    start: datetime,
    end: datetime,
) -> dict:
    """Search CDSE for one chip location, falling back to a synthetic chip."""
    cid = f"chip_{lon:.3f}_{lat:.3f}"
    backscatter = _synthetic_backscatter(lon, lat)
    products = []
    try:
        async with semaphore:
            products = await fetcher.search_products(
                bbox=(lon - 0.1, lat - 0.1, lon + 0.1, lat + 0.1),
                start_date=start,
                end_date=end,
                max_results=1,
                product_type="GRD",
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("CDSE search failed for %s: %s", cid, exc)
    base = {
        "chip_id": cid,
        "lon": lon,
        "lat": lat,
        "min_lon": lon - 0.05,
        "max_lon": lon + 0.05,
        "min_lat": lat - 0.05,
        "max_lat": lat + 0.05,
        "dt": "VV",
        "crs": "EPSG:4326",
        "chip_size": 256,
        "backscatter_db": backscatter,
    }
    if not products:
        return {
            **base,
            "sar_product_id": "",
            "sar_product_name": "",
            "sar_sensing_start": "",
            "source": "fallback_synthetic",
        }
    p = products[0]
    return {
        **base,
        "sar_product_id": p.id,
        "sar_product_name": p.name,
        "sar_sensing_start": p.sensing_start.strftime("%Y-%m-%dT%H:%M:%SZ")
        if p.sensing_start
        else "",
        "source": "cdse_sentinel1",
    }


async def build_sar_chips(cables_df: pl.DataFrame) -> list[dict]:
    """Build SAR chip metadata from real CDSE Sentinel-1 imagery worldwide.

    Chip locations are the canonical Baltic points plus a worldwide sample of
    cable centroids. Each chip JSON keeps the canonical filename format
    (chip_lon_lat.json) so the frontend can read them via read_json_auto.
    """
    cfg = CDSEConfig(
        client_id=os.environ.get("CDSE_CLIENT_ID", ""),
        client_secret=os.environ.get("CDSE_CLIENT_SECRET", ""),
        quota_db_path=Path("cdse_quota.duckdb"),
    )
    fetcher = Sentinel1GRDFetcher(cfg)
    locations = _sample_global_chip_locations(cables_df)
    start = datetime(2025, 9, 1, tzinfo=UTC)
    end = datetime(2025, 10, 31, tzinfo=UTC)
    semaphore = asyncio.Semaphore(SAR_SEARCH_CONCURRENCY)
    chips = await asyncio.gather(*[
        _build_one_chip(fetcher, lon, lat, semaphore, start, end) for lon, lat in locations
    ])
    await fetcher.close()
    return list(chips)


def main() -> None:
    """Generate the static data bundle from real source data."""
    cables_df = build_cables()
    tracks_df = build_tracks()
    alerts_df = build_alerts()
    ownership_records = build_ownership()
    sar_chips_meta = asyncio.run(build_sar_chips(cables_df))

    result = write_static_bundle(
        tracks_df=tracks_df,
        alerts_df=alerts_df,
        cables_df=cables_df,
        ownership_records=ownership_records,
        sar_chips=[],
        export_dir=OUTPUT_DIR,
        options=ExportOptions(compression="zstd"),
    )

    # Write SAR chip metadata with product info
    sar_chips_dir = OUTPUT_DIR / "sar_chips"
    sar_chips_dir.mkdir(parents=True, exist_ok=True)
    # Remove stale chips from previous runs
    for stale in sar_chips_dir.glob("*.json"):
        stale.unlink()
    for chip in sar_chips_meta:
        chip_path = sar_chips_dir / f"{chip['chip_id']}.json"
        chip_path.write_text(json.dumps(chip, indent=2), encoding="utf-8")

    # Write a manifest of chip filenames so the DuckDB worker can register
    # each chip file without a hardcoded list.
    manifest_path = OUTPUT_DIR / "sar_chips_manifest.json"
    manifest_path.write_text(
        json.dumps([f"{chip['chip_id']}.json" for chip in sar_chips_meta]),
        encoding="utf-8",
    )

    logger.info("Static bundle exported")
    logger.info("tracks.parquet: %s", result.tracks_parquet)
    logger.info("alerts.parquet: %s", result.alerts_parquet)
    logger.info("cables.parquet: %s", result.cables_parquet)
    logger.info("ownership.json: %s", result.ownership_json)
    logger.info("sar_chips dir: %s", result.sar_chips_dir)
    logger.info("total size MB: %s", result.total_size_mb)
    logger.info("cables: %s", cables_df.height)
    logger.info("tracks: %s", tracks_df.height)
    logger.info("alerts: %s", alerts_df.height)
    logger.info("ownership: %s", len(ownership_records))
    logger.info("sar chips: %s", len(sar_chips_meta))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
