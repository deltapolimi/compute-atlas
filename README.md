# Compute Atlas

An open map of the computing power behind AI: where it is, how much there is, and who owns it.
A [DeLTA](https://deltapolimi.org) student project at Politecnico di Milano.

**Brief:** https://deltapolimi.org/projects/compute-atlas/
**Project lead:** Ermanno di Giulio

## What we're building

Sources → ETL → Database → REST API → Website

- **Data:** AI data centers and GPU clusters (Epoch AI), cloud regions of the main providers,
  ownership chains (GLEIF, Wikidata).
- **Platform:** REST API and website with search, entity and country pages, and a map.
- **Rule:** every record has a source and a last-updated date.

## Licence

Code: MIT. Data keeps the licence of its source (e.g. Epoch AI: CC BY; OpenStreetMap: ODbL)
and is always credited.

## Running it locally

Requirements: Docker, and [uv](https://docs.astral.sh/uv/) for development.

```sh
cp .env.example .env          # adjust if needed
docker compose up -d --build  # database, migrations, API and scheduled ETL
```

- API: http://localhost:8000/v1 (interactive docs at http://localhost:8000/docs)
- The `etl` service loads all sources on start, then every `CA_ETL_INTERVAL_HOURS`.
- Run the ETL by hand: `docker compose run --rm etl atlas-etl run`

### Development

```sh
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run atlas-etl run                       # load every source
uv run uvicorn compute_atlas.api.main:app --reload
uv run pytest                              # uses an atlas_test database on the same server
uv run ruff check src tests migrations && uv run mypy
```

## Repository layout

| Path | What |
|---|---|
| `src/compute_atlas/etl/loaders/` | One loader per source. Each owns its field mapping |
| `src/compute_atlas/etl/engine.py` | Writes loader output to the database (stable IDs, raw record history) |
| `src/compute_atlas/api/` | The public read-only REST API (`/v1`) |
| `migrations/` | `0001` is the agreed schema; `0002` holds proposed extras and can be rolled back |
| `data/` | Curated inputs: cloud regions, organization aliases, geocoding cache |
| `docs/` | API usage and deployment notes |

See `docs/api.md` for the API and `docs/deployment.md` for hosting. Changes are recorded in `CHANGELOG.md`.
