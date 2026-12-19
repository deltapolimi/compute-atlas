import csv
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx

from compute_atlas.config import Settings

FIELDS = ["query", "latitude", "longitude", "precision", "display_name", "provider", "retrieved_at"]

_CITY_TYPES = {"city", "town", "village", "municipality", "suburb", "hamlet", "borough"}
_AREA_TYPES = {"state", "county", "region", "province", "district", "state_district"}


@dataclass(frozen=True)
class GeoPoint:
    latitude: Decimal
    longitude: Decimal
    precision: str


class GeocodeCache:
    """Reviewed geocoding results kept in a CSV file in the repository."""

    def __init__(self, path: Path, settings: Settings) -> None:
        self.path = path
        self.settings = settings
        self.rows: dict[str, dict[str, str]] = {}
        self._last_request = 0.0
        if path.exists():
            with path.open(encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    self.rows[row["query"]] = row
        self.dirty = False

    def lookup(self, query: str) -> GeoPoint | None:
        row = self.rows.get(query)
        if row is None and self.settings.geocode_online:
            row = self._request(query)
        if not row or not row.get("latitude"):
            return None
        return GeoPoint(Decimal(row["latitude"]), Decimal(row["longitude"]), row["precision"])

    def _request(self, query: str) -> dict[str, str]:
        wait = self.settings.geocoder_min_interval_seconds - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        response = httpx.get(
            self.settings.geocoder_url,
            params={"q": query, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": self.settings.http_user_agent},
            timeout=self.settings.http_timeout_seconds,
        )
        response.raise_for_status()
        results = response.json()
        row = {key: "" for key in FIELDS}
        row["query"] = query
        row["provider"] = "nominatim"
        row["retrieved_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        if results:
            hit = results[0]
            row["latitude"] = f"{float(hit['lat']):.6f}"
            row["longitude"] = f"{float(hit['lon']):.6f}"
            row["precision"] = precision_for(hit.get("addresstype") or hit.get("type") or "")
            row["display_name"] = hit.get("display_name", "")
        self.rows[query] = row
        self.dirty = True
        return row

    def save(self) -> None:
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            for query in sorted(self.rows):
                writer.writerow({key: self.rows[query].get(key, "") for key in FIELDS})
        self.dirty = False


def precision_for(address_type: str) -> str:
    if address_type == "country":
        return "country"
    if address_type in _AREA_TYPES:
        return "area"
    if address_type in _CITY_TYPES:
        return "city"
    return "address"
