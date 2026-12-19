"""Full-dataset downloads written after every ETL run."""

import csv
import io
import json
import shutil
import tempfile
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, select

from compute_atlas import queries
from compute_atlas.etl.normalize import country_name
from compute_atlas.schema import data_centers, entity_organizations, organizations, sources

ASSET_COLUMNS = [
    "id",
    "type",
    "name",
    "status",
    "country_code",
    "country",
    "city",
    "address",
    "latitude",
    "longitude",
    "coordinate_precision",
    "h100_equivalents",
    "power_mw",
    "chip_types",
    "chip_count",
    "capital_cost_usd_bn",
    "first_operational_date",
    "owners",
    "users",
    "providers",
    "sources",
]


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def collect(engine: Engine) -> dict[str, Any]:
    with engine.connect() as conn:
        assets = list(conn.execute(select(data_centers).order_by(data_centers.c.data_center_id)))
        ids = [row.data_center_id for row in assets]
        links = queries.links_for_assets(conn, ids)
        asset_sources = queries.sources_for_assets(conn, ids)
        orgs = list(conn.execute(select(organizations).order_by(organizations.c.organization_id)))
        link_rows = list(
            conn.execute(
                select(entity_organizations).order_by(entity_organizations.c.entity_organization_id)
            )
        )
        source_rows = list(conn.execute(select(sources).order_by(sources.c.source_id)))

    asset_items = []
    for row in assets:
        item_links = links.get(row.data_center_id, [])
        item_sources = asset_sources.get(row.data_center_id, [])
        asset_items.append(
            {
                "id": row.data_center_id,
                "type": row.asset_type,
                "name": row.name,
                "status": row.status,
                "country_code": row.country,
                "country": country_name(row.country),
                "city": row.city,
                "address": row.address,
                "latitude": _plain(row.latitude),
                "longitude": _plain(row.longitude),
                "coordinate_precision": row.coordinate_precision,
                "h100_equivalents": _plain(row.h100_equivalents),
                "power_mw": _plain(row.power_mw),
                "chip_types": row.chip_types,
                "chip_count": row.chip_count,
                "capital_cost_usd_bn": _plain(row.capital_cost_usd_bn),
                "first_operational_date": _plain(row.first_operational_date),
                "owners": [link["name"] for link in item_links if link["role"] == "owner"],
                "users": [link["name"] for link in item_links if link["role"] == "user"],
                "providers": [link["name"] for link in item_links if link["role"] == "provider"],
                "sources": [source["name"] for source in item_sources],
            }
        )
    return {
        "data_centers": asset_items,
        "organizations": [
            {
                "id": row.organization_id,
                "name": row.name,
                "website": row.website,
                "country": row.country,
                "parent_organization_id": row.parent_organization_id,
            }
            for row in orgs
        ],
        "links": [
            {
                "data_center_id": row.data_center_id,
                "organization_id": row.organization_id,
                "role": row.role,
                "confidence": row.confidence,
            }
            for row in link_rows
        ],
        "sources": [
            {
                "id": row.source_id,
                "name": row.name,
                "url": row.source_url,
                "license": row.license,
                "type": row.source_type,
                "citation": row.citation,
                "last_updated": _plain(row.last_updated),
            }
            for row in source_rows
        ],
    }


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: Any) -> Any:
    """Keep spreadsheet apps from running source text as a formula."""
    if isinstance(value, list):
        value = "; ".join(str(item) for item in value)
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def _csv(rows: list[dict[str, Any]], columns: list[str]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: safe_cell(value) for key, value in row.items()})
    return buffer.getvalue()


def attribution_text(source_list: list[dict[str, Any]], generated_at: str) -> str:
    lines = [
        "# Compute Atlas data export",
        "",
        f"Generated: {generated_at}",
        "",
        "This export combines data from the sources below. Each source keeps its own licence",
        "and must be credited when you reuse the data.",
        "",
    ]
    for source in source_list:
        lines.append(
            f"- **{source['name']}** ({source['license']}): {source['citation']}. {source['url']}"
        )
    lines.append("")
    lines.append(
        "Coordinates marked with a precision other than `exact`/`address` are approximate."
    )
    return "\n".join(lines) + "\n"


def write_exports(engine: Engine, directory: Path) -> list[Path]:
    data = collect(engine)
    generated_at = datetime.now(UTC).isoformat(timespec="seconds")
    files = {
        "data_centers.csv": _csv(data["data_centers"], ASSET_COLUMNS),
        "organizations.csv": _csv(
            data["organizations"], ["id", "name", "website", "country", "parent_organization_id"]
        ),
        "links.csv": _csv(
            data["links"], ["data_center_id", "organization_id", "role", "confidence"]
        ),
        "sources.csv": _csv(
            data["sources"], ["id", "name", "url", "license", "type", "citation", "last_updated"]
        ),
        "compute-atlas.json": json.dumps(
            {"generated_at": generated_at, **data}, ensure_ascii=False, indent=1
        ),
        "ATTRIBUTION.md": attribution_text(data["sources"], generated_at),
    }
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        staged = Path(staging)
        for name, content in files.items():
            (staged / name).write_text(content, encoding="utf-8")
        with zipfile.ZipFile(staged / "compute-atlas.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                archive.write(staged / name, arcname=name)
        written = []
        for path in sorted(staged.iterdir()):
            target = directory / path.name
            shutil.move(path, target)
            written.append(target)
    return written
