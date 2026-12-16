from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from compute_atlas.api import serialize
from compute_atlas.api.deps import Conn
from compute_atlas.api.models import CountryDetail, CountrySummary
from compute_atlas.etl.normalize import country_name
from compute_atlas.schema import data_centers, entity_organizations, organizations

router = APIRouter(prefix="/v1/countries", tags=["countries"])


def totals(conn: Conn, code: str | None = None) -> dict[str, dict[str, dict[str, Any]]]:
    query = (
        select(
            data_centers.c.country,
            data_centers.c.asset_type,
            func.count().label("count"),
            func.sum(data_centers.c.power_mw).label("power"),
            func.sum(data_centers.c.h100_equivalents).label("h100"),
        )
        .where(data_centers.c.country.is_not(None))
        .group_by(data_centers.c.country, data_centers.c.asset_type)
    )
    if code:
        query = query.where(data_centers.c.country == code)
    result: dict[str, dict[str, dict[str, Any]]] = {}
    for row in conn.execute(query):
        result.setdefault(row.country, {})[row.asset_type] = {
            "count": row.count,
            "power_mw": serialize.num(row.power),
            "h100_equivalents": serialize.num(row.h100),
        }
    return result


@router.get("", response_model=list[CountrySummary], summary="Countries with assets and totals")
def list_countries(conn: Conn) -> Any:
    rows = totals(conn)
    summaries = [
        {"code": code, "name": country_name(code) or code, "totals": by_type}
        for code, by_type in rows.items()
    ]
    return sorted(summaries, key=lambda item: item["name"])


@router.get("/{code}", response_model=CountryDetail, summary="One country, with its largest owners")
def get_country(code: str, conn: Conn) -> Any:
    code = code.upper()
    rows = totals(conn, code)
    if code not in rows:
        raise HTTPException(404, "no assets in this country")
    owners = conn.execute(
        select(
            organizations.c.organization_id,
            organizations.c.name,
            data_centers.c.asset_type,
            func.count().label("assets"),
            func.sum(data_centers.c.power_mw).label("power"),
            func.sum(data_centers.c.h100_equivalents).label("h100"),
        )
        .join(
            entity_organizations,
            entity_organizations.c.organization_id == organizations.c.organization_id,
        )
        .join(data_centers, data_centers.c.data_center_id == entity_organizations.c.data_center_id)
        .where(
            data_centers.c.country == code,
            entity_organizations.c.role.in_(("owner", "provider")),
        )
        .group_by(organizations.c.organization_id, organizations.c.name, data_centers.c.asset_type)
        .order_by(func.sum(data_centers.c.power_mw).desc().nulls_last(), func.count().desc())
        .limit(30)
    )
    return {
        "code": code,
        "name": country_name(code) or code,
        "totals": rows[code],
        "top_owners": [
            {
                "id": row.organization_id,
                "name": row.name,
                "asset_type": row.asset_type,
                "assets": row.assets,
                "power_mw": serialize.num(row.power),
                "h100_equivalents": serialize.num(row.h100),
            }
            for row in owners
        ],
    }
