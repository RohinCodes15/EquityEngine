# EquityEngine: Agent Guide

## Purpose

EquityEngine is a school resource redistribution and procurement optimization platform. Given per-school inventories, per-school demand, and supplier offers, it recommends transfers between schools and purchases from suppliers. The goal is to minimize cost and unmet need while respecting budget, transport, and equity constraints.

The project is currently a skeleton. The solver covers a small min-cost model (transfers, purchases, unmet-demand penalty, optional budget). Transport distance and equity constraints are not modeled yet.

## Architecture map

- `backend/app/main.py`: FastAPI app; exposes `GET /health`.
- `backend/app/api/routes.py`: HTTP routes; `POST /plan` validates a `PlanRequest` and calls the solver.
- `backend/app/domain/models.py`: frozen pydantic models (School, Item, Inventory, Demand, SupplierOffer, Transfer, Purchase, Plan).
- `backend/app/optimization/solver.py`: `optimize(...) -> Plan`, built on OR-Tools CP-SAT with integer quantities and costs.
- `backend/app/data/`: empty package reserved for data ingestion.
- `backend/tests/`: pytest tests (`test_health.py`, `test_solver.py`).
- `frontend/src/app/`: Next.js App Router pages (`layout.tsx`, `page.tsx`).
- `frontend/src/lib/api.ts`: typed fetch helpers for `/health` and `/plan`. The base URL comes from `NEXT_PUBLIC_API_URL` and defaults to `http://localhost:8000`.
- `reports/skill_inventory.md`: inventory of the agent skills, agents, and tools available for this project.

## Conventions

- Immutability: never mutate existing objects. Domain models are frozen pydantic models; build new values instead of editing old ones. In TypeScript, use `readonly` fields.
- File size: keep files small and focused, ideally under 400 lines and never over 800.
- Validation: validate all external input at the API boundary with pydantic. Do not trust data that has not passed through a model.
- Errors: handle errors explicitly. Never swallow them silently.
- Tests first (TDD): write a failing test, make it pass with minimal code, then refactor.
- Coverage target: at least 80 percent.
- Quantities and costs are whole integers because CP-SAT works on integers.
- Install nothing globally and do not deploy without the owner's explicit approval.

## Verification commands

Backend:

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'
pytest -q
ruff check .
mypy app
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend && npm install
npm run typecheck
npm run lint
npm run build
```

## Recommended skills by phase

| Phase | Recommended skills |
| --- | --- |
| Research | ecc:deep-research, ecc:search-first |
| Data | ecc:postgres-patterns, ecc:database-migrations |
| Optimization (gap: no OR-Tools skill exists) | ecc:python-patterns, ecc:benchmark-optimization-loop, ecc:mle-reviewer |
| Backend | ecc:fastapi-patterns, ecc:api-design, ecc:python-patterns |
| Frontend | ecc:nextjs-turbopack, ecc:react-patterns, ecc:frontend-a11y |
| Testing | ecc:tdd-workflow, ecc:python-testing, ecc:e2e-testing |
| Release | ecc:verification-loop, ecc:security-review |

See `reports/skill_inventory.md` for the full inventory and known gaps. Note that the context7 MCP server is not configured, so the `ecc:docs-lookup` agent does not work; use the official OR-Tools documentation directly.
