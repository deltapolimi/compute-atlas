from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import ColumnElement, and_, func, select

from compute_atlas import queries
from compute_atlas.api import serialize
from compute_atlas.api.deps import Conn, page_links, split_param
from compute_atlas.api.models import Asset, Item, Page
from compute_atlas.schema import ASSET_TYPES, data_centers, entity_organizations

router = APIRouter(prefix="/v1/data-centers", tags=["data centers"])

SORTS = {
    "name": data_centers.c.name.asc(),
    "-name": data_centers.c.name.desc(),
    "power_mw": data_centers.c.power_mw.asc().nulls_last(),
    "-power_mw": data_centers.c.power_mw.desc().nulls_last(),
    "h100_equivalents": data_centers.c.h100_equivalents.asc().nulls_last(),
    "-h100_equivalents": data_centers.c.h100_equivalents.desc().nulls_last(),
    "first_operational_date": data_centers.c.first_operational_date.asc().nulls_last(),
    "-first_operational_date": data_centers.c.first_operational_date.desc().nulls_last(),
}
FIELDS = set(Asset.model_fields)


def parse_bbox(value: str) -> tuple[float, float, float, float]:
    try:
        min_lon, min_lat, max_lon, max_lat = (float(part) for part in value.split(","))
    except ValueError as error:
        raise HTTPException(400, "bbox must be min_lon,min_lat,max_lon,max_lat") from error
    if not (-180 <= min_lon <= 180 and -180 <= max_lon <= 180):
        raise HTTPException(400, "bbox longitudes must be between -180 and 180")
    if not (-90 <= min_lat <= max_lat <= 90):
        raise HTTPException(400, "bbox latitudes must be between -90 and 90, min first")
    return min_lon, min_lat, max_lon, max_lat


def build(rows: list[Any], conn: Conn) -> list[dict[str, Any]]:
    ids = [row.data_center_id for row in rows]
    links = queries.links_for_assets(conn, ids)
    item_sources = queries.sources_for_assets(conn, ids)
    return [
        serialize.asset(
            row, links.get(row.data_center_id, []), item_sources.get(row.data_center_id, [])
        )
        for row in rows
    ]


@router.get(
    "", response_model=Page[Asset], summary="List data centers, GPU clusters and cloud regions"
)
def list_assets(
    request: Request,
    conn: Conn,
    type: Annotated[
        str | None, Query(description="Comma list: data_center, gpu_cluster, cloud_region")
    ] = None,
    country: Annotated[
        str | None, Query(description="Comma list of ISO 3166-1 alpha-2 codes")
    ] = None,
    status: Annotated[str | None, Query(description="Comma list, e.g. operational,planned")] = None,
    organization_id: Annotated[
        int | None, Query(description="Only assets linked to this organization")
    ] = None,
    role: Annotated[
        str | None, Query(description="With organization_id: owner, user or provider")
    ] = None,
    bbox: Annotated[str | None, Query(description="min_lon,min_lat,max_lon,max_lat")] = None,
    q: Annotated[str | None, Query(min_length=2, description="Name contains")] = None,
    min_power_mw: Annotated[float | None, Query(ge=0)] = None,
    sort: Annotated[str, Query(description=f"One of: {', '.join(SORTS)}")] = "name",
    fields: Annotated[
        str | None, Query(description="Comma list of top-level fields to return")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    if sort not in SORTS:
        raise HTTPException(400, f"sort must be one of: {', '.join(SORTS)}")
    conditions: list[ColumnElement[bool]] = []
    types = split_param(type)
    if unknown := set(types) - set(ASSET_TYPES):
        raise HTTPException(400, f"unknown type(s): {', '.join(sorted(unknown))}")
    if types:
        conditions.append(data_centers.c.asset_type.in_(types))
    if countries := [code.upper() for code in split_param(country)]:
        conditions.append(data_centers.c.country.in_(countries))
    if statuses := split_param(status):
        conditions.append(data_centers.c.status.in_(statuses))
    if organization_id is not None:
        link = select(entity_organizations.c.data_center_id).where(
            entity_organizations.c.organization_id == organization_id
        )
        if role:
            link = link.where(entity_organizations.c.role == role)
        conditions.append(data_centers.c.data_center_id.in_(link))
    if bbox:
        min_lon, min_lat, max_lon, max_lat = parse_bbox(bbox)
        conditions.append(data_centers.c.latitude.between(min_lat, max_lat))
        if min_lon <= max_lon:
            conditions.append(data_centers.c.longitude.between(min_lon, max_lon))
        else:
            conditions.append(
                (data_centers.c.longitude >= min_lon) | (data_centers.c.longitude <= max_lon)
            )
    if q:
        conditions.append(data_centers.c.name.ilike(f"%{q}%"))
    if min_power_mw is not None:
        conditions.append(data_centers.c.power_mw >= min_power_mw)

    where = and_(*conditions) if conditions else None
    count_query = select(func.count()).select_from(data_centers)
    query = select(data_centers)
    if where is not None:
        count_query = count_query.where(where)
        query = query.where(where)
    total = int(conn.execute(count_query).scalar_one())
    rows = list(
        conn.execute(
            query.order_by(SORTS[sort], data_centers.c.data_center_id).limit(limit).offset(offset)
        )
    )
    items = build(rows, conn)
    next_link, prev_link = page_links(request, total, limit, offset)
    body: dict[str, Any] = {
        "data": items,
        "meta": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "next": next_link,
            "prev": prev_link,
        },
        "attribution": queries.attribution(items),
    }
    if fields:
        wanted = set(split_param(fields))
        if unknown_fields := wanted - FIELDS:
            raise HTTPException(400, f"unknown field(s): {', '.join(sorted(unknown_fields))}")
        wanted.add("id")
        body["data"] = [{key: item[key] for key in item if key in wanted} for item in items]
        return JSONResponse(jsonable_encoder(body))
    return body


@router.get(
    "/{asset_id}",
    response_model=Item[Asset],
    summary="One data center, GPU cluster or cloud region",
)
def get_asset(asset_id: int, conn: Conn) -> Any:
    row = conn.execute(
        select(data_centers).where(data_centers.c.data_center_id == asset_id)
    ).first()
    if row is None:
        raise HTTPException(404, "not found")
    item = build([row], conn)[0]
    return {"data": item, "attribution": queries.attribution([item])}
