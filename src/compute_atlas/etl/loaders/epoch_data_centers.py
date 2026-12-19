import csv
import io
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, datetime

import httpx

from compute_atlas.etl.fetch import fetch_text
from compute_atlas.etl.loaders.base import LoadContext, Loader, locate
from compute_atlas.etl.normalize import (
    clean,
    country_code,
    parse_tagged_list,
    to_date,
    to_decimal,
)
from compute_atlas.etl.records import AssetRecord, OrgLink, SourceInfo

PAGE_URL = "https://epoch.ai/data/ai-data-centers"
SOURCE = SourceInfo(
    name="Epoch AI - AI Data Centers",
    source_url=PAGE_URL,
    license="CC BY 4.0",
    source_type="dataset",
    citation='Epoch AI, "AI data centers". Published online at epoch.ai. '
    "Retrieved from https://epoch.ai/data/ai-data-centers",
)

_UPDATED = re.compile(r"Updated\s+([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),\s+(\d{4})")


def page_updated(url: str, user_agent: str) -> date | None:
    try:
        html = httpx.get(url, headers={"User-Agent": user_agent}, timeout=30).text
    except httpx.HTTPError:
        return None
    match = _UPDATED.search(html)
    if not match:
        return None
    month, day, year = match.groups()
    for pattern in ("%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(f"{month[:3]} {day} {year}", pattern).date()
        except ValueError:
            continue
    return None


def timeline_summary(rows: list[dict[str, str]], today: date) -> tuple[str | None, date | None]:
    """Status and first operational date from Epoch's dated timeline rows."""
    dated = sorted(
        ((to_date(row.get("Date")), row) for row in rows if to_date(row.get("Date"))),
        key=lambda item: item[0] or date.min,
    )
    if not dated:
        return None, None

    def running(row: dict[str, str]) -> bool:
        power = to_decimal(row.get("Power (MW)")) or 0
        buildings = to_decimal(row.get("Buildings operational")) or 0
        return power > 0 or buildings > 0

    first_running = next((day for day, row in dated if running(row)), None)
    past = [(day, row) for day, row in dated if day and day <= today]
    if first_running and first_running <= today:
        return "operational", first_running
    if past:
        return "under_construction", None
    return "planned", None


class EpochDataCenters(Loader):
    key = "epoch-data-centers"
    description = "Epoch AI large AI data centers (with timelines for status and dates)"

    def sources(self, ctx: LoadContext) -> list[SourceInfo]:
        updated = None
        if ctx.settings.epoch_data_centers_url.startswith("http"):
            updated = page_updated(PAGE_URL, ctx.settings.http_user_agent)
        return [replace(SOURCE, last_updated=updated)]

    def extract(self, ctx: LoadContext) -> Iterator[tuple[str, AssetRecord]]:
        settings = ctx.settings
        sites = list(
            csv.DictReader(io.StringIO(fetch_text(settings.epoch_data_centers_url, settings)))
        )
        timelines: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in csv.DictReader(io.StringIO(fetch_text(settings.epoch_timelines_url, settings))):
            timelines[row.get("Data center", "").strip()].append(row)

        today = date.today()
        for row in sites:
            name = clean(row.get("Name"))
            if not name:
                continue
            country = country_code(row.get("Country"))
            address = clean(row.get("Address"))
            status, first_operational = timeline_summary(timelines.get(name, []), today)
            power = to_decimal(row.get("Current power (MW)"))
            if power and power > 0 and status != "operational":
                status = "operational"

            point = locate(ctx, address, country)

            links = [
                OrgLink(ctx.orgs.display(org), "owner", confidence)
                for org, confidence in parse_tagged_list(row.get("Owner"))
            ] + [
                OrgLink(ctx.orgs.display(org), "user", confidence)
                for org, confidence in parse_tagged_list(row.get("Users"))
            ]
            yield (
                SOURCE.name,
                AssetRecord(
                    external_id=name,
                    name=name,
                    asset_type="data_center",
                    raw={"site": row, "timeline": timelines.get(name, [])},
                    country=country,
                    address=address,
                    latitude=point.latitude if point else None,
                    longitude=point.longitude if point else None,
                    coordinate_precision=point.precision if point else None,
                    status=status,
                    h100_equivalents=to_decimal(row.get("Current H100 equivalents")),
                    power_mw=power,
                    chip_types=clean(row.get("Current chip types")),
                    capital_cost_usd_bn=to_decimal(
                        row.get("Current total capital cost (2025 USD billions)")
                    ),
                    first_operational_date=first_operational,
                    record_url=PAGE_URL,
                    organizations=links,
                ),
            )
