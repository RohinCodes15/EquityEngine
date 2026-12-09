# EquityEngine: Agent Guide

## Purpose

EquityEngine helps people give to the public schools near them with the most students from low-income families. Keep it simple: one page, three questions, one clear plan.

## Architecture map

- `frontend/src/app/page.tsx`: the page (hero, planner, how it works).
- `frontend/src/app/Planner.tsx`: location search, form, results, school browser.
- `frontend/src/app/SchoolMap.tsx`: Leaflet map, loaded client-side only.
- `frontend/src/lib/plan.ts`: the planning engine and gift types.
- `frontend/src/lib/schools.ts`: school loading by map cell, distance, place search.
- `frontend/public/data/`: generated data. Do not edit by hand; run `cd backend && python -m app.data.export_schools`.
- `backend/`: data export plus the older surplus-matching research and OR-Tools engine (not used by the site).

## Conventions

- Keep the page jargon-free. Say "low-income families", not "FRL".
- Never invent numbers. Every figure on the page comes from NCES data or the plan.
- Keep files small and focused. Make inputs accessible (labels, keyboard support, focus rings).

## Verification

```bash
cd frontend && npm run typecheck && npm run build
cd backend && . .venv/bin/activate && pytest -q
```
