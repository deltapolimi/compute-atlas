from alembic import command
from sqlalchemy import Engine, inspect

from tests.conftest import alembic_config


def test_extras_migration_is_removable(database: Engine) -> None:
    config = alembic_config()
    command.downgrade(config, "0001_core_schema")
    try:
        columns = {column["name"] for column in inspect(database).get_columns("data_centers")}
        assert columns == {
            "data_center_id",
            "name",
            "country",
            "city",
            "latitude",
            "longitude",
            "status",
        }
    finally:
        command.upgrade(config, "head")
    columns = {column["name"] for column in inspect(database).get_columns("data_centers")}
    assert {"asset_type", "power_mw", "h100_equivalents"} <= columns
