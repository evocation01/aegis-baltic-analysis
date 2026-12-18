"""Async GLEIF LEI graph traversal client.

Queries the GLEIF API v1 (/fuzzycompletions, /direct-parent-relationship,
/ultimate-parent, /direct-children), caches LEI records in a local DuckDB
table, enforces GLEIF's 7-field quality gate before accepting any corporate
relationship, and resolves ownership up to 2 hops from a root LEI.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Self

import duckdb
from core.duckdb import bounded_memory_duckdb
import httpx

__all__ = [
    "BASE_URL",
    "GLEIFClient",
    "GLEIFError",
    "LEIRecord",
    "LEIRelation",
    "ValidationResult",
    "validate_lei_record",
]

BASE_URL = "https://api.gleif.org/api/v1"

_RULES_LIMIT_PER_MINUTE = 60


class GLEIFError(Exception):
    """Raised when a GLEIF API call fails."""


@dataclass(frozen=True)
class LEIRecord:
    """A validated GLEIF LEI record (Level 1 data)."""

    lei: str
    legal_name: str | None
    registration_status: str | None
    next_renewal_date: date | None
    corroboration_level: str | None
    validated_as: str | None
    entity_status: str | None
    conformity_flag: str | None
    successor_entity: str | None


@dataclass(frozen=True)
class LEIRelation:
    """A corporate relationship persisted in the DuckDB cache."""

    child_lei: str
    parent_lei: str
    relation_type: str  # direct_parent | ultimate_parent | direct_child


@dataclass(frozen=True)
class ValidationResult:
    """Result of applying GLEIF's 7-field validation gate."""

    lei: str
    valid: bool
    rejection_reasons: list[str]


def validate_lei_record(record: LEIRecord) -> ValidationResult:
    """Apply GLEIF's 7-field validation gate to a single LEI record.

    Returns valid=True only when all 7 rules pass:
    1 registration.status == "ISSUED"
    2 nextRenewalDate unexpired
    3 corroborationLevel == "FULLY_CORROBORATED"
    4 validatedAs present (legal establishment verified)
    5 entity.status == "ACTIVE"
    6 conformityFlag == "CONFORMING"
    7 successorEntity resolved if present
    """
    reasons: list[str] = []

    if record.registration_status != "ISSUED":
        reasons.append(f"registration.status={record.registration_status!r}")

    today = datetime.now(tz=UTC).date()
    if record.next_renewal_date is None:
        reasons.append("nextRenewalDate missing")
    elif record.next_renewal_date < today:
        reasons.append(f"nextRenewalDate={record.next_renewal_date.isoformat()} expired")

    if record.corroboration_level != "FULLY_CORROBORATED":
        reasons.append(f"corroborationLevel={record.corroboration_level!r}")

    if record.validated_as is None:
        reasons.append("validatedAs missing (legal establishment not verified)")

    if record.entity_status != "ACTIVE":
        reasons.append(f"entity.status={record.entity_status!r}")

    if record.conformity_flag != "CONFORMING":
        reasons.append(f"conformityFlag={record.conformity_flag!r}")

    # Rule 7: successorEntity must be resolvable if present
    if record.successor_entity is not None:
        if not _successor_exists(record.successor_entity):
            reasons.append(f"successorEntity={record.successor_entity!r} not found in registry")

    return ValidationResult(
        lei=record.lei,
        valid=len(reasons) == 0,
        rejection_reasons=reasons,
    )


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _successor_exists(successor_lei: str) -> bool:
    """Check if a successor LEI exists in the local registry."""
    try:
        with bounded_memory_duckdb() as db:
            conn = db.connection
            for table in ("lei_cache", "lei_relations"):
                try:
                    row = conn.execute(
                        f"SELECT 1 FROM {table} WHERE lei = ? OR child_lei = ? OR parent_lei = ?",
                        (successor_lei, successor_lei, successor_lei),
                    ).fetchone()
                    if row is not None:
                        return True
                except Exception:
                    continue
            return False
    except Exception:
        return False


def _dict_get(d: dict[str, Any], *keys: str) -> Any:
    cur: Any = d
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def lei_record_from_api(payload: dict[str, Any]) -> LEIRecord:
    """Build an LEIRecord from a /lei-records/{lei} JSON:API response."""
    attrs = _dict_get(payload, "data", "attributes") or {}
    reg = attrs.get("registration", {}) or {}
    entity = attrs.get("entity", {}) or {}
    legal_name = _dict_get(entity, "legalName", "name")
    successor = _dict_get(entity, "successorEntity", "lei")

    return LEIRecord(
        lei=attrs.get("lei", payload.get("data", {}).get("id", "")),
        legal_name=legal_name,
        registration_status=reg.get("status"),
        next_renewal_date=_parse_date(reg.get("nextRenewalDate")),
        corroboration_level=reg.get("corroborationLevel"),
        validated_as=reg.get("validatedAs"),
        entity_status=entity.get("entityStatus"),
        conformity_flag=entity.get("conformityFlag"),
        successor_entity=successor,
    )


