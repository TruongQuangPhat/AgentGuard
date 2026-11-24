# AgentGuard

Payment-control API for AI agents, built by team **Zero Trust Agents** for MoMo Tech Contest 2026.
The user sets a spending mandate in natural language; AgentGuard checks every payment request
from an AI agent and returns `ALLOW`, `ASK` or `BLOCK` with an explanation in Vietnamese.
All data is simulated: no real money, accounts or brands.

> This README is completed in phase P8 (how to run, technologies, pre-existing assets,
> AI tools used, curl examples). Design documents live in `docs/` (Vietnamese).

## Repository layout

| Path | Content |
|---|---|
| `backend/` | FastAPI service (Python 3.12, uv) |
| `frontend/` | Next.js web app (pnpm) |
| `contracts/openapi.json` | API contract exported from the backend; source of `frontend/lib/types.ts` |
| `docs/` | Specification, phase plan, decision log |
| `evals/` | Guard evaluation and scenario scripts |

## Backend: local development

```bash
# PostgreSQL 17 (the schema uses TEXT[] and JSONB, so SQLite is not supported)
docker run -d --name agentguard-pg -e POSTGRES_USER=agentguard -e POSTGRES_PASSWORD=agentguard \
  -e POSTGRES_DB=agentguard -p 5432:5432 postgres:17
docker exec agentguard-pg psql -U agentguard -c "CREATE DATABASE agentguard_test"

cd backend
cp .env.example .env              # then set GUARD_SIGNING_SECRET (>= 32 bytes)
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload   # Swagger UI: http://localhost:8000/docs

uv run pytest -m "not llm"            # uses the agentguard_test database
uv run ruff check . && uv run black --check .
uv run python -m app.export_openapi   # rewrites ../contracts/openapi.json (commit it)
```

## Open-source libraries

| Library | License | Use |
|---|---|---|
| [FastAPI](https://github.com/fastapi/fastapi) | MIT | HTTP API framework |
| [Uvicorn](https://github.com/encode/uvicorn) | BSD-3-Clause | ASGI server |
| [Pydantic](https://github.com/pydantic/pydantic) | MIT | Schemas and validation |
| [pydantic-settings](https://github.com/pydantic/pydantic-settings) | MIT | Configuration from environment |
| [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) | MIT | ORM and database access |
| [asyncpg](https://github.com/MagicStack/asyncpg) | Apache-2.0 | PostgreSQL driver |
| [Alembic](https://github.com/sqlalchemy/alembic) | MIT | Database migrations |
| [OpenAI Python SDK](https://github.com/openai/openai-python) | Apache-2.0 | LLM calls (Responses API) |
| [HTTPX](https://github.com/encode/httpx) | BSD-3-Clause | Test client (dev) |
| [pytest](https://github.com/pytest-dev/pytest) | MIT | Tests (dev) |
| [pytest-asyncio](https://github.com/pytest-dev/pytest-asyncio) | Apache-2.0 | Async tests (dev) |
| [Ruff](https://github.com/astral-sh/ruff) | MIT | Linter (dev) |
| [Black](https://github.com/psf/black) | MIT | Formatter (dev) |
| [uv](https://github.com/astral-sh/uv) | MIT / Apache-2.0 | Python package manager (tooling) |
| [PostgreSQL](https://www.postgresql.org/) | PostgreSQL License | Database |
