# EquityEngine

**Share surplus school equipment fairly.**

Schools and government agencies get rid of working equipment while nearby districts are asking for the same thing. EquityEngine finds that surplus, matches it to real requests from school districts, and splits it so every district that asked gets a share, not just whoever asked first.

## The result on real data

A real federal surplus lot of **216 used Cisco wireless access points** can go to **33 Oklahoma school districts** that asked for about 10,600 access points.

| | First come, first served | EquityEngine |
| --- | --- | --- |
| Units shipped | 216 | 216 |
| Districts that get equipment | **4 of 33** | **33 of 33** |

The same equipment reaches eight times as many districts. The web demo also lets you raise the supply (5%, 10%, 25%, 50%, 100% of demand) to see how both methods behave as more surplus becomes available.

## How it works

1. **Find surplus.** Collect surplus lists from school districts (Olympia WA, Eastmont WA, Hilldale OK) and live GSA federal auctions.
2. **Match to need.** Match each lot to districts that requested that kind of device, using public E-Rate Form 470 requests (USAC) and NCES school records.
3. **Allocate fairly.** A Google OR-Tools optimizer first raises the smallest share any district gets, then ships as many units as possible. Every decision comes with a plain-language reason.

## Run it

Frontend demo (no backend needed; it reads `frontend/src/data/demo.json`):

```bash
cd frontend && npm install && npm run dev     # http://localhost:3000
```

Backend (Python 3.11+):

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev,ingest]'
uvicorn app.main:app --reload                 # http://localhost:8000  (GET /demo, POST /plan)
python -m app.demo --export ../frontend/src/data/demo.json   # regenerate the demo data
pytest -q                                     # 624 tests
```

## Repository

```
frontend/          Next.js web demo (one page)
backend/app/
  demo.py          Builds the demo comparison shown on the website
  api/             FastAPI routes: /health, /demo, /plan
  optimization/    The allocation engine (OR-Tools CP-SAT) and baseline methods
  data/ingest/     Downloads and cleans each public data source
  data/matching/   Matches surplus lots to district requests
data/              Raw downloads, cleaned CSVs, matches and engine output
docs/              Research log, data feasibility study and benchmark reports
```

## Honest limits

- Only one device type (wireless access points) has both real surplus and real demand today. Most surplus is Chromebooks and furniture, while E-Rate demand is network gear.
- The data has no prices or shipping costs, so the demo compares units and fairness, not cost. The engine supports budgets and costs (tested on synthetic data).
- The GSA lot is an auction, so a real transfer would mean winning the bid.

Details: [docs/reports/data_feasibility.md](docs/reports/data_feasibility.md) and [docs/research-log.md](docs/research-log.md).

## Data sources

NCES Common Core of Data 2024-25 (public domain), USAC E-Rate Form 470 (public domain), GSA Auctions API, and public surplus lists from Olympia SD, Eastmont SD 206 and Hilldale Public Schools. See [data/LICENSES.md](data/LICENSES.md).
