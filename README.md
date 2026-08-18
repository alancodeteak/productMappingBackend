# Product cleaner — backend

FastAPI service that uploads Excel/CSV catalogs, cleans and matches products, and can publish the clean list into a shop Postgres catalog.

This folder is a standalone Python project.

## Requirements

- Python 3.11+
- pip
- Optional: Postgres URL if you want to publish products to a shop catalog

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `CATALOG_DATABASE_URL` if you will publish to a shop. Cleaning-only use does not need it.

## Run

From this `backend` directory:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- API: http://127.0.0.1:8000
- Health: http://127.0.0.1:8000/api/health
- Docs: http://127.0.0.1:8000/docs

The UI (separate frontend project) should proxy `/api` to this port.

## Tests

```bash
source .venv/bin/activate
pytest -q
```

## Layout

| Path | Role |
|------|------|
| `app/main.py` | FastAPI app |
| `app/api/` | HTTP routes |
| `app/services/` | Cleaning, matching, publish |
| `app/models/` | SQLite workbench tables |
| `tests/` | Pytest suite |
| `.env` | Local secrets (not committed) |

Workbench data (uploads, SQLite, exports) is stored under `data/` by default.

## Publish

`POST /api/jobs/{job_id}/publish` with `{ "shop_id": "<uuid>" }` writes clean products to `global_products` and `shop_products` on `CATALOG_DATABASE_URL`.
