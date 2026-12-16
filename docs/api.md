# Compute Atlas API

Base URL: `/v1`. Read-only, JSON. The full schema is at `/openapi.json` and `/docs`.

## Endpoints

| Endpoint | What |
|---|---|
| `GET /v1/data-centers` | Data centers, GPU clusters and cloud regions |
| `GET /v1/data-centers/{id}` | One asset with its organizations and sources |
| `GET /v1/organizations` | Organizations, with asset counts and owned capacity |
| `GET /v1/organizations/{id}` | One organization with its assets and subsidiaries |
| `GET /v1/countries` | Countries with totals per asset type |
| `GET /v1/countries/{code}` | One country (ISO 3166-1 alpha-2) and its largest owners |
| `GET /v1/sources` | Every source, with licence and citation |
| `GET /v1/search?q=` | Assets, organizations and countries by name |
| `GET /v1/exports` | Full downloads (CSV, JSON, ZIP), regenerated after each ETL run |

## Filters for `/v1/data-centers`

| Parameter | Example | Meaning |
|---|---|---|
| `type` | `data_center,gpu_cluster` | Asset types |
| `country` | `IT,FR` | ISO country codes |
| `status` | `operational` | `operational`, `under_construction`, `planned`, `decommissioned` |
| `organization_id`, `role` | `12`, `owner` | Assets linked to an organization |
| `bbox` | `6.6,36.6,18.5,47.1` | `min_lon,min_lat,max_lon,max_lat`, for the map view |
| `q` | `stargate` | Name contains |
| `min_power_mw` | `100` | Minimum power |
| `sort` | `-power_mw` | `name`, `power_mw`, `h100_equivalents`, `first_operational_date`, `-` for descending |
| `fields` | `id,name,location` | Only these top-level fields (smaller responses for the map) |
| `limit`, `offset` | `100`, `200` | Paging, `limit` up to 1000 |

List responses look like:

```json
{
  "data": [ ... ],
  "meta": {"total": 712, "limit": 50, "offset": 0, "next": "/v1/data-centers?offset=50&limit=50", "prev": null},
  "attribution": [{"source": "Epoch AI - AI Data Centers", "license": "CC BY 4.0", "citation": "...", "url": "..."}]
}
```

## Data notes

- `location.precision` says how exact a point is: `address`, `city`, `area` or `country`.
- Organization links carry a `confidence` (`confident`, `likely`, `speculative`) when the source gives one.
- Data centers and GPU clusters come from different Epoch datasets and can describe the same site.
  Country and organization totals are therefore reported per asset type and never added
  together. Organization rankings (`sort=-owned_power_mw`) use data centers only.
- Cloud regions have no capacity data: providers publish locations only.

## Limits

Anonymous clients get `CA_RATE_LIMIT_PER_MINUTE` requests per minute per IP (default 60).
Responses carry `X-RateLimit-Limit` and `X-RateLimit-Remaining`; over the limit the API answers
`429` with `Retry-After`. For the whole dataset use `/v1/exports` instead of paging.

The website's server sends the shared secret `CA_FRONTEND_TOKEN` in the `X-Frontend-Token`
header and is not limited. Never send this header from the browser.

## Licence

Code is MIT. Data keeps the licence of its source and must be credited: use the `attribution`
block of each response, or `ATTRIBUTION.md` inside the export.
