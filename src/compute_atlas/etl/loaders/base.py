from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from typing import ClassVar

from compute_atlas.config import Settings
from compute_atlas.etl.geocode import GeocodeCache, GeoPoint
from compute_atlas.etl.normalize import OrgNames, country_name
from compute_atlas.etl.records import AssetRecord, SourceInfo


@dataclass
class LoadContext:
    settings: Settings
    orgs: OrgNames
    geocoder: GeocodeCache


class Loader(ABC):
    """One source of assets. Each loader owns its own field mapping."""

    key: ClassVar[str]
    description: ClassVar[str]

    @abstractmethod
    def sources(self, ctx: LoadContext) -> list[SourceInfo]: ...

    @abstractmethod
    def extract(self, ctx: LoadContext) -> Iterator[tuple[str, AssetRecord]]:
        """Yield (source name, record) pairs."""


def locate(ctx: LoadContext, place: str | None, country: str | None) -> GeoPoint | None:
    """Geocode a free-text place, falling back to a broader query and then to the country."""
    name = country_name(country) if country else None
    queries: list[str] = []
    if place:
        text = " ".join(place.split())
        if name and not text.casefold().endswith(name.casefold()):
            text = f"{text}, {name}"
        queries.append(text)
        parts = [part.strip() for part in text.split(",") if part.strip()]
        if len(parts) > 2:
            queries.append(", ".join(parts[1:]))
    if name:
        queries.append(name)
    for query in queries:
        point = ctx.geocoder.lookup(query)
        if point is not None:
            return point
    return None
