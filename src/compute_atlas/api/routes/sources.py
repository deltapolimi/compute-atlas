from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from compute_atlas.api.deps import Conn
from compute_atlas.api.models import Source
from compute_atlas.schema import source_records, sources

router = APIRouter(prefix="/v1/sources", tags=["sources"])


def query() -> Any:
    counts = (
        select(
            source_records.c.source_id,
            func.count(func.distinct(source_records.c.data_center_id)).label("assets"),
            func.max(source_records.c.last_seen_at).label("last_retrieved_at"),
        )
        .group_by(source_records.c.source_id)
        .subquery()
    )
    return select(sources, counts.c.assets, counts.c.last_retrieved_at).outerjoin(
        counts, counts.c.source_id == sources.c.source_id
    )


def item(row: Any) -> dict[str, Any]:
    return {
        "id": row.source_id,
        "name": row.name,
        "url": row.source_url,
        "license": row.license,
        "type": row.source_type,
        "citation": row.citation,
        "last_updated": row.last_updated,
        "assets": row.assets or 0,
        "last_retrieved_at": row.last_retrieved_at,
    }


@router.get("", response_model=list[Source], summary="Every source used, with licence and citation")
def list_sources(conn: Conn) -> Any:
    return [item(row) for row in conn.execute(query().order_by(sources.c.name))]


@router.get("/{source_id}", response_model=Source, summary="One source")
def get_source(source_id: int, conn: Conn) -> Any:
    row = conn.execute(query().where(sources.c.source_id == source_id)).first()
    if row is None:
        raise HTTPException(404, "not found")
    return item(row)
