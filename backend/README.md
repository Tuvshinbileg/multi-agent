# LOS backend

FastAPI + Clean Architecture (`.claude/skills/fastapi-clean-architecture`) + LangGraph agents.
Plan: `../docs/backend-plan.md` · Agents: `../docs/agent-design.md`.

## Start

```bash
cd backend
uv sync
cp .env.example .env          # then fill REGISTER_ENC_KEY / REGISTER_HASH_KEY (commands in the file) and LLM_API_KEY (ai&)
uv run alembic upgrade head
uv run python -m scripts.seed   # demo data, same as the frontend mock (idempotent)
uv run uvicorn src.main:app --reload --port 8100
curl localhost:8100/api/health
```

Frontend against this backend: `NEXT_PUBLIC_API_BASE_URL=http://localhost:8100 npm run dev` (in `frontend/`).

## Database: SQLite or Postgres

`.env` → `DB_BACKEND=sqlite` (default, file `data/los.db`) or `DB_BACKEND=postgres`.
`DATABASE_URL` overrides both. The LangGraph checkpointer uses the same database.

```bash
docker compose up -d db       # Postgres 16 on 127.0.0.1:55432 (5432/5433 are often taken locally)
DB_BACKEND=postgres uv run alembic upgrade head
```

**Postgres locale (production requirement):** create the database with a UTF-8, non-`C` `LC_CTYPE` (e.g. `en_US.utf8`)
or an ICU locale. Name search relies on `lower()`; under `COLLATE "C"` it folds ASCII only and Cyrillic search silently
becomes case-sensitive. The compose image is `en_US.utf8`.

Migrations run on both (SQLite uses Alembic batch mode). After changing `models.py`:
`uv run alembic revision --autogenerate -m "..."`, then check the file runs on both engines
(`uv run pytest tests/infra/test_migrations.py -m "postgres or not postgres"`).

## Checks

```bash
uv run pytest                  # unit + api + contract (Postgres tests skipped)
uv run pytest -m postgres      # DB tests on Postgres only (docker compose up -d db; fresh database per test)
uv run pytest -m "postgres or not postgres"   # both backends (~45s)
uv run ruff check src tests scripts && uv run ruff format --check src tests scripts
uv run mypy src
uv run lint-imports            # domain ↛ infra/api/frameworks, api ↛ infra
```

## Contract

The frontend mock (`frontend/src/app/api/mock`) is the API contract. With the frontend dev server running:
`uv run python scripts/capture_contract_fixtures.py` re-records `tests/contract/fixtures/`.
`tests/contract/test_contract.py` checks the DTOs against the fixtures and the backend against both;
endpoints not built yet are listed in `PENDING` there (remove a name when it passes).

## Layout

```
src/
  domain/   entities, I*Repository / I*Service interfaces, rules — no framework imports
  infra/    SQLAlchemy (database/alchemist), migrations, adapters (ЗМС/ХУР, PDF, LLM), agent (LangGraph), services
  api/      routers (path/), DTOs (schemas/), error handler (middlewares/)
  config/   settings (.env), database factory, DI Container
```

Personal data: the full register number is stored Fernet-encrypted (`applicants.register_token`), looked up by
HMAC (`register_hash`), and leaves the backend only masked (`УБ****12`). Never log it or send it to the LLM.
