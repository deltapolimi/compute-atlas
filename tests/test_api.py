import io
import zipfile

from fastapi.testclient import TestClient


def test_list_with_paging_and_attribution(client: TestClient) -> None:
    response = client.get("/v1/data-centers", params={"limit": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total"] == 13
    assert len(body["data"]) == 5
    assert body["meta"]["next"].endswith("offset=5")
    assert body["meta"]["prev"] is None
    assert body["attribution"]
    first = body["data"][0]
    assert first["sources"] and first["last_updated"]
    assert response.headers["X-RateLimit-Limit"] == "1000"


def test_filters(client: TestClient) -> None:
    def total(**params: str) -> int:
        response = client.get("/v1/data-centers", params=params)
        assert response.status_code == 200, response.text
        return int(response.json()["meta"]["total"])

    assert total(type="cloud_region") == 4
    assert total(type="data_center,gpu_cluster") == 9
    assert total(country="IT") == 2
    assert total(country="it", type="cloud_region") == 2
    assert total(bbox="8,44,11,47") == 2
    assert total(q="colossus") == 2
    assert total(min_power_mw="500") >= 2
    assert client.get("/v1/data-centers", params={"type": "boat"}).status_code == 400
    assert client.get("/v1/data-centers", params={"bbox": "1,2,3"}).status_code == 400
    assert client.get("/v1/data-centers", params={"sort": "random"}).status_code == 400


def test_fields_and_sort(client: TestClient) -> None:
    response = client.get(
        "/v1/data-centers", params={"fields": "name,location", "sort": "-power_mw", "limit": 1}
    )
    item = response.json()["data"][0]
    assert set(item) == {"id", "name", "location"}
    assert item["name"] == "Colossus 2"
    assert client.get("/v1/data-centers", params={"fields": "secret"}).status_code == 400


def test_detail_and_404(client: TestClient) -> None:
    listing = client.get("/v1/data-centers", params={"q": "Colossus 2"}).json()["data"][0]
    detail = client.get(f"/v1/data-centers/{listing['id']}").json()["data"]
    assert detail["name"] == "Colossus 2"
    assert {"owner", "user"} <= {org["role"] for org in detail["organizations"]}
    assert client.get("/v1/data-centers/999999").status_code == 404


def test_organizations(client: TestClient) -> None:
    body = client.get("/v1/organizations", params={"q": "Microsoft"}).json()
    org = body["data"][0]
    assert org["name"] == "Microsoft"
    assert org["stats"]["assets_by_role"]["provider"] == 1
    detail = client.get(f"/v1/organizations/{org['id']}").json()["data"]
    assert {asset["role"] for asset in detail["assets"]} >= {"provider", "owner"}
    top = client.get("/v1/organizations", params={"sort": "-owned_power_mw", "limit": 1}).json()
    assert top["data"][0]["stats"]["owned"]["data_center"]["power_mw"] > 0
    assert client.get("/v1/organizations/999999").status_code == 404


def test_countries_sources_search(client: TestClient) -> None:
    countries = client.get("/v1/countries").json()
    italy = next(country for country in countries if country["code"] == "IT")
    assert italy["totals"]["cloud_region"]["count"] == 2
    detail = client.get("/v1/countries/us").json()
    assert detail["top_owners"]
    assert client.get("/v1/countries/ZZ").status_code == 404

    source_list = client.get("/v1/sources").json()
    assert {source["license"] for source in source_list} >= {"CC BY 4.0"}
    assert client.get(f"/v1/sources/{source_list[0]['id']}").status_code == 200

    results = client.get("/v1/search", params={"q": "mal"}).json()
    assert any(country["code"] == "MY" for country in results["countries"])
    assert client.get("/v1/search", params={"q": "x"}).status_code == 422


def test_exports(client: TestClient) -> None:
    files = {item["name"]: item for item in client.get("/v1/exports").json()}
    assert {"data_centers.csv", "compute-atlas.json", "ATTRIBUTION.md", "compute-atlas.zip"} <= set(
        files
    )
    archive = client.get("/v1/exports/compute-atlas.zip")
    assert archive.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(archive.content)).namelist()
    assert "ATTRIBUTION.md" in names
    assert client.get("/v1/exports/..%2F..%2Fetc%2Fpasswd").status_code == 404


def test_health_and_index(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    assert "/v1/data-centers" in client.get("/v1").json()["endpoints"]
