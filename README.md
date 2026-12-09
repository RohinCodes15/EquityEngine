# EquityEngine

EquityEngine is a school resource redistribution and procurement optimization platform. Given per-school inventories, per-school demand, and supplier offers, it recommends transfers between schools and purchases that minimize cost and unmet need under budget, transport, and equity constraints.

This repository is an early skeleton. See `HANDOFF.md` for what exists and what is missing.

## Layout

```
backend/    FastAPI service, domain models, and the OR-Tools solver
frontend/   Next.js (App Router) user interface
reports/    Project reports, including the skill inventory
AGENTS.md   Guide for coding agents (conventions, commands)
HANDOFF.md  Current state and next steps
```

## Setup and run

Backend (Python 3.11 or newer):

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'
uvicorn app.main:app --reload
```

The API then listens on http://localhost:8000. Check it with `GET /health`.

Frontend (Node.js):

```bash
cd frontend && npm install
npm run dev
```

The frontend reads the API address from `NEXT_PUBLIC_API_URL` and defaults to `http://localhost:8000`.

## Checks

```bash
cd backend && pytest -q && ruff check . && mypy app
cd frontend && npm run typecheck && npm run lint && npm run build
```
