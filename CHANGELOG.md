# Changelog

Every addition to the project is recorded here.

## 2026-12-16

### Added
- Database schema from the 2 Dec meeting as migration `0001_core_schema`.
- Migration `0002_extras` with proposed additions for team review: asset type
  (data center, GPU cluster, cloud region), compute and power metrics, chips, cost,
  first operational date, link confidence, address and coordinate precision, and
  the constraints and indexes the ETL and the map queries need. It can be rolled back
  with `alembic downgrade 0001_core_schema`.
- ETL with one loader per source:
  - `epoch-data-centers`: Epoch AI data centers, with status and first operational date
    from the timelines file.
  - `epoch-gpu-clusters`: Epoch AI GPU clusters.
  - `cloud-regions`: AWS, Azure and Google Cloud public regions from `data/cloud_regions.csv`.
- Organization name normalization with `data/organization_aliases.csv`.
- Geocoding cache (`data/geocode_cache.csv`) with a precision flag for every point.
- Raw source records are kept as versions: a new row only when the source data changes.
- Public read-only REST API under `/v1`: data centers, organizations, countries, sources,
  search and full exports. Every record includes its sources and last retrieval date.
- Per-IP rate limit for anonymous clients and a token header for the frontend server.
- Docker Compose setup (database, migrations, API, scheduled ETL).
- CSV exports escape cells that a spreadsheet would read as a formula.
- CI: lint, type checks, tests against PostgreSQL, image build; image published to GHCR on `main`.
