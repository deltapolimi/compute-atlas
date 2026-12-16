import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from compute_atlas.config import get_settings


def make_client(monkeypatch: pytest.MonkeyPatch, limit: int) -> TestClient:
    monkeypatch.setenv("CA_RATE_LIMIT_PER_MINUTE", str(limit))
    get_settings.cache_clear()
    from compute_atlas.api.main import create_app

    return TestClient(create_app())


def test_anonymous_clients_are_limited(loaded: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    with make_client(monkeypatch, 3) as client:
        codes = [client.get("/v1/sources").status_code for _ in range(4)]
        assert codes == [200, 200, 200, 429]
        limited = client.get("/v1/sources")
        assert int(limited.headers["Retry-After"]) >= 1
        assert client.get("/health").status_code == 200


def test_frontend_token_skips_the_limit(loaded: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    with make_client(monkeypatch, 1) as client:
        headers = {"X-Frontend-Token": "frontend-secret"}
        codes = [client.get("/v1/sources", headers=headers).status_code for _ in range(5)]
        assert codes == [200] * 5
        wrong = {"X-Frontend-Token": "nope"}
        assert [client.get("/v1/sources", headers=wrong).status_code for _ in range(2)] == [
            200,
            429,
        ]
