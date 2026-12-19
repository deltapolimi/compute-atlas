from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import select

from compute_atlas.api import serialize
from compute_atlas.api.deps import Conn
from compute_atlas.api.models import SearchResults
from compute_atlas.etl.normalize import country_name
from compute_atlas.schema import data_centers, organizations

router = APIRouter(prefix="/v1/search", tags=["search"])


@router.get(
    "", response_model=SearchResults, summary="Search assets, organizations and countries by name"
)
def search(
    conn: Conn,
    q: Annotated[str, Query(min_length=2)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> Any:
    pattern = f"%{q}%"
    assets = conn.execute(
        select(data_centers)
        .where(data_centers.c.name.ilike(pattern))
        .order_by(data_centers.c.power_mw.desc().nulls_last(), data_centers.c.name)
        .limit(limit)
    )
    orgs = conn.execute(
        select(organizations.c.organization_id, organizations.c.name)
        .where(organizations.c.name.ilike(pattern))
        .order_by(organizations.c.name)
        .limit(limit)
    )
    needle = q.casefold()
    codes = conn.execute(
        select(data_centers.c.country).where(data_centers.c.country.is_not(None)).distinct()
    )
    countries = []
    for (code,) in codes:
        name = country_name(code) or code
        if needle in name.casefold() or needle == code.casefold():
            countries.append({"code": code, "name": name})
    return {
        "assets": [serialize.asset_summary(row) for row in assets],
        "organizations": [{"id": row.organization_id, "name": row.name} for row in orgs],
        "countries": sorted(countries, key=lambda item: item["name"])[:limit],
    }
