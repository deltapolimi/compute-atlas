from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CA_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://atlas:atlas@localhost:5440/atlas"

    rate_limit_per_minute: int = 60
    frontend_token: str | None = None
    public_base_url: str = "http://localhost:8000"

    data_dir: Path = Path("data")
    cache_dir: Path = Path(".cache")
    export_dir: Path = Path("exports")

    http_user_agent: str = "compute-atlas-etl (+https://github.com/deltapolimi/compute-atlas)"
    http_timeout_seconds: float = 60.0

    epoch_data_centers_url: str = "https://epoch.ai/data/data_centers/data_centers.csv"
    epoch_timelines_url: str = "https://epoch.ai/data/data_centers/data_center_timelines.csv"
    epoch_gpu_clusters_url: str = "https://epoch.ai/data/gpu_clusters.csv"

    geocode_online: bool = False
    geocoder_url: str = "https://nominatim.openstreetmap.org/search"
    geocoder_min_interval_seconds: float = 1.1

    etl_interval_hours: float = 24.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
