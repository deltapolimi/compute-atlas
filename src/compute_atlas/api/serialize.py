from decimal import Decimal
from typing import Any

from compute_atlas.etl.normalize import country_name


def num(value: Decimal | float | int | None) -> float | None:
    return float(value) if value is not None else None


def country(code: str | None) -> dict[str, str] | None:
    if not code:
        return None
    return {"code": code, "name": country_name(code) or code}


def last_updated(item_sources: list[dict[str, Any]]) -> Any:
    stamps = [source["retrieved_at"] for source in item_sources if source.get("retrieved_at")]
    return max(stamps) if stamps else None


def asset(
    row: Any, links: list[dict[str, Any]], item_sources: list[dict[str, Any]]
) -> dict[str, Any]:
    location = None
    if row.latitude is not None and row.longitude is not None:
        location = {
            "latitude": float(row.latitude),
            "longitude": float(row.longitude),
            "precision": row.coordinate_precision,
        }
    return {
        "id": row.data_center_id,
        "type": row.asset_type,
        "name": row.name,
        "status": row.status,
        "country": country(row.country),
        "city": row.city,
        "address": row.address,
        "location": location,
        "metrics": {
            "h100_equivalents": num(row.h100_equivalents),
            "power_mw": num(row.power_mw),
            "chip_types": [
                chip.strip() for chip in (row.chip_types or "").split(",") if chip.strip()
            ],
            "chip_count": row.chip_count,
            "capital_cost_usd_bn": num(row.capital_cost_usd_bn),
        },
        "first_operational_date": row.first_operational_date,
        "organizations": links,
        "sources": item_sources,
        "last_updated": last_updated(item_sources),
    }


def asset_summary(row: Any) -> dict[str, Any]:
    return {
        "id": row.data_center_id,
        "name": row.name,
        "type": row.asset_type,
        "country": country(row.country),
        "status": row.status,
        "power_mw": num(row.power_mw),
        "h100_equivalents": num(row.h100_equivalents),
    }
