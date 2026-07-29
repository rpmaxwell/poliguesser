# poliguesser

A mobile-friendly browser quiz: a country's outline is highlighted on a map, and you type its name. Supports solo practice and pass-the-device competitive play — no accounts, no login, designed for casual in-person play.

**Stack:** FastAPI + SQLite (aiosqlite), server-rendered/vanilla-JS frontend in `static/`.
**Status:** active.

## Run locally

```bash
uv sync
uv run python db/seed_territories.py   # populate db/poliguesser.db
uv run uvicorn app.main:app --reload
```

## Deploy

Runs as its own service on the droplet (`/var/www/poliguesser/`) — see `deploy/` for the nginx config and systemd unit.
