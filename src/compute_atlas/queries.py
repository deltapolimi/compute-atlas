"""Read queries shared by the API and the exports."""

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from sqlalchemy import Connection, func, select

from compute_atlas.schema import entity_organizations, organizations, source_records, sources


def _source_rows(conn: Connection, column: Any, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    if not ids:
        return {}
    ranked = (
        select(
            column.label("owner_id"),
            source_records.c.source_id,
            source_records.c.source_record_url,
            source_records.c.last_seen_at,
            func.row_number()
            .over(
                partition_by=(column, source_records.c.source_id),
                order_by=source_records.c.retrieved_at.desc(),
            )
            .label("rank"),
        )
        .where(column.in_(ids))
        .subquery()
    )
    rows = conn.execute(
        select(
            ranked.c.owner_id,
            ranked.c.source_record_url,
            ranked.c.last_seen_at,
            sources.c.source_id,
            sources.c.name,
            sources.c.source_url,
            sources.c.license,
            sources.c.citation,
            sources.c.last_updated,
        )
        .join(sources, sources.c.source_id == ranked.c.source_id)
        .where(ranked.c.rank == 1)
        .order_by(ranked.c.owner_id, sources.c.name)
    )
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row.owner_id].append(
            {
                "id": row.source_id,
                "name": row.name,
                "url": row.source_url,
                "license": row.license,
                "citation": row.citation,
                "record_url": row.source_record_url,
                "retrieved_at": row.last_seen_at,
                "source_last_updated": row.last_updated,
            }
        )
    return grouped


def sources_for_assets(conn: Connection, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    return _source_rows(conn, source_records.c.data_center_id, ids)


def sources_for_organizations(conn: Connection, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    return _source_rows(conn, source_records.c.organization_id, ids)


def links_for_assets(conn: Connection, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    if not ids:
        return {}
    rows = conn.execute(
        select(
            entity_organizations.c.data_center_id,
            entity_organizations.c.role,
            entity_organizations.c.confidence,
            organizations.c.organization_id,
            organizations.c.name,
        )
        .join(
            organizations, organizations.c.organization_id == entity_organizations.c.organization_id
        )
        .where(entity_organizations.c.data_center_id.in_(ids))
        .order_by(entity_organizations.c.role, organizations.c.name)
    )
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row.data_center_id].append(
            {
                "id": row.organization_id,
                "name": row.name,
                "role": row.role,
                "confidence": row.confidence,
            }
        )
    return grouped


def attribution(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[int, dict[str, Any]] = {}
    for item in items:
        for source in item.get("sources", []):
            seen.setdefault(
                source["id"],
                {
                    "source": source["name"],
                    "license": source["license"],
                    "citation": source["citation"],
                    "url": source["url"],
                },
            )
    return sorted(seen.values(), key=lambda entry: str(entry["source"]))
