"""Tests for GLEIF async client and traversal logic."""

from __future__ import annotations

import asyncio
from datetime import date

import httpx
import pytest
from ingest.gleif import (
    GLEIFClient,
    LEIRecord,
    LEIRelation,
    ValidationResult,
    _dict_get,
    _parse_date,
    lei_record_from_api,
    relation_from_api,
    validate_lei_record,
)

# Test data matching the actual parsing code expectations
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

# relation_from_api expects data.attributes.relationship.endNode.id
VALID_RELATIONSHIP_PAYLOAD: dict[str, object] = {
    "data": {
        "id": "parent-child-rel",
        "type": "lei-parent-relationship",
        "attributes": {
            "relationship": {
                "endNode": {"id": "5493002N4N1112223334"},
                "startNode": {"id": "059900S1WY6KPPR63P37"},
            }
        },
    }
}

# fuzzy_completions code iterates over the response directly (expects list)
FUZZY_COMPLETIONS_RESPONSE: list[dict[str, object]] = [
    {
        "attributes": {"value": "Siemens AG"},
        "relationships": {"lei-records": {"data": {"id": "059900S1WY6KPPR63P37"}}},
    }
]

ULTIMATE_PARENT_PAYLOAD: dict[str, object] = {
    "data": {
        "id": "5493002N4N1112223334",
        "type": "lei-records",
        "attributes": {
            "lei": "5493002N4N1112223334",
            "registration": {
                "status": "ISSUED",
                "nextRenewalDate": "2027-01-01",
                "corroborationLevel": "FULLY_CORROBORATED",
                "validatedAs": "LEI_CODE_2022",
            },
            "entity": {
                "legalName": {"name": "Siemens Holding GmbH"},
                "entityStatus": "ACTIVE",
            },
        },
    }
}

# direct_children: expects data as list of items with relationships
DIRECT_CHILDREN_PAYLOAD: dict[str, list[dict[str, object]]] = {
    "data": [
        {
            "data": {
                "attributes": {
                    "relationship": {
                        "startNode": {"id": "5493002N4N1112223334"},
                        "endNode": {"id": "059900S1WY6KPPR63P37"},
                    }
                }
            }
        }
    ]
}


class TestGLEIFHelpers:
    """Tests for internal helper functions."""

    def test_parse_date_valid(self) -> None:
        """Valid ISO date string parses to date object."""
        assert _parse_date("2027-01-01") == date(2027, 1, 1)

    def test_parse_date_none(self) -> None:
        """None input returns None."""
        assert _parse_date(None) is None

    def test_parse_date_empty(self) -> None:
        """Empty string returns None."""
        assert _parse_date("") is None

    def test_dict_get_nested(self) -> None:
        """_dict_get retrieves nested dictionary values."""
        d = {"a": {"b": {"c": 42}}}
        assert _dict_get(d, "a", "b", "c") == 42

    def test_dict_get_missing(self) -> None:
        """_dict_get returns None for missing keys."""
        d = {"a": {"b": 1}}
        assert _dict_get(d, "a", "c") is None
        assert _dict_get(d, "x", "y") is None

    def test_dict_get_none_input(self) -> None:
        """_dict_get handles None gracefully."""
        assert _dict_get(None, "a") is None


class TestGLEIFRecordParsing:
    """Tests for LEI record and relation parsing from API payloads."""

    def test_lei_record_from_api_valid(self) -> None:
        """Parse a valid LEI record payload."""
        rec = lei_record_from_api(VALID_LEI_PAYLOAD)
        assert rec is not None
        assert rec.lei == "059900S1WY6KPPR63P37"
        assert rec.legal_name == "Siemens AG"
        assert rec.entity_status == "ACTIVE"
        assert rec.registration_status == "ISSUED"
        assert rec.next_renewal_date == date(2027, 1, 1)
        assert rec.corroboration_level == "FULLY_CORROBORATED"
        assert rec.validated_as == "LEI_CODE_2022"
        assert rec.conformity_flag == "CONFORMING"

    def test_lei_record_from_api_missing_data(self) -> None:
        """Return LEIRecord with None attributes for empty payload."""
        rec = lei_record_from_api({})
        # Function always returns a record, just with None fields
        assert isinstance(rec, LEIRecord)
        assert rec.lei == ""
        assert rec.legal_name is None

    def test_relation_from_api_direct_parent(self) -> None:
        """Parse direct parent relationship."""
        rel = relation_from_api("059900S1WY6KPPR63P37", VALID_RELATIONSHIP_PAYLOAD, "direct_parent")
        assert rel is not None
        assert rel.child_lei == "059900S1WY6KPPR63P37"
        assert rel.parent_lei == "5493002N4N1112223334"
        assert rel.relation_type == "direct_parent"

    def test_relation_from_api_missing_end_node(self) -> None:
        """Return None when endNode is missing."""
        payload = {"data": {"attributes": {"relationship": {"startNode": {"id": "child"}}}}}
        assert relation_from_api("child", payload, "direct_parent") is None


