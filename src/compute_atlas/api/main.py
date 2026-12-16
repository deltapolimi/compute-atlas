from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from compute_atlas import __version__
from compute_atlas.api.deps import Conn
from compute_atlas.api.models import Health
from compute_atlas.api.ratelimit import RateLimitMiddleware
from compute_atlas.api.routes import assets, countries, exports, organizations, search, sources
from compute_atlas.config import get_settings

DESCRIPTION = """
Open data on the computing power behind AI: where it is, how much there is, and who owns it.

* Read-only. Every record carries its sources, licence and the date it was last retrieved.
* Anonymous clients are limited to a number of requests per minute per IP
  (see the `X-RateLimit-*` headers). Use `/v1/exports` for full downloads.
* Data keeps the licence of its source and must be credited: see the `attribution` block
  in every response and `/v1/sources`.
"""


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Compute Atlas API",
        version=__version__,
        description=DESCRIPTION,
        license_info={"name": "Code: MIT. Data: licence of each source"},
    )
    app.add_middleware(
        RateLimitMiddleware,
        limit=settings.rate_limit_per_minute,
        frontend_token=settings.frontend_token,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET"],
        allow_headers=["*"],
        expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After"],
    )
    for module in (assets, organizations, countries, sources, search, exports):
        app.include_router(module.router)

    @app.get("/health", response_model=Health, tags=["meta"])
    def health(conn: Conn) -> Any:
        conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}

    @app.get("/v1", tags=["meta"], summary="API index")
    def index() -> dict[str, Any]:
        return {
            "name": "Compute Atlas API",
            "version": __version__,
            "docs": "/docs",
            "openapi": "/openapi.json",
            "endpoints": [
                "/v1/data-centers",
                "/v1/organizations",
                "/v1/countries",
                "/v1/sources",
                "/v1/search",
                "/v1/exports",
            ],
        }

    return app


app = create_app()
