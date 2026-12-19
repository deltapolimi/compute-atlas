import csv
import hashlib
import io
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal

from compute_atlas.etl.fetch import fetch_text
from compute_atlas.etl.loaders.base import LoadContext, Loader, locate
from compute_atlas.etl.loaders.epoch_data_centers import page_updated
from compute_atlas.etl.normalize import (
    clean,
    country_code,
    to_date,
    to_decimal,
    to_int,
)
from compute_atlas.etl.records import AssetRecord, OrgLink, SourceInfo

PAGE_URL = "https://epoch.ai/data/ai-supercomputers"
SOURCE = SourceInfo(
    name="Epoch AI - GPU Clusters",
    source_url=PAGE_URL,
    license="CC BY 4.0",
    source_type="dataset",
    citation='Epoch AI, "Data on GPU clusters". Published online at epoch.ai. '
    "Retrieved from https://epoch.ai/data/ai-supercomputers",
)


def external_ids(rows: list[dict[str, str]]) -> list[str]:
    """Stable ids: the name when unique, otherwise name + hash of the row (+ occurrence)."""
    name_counts = Counter(row["Name"].strip() for row in rows)
    seen: Counter[str] = Counter()
    ids = []
    for row in rows:
        name = row["Name"].strip()
        if name_counts[name] == 1:
            ids.append(name)
            continue
        digest = hashlib.sha1(
            "|".join(f"{key}={value}" for key, value in sorted(row.items())).encode()
        ).hexdigest()[:12]
        candidate = f"{name}#{digest}"
        seen[candidate] += 1
        ids.append(candidate if seen[candidate] == 1 else f"{candidate}-{seen[candidate]}")
    return ids


def split_names(value: str | None) -> list[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


class EpochGpuClusters(Loader):
    key = "epoch-gpu-clusters"
    description = "Epoch AI GPU clusters / AI supercomputers (no longer updated since March 2026)"

    def sources(self, ctx: LoadContext) -> list[SourceInfo]:
        updated = None
        if ctx.settings.epoch_gpu_clusters_url.startswith("http"):
            updated = page_updated(PAGE_URL, ctx.settings.http_user_agent)
        return [replace(SOURCE, last_updated=updated)]

    def extract(self, ctx: LoadContext) -> Iterator[tuple[str, AssetRecord]]:
        text = fetch_text(ctx.settings.epoch_gpu_clusters_url, ctx.settings)
        rows = [row for row in csv.DictReader(io.StringIO(text)) if clean(row.get("Name"))]
        ids = external_ids(rows)

        owners_in_file = {owner for row in rows for owner in split_names(row.get("Owner"))}
        for owner in owners_in_file:
            ctx.orgs.display(owner)

        for row, record_id in zip(rows, ids, strict=True):
            name = row["Name"].strip()
            country = country_code(row.get("Country"))
            latitude = to_decimal(row.get("latitude"))
            longitude = to_decimal(row.get("longitude"))
            precision = "address" if latitude is not None and longitude is not None else None
            if precision is None:
                point = locate(ctx, clean(row.get("Location")), country)
                if point:
                    latitude, longitude, precision = (
                        point.latitude,
                        point.longitude,
                        point.precision,
                    )

            status = "operational"
            if clean(row.get("Decommissioned Date (if applicable)")):
                status = "decommissioned"

            chips = [
                chip
                for chip in (
                    clean(row.get("Chip type (primary)")),
                    clean(row.get("Chip type (secondary)")),
                )
                if chip
            ]
            cost = to_decimal(row.get("Hardware Cost"))
            links = [
                OrgLink(ctx.orgs.display(owner), "owner") for owner in split_names(row.get("Owner"))
            ]
            links += [
                OrgLink(ctx.orgs.display(user), "user")
                for user in split_names(row.get("Users"))
                if ctx.orgs.is_known(user)
            ]
            yield (
                SOURCE.name,
                AssetRecord(
                    external_id=record_id,
                    name=name,
                    asset_type="gpu_cluster",
                    raw=row,
                    country=country,
                    address=clean(row.get("Location")),
                    latitude=latitude,
                    longitude=longitude,
                    coordinate_precision=precision,
                    status=status,
                    h100_equivalents=to_decimal(row.get("H100 equivalents")),
                    power_mw=to_decimal(row.get("Power Capacity (MW)")),
                    chip_types=", ".join(chips) or None,
                    chip_count=to_int(row.get("Total number of AI chips")),
                    capital_cost_usd_bn=(cost / Decimal(1_000_000_000))
                    if cost is not None
                    else None,
                    first_operational_date=to_date(row.get("First Operational Date")),
                    record_url=clean(row.get("Source 1")) or PAGE_URL,
                    organizations=links,
                ),
            )