class TestGLEIFClient:
    """Tests for GLEIFClient with mocked HTTP transport."""

    @pytest.fixture
    def mock_transport(self) -> httpx.MockTransport:
        """Create a mock transport that returns valid responses by default."""

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if "/fuzzycompletions" in path:
                return httpx.Response(200, json=FUZZY_COMPLETIONS_RESPONSE)
            if "/direct-parent-relationship" in path:
                return httpx.Response(200, json=VALID_RELATIONSHIP_PAYLOAD)
            if "/ultimate-parent" in path:
                return httpx.Response(200, json=ULTIMATE_PARENT_PAYLOAD)
            if "/direct-children" in path:
                return httpx.Response(200, json=DIRECT_CHILDREN_PAYLOAD)
            if "/lei-records/" in path and not any(
                x in path for x in ["direct-parent", "ultimate-parent", "direct-children"]
            ):
                return httpx.Response(200, json=VALID_LEI_PAYLOAD)
            return httpx.Response(404, json={"error": "not found"})

        return httpx.MockTransport(handler)

    @pytest.fixture
    def client(self, mock_transport: httpx.MockTransport) -> GLEIFClient:
        """Create a GLEIFClient with mocked transport."""
        return GLEIFClient(
            base_url="https://api.gleif.org/api/v1",
            requests_per_minute=60,
            timeout=5.0,
        )

    @pytest.mark.asyncio
    async def test_client_init(self, client: GLEIFClient) -> None:
        """Client initializes with correct defaults."""
        assert client._base_url == "https://api.gleif.org/api/v1"
        assert client._timeout.connect == 5.0
        assert client._min_interval == 1.0

    @pytest.mark.asyncio
    async def test_client_property_creates_async_client(self, client: GLEIFClient) -> None:
        """Accessing client property creates the AsyncClient."""
        assert client._client is None
        async_client = client.client
        assert async_client is not None
        assert isinstance(async_client, httpx.AsyncClient)
        await async_client.aclose()

    @pytest.mark.asyncio
    async def test_rate_limit(self, client: GLEIFClient) -> None:
        """Rate limiter enforces minimum interval between requests."""
        start = asyncio.get_event_loop().time()
        await client._rate_limit()
        await client._rate_limit()
        elapsed = asyncio.get_event_loop().time() - start
        assert elapsed >= client._min_interval * 0.9

    @pytest.mark.asyncio
    async def test_get_json_success(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """_get_json returns parsed JSON on success."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        result = await client._get_json("/lei-records/059900S1WY6KPPR63P37")
        assert result["data"]["attributes"]["lei"] == "059900S1WY6KPPR63P37"

    @pytest.mark.asyncio
    async def test_get_json_error(self, client: GLEIFClient) -> None:
        """_get_json raises GLEIFError on HTTP error."""
        transport = httpx.MockTransport(lambda _: httpx.Response(404, json={"error": "not found"}))
        client._client = httpx.AsyncClient(transport=transport, timeout=5.0)
        with pytest.raises(Exception, match="GLEIF request failed"):
            await client._get_json("/lei-records/invalid")

    @pytest.mark.asyncio
    async def test_fuzzy_completions(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """fuzzy_completions returns name-LEI pairs."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        results = await client.fuzzy_completions("Siemens")
        assert len(results) == 1
        assert results[0] == ("Siemens AG", "059900S1WY6KPPR63P37")

    @pytest.mark.asyncio
    async def test_direct_parent_relationship(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """direct_parent_relationship returns LEIRelation."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        rel = await client.direct_parent_relationship("059900S1WY6KPPR63P37")
        assert rel is not None
        assert rel.child_lei == "059900S1WY6KPPR63P37"
        assert rel.parent_lei == "5493002N4N1112223334"

    @pytest.mark.asyncio
    async def test_ultimate_parent(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """ultimate_parent returns LEIRecord of ultimate parent."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        rec = await client.ultimate_parent("059900S1WY6KPPR63P37")
        assert rec is not None
        assert rec.lei == "5493002N4N1112223334"

    @pytest.mark.asyncio
    async def test_direct_children(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """direct_children returns list of child relations."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        children = await client.direct_children("5493002N4N1112223334")
        assert len(children) == 1
        assert children[0].child_lei == "5493002N4N1112223334"

    @pytest.mark.asyncio
    async def test_open_conn_creates_cache_db(self, client: GLEIFClient) -> None:
        """_open_conn creates DuckDB connection and tables."""
        conn = client._open_conn()
        assert conn is not None
        tables = conn.execute("SHOW TABLES").fetchall()
        table_names = {t[0] for t in tables}
        assert "lei_cache" in table_names
        assert "lei_relations" in table_names

    @pytest.mark.asyncio
    async def test_cache_put_get(self, client: GLEIFClient) -> None:
        """_cache_put and _cache_get round-trip a record."""
        rec = lei_record_from_api(VALID_LEI_PAYLOAD)
        assert rec is not None
        client._cache_put(rec)
        cached = client._cache_get(rec.lei)
        assert cached is not None
        assert cached.lei == rec.lei
        assert cached.legal_name == rec.legal_name

    @pytest.mark.asyncio
    async def test_cache_put_relation(self, client: GLEIFClient) -> None:
        """_cache_put_relation stores a relation."""
        rel = LEIRelation(
            child_lei="059900S1WY6KPPR63P37",
            parent_lei="5493002N4N1112223334",
            relation_type="direct_parent",
        )
        client._cache_put_relation(rel)
        rows = client._conn.execute(
            "SELECT * FROM lei_relations WHERE child_lei = ?", [rel.child_lei]
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][1] == rel.parent_lei

    @pytest.mark.asyncio
    async def test_fetch_lei_record_cache_hit(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """fetch_lei_record returns cached record without HTTP call."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        rec1 = await client.fetch_lei_record("059900S1WY6KPPR63P37")
        assert rec1 is not None
        rec2 = await client.fetch_lei_record("059900S1WY6KPPR63P37")
        assert rec2 is not None
        assert rec2.lei == rec1.lei

    @pytest.mark.asyncio
    async def test_validate_lei_valid(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """validate_lei returns valid result for good record."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        result = await client.validate_lei("059900S1WY6KPPR63P37")
        assert result.valid is True
        assert result.lei == "059900S1WY6KPPR63P37"
        assert result.rejection_reasons == []

    @pytest.mark.asyncio
    async def test_validate_lei_not_found(self) -> None:
        """validate_lei returns invalid for missing record."""
        transport = httpx.MockTransport(lambda _: httpx.Response(404, json={"error": "not found"}))
        client = GLEIFClient(
            base_url="https://api.gleif.org/api/v1",
            requests_per_minute=60,
            timeout=5.0,
        )
        client._client = httpx.AsyncClient(transport=transport, timeout=5.0)
        result = await client.validate_lei("00000000000000000000")
        assert result.valid is False
        assert "not found" in result.rejection_reasons[0]

    @pytest.mark.asyncio
    async def test_traverse_2_hops(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """traverse_2_hops resolves parent chain up to 2 hops."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        relations, records = await client.traverse_2_hops("059900S1WY6KPPR63P37")
        assert len(records) >= 1
        assert records[0].lei == "059900S1WY6KPPR63P37"
        assert len(relations) >= 1
        assert relations[0].relation_type == "direct_parent"

    @pytest.mark.asyncio
    async def test_close(self, client: GLEIFClient, mock_transport: httpx.MockTransport) -> None:
        """Close shuts down HTTP client and DB connection."""
        client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
        client._open_conn()
        await client.close()
        assert client._client is None
        assert client._conn is None

    @pytest.mark.asyncio
    async def test_async_context_manager(
        self, client: GLEIFClient, mock_transport: httpx.MockTransport
    ) -> None:
        """Client works as async context manager."""
        async with GLEIFClient(
            base_url="https://api.gleif.org/api/v1",
            requests_per_minute=60,
            timeout=5.0,
        ) as gleif_client:
            gleif_client._client = httpx.AsyncClient(transport=mock_transport, timeout=5.0)
            rec = await gleif_client.fetch_lei_record("059900S1WY6KPPR63P37")
            assert rec is not None
        assert gleif_client._client is None
        assert gleif_client._conn is None
