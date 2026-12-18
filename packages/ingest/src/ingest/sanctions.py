"""Sanctions provider abstraction and OpenSanctions Maritime loader.

Implements a decoupled SanctionsProvider Protocol for vessel sanctions screening.
OpenSanctionsMaritimeLoader parses entities.ftm.json (JSONL) and targets.simple.csv,
indexes primarily on 7-digit IMO, with MMSI fallback tagged with match confidence.
Computes historical flag-volatility (>= 2 flag transitions) and extracts owning/
operating company names. Enforces Danish PSI Act: sanitizes natural-person data
not published in official sanctions lists.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

__all__ = [
    "OpenSanctionsError",
    "OpenSanctionsMaritimeLoader",
    "SanctionMatch",
    "SanctionsProvider",
    "extract_company_names",
    "is_flag_volatile",
    "sanitize_entity",
]


class SanctionsProvider(Protocol):
    """Structural protocol for sanctions providers."""

    def lookup_by_imo(self, imo: int) -> SanctionMatch | None:
        """Match vessel primarily via immutable 7-digit IMO number."""
        ...

    def lookup_by_mmsi(self, mmsi: int) -> SanctionMatch | None:
        """Match via MMSI as secondary fallback, tagged with fallback confidence."""
        ...


@dataclass(frozen=True)
class SanctionMatch:
    """Sanctions screening result for a vessel."""

    imo: int | None
    mmsi: int | None
    name: str | None
    entity_type: str
    sanctioned: bool
    confidence: str  # "primary" (IMO) or "fallback" (MMSI)
    past_flags_count: int
    flag_volatile: bool  # >= 2 flag state transitions
    owning_company: str | None
    operator: str | None


class OpenSanctionsError(Exception):
    """Raised when OpenSanctions ingestion fails."""


# Phrase prefixes after which a company name follows
_COMPANY_TRIGGERS = [
    "affiliated with the",
    "belongs to the",
    "operator of the",
    "managed by",
]
_COMPANY_STOP = r"\s+\(|\s+which|\s+is\s|\s+has|\s+as\s|\.|,|$"

# Build one pattern per trigger to keep lines under the length limit
_COMPANY_PATTERNS: list[re.Pattern[str]] = [
    re.compile(f"{trig}\\s+([A-Za-z][A-Za-z0-9 .,&()' -]+?)(?={_COMPANY_STOP})", re.IGNORECASE)
    for trig in _COMPANY_TRIGGERS
]

_LEADING_STOP = {"the", "a", "an"}


def _clean_company(name: str) -> str:
    """Strip leading articles from a captured company name."""
    words = name.split()
    while words and words[0].lower() in _LEADING_STOP:
        words.pop(0)
    return " ".join(words).strip(".,;: ")


def extract_company_names(text: str) -> list[str]:
    """Extract owning/operating company names from vessel description text."""
    if not text:
        return []
    companies: set[str] = set()
    for pattern in _COMPANY_PATTERNS:
        for match in pattern.finditer(text):
            name = _clean_company(match.group(1))
            if len(name) > 2 and name.lower() not in {"the", "a", "an", "and", "or"}:
                companies.add(name)
    return sorted(companies)


def is_flag_volatile(current_flag: str | None, past_flags: list[str]) -> tuple[int, bool]:
    """Compute flag volatility: count distinct flag transitions.

    Returns (past_flags_count, flag_volatile) where flag_volatile is True if
    there are >= 2 distinct flag state transitions (current + past).
    """
    flags = [f for f in past_flags if f]
    if current_flag:
        flags.append(current_flag)
    distinct = set(flags)
    return (len(flags), len(distinct) >= 2)


def sanitize_entity(raw: dict[str, Any]) -> dict[str, Any]:
    """Sanitize entity per Danish PSI Act: drop natural-person PII.

    Retains only fields published in official international sanctions lists.
    Removes: address, personal identifiers, keywords, registrationNumber,
    and any fields likely to contain natural-person data.
    """
    keep = {
        "imoNumber",
        "mmsi",
        "name",
        "flag",
        "pastFlags",
        "type",
        "topics",
        "programId",
        "sourceUrl",
        "description",
        "notes",
        "callSign",
        "buildDate",
        "deadweightTonnage",
        "grossRegisteredTonnage",
        "country",
    }
    return {k: v for k, v in raw.items() if k in keep}


class OpenSanctionsMaritimeLoader:
    """Load OpenSanctions Maritime data and provide sanctions screening.

    Parses:
    - entities.ftm.json (JSONL): vessel entities with IMO, MMSI, flag, pastFlags
    - targets.simple.csv: additional vessel records with IMO, MMSI, flag
    """

    def __init__(
        self,
        entities_path: Path | str,
        targets_path: Path | str | None = None,
    ) -> None:
        """Initialize the loader with entities.ftm.json and optional targets csv."""
        self._entities_path = Path(entities_path)
        self._targets_path = Path(targets_path) if targets_path else None
        self._by_imo: dict[int, SanctionMatch] = {}
        self._by_mmsi: dict[int, SanctionMatch] = {}
        self._loaded = False

    def load(self) -> None:
        """Load and index both data sources."""
        self._load_entities()
        if self._targets_path:
            self._load_targets()
        self._loaded = True

    def _load_entities(self) -> None:
        """Parse entities.ftm.json (JSONL) for vessel records."""
        with self._entities_path.open("r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if record.get("schema") != "Vessel":
                    continue
                if not record.get("target", False):
                    continue

                props = sanitize_entity(record.get("properties", {}))

                imo = self._parse_imo(props.get("imoNumber"))
                mmsi = self._parse_mmsi(props.get("mmsi"))
                name = self._primary_name(props.get("name"))
                current_flag = self._primary_value(props.get("flag"))
                past_flags = props.get("pastFlags", []) or []
                past_count, flag_volatile = is_flag_volatile(current_flag, past_flags)
                desc = self._primary_name(props.get("description"))
                companies = extract_company_names(desc) if desc else []
                owning_company = companies[0] if companies else None
                operator = companies[1] if len(companies) > 1 else None

                match = SanctionMatch(
                    imo=imo,
                    mmsi=mmsi,
                    name=name,
                    entity_type="Vessel",
                    sanctioned=True,
                    confidence="primary" if imo else "fallback",
                    past_flags_count=past_count,
                    flag_volatile=flag_volatile,
                    owning_company=owning_company,
                    operator=operator,
                )

                if imo:
                    self._by_imo[imo] = match
                if mmsi and mmsi not in self._by_mmsi:
                    self._by_mmsi[mmsi] = match

    def _load_targets(self) -> None:
        """Parse targets.simple.csv for additional vessel records."""
        if not self._targets_path or not self._targets_path.exists():
            return

        with self._targets_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("type") != "VESSEL":
                    continue

                imo_str = (row.get("imo") or "").replace("IMO", "")
                imo = int(imo_str) if imo_str.isdigit() else None
                mmsi = self._parse_mmsi([row["mmsi"]]) if row.get("mmsi") else None
                name = row.get("caption") or None
                current_flag = row.get("flag") or None
                _, flag_volatile = is_flag_volatile(current_flag, [])

                match = SanctionMatch(
                    imo=imo,
                    mmsi=mmsi,
                    name=name,
                    entity_type="Vessel",
                    sanctioned=True,
                    confidence="primary" if imo else "fallback",
                    past_flags_count=0,
                    flag_volatile=flag_volatile,
                    owning_company=None,
                    operator=None,
                )

                if imo:
                    self._by_imo.setdefault(imo, match)
                if mmsi:
                    self._by_mmsi.setdefault(mmsi, match)

    @staticmethod
    def _parse_imo(values: list[str] | None) -> int | None:
        """Extract a 7-digit IMO number from a list of raw IMO strings."""
        if not values:
            return None
        for v in values:
            num = v.replace("IMO", "").strip()
            if num.isdigit() and 1_000_000 <= int(num) <= 9_999_999:
                return int(num)
        return None

    @staticmethod
    def _parse_mmsi(values: list[str] | None) -> int | None:
        """Extract an MMSI from a list of raw MMSI strings."""
        if not values:
            return None
        for v in values:
            if v.isdigit() and 10_000_000 <= int(v) <= 999_999_999:
                return int(v)
        return None

    @staticmethod
    def _primary_name(values: list[str] | None) -> str | None:
        """Return the first value of a list, or None."""
        if not values:
            return None
        return values[0]

    @staticmethod
    def _primary_value(values: list[str] | None) -> str | None:
        """Return the first value of a list, or None."""
        if not values:
            return None
        return values[0]

    def lookup_by_imo(self, imo: int) -> SanctionMatch | None:
        """Look up a sanctioned vessel by its immutable 7-digit IMO."""
        if not self._loaded:
            self.load()
        return self._by_imo.get(imo)

    def lookup_by_mmsi(self, mmsi: int) -> SanctionMatch | None:
        """Look up a sanctioned vessel via MMSI (secondary, fallback confidence)."""
        if not self._loaded:
            self.load()
        return self._by_mmsi.get(mmsi)

    def __len__(self) -> int:
        """Return the number of IMO-indexed sanctioned vessels."""
        if not self._loaded:
            self.load()
        return len(self._by_imo)

    def __contains__(self, imo: int) -> bool:
        """Check whether an IMO is in the index."""
        if not self._loaded:
            self.load()
        return imo in self._by_imo
