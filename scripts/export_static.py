"""Generate static showcase data bundle under apps/web/public/data/.

This script produces:
- tracks.parquet  : synthetic vessel tracks
- alerts.parquet  : minimal alert records
- cables.parquet  : EMODnet cable infrastructure (chokepoints)
- ownership.json  : LEI corporate ownership tree
- sar_chips/      : SAR amplitude chip metadata (JSONL)

The total output is kept under 50 MB by controlling compression and
chunking, including only essential columns.
"""

from pathlib import Path

import polars as pl
from ml.exporter import ExportOptions, write_static_bundle

# ── Synthetic tracks from the API router ────────────────────────────
# MMSI 111111111: a short Baltic transit
tracks_data_1 = [
    {
        "timestamp": "2025-09-01T00:00:00Z",
        "lat": 55.7,
        "lon": 25.3,
        "sog": 12.5,
        "cog": 45.0,
        "mmsi": 111111111,
    },
    {
        "timestamp": "2025-09-01T00:10:00Z",
        "lat": 55.72,
        "lon": 25.32,
        "sog": 12.4,
        "cog": 46.0,
        "mmsi": 111111111,
    },
    {
        "timestamp": "2025-09-01T00:20:00Z",
        "lat": 55.74,
        "lon": 25.34,
        "sog": 12.6,
        "cog": 44.0,
        "mmsi": 111111111,
    },
]
# MMSI 222222222: another short transit
tracks_data_2 = [
    {
        "timestamp": "2025-09-01T00:00:00Z",
        "lat": 59.1,
        "lon": 24.9,
        "sog": 8.2,
        "cog": 180.0,
        "mmsi": 222222222,
    },
    {
        "timestamp": "2025-09-01T00:10:00Z",
        "lat": 59.08,
        "lon": 24.9,
        "sog": 8.0,
        "cog": 179.0,
        "mmsi": 222222222,
    },
]

# Flatten into a single list of dicts (all tracks share the same column set)
all_tracks = tracks_data_1 + tracks_data_2
tracks_df = pl.DataFrame(all_tracks)

# ── Minimal alerts ──────────────────────────────────────────────────
alerts_data = [
    {
        "id": "alert-1",
        "type": "cable_proximity",
        "start_date": "2025-01-01T00:00:00Z",
        "end_date": "2025-12-31T23:59:59Z",
    },
]
alerts_df = pl.DataFrame(alerts_data)

# ── EMODnet chokepoints as cable infrastructure ─────────────────────
# Hard-coded from packages/ingest/src/ingest/emodnet.py
_CHOKEPOINTS = [
    ("Bornholm Basin", 15.0, 55.2),
    ("Gotland Deep", 19.0, 56.5),
    ("Gulf of Finland", 25.5, 60.0),
    ("Skagen passage", 10.6, 57.7),
    ("Fehmarn Belt", 11.0, 54.5),
]

cables_records = []
for name, lon, lat in _CHOKEPOINTS:
    cables_records.append({
        "id": name.lower().replace(" ", "-"),
        "name": name,
        "kind": "telecom",
        "lon": lon,
        "lat": lat,
    })
cables_df = pl.DataFrame(cables_records)

# ── Ownership records (sample LEI tree) ─────────────────────────────
ownership_records = [
    {"imo": "9074374", "name": "Vessel A", "owner_lei": "LEI001", "parent_lei": None, "level": 0},
    {
        "imo": "9074375",
        "name": "Vessel B",
        "owner_lei": "LEI002",
        "parent_lei": "LEI001",
        "level": 1,
    },
    {
        "imo": "9074376",
        "name": "Vessel C",
        "owner_lei": "LEI003",
        "parent_lei": "LEI002",
        "level": 2,
    },
]

# ── Chokepoint locations for default SAR chips ───────────────────────
default_sar_chips = [
    (15.0, 55.2),  # Bornholm Basin
    (19.0, 56.5),  # Gotland Deep
    (25.5, 60.0),  # Gulf of Finland
    (10.6, 57.7),  # Skagen passage
    (11.0, 54.5),  # Fehmarn Belt
]

# ── Export bundle ───────────────────────────────────────────────────
output_dir = Path("apps/web/public/data")
result = write_static_bundle(
    tracks_df=tracks_df,
    alerts_df=alerts_df,
    cables_df=cables_df,
    ownership_records=ownership_records,
    sar_chips=default_sar_chips,
    export_dir=output_dir,
    options=ExportOptions(compression="snappy"),
)

# Static bundle exported - result available for inspection
