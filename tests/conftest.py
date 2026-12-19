import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
TEST_DATABASE_URL = os.environ.get(
    "CA_TEST_DATABASE_URL", "postgresql+psycopg://atlas:atlas@localhost:5440/atlas_test"
)
TABLES = "entity_organizations, source_records, data_centers, organizations, sources"


def _ensure_database(url: str) -> None:
    parsed = make_url(url)
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": parsed.database}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    admin.dispose()


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    return config


@pytest.fixture(scope="session")
def database() -> Iterator[Engine]:
    _ensure_database(TEST_DATABASE_URL)
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(alembic_config(), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def settings_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    values = {
        "CA_DATABASE_URL": TEST_DATABASE_URL,
        "CA_DATA_DIR": str(FIXTURES / "data"),
        "CA_EXPORT_DIR": str(tmp_path / "exports"),
        "CA_EPOCH_DATA_CENTERS_URL": str(FIXTURES / "data_centers.csv"),
        "CA_EPOCH_TIMELINES_URL": str(FIXTURES / "data_center_timelines.csv"),
        "CA_EPOCH_GPU_CLUSTERS_URL": str(FIXTURES / "gpu_clusters.csv"),
        "CA_GEOCODE_ONLINE": "false",
        "CA_RATE_LIMIT_PER_MINUTE": "1000",
        "CA_FRONTEND_TOKEN": "frontend-secret",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    from compute_atlas.config import get_settings
    from compute_atlas.db import get_engine

    get_settings.cache_clear()
    get_engine.cache_clear()
    return tmp_path


@pytest.fixture
def clean_db(database: Engine) -> Engine:
    with database.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    return database


@pytest.fixture
def loaded(clean_db: Engine, settings_env: Path) -> Engine:
    from compute_atlas.config import get_settings
    from compute_atlas.db import get_engine
    from compute_atlas.etl import engine as etl_engine
    from compute_atlas.exports import write_exports

    etl_engine.run(get_engine(), get_settings())
    write_exports(get_engine(), get_settings().export_dir)
    return clean_db


@pytest.fixture
def client(loaded: Engine) -> Iterator[TestClient]:
    from compute_atlas.api.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client