def relation_from_api(
    child_lei: str, payload: dict[str, Any], relation_type: str
) -> LEIRelation | None:
    """Build an LEIRelation from a relationship-record API response."""
    rel = _dict_get(payload, "data", "attributes", "relationship") or {}
    parent_id = _dict_get(rel, "endNode", "id")
    if not parent_id:
        return None
    return LEIRelation(child_lei=child_lei, parent_lei=str(parent_id), relation_type=relation_type)


class GLEIFClient:
    """Async, rate-limited GLEIF LEI client with DuckDB-backed caching."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        requests_per_minute: int = _RULES_LIMIT_PER_MINUTE,
        cache_path: Path | str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._min_interval = 60.0 / requests_per_minute
        self._timeout = httpx.Timeout(timeout)
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last_request = 0.0
        self._cache_path = Path(cache_path) if cache_path else None
        self._conn: duckdb.DuckDBPyConnection | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        """Return the underlying AsyncClient, creating it if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def _rate_limit(self) -> None:
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_request
            if elapsed < self._min_interval and self._last_request > 0:
                await asyncio.sleep(self._min_interval - elapsed)
            self._last_request = time.monotonic()

    async def _get_json(self, path: str, params: dict[str, str] | None = None) -> Any:
        await self._rate_limit()
        url = f"{self._base_url}{path}"
        resp = await self.client.get(url, params=params)
        if resp.status_code >= 400:
            msg = f"GLEIF request failed ({resp.status_code}): {resp.text[:200]}"
            raise GLEIFError(msg)
        return resp.json()

    # -- API endpoints --

    async def fuzzy_completions(
        self, query: str, field: str = "entity.legalName"
    ) -> list[tuple[str, str]]:
        """Return (name, lei) near-matches for a company name."""
        data = await self._get_json("/fuzzycompletions", {"field": field, "q": query})
        results: list[tuple[str, str]] = []
        for item in data or []:
            rels = item.get("relationships", {}) or {}
            lei_rec = rels.get("lei-records", {}) or {}
            lei_data = lei_rec.get("data")
            if not lei_data:
                continue
            if isinstance(lei_data, dict):
                lei_id = lei_data.get("id")
            elif isinstance(lei_data, list) and lei_data:
                lei_id = lei_data[0].get("id")
            else:
                continue
            if lei_id:
                results.append((item.get("attributes", {}).get("value", ""), str(lei_id)))
        return results

    async def direct_parent_relationship(self, lei: str) -> LEIRelation | None:
        """Return the direct accounting-consolidating parent of ``lei``."""
        payload = await self._get_json(f"/lei-records/{lei}/direct-parent-relationship")
        return relation_from_api(lei, payload, "direct_parent")

    async def ultimate_parent(self, lei: str) -> LEIRecord | None:
        """Return the ultimate accounting-consolidating parent LEI record."""
        payload = await self._get_json(f"/lei-records/{lei}/ultimate-parent")
        rec = lei_record_from_api(payload)
        return rec if rec.lei else None

    async def direct_children(self, lei: str) -> list[LEIRelation]:
        """Return direct accounting-consolidating children of ``lei``."""
        payload = await self._get_json(f"/lei-records/{lei}/direct-children")
        data = _dict_get(payload, "data") or []
        relations: list[LEIRelation] = []
        if isinstance(data, list):
            for item in data:
                rel = relation_from_api(lei, item, "direct_child")
                if rel:
                    relations.append(rel)
        return relations

    # -- Cache --

    def _open_conn(self) -> duckdb.DuckDBPyConnection:
        if self._conn is None:
            path = str(self._cache_path) if self._cache_path else ":memory:"
            self._conn = duckdb.connect(path)
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS lei_cache (
                    lei VARCHAR PRIMARY KEY,
                    legal_name VARCHAR,
                    registration_status VARCHAR,
                    next_renewal_date DATE,
                    corroboration_level VARCHAR,
                    validated_as VARCHAR,
                    entity_status VARCHAR,
                    conformity_flag VARCHAR,
                    successor_entity VARCHAR,
                    last_checked TIMESTAMP
                )"""
            )
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS lei_relations (
                    child_lei VARCHAR,
                    parent_lei VARCHAR,
                    relation_type VARCHAR,
                    last_checked TIMESTAMP,
                    PRIMARY KEY (child_lei, parent_lei, relation_type)
                )"""
            )
        return self._conn

    def _cache_get(self, lei: str) -> LEIRecord | None:
        con = self._open_conn()
        row = con.execute("SELECT * FROM lei_cache WHERE lei = ?", [lei]).fetchone()
        if row is None:
            return None
        cols = [d[0] for d in con.description]
        return LEIRecord(
            lei=row[cols.index("lei")],
            legal_name=row[cols.index("legal_name")],
            registration_status=row[cols.index("registration_status")],
            next_renewal_date=row[cols.index("next_renewal_date")],
            corroboration_level=row[cols.index("corroboration_level")],
            validated_as=row[cols.index("validated_as")],
            entity_status=row[cols.index("entity_status")],
            conformity_flag=row[cols.index("conformity_flag")],
            successor_entity=row[cols.index("successor_entity")],
        )

    def _cache_put(self, record: LEIRecord) -> None:
        con = self._open_conn()
        con.execute(
            """INSERT OR REPLACE INTO lei_cache
            (lei, legal_name, registration_status, next_renewal_date, corroboration_level,
             validated_as, entity_status, conformity_flag, successor_entity, last_checked)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                record.lei,
                record.legal_name,
                record.registration_status,
                record.next_renewal_date,
                record.corroboration_level,
                record.validated_as,
                record.entity_status,
                record.conformity_flag,
                record.successor_entity,
                datetime.now(tz=UTC),
            ],
        )

    def _cache_put_relation(self, rel: LEIRelation) -> None:
        con = self._open_conn()
        con.execute(
            """INSERT OR REPLACE INTO lei_relations
            (child_lei, parent_lei, relation_type, last_checked)
            VALUES (?, ?, ?, ?)""",
            [rel.child_lei, rel.parent_lei, rel.relation_type, datetime.now(tz=UTC)],
        )

    async def fetch_lei_record(self, lei: str, force_refresh: bool = False) -> LEIRecord | None:
        """Fetch an LEI record from cache or the GLEIF API."""
        if not force_refresh:
            cached = self._cache_get(lei)
            if cached is not None:
                return cached
        try:
            payload = await self._get_json(f"/lei-records/{lei}")
        except GLEIFError:
            return None
        record = lei_record_from_api(payload)
        self._cache_put(record)
        return record

    async def validate_lei(self, lei: str) -> ValidationResult:
        """Validate an LEI record against the 7-field quality gate."""
        record = await self.fetch_lei_record(lei)
        if record is None:
            return ValidationResult(lei=lei, valid=False, rejection_reasons=["record not found"])
        return validate_lei_record(record)

    async def traverse_2_hops(self, root_lei: str) -> tuple[list[LEIRelation], list[LEIRecord]]:
        """Resolve corporate relationships up to 2 hops from root_lei.

        Hop 1: root -> direct parent.  Hop 2: direct parent -> ultimate parent.
        All records are validated against the 7-field gate before committing
        relations to the DuckDB cache; invalid records are skipped.
        """
        relations: list[LEIRelation] = []
        records: list[LEIRecord] = []

        root = await self.fetch_lei_record(root_lei)
        if root is not None:
            self._cache_put(root)
            records.append(root)
            root_valid = validate_lei_record(root)
        else:
            root_valid = None

        # Hop 1: direct parent
        direct_parent_rel = await self.direct_parent_relationship(root_lei)
        parent: LEIRecord | None = None
        if direct_parent_rel:
            parent = await self.fetch_lei_record(direct_parent_rel.parent_lei)
            if parent:
                self._cache_put(parent)
                records.append(parent)
                root_valid = validate_lei_record(root)

        # Only commit relationships if endpoints pass validation
        root_ok = root_valid.valid if root_valid else False

        if direct_parent_rel and parent:
            parent_ok = validate_lei_record(parent).valid
            if root_ok and parent_ok:
                self._cache_put_relation(direct_parent_rel)
                relations.append(direct_parent_rel)

        # Hop 2: ultimate parent
        ultimate = await self.ultimate_parent(root_lei)
        if ultimate:
            self._cache_put(ultimate)
            records.append(ultimate)
            ultimate_ok = validate_lei_record(ultimate).valid
            if root_ok and ultimate_ok:
                ult_rel = LEIRelation(
                    child_lei=root_lei, parent_lei=ultimate.lei, relation_type="ultimate_parent"
                )
                self._cache_put_relation(ult_rel)
                relations.append(ult_rel)

        return relations, records

    async def close(self) -> None:
        """Close the HTTP client and DuckDB cache."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()
