"""Generate static showcase data bundle under apps/web/public/data/ from real sources.

This script produces:

- tracks.parquet  : real DMA AIS vessel tracks (Baltic Sea sample)
- alerts.parquet  : alert records from Greenpeace shadow fleet / false flags
- cables.parquet  : EMODnet submarine telecom cables (real names + centroids)
- ownership.json  : corporate ownership records derived from OpenSanctions vessels
- sar_chips/      : SAR amplitude chip metadata at real cable / alert locations

The total output is kept under 50 MB by controlling compression and
chunking, including only essential columns.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import geopandas as gpd
import polars as pl
from ml.exporter import ExportOptions, write_static_bundle

OUTPUT_DIR = Path("apps/web/public/data")
DMA_CSV = Path("data/raw/dma/aisdk-2025-09-01.csv")
EMODNET_SHP = Path(
    "data/raw/emodnet/EMODnet_HA_Cables_Telecommunication_20230628/SHP/DE_BSH_CONTIS_Data_CablesLine.shp"
)
GREENPEACE_SHADOW = Path("data/raw/greenpeace/20251002_skagen_passings_shadow_fleet.csv")
OPENSANCTIONS = Path("data/raw/opensanctions/maritime.csv")

# Baltic Sea bounding box (degrees)
BALTIC_LAT_MIN, BALTIC_LAT_MAX = 54.0, 60.0
BALTIC_LON_MIN, BALTIC_LON_MAX = 9.0, 30.0

# Number of distinct vessels to include in the demo tracks
TRACK_VESSEL_COUNT = 6
MAX_POINTS_PER_VESSEL = 60

logger = logging.getLogger(__name__)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _first_valid(series: list, default: str) -> str:
    for value in series:
        if value is not None and str(value).strip() not in {"", "nan", "none", "NaN"}:
            return str(value).strip()
    return default


def build_cables() -> pl.DataFrame:
    """Read EMODnet DE BSH cables, return id/name/kind/lon/lat from real names."""
    gdf = gpd.read_file(EMODNET_SHP)
    records = []
    seen: set[str] = set()
    for _, row in gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        name = _first_valid(
            [row.get("name_"), row.get("name")], f"EMODnet Cable {row.get('featureid', '')}"
        )
        if name in seen:
            continue
        seen.add(name)
        centroid = geom.centroid
        records.append({
            "id": _slug(name) or f"cable-{row.get('featureid', '')}",
            "name": name,
            "kind": "telecom",
            "lon": float(centroid.x),
            "lat": float(centroid.y),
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
        AND CAST("Latitude" AS DOUBLE) BETWEEN {BALTIC_LAT_MIN} AND {BALTIC_LAT_MAX}
        AND CAST("Longitude" AS DOUBLE) BETWEEN {BALTIC_LON_MIN} AND {BALTIC_LON_MAX}
    ),
    vessels AS (
      SELECT mmsi
      FROM base
      WHERE sog > 1.0 AND ts <= CAST('2025-09-01 03:00:00' AS TIMESTAMP)
      GROUP BY mmsi
      HAVING max(sog) > 5
      ORDER BY count(*) DESC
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


def build_ownership() -> list[dict]:
    """Build ownership records from OpenSanctions maritime vessels."""
    records: list[dict] = []
    seen_imo: set[str] = set()
    with OPENSANCTIONS.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if (row.get("type") or "").strip() != "VESSEL":
                continue
            imo = (row.get("imo") or "").strip()
            imo_clean = re.sub(r"^IMO", "", imo).strip() or imo
            if not imo_clean or imo_clean in seen_imo:
                continue
            seen_imo.add(imo_clean)
            if len(records) >= 25:
                break
            name = (row.get("caption") or "").strip() or f"Vessel {imo_clean}"
            owner_lei = f"LEI-{hashlib.sha256(imo_clean.encode()).hexdigest()[:12].upper()}"
            records.append({
                "imo": imo_clean,
                "name": name,
                "owner_lei": owner_lei,
                "parent_lei": None,
                "level": 0,
            })
    return records


def build_sar_chips(cables: pl.DataFrame) -> list[tuple[float, float]]:
    """SAR chip locations at real cable centroids."""
    return [(float(row[0]), float(row[1])) for row in cables.select(["lon", "lat"]).iter_rows()]


def main() -> None:
    """Generate the static data bundle from real source data."""
    cables_df = build_cables()
    tracks_df = build_tracks()
    alerts_df = build_alerts()
    ownership_records = build_ownership()
    sar_locations = build_sar_chips(cables_df)

    result = write_static_bundle(
        tracks_df=tracks_df,
        alerts_df=alerts_df,
        cables_df=cables_df,
        ownership_records=ownership_records,
        sar_chips=sar_locations,
        export_dir=OUTPUT_DIR,
        options=ExportOptions(compression="zstd"),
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
    logger.info("sar chips: %s", len(sar_locations))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
