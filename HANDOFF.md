# Handoff

## What EquityEngine is now

A website that helps anyone give to the public schools near them with the most kids in need. Enter a location, a gift and some preferences, and you get a donation plan with a map, contacts and a route. See the README.

## Done

- **Data:** `backend/app/data/export_schools.py` joins four NCES 2024-25 files into `frontend/public/data/`: 80,708 schools in 1x1 degree cells, plus a city and ZIP index. The membership zip (212 MB) is gitignored; re-download it with the URL in `data/raw/nces_ccd_membership_2425/fetch.json`.
- **Engine:** `frontend/src/lib/plan.ts` ranks schools by need and makes a proportional, capped, whole-unit split. It also builds the closest-schools comparison.
- **Website:** location search, gift and school-level choices, impact comparison, Leaflet map, stop cards with contacts, Google Maps route, copy and print, and a nearby-school browser.

## Next steps

1. Live at https://equityengine-two.vercel.app (Vercel project "equityengine"). No auto-deploy: redeploy with `cd frontend && npx vercel deploy --prod --yes`.
2. Record the demo video and add screenshots.
3. Add a way for schools to post current needs.
4. Write unit tests for `plan.ts` (they are not written yet).

## Older work

`backend/` also holds the earlier surplus-equipment research: E-Rate matching, the OR-Tools engine and benchmarks. It is not used by the website. History is in `docs/research-log.md`.
