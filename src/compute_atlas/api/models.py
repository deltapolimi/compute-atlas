from datetime import date, datetime

from pydantic import BaseModel, Field


class Country(BaseModel):
    code: str = Field(examples=["IT"])
    name: str = Field(examples=["Italy"])


class Location(BaseModel):
    latitude: float
    longitude: float
    precision: str | None = Field(
        description="How exact the point is: address, city, area or country", examples=["city"]
    )


class Metrics(BaseModel):
    h100_equivalents: float | None = None
    power_mw: float | None = None
    chip_types: list[str] = []
    chip_count: int | None = None
    capital_cost_usd_bn: float | None = None


class OrganizationLink(BaseModel):
    id: int
    name: str
    role: str = Field(examples=["owner"])
    confidence: str | None = Field(default=None, examples=["confident"])


class SourceRef(BaseModel):
    id: int
    name: str
    url: str | None
    license: str | None
    citation: str | None
    record_url: str | None
    retrieved_at: datetime | None
    source_last_updated: date | None


class Asset(BaseModel):
    id: int
    type: str = Field(examples=["data_center"])
    name: str
    status: str | None
    country: Country | None
    city: str | None
    address: str | None
    location: Location | None
    metrics: Metrics
    first_operational_date: date | None
    organizations: list[OrganizationLink]
    sources: list[SourceRef]
    last_updated: datetime | None


class Attribution(BaseModel):
    source: str
    license: str | None
    citation: str | None
    url: str | None


class PageMeta(BaseModel):
    total: int
    limit: int
    offset: int
    next: str | None
    prev: str | None


class Page[T](BaseModel):
    data: list[T]
    meta: PageMeta
    attribution: list[Attribution]


class OrganizationRef(BaseModel):
    id: int
    name: str


class RoleCounts(BaseModel):
    owner: int = 0
    user: int = 0
    provider: int = 0


class TypeTotals(BaseModel):
    count: int
    power_mw: float | None = None
    h100_equivalents: float | None = None


class OrganizationStats(BaseModel):
    assets_by_role: RoleCounts
    owned: dict[str, TypeTotals] = Field(
        description="Owned assets per type. Data centers and GPU clusters come from different "
        "datasets and can describe the same site, so they are not added together."
    )


class Organization(BaseModel):
    id: int
    name: str
    website: str | None
    country: Country | None
    parent: OrganizationRef | None
    stats: OrganizationStats
    sources: list[SourceRef]
    last_updated: datetime | None


class AssetSummary(BaseModel):
    id: int
    name: str
    type: str
    country: Country | None
    status: str | None
    power_mw: float | None
    h100_equivalents: float | None


class OrganizationAsset(AssetSummary):
    role: str
    confidence: str | None


class OrganizationDetail(Organization):
    assets: list[OrganizationAsset]
    children: list[OrganizationRef]


class Item[T](BaseModel):
    data: T
    attribution: list[Attribution]


class CountrySummary(BaseModel):
    code: str
    name: str
    totals: dict[str, TypeTotals] = Field(
        description="Per asset type. Data centers and GPU clusters come from different "
        "datasets and can describe the same site, so they are not added together."
    )


class OwnerShare(BaseModel):
    id: int
    name: str
    asset_type: str
    assets: int
    power_mw: float | None
    h100_equivalents: float | None


class CountryDetail(CountrySummary):
    top_owners: list[OwnerShare]


class Source(BaseModel):
    id: int
    name: str
    url: str | None
    license: str | None
    type: str | None
    citation: str | None
    last_updated: date | None
    assets: int
    last_retrieved_at: datetime | None


class SearchResults(BaseModel):
    assets: list[AssetSummary] = []
    organizations: list[OrganizationRef] = []
    countries: list[Country] = []


class ExportFile(BaseModel):
    name: str
    size_bytes: int
    generated_at: datetime
    url: str


class Health(BaseModel):
    status: str
    database: str
