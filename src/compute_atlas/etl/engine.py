import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, and_, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from compute_atlas.config import Settings
from compute_atlas.etl.geocode import GeocodeCache
from compute_atlas.etl.loaders import LOADERS, LoadContext, Loader
from compute_atlas.etl.normalize import OrgNames, org_key
from compute_atlas.etl.records import AssetRecord, OrgLink, SourceInfo
from compute_atlas.schema import (
    data_centers,
    entity_organizations,
    organizations,
    source_records,
    sources,
)

log = logging.getLogger(__name__)

ORG_PREFIX = "org:"
MIN_KEEP_RATIO = 0.5


class LoadAborted(RuntimeError):
    pass


@dataclass
class LoadStats:
    loader: str
    records: int = 0
    inserted: int = 0
    updated: int = 0
    removed: int = 0
    new_versions: int = 0
    organizations: set[str] = field(default_factory=set)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def upsert_source(conn: Connection, info: SourceInfo) -> int:
    values: dict[str, Any] = {
        "source_url": info.source_url,
        "license": info.license,
        "source_type": info.source_type,
        "citation": info.citation,
    }
    if info.last_updated:
        values["last_updated"] = info.last_updated
    statement = (
        pg_insert(sources)
        .values(name=info.name, **values)
        .on_conflict_do_update(constraint="uq_sources_name", set_=values)
        .returning(sources.c.source_id)
    )
    return int(conn.execute(statement).scalar_one())


def organization_id(conn: Connection, name: str) -> int:
    statement = (
        pg_insert(organizations)
        .values(name=name)
        .on_conflict_do_nothing(constraint="uq_organizations_name")
        .returning(organizations.c.organization_id)
    )
    created = conn.execute(statement).scalar_one_or_none()
    if created is not None:
        return int(created)
    return int(
        conn.execute(
            select(organizations.c.organization_id).where(organizations.c.name == name)
        ).scalar_one()
    )


def latest_record(conn: Connection, source_id: int, external_id: str) -> Any:
    return conn.execute(
        select(source_records)
        .where(
            source_records.c.source_id == source_id,
            source_records.c.external_id == external_id,
        )
        .order_by(source_records.c.retrieved_at.desc(), source_records.c.source_record_id.desc())
        .limit(1)
    ).first()


def record_version(
    conn: Connection,
    *,
    source_id: int,
    external_id: str,
    raw: dict[str, Any],
    url: str | None,
    now: datetime,
    latest: Any,
    data_center_id: int | None = None,
    organization_id: int | None = None,
) -> bool:
    """Append a raw record when it changed; otherwise only mark it as seen again."""
    raw = _json_safe(raw)
    unchanged = (
        latest is not None
        and latest.raw_record == raw
        and latest.data_center_id == data_center_id
        and latest.organization_id == organization_id
    )
    if unchanged:
        conn.execute(
            update(source_records)
            .where(source_records.c.source_record_id == latest.source_record_id)
            .values(last_seen_at=now, source_record_url=url)
        )
        return False
    conn.execute(
        insert(source_records).values(
            source_id=source_id,
            external_id=external_id,
            data_center_id=data_center_id,
            organization_id=organization_id,
            source_record_url=url,
            raw_record=raw,
            retrieved_at=now,
            last_seen_at=now,
        )
    )
    return True


def _asset_values(record: AssetRecord) -> dict[str, Any]:
    return {
        "name": record.name[:255],
        "asset_type": record.asset_type,
        "country": record.country,
        "city": record.city,
        "address": record.address,
        "latitude": record.latitude,
        "longitude": record.longitude,
        "coordinate_precision": record.coordinate_precision,
        "status": record.status,
        "h100_equivalents": record.h100_equivalents,
        "power_mw": record.power_mw,
        "chip_types": record.chip_types,
        "chip_count": record.chip_count,
        "capital_cost_usd_bn": record.capital_cost_usd_bn,
        "first_operational_date": record.first_operational_date,
    }


def _write_links(
    conn: Connection,
    data_center_id: int,
    links: list[OrgLink],
    *,
    source_id: int,
    now: datetime,
    stats: LoadStats,
    seen_orgs: set[tuple[int, str]],
) -> None:
    conn.execute(
        delete(entity_organizations).where(entity_organizations.c.data_center_id == data_center_id)
    )
    for link in links:
        org_id = organization_id(conn, link.name[:255])
        stats.organizations.add(link.name)
        conn.execute(
            pg_insert(entity_organizations)
            .values(
                data_center_id=data_center_id,
                organization_id=org_id,
                role=link.role,
                confidence=link.confidence,
            )
            .on_conflict_do_nothing(constraint="uq_entity_organizations_link")
        )
        marker = (source_id, link.name)
        if marker in seen_orgs:
            continue
        seen_orgs.add(marker)
        external = f"{ORG_PREFIX}{org_key(link.name)}"
        record_version(
            conn,
            source_id=source_id,
            external_id=external,
            raw={"name": link.name},
            url=None,
            now=now,
            latest=latest_record(conn, source_id, external),
            organization_id=org_id,
        )


