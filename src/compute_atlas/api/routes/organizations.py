from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import Select, and_, case, func, select

from compute_atlas import queries
from compute_atlas.api import serialize
from compute_atlas.api.deps import Conn, page_links
from compute_atlas.api.models import Item, Organization, OrganizationDetail, Page
from compute_atlas.schema import data_centers, entity_organizations, organizations

router = APIRouter(prefix="/v1/organizations", tags=["organizations"])

parent = organizations.alias("parent")


def stats_query() -> Select[Any]:
    """Role counts, plus owned power/compute of data centers (the sort key for rankings)."""
    owned_dc = and_(
        entity_organizations.c.role == "owner", data_centers.c.asset_type == "data_center"
    )
    return (
        select(
            entity_organizations.c.organization_id.label("organization_id"),
            func.count().filter(entity_organizations.c.role == "owner").label("owner"),
            func.count().filter(entity_organizations.c.role == "user").label("user"),
            func.count().filter(entity_organizations.c.role == "provider").label("provider"),
            func.sum(case((owned_dc, data_centers.c.h100_equivalents))).label("owned_h100"),
            func.sum(case((owned_dc, data_centers.c.power_mw))).label("owned_power"),
        )
        .join(data_centers, data_centers.c.data_center_id == entity_organizations.c.data_center_id)
        .group_by(entity_organizations.c.organization_id)
    )


def owned_by_type(conn: Conn, ids: list[int]) -> dict[int, dict[str, dict[str, Any]]]:
    if not ids:
        return {}
    rows = conn.execute(
        select(
            entity_organizations.c.organization_id,
            data_centers.c.asset_type,
            func.count().label("count"),
            func.sum(data_centers.c.power_mw).label("power"),
            func.sum(data_centers.c.h100_equivalents).label("h100"),
        )
        .join(data_centers, data_centers.c.data_center_id == entity_organizations.c.data_center_id)
        .where(
            entity_organizations.c.organization_id.in_(ids),
            entity_organizations.c.role.in_(("owner", "provider")),
        )
        .group_by(entity_organizations.c.organization_id, data_centers.c.asset_type)
    )
    result: dict[int, dict[str, dict[str, Any]]] = {}
    for row in rows:
        result.setdefault(row.organization_id, {})[row.asset_type] = {
            "count": row.count,
            "power_mw": serialize.num(row.power),
            "h100_equivalents": serialize.num(row.h100),
        }
    return result


SORTS = {"name", "-name", "-owned_power_mw", "-owned_h100_equivalents", "-assets"}


def build(rows: list[Any], conn: Conn) -> list[dict[str, Any]]:
    ids = [row.organization_id for row in rows]
    org_sources = queries.sources_for_organizations(conn, ids)
    owned = owned_by_type(conn, ids)
    items = []
    for row in rows:
        item_sources = org_sources.get(row.organization_id, [])
        items.append(
            {
                "id": row.organization_id,
                "name": row.name,
                "website": row.website,
                "country": serialize.country(row.country),
                "parent": {"id": row.parent_id, "name": row.parent_name} if row.parent_id else None,
                "stats": {
                    "assets_by_role": {
                        "owner": row.owner or 0,
                        "user": row.user or 0,
                        "provider": row.provider or 0,
                    },
                    "owned": owned.get(row.organization_id, {}),
                },
                "sources": item_sources,
                "last_updated": serialize.last_updated(item_sources),
            }
        )
    return items


def base_query() -> tuple[Select[Any], Any]:
    stats = stats_query().subquery()
    query = (
        select(
            organizations,
            parent.c.organization_id.label("parent_id"),
            parent.c.name.label("parent_name"),
            stats.c.owner,
            stats.c.user,
            stats.c.provider,
            stats.c.owned_h100,
            stats.c.owned_power,
        )
        .outerjoin(parent, parent.c.organization_id == organizations.c.parent_organization_id)
        .outerjoin(stats, stats.c.organization_id == organizations.c.organization_id)
    )
    return query, stats


@router.get("", response_model=Page[Organization], summary="List organizations")
def list_organizations(
    request: Request,
    conn: Conn,
    q: Annotated[str | None, Query(min_length=2, description="Name contains")] = None,
    role: Annotated[
        str | None, Query(description="Only organizations with assets in this role")
    ] = None,
    sort: Annotated[str, Query(description=f"One of: {', '.join(sorted(SORTS))}")] = "name",
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    if sort not in SORTS:
        raise HTTPException(400, f"sort must be one of: {', '.join(sorted(SORTS))}")
    query, stats = base_query()
    if q:
        query = query.where(organizations.c.name.ilike(f"%{q}%"))
    if role:
        query = query.where(
            organizations.c.organization_id.in_(
                select(entity_organizations.c.organization_id).where(
                    entity_organizations.c.role == role
                )
            )
        )
    total = int(conn.execute(select(func.count()).select_from(query.subquery())).scalar_one())
    order = {
        "name": organizations.c.name.asc(),
        "-name": organizations.c.name.desc(),
        "-owned_power_mw": stats.c.owned_power.desc().nulls_last(),
        "-owned_h100_equivalents": stats.c.owned_h100.desc().nulls_last(),
        "-assets": (
            func.coalesce(stats.c.owner, 0)
            + func.coalesce(stats.c.user, 0)
            + func.coalesce(stats.c.provider, 0)
        ).desc(),
    }[sort]
    rows = list(
        conn.execute(
            query.order_by(order, organizations.c.organization_id).limit(limit).offset(offset)
        )
    )
    items = build(rows, conn)
    next_link, prev_link = page_links(request, total, limit, offset)
    return {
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


@router.get(
    "/{organization_id}", response_model=Item[OrganizationDetail], summary="One organization"
)
def get_organization(organization_id: int, conn: Conn) -> Any:
    query, _ = base_query()
    row = conn.execute(query.where(organizations.c.organization_id == organization_id)).first()
    if row is None:
        raise HTTPException(404, "not found")
    item = build([row], conn)[0]
    assets = conn.execute(
        select(data_centers, entity_organizations.c.role, entity_organizations.c.confidence)
        .join(
            entity_organizations,
            entity_organizations.c.data_center_id == data_centers.c.data_center_id,
        )
        .where(entity_organizations.c.organization_id == organization_id)
        .order_by(data_centers.c.power_mw.desc().nulls_last(), data_centers.c.name)
    )
    item["assets"] = [
        {**serialize.asset_summary(asset), "role": asset.role, "confidence": asset.confidence}
        for asset in assets
    ]
    children = conn.execute(
        select(organizations.c.organization_id, organizations.c.name)
        .where(organizations.c.parent_organization_id == organization_id)
        .order_by(organizations.c.name)
    )
    item["children"] = [{"id": child.organization_id, "name": child.name} for child in children]
    return {"data": item, "attribution": queries.attribution([item])}
