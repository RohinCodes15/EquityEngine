# EquityEngine: Agent Guide

## Purpose

EquityEngine shares surplus school equipment fairly. It matches surplus lots (district surplus lists, GSA auctions) to school district requests (E-Rate Form 470) and allocates them with an OR-Tools optimizer that raises the smallest share any district gets. Keep the product simple: one clear demo that judges can understand in a minute.

## Architecture map

- `frontend/src/app/page.tsx`: the one-page site. `Demo.tsx` animates the real example (reads `frontend/src/data/demo.json`); `Planner.tsx` is the make-your-own fair share tool, using `frontend/src/lib/fair.ts`.
- `backend/app/demo.py`: builds that JSON (`python -m app.demo --export ../frontend/src/data/demo.json`).
- `backend/app/api/routes.py`: `GET /demo`, `POST /plan` (takes `{problem, config}`, returns a `Result`).
- `backend/app/optimization/`: the engine (`engine.py` is the entry point, `models.py` holds the inputs, `results.py` the outputs). `baselines/` and `sweeps/` hold the comparison methods and the benchmark.
- `backend/app/data/ingest/`: one module per data source; `run_all.py` runs them all.
- `backend/app/data/matching/`: supply-demand matching.
- `docs/`: research log and generated reports. Not needed to run the product.

## Conventions

- Frozen pydantic models; build new values instead of mutating.
- Quantities and costs are whole integers (CP-SAT). An unknown cost is `None`, never 0.
- Validate external input at the API boundary.
- Keep files small and focused.
- Do not deploy without the owner's approval.

## Verification

```bash
cd backend && . .venv/bin/activate && pytest -q
cd frontend && npm run typecheck && npm run build
```

See [HANDOFF.md](./HANDOFF.md) for current state and next steps.