def _current_assets(conn: Connection, source_id: int) -> dict[str, int]:
    """external_id -> data_center_id for assets whose latest record belongs to this source."""
    ranked = (
        select(
            source_records.c.external_id,
            source_records.c.data_center_id,
            func.row_number()
            .over(
                partition_by=source_records.c.external_id,
                order_by=(
                    source_records.c.retrieved_at.desc(),
                    source_records.c.source_record_id.desc(),
                ),
            )
            .label("rank"),
        )
        .where(
            source_records.c.source_id == source_id,
            ~source_records.c.external_id.startswith(ORG_PREFIX),
        )
        .subquery()
    )
    rows = conn.execute(
        select(ranked.c.external_id, ranked.c.data_center_id).where(
            and_(ranked.c.rank == 1, ranked.c.data_center_id.is_not(None))
        )
    )
    return {row.external_id: int(row.data_center_id) for row in rows}


def run_loader(conn: Connection, loader: Loader, ctx: LoadContext) -> LoadStats:
    now = datetime.now(UTC)
    stats = LoadStats(loader=loader.key)
    source_ids = {info.name: upsert_source(conn, info) for info in loader.sources(ctx)}
    existing = {name: _current_assets(conn, sid) for name, sid in source_ids.items()}
    seen: dict[str, set[str]] = defaultdict(set)
    seen_orgs: set[tuple[int, str]] = set()

    for source_name, record in loader.extract(ctx):
        source_id = source_ids[source_name]
        if record.external_id in seen[source_name]:
            log.warning("duplicate external id %s in %s, skipped", record.external_id, source_name)
            continue
        seen[source_name].add(record.external_id)
        stats.records += 1

        latest = latest_record(conn, source_id, record.external_id)
        data_center_id = existing[source_name].get(record.external_id)
        values = _asset_values(record)
        if data_center_id is not None:
            conn.execute(
                update(data_centers)
                .where(data_centers.c.data_center_id == data_center_id)
                .values(**values)
            )
            stats.updated += 1
        else:
            data_center_id = int(
                conn.execute(
                    insert(data_centers).values(**values).returning(data_centers.c.data_center_id)
                ).scalar_one()
            )
            stats.inserted += 1

        if record_version(
            conn,
            source_id=source_id,
            external_id=record.external_id,
            raw=record.raw,
            url=record.record_url,
            now=now,
            latest=latest,
            data_center_id=data_center_id,
        ):
            stats.new_versions += 1
        _write_links(
            conn,
            data_center_id,
            record.organizations,
            source_id=source_id,
            now=now,
            stats=stats,
            seen_orgs=seen_orgs,
        )

    for source_name, current in existing.items():
        missing = {ext: dc for ext, dc in current.items() if ext not in seen[source_name]}
        if not missing:
            continue
        if len(seen[source_name]) < MIN_KEEP_RATIO * len(current):
            raise LoadAborted(
                f"{source_name}: only {len(seen[source_name])} of {len(current)} known records "
                "came back, refusing to remove the rest"
            )
        conn.execute(
            delete(data_centers).where(data_centers.c.data_center_id.in_(list(missing.values())))
        )
        stats.removed += len(missing)
    return stats


def build_context(engine: Engine, settings: Settings) -> LoadContext:
    orgs = OrgNames.from_file(settings.data_dir / "organization_aliases.csv")
    with engine.connect() as conn:
        for name in conn.execute(select(organizations.c.name)).scalars():
            orgs.display(name)
    geocoder = GeocodeCache(settings.data_dir / "geocode_cache.csv", settings)
    return LoadContext(settings=settings, orgs=orgs, geocoder=geocoder)


def run(engine: Engine, settings: Settings, keys: list[str] | None = None) -> list[LoadStats]:
    selected = keys or list(LOADERS)
    unknown = [key for key in selected if key not in LOADERS]
    if unknown:
        raise ValueError(f"unknown loader(s): {', '.join(unknown)}")
    ctx = build_context(engine, settings)
    results = []
    try:
        for key in selected:
            loader = LOADERS[key]()
            with engine.begin() as conn:
                stats = run_loader(conn, loader, ctx)
            log.info(
                "%s: %d records (%d new, %d updated, %d removed, %d new raw versions)",
                key,
                stats.records,
                stats.inserted,
                stats.updated,
                stats.removed,
                stats.new_versions,
            )
            results.append(stats)
    finally:
        ctx.geocoder.save()
    return results
