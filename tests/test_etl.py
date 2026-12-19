import csv
import shutil
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select

from compute_atlas.config import get_settings
from compute_atlas.db import get_engine
from compute_atlas.etl import engine as etl_engine
from compute_atlas.schema import data_centers, entity_organizations, organizations, source_records
from tests.conftest import FIXTURES


def count(engine: Engine, table: object, *where: object) -> int:
    query = select(func.count()).select_from(table)  # type: ignore[arg-type]
    for condition in where:
        query = query.where(condition)  # type: ignore[arg-type]
    with engine.connect() as conn:
        return int(conn.execute(query).scalar_one())


def test_loads_all_sources(loaded: Engine) -> None:
    assert count(loaded, data_centers, data_centers.c.asset_type == "data_center") == 4
    assert count(loaded, data_centers, data_centers.c.asset_type == "gpu_cluster") == 5
    assert count(loaded, data_centers, data_centers.c.asset_type == "cloud_region") == 4

    with loaded.connect() as conn:
        colossus = conn.execute(
            select(data_centers).where(data_centers.c.name == "Colossus 2")
        ).one()
        assert colossus.country == "US"
        assert colossus.coordinate_precision == "address"
        assert colossus.status == "operational"
        assert colossus.power_mw > 0
        links = conn.execute(
            select(
                organizations.c.name, entity_organizations.c.role, entity_organizations.c.confidence
            )
            .select_from(entity_organizations)
            .join(organizations)
            .where(entity_organizations.c.data_center_id == colossus.data_center_id)
        ).all()
        assert ("SpaceXAI", "owner", "confident") in links
        assert any(role == "user" and confidence == "confident" for _, role, confidence in links)

        no_address = conn.execute(
            select(data_centers).where(data_centers.c.name == "DayOne Nusajaya")
        ).one()
        assert no_address.coordinate_precision == "country"

        anonymized = conn.execute(
            select(data_centers.c.data_center_id).where(
                data_centers.c.name == "Anonymized Chinese System"
            )
        ).all()
        assert len(anonymized) == 2

        provider = conn.execute(
            select(organizations.c.name)
            .select_from(organizations)
            .join(entity_organizations)
            .join(
                data_centers, data_centers.c.data_center_id == entity_organizations.c.data_center_id
            )
            .where(
                data_centers.c.name.like("Azure italynorth%"),
                entity_organizations.c.role == "provider",
            )
        ).scalar_one()
        assert provider == "Microsoft"


def test_gpu_users_only_link_known_organizations(loaded: Engine) -> None:
    with loaded.connect() as conn:
        names = set(conn.execute(select(organizations.c.name)).scalars())
    assert "Microsoft" in names
    assert "U.K. government\u2019s Frontier AI Taskforce" not in names


def test_rerun_keeps_ids_and_does_not_duplicate_raw_records(loaded: Engine) -> None:
    with loaded.connect() as conn:
        before = dict(
            conn.execute(select(data_centers.c.name, data_centers.c.data_center_id)).all()
        )
    raw_before = count(loaded, source_records)

    stats = etl_engine.run(get_engine(), get_settings())

    with loaded.connect() as conn:
        after = dict(conn.execute(select(data_centers.c.name, data_centers.c.data_center_id)).all())
    assert after == before
    assert count(loaded, source_records) == raw_before
    assert all(item.inserted == 0 and item.new_versions == 0 for item in stats)


def _copy_fixture(tmp_path: Path, name: str) -> Path:
    target = tmp_path / name
    shutil.copy(FIXTURES / name, target)
    return target


def test_changed_and_removed_records(
    loaded: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _copy_fixture(tmp_path, "data_centers.csv")
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    fieldnames = list(rows[0].keys())
    rows[0]["Current power (MW)"] = "9999"
    removed_name = rows[-1]["Name"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows[:-1])

    monkeypatch.setenv("CA_EPOCH_DATA_CENTERS_URL", str(path))
    get_settings.cache_clear()
    raw_before = count(loaded, source_records)
    stats = etl_engine.run(get_engine(), get_settings(), ["epoch-data-centers"])

    assert stats[0].removed == 1
    assert stats[0].new_versions == 1
    with loaded.connect() as conn:
        power = conn.execute(
            select(data_centers.c.power_mw).where(data_centers.c.name == rows[0]["Name"])
        ).scalar_one()
        assert power == 9999
        gone = conn.execute(select(data_centers).where(data_centers.c.name == removed_name)).first()
        assert gone is None
    assert count(loaded, source_records) == raw_before + 1


def test_refuses_to_wipe_on_empty_download(
    loaded: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "empty.csv"
    with (FIXTURES / "data_centers.csv").open(encoding="utf-8") as handle:
        path.write_text(handle.readline(), encoding="utf-8")
    monkeypatch.setenv("CA_EPOCH_DATA_CENTERS_URL", str(path))
    get_settings.cache_clear()
    with pytest.raises(etl_engine.LoadAborted):
        etl_engine.run(get_engine(), get_settings(), ["epoch-data-centers"])
    assert count(loaded, data_centers, data_centers.c.asset_type == "data_center") == 4
