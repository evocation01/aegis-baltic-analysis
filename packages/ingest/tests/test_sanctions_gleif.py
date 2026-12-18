"""Tests for Phase 2 modules: sanctions, GLEIF, and EMODnet."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pytest
from ingest.emodnet import (
    buffer_infrastructure,
    build_corridor_records,
    load_emodnet_features,
    write_infrastructure_parquet,
)
from ingest.gleif import (
    ValidationResult,
    lei_record_from_api,
    validate_lei_record,
)
from ingest.sanctions import (
    OpenSanctionsMaritimeLoader,
    extract_company_names,
    is_flag_volatile,
    sanitize_entity,
)
from shapely.geometry import Point

VALID_LEI_PAYLOAD: dict[str, object] = {
    "data": {
        "id": "059900S1WY6KPPR63P37",
        "type": "lei-records",
        "attributes": {
            "lei": "059900S1WY6KPPR63P37",
            "registration": {
                "status": "ISSUED",
                "nextRenewalDate": "2027-01-01",
                "corroborationLevel": "FULLY_CORROBORATED",
                "validatedAs": "LEI_CODE_2022",
            },
            "entity": {
                "legalName": {"name": "Siemens AG"},
                "entityStatus": "ACTIVE",
                "conformityFlag": "CONFORMING",
                "successorEntity": None,
            },
        },
    }
}


class TestIsFlagVolatile:
    """Tests for the is_flag_volatile helper."""

    def test_volatile_two_distinct_flags(self) -> None:
        """Two distinct flags (one past, one current) mark the entity volatile."""
        count, volatile = is_flag_volatile("ru", ["tr"])
        assert count == 2
        assert volatile is True

    def test_not_volatile_single_flag(self) -> None:
        """A single flag never marks the entity volatile."""
        count, volatile = is_flag_volatile("ru", [])
        assert count == 1
        assert volatile is False

    def test_past_flags_only_two_same(self) -> None:
        """Two past entries with the same flag do not mark the entity volatile."""
        count, volatile = is_flag_volatile(None, ["tr", "tr"])
        assert count == 2
        assert volatile is False

    def test_volatile_past_plus_current(self) -> None:
        """One distinct past flag plus a current flag mark the entity volatile."""
        count, volatile = is_flag_volatile("us", ["tr"])
        assert count == 2
        assert volatile is True


class TestSanitizeEntity:
    """Tests for the sanitize_entity helper."""

    def test_removes_pii(self) -> None:
        """PII fields (address, keywords) are removed while others are kept."""
        raw = {
            "imoNumber": ["9422964"],
            "name": ["ABRAU"],
            "address": ["Street 1"],
            "keywords": ["sensitive"],
            "type": ["Vessel"],
        }
        cleaned = sanitize_entity(raw)
        assert "address" not in cleaned
        assert "keywords" not in cleaned
        assert "imoNumber" in cleaned
        assert "type" in cleaned


class TestExtractCompanyNames:
    """Tests for the extract_company_names regex-based extraction."""

    def test_affiliated_with(self) -> None:
        """Companies mentioned in an 'affiliated with' sentence are extracted."""
        companies = extract_company_names(
            "The tanker is affiliated with the Cypriot company Lagosmarine Ltd"
        )
        assert any("Lagosmarine" in c for c in companies)

    def test_no_match(self) -> None:
        """No company phrases yields an empty list."""
        assert extract_company_names("") == []


class TestValidateLeiRecord:
    """Tests for LEI record validation."""

    def test_valid_record(self) -> None:
        """A fully valid record passes validation."""
        rec = lei_record_from_api(VALID_LEI_PAYLOAD)
        assert rec is not None
        result = validate_lei_record(rec)
        assert result.valid is True
        assert result.rejection_reasons == []

    def test_expired_renewal(self) -> None:
        """An expired nextRenewalDate fails validation."""
        payload = {
            "data": {
                "id": "X",
                "attributes": {
                    "lei": "059900S1WY6KPPR63P37",
                    "registration": {
                        "status": "ISSUED",
                        "nextRenewalDate": "2019-01-01",
                        "corroborationLevel": "FULLY_CORROBORATED",
                        "validatedAs": "LEI_CODE_2022",
                    },
                    "entity": {
                        "legalName": {"name": "Siemens AG"},
                        "entityStatus": "ACTIVE",
                        "conformityFlag": "CONFORMING",
                        "successorEntity": None,
                    },
                },
            }
        }
        rec = lei_record_from_api(payload)
        assert rec is not None
        result = validate_lei_record(rec)
        assert result.valid is False
        assert any("expired" in r for r in result.rejection_reasons)


class TestOpenSanctionsLoader:
    """Tests for the OpenSanctions maritime loader."""

    def test_load_and_index(self) -> None:
        """Loading the FTM file and simple CSV yields a searchable index."""
        loader = OpenSanctionsMaritimeLoader(
            "data/raw/opensanctions/entities.ftm.json",
            "data/raw/opensanctions/targets.simple.csv",
        )
        loader.load()
        assert len(loader) > 0
        match = loader.lookup_by_imo(9422964)
        assert match is not None
        assert match.name == "ABRAU"


class TestEMODnetBufferGeometry:
    """Tests for EMODnet buffer geometry construction."""

    def test_buffer_is_valid_polygon(self) -> None:
        """A projected point yields a valid polygon buffer."""
        pt = Point(25.0, 60.0)
        buf = buffer_infrastructure(pt)
        assert buf.geom_type == "Polygon"
        assert buf.is_valid

    def test_round_trip_on_real_assets(self) -> None:
        """Real EMODnet assets produce valid raw and buffer geometries."""
        assets = load_emodnet_features("data/raw/emodnet")
        assert len(assets) > 0
        records = build_corridor_records(assets[:3])
        assert len(records) == 3
        for r in records:
            assert r.raw.is_valid
            assert r.buffer.is_valid


class TestEMODnetParquetWrite:
    """Tests for writing corridor records to GeoParquet."""

    def test_write_and_read(self, tmp_path: Path) -> None:
        """Records written to GeoParquet can be read back with geometries."""
        assets = load_emodnet_features("data/raw/emodnet")
        records = build_corridor_records(assets[:3])
        out = tmp_path / "cables.parquet"
        write_infrastructure_parquet(records, out)
        loaded = gpd.read_parquet(out)
        assert len(loaded) == 3
        assert "name" in loaded.columns
        assert "corridor_buffer" in loaded.columns
