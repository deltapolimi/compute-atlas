from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class SourceInfo:
    name: str
    source_url: str
    license: str
    source_type: str
    citation: str
    last_updated: date | None = None


@dataclass(frozen=True)
class OrgLink:
    name: str
    role: str
    confidence: str | None = None


@dataclass
class AssetRecord:
    external_id: str
    name: str
    asset_type: str
    raw: dict[str, Any]
    country: str | None = None
    city: str | None = None
    address: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    coordinate_precision: str | None = None
    status: str | None = None
    h100_equivalents: Decimal | None = None
    power_mw: Decimal | None = None
    chip_types: str | None = None
    chip_count: int | None = None
    capital_cost_usd_bn: Decimal | None = None
    first_operational_date: date | None = None
    record_url: str | None = None
    organizations: list[OrgLink] = field(default_factory=list)
