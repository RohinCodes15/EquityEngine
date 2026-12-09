# Handoff

The short version of where things stand. The full history of the data and benchmark work is in [docs/research-log.md](docs/research-log.md).

## Done

- **Data pipeline:** 122 surplus lots from 4 sources, 2,328 E-Rate requests, and 4,354 NCES schools (WA and OK) are downloaded, cleaned and validated (`backend/app/data/ingest/`, output in `data/normalized/`).
- **Matching:** surplus is matched to requests by device type, condition, state and dates (`backend/app/data/matching/`). The one real overlap today is 216 access points against 37 Oklahoma requests from 33 districts.
- **Engine:** OR-Tools CP-SAT allocator with fairness, fulfillment and cost objectives, budgets and plain-language reasons (`backend/app/optimization/`). It is benchmarked against four simple methods in `docs/reports/`.
- **Demo:** `backend/app/demo.py` compares first come, first served with EquityEngine on the real lot plus what-if supply levels. The website (`frontend/`) shows it. Result: 4 of 33 districts served versus 33 of 33.
- **Tests:** 624 pass (`cd backend && pytest -q`). The frontend typechecks and builds as a static page.

## Next steps (in order)

1. **Deploy the frontend** (static, for example on Vercel with root `frontend/`) and put the link in the README.
2. **Polish the demo:** add a map of the districts (NCES has coordinates) and a short "why it matters" stat on the page.
3. **More matching data:** find a demand source for Chromebooks and furniture (for example DonorsChoose with a verified license) so more of the surplus can be matched.
4. **Costs:** add shipping estimates by distance so the cost objective runs on real data.
5. **Live mode:** let the page call `GET /demo` or `POST /plan` on a hosted backend instead of the bundled JSON.

## Known issues

- `ruff` and `mypy` report findings in some older ingest files.
- Online `run_all` re-downloads about 280 MB; use `--offline` to rebuild from the stored raw files.
- GSA data is live, so a fresh download will differ from the stored snapshot.
