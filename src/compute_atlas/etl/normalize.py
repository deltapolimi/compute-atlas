import csv
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pycountry

_COUNTRY_OVERRIDES = {
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "south korea": "KR",
    "korea": "KR",
    "russia": "RU",
    "taiwan": "TW",
    "vietnam": "VN",
    "czechia": "CZ",
    "hong kong": "HK",
    "philippines (the)": "PH",
    "uk": "GB",
    "united kingdom": "GB",
    "turkey": "TR",
    "iran": "IR",
}

_CONFIDENCE_TAG = re.compile(r"#\s*(confident|likely|speculative)\b", re.IGNORECASE)
_LEGAL_SUFFIXES = re.compile(
    r"[,.]?\s+(inc|corp|corporation|co|company|ltd|limited|llc|plc|gmbh|ag|sa|s\.a|s\.p\.a|spa)\.?$",
    re.IGNORECASE,
)


def country_code(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    text = value.strip()
    override = _COUNTRY_OVERRIDES.get(text.casefold())
    if override:
        return override
    if len(text) == 2 and pycountry.countries.get(alpha_2=text.upper()):
        return text.upper()
    try:
        match = pycountry.countries.lookup(text)
    except LookupError:
        try:
            match = pycountry.countries.search_fuzzy(text)[0]
        except LookupError:
            return None
    code: str = match.alpha_2
    return code


def country_name(code: str | None) -> str | None:
    if not code:
        return None
    match = pycountry.countries.get(alpha_2=code)
    if match is None:
        return code
    name: str = getattr(match, "common_name", None) or match.name
    return name


def parse_tagged_list(value: str | None) -> list[tuple[str, str | None]]:
    """Split 'A #confident, B #likely' into [(A, confident), (B, likely)]."""
    if not value:
        return []
    items: list[tuple[str, str | None]] = []
    for part in value.split(","):
        tag = _CONFIDENCE_TAG.search(part)
        name = _CONFIDENCE_TAG.sub("", part).strip()
        if name:
            items.append((name, tag.group(1).lower() if tag else None))
    return items


def org_key(name: str) -> str:
    text = re.sub(r"\s+", " ", name).strip()
    previous = None
    while previous != text:
        previous = text
        text = _LEGAL_SUFFIXES.sub("", text).strip()
    return re.sub(r"[^\w]+", "", text.casefold())


class OrgNames:
    """Maps spellings to one display name, using an alias file plus key normalization."""

    def __init__(self, aliases: dict[str, str] | None = None) -> None:
        self._canonical: dict[str, str] = {}
        for alias, canonical in (aliases or {}).items():
            self._canonical[org_key(alias)] = canonical
            self._canonical.setdefault(org_key(canonical), canonical)

    @classmethod
    def from_file(cls, path: Path) -> "OrgNames":
        aliases: dict[str, str] = {}
        if path.exists():
            with path.open(encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    if row.get("alias") and row.get("canonical"):
                        aliases[row["alias"].strip()] = row["canonical"].strip()
        return cls(aliases)

    def display(self, name: str) -> str:
        key = org_key(name)
        if key not in self._canonical:
            self._canonical[key] = re.sub(r"\s+", " ", name).strip()
        return self._canonical[key]

    def is_known(self, name: str) -> bool:
        return org_key(name) in self._canonical


def to_decimal(value: str | None) -> Decimal | None:
    if value is None or not str(value).strip():
        return None
    try:
        number = Decimal(str(value).strip().replace(",", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def to_int(value: str | None) -> int | None:
    number = to_decimal(value)
    return int(number) if number is not None else None


def to_date(value: str | None) -> date | None:
    if not value or not value.strip():
        return None
    text = value.strip()
    for length, pattern in ((10, "%Y-%m-%d"), (7, "%Y-%m"), (4, "%Y")):
        try:
            return datetime.strptime(text[:length], pattern).date()
        except ValueError:
            continue
    return None


def clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None
