# EquityEngine

**Got extra stuff? Share it fairly.**

When schools give away old computers or Wi-Fi gear, the first few to ask usually get everything. EquityEngine splits it up so **every school that asks gets some**.

Two things to try on the website:

1. **See it happen.** 216 real Wi-Fi boxes, 33 real school districts. Press "First come, first served" or "Fair share" and watch who gets them.
2. **Make your own plan.** Type what you are giving away and which schools need it. You get a fair split you can copy and send.

## The result on real data

A real federal surplus lot of **216 used Cisco wireless access points** can go to **33 Oklahoma school districts** that asked for about 10,600 access points.

| | First come, first served | EquityEngine |
| --- | --- | --- |
| Units shipped | 216 | 216 |
| Districts that get equipment | **4 of 33** | **33 of 33** |

The same equipment reaches eight times as many districts.

## How it works

1. **Find the extras.** Collect lists of things schools and the government no longer need (school district surplus lists, GSA federal auctions).
2. **Find who needs them.** Read the public requests schools file when they need equipment (USAC E-Rate Form 470, NCES school records).
3. **Share fairly.** Make sure the school getting the least still gets as much as possible. The real data runs through a Google OR-Tools optimizer; the "make your own plan" tool uses a simple version of the same rule in the browser (hand out one item at a time to the school with the smallest share so far).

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
frontend/          Next.js website: live example + fair share planner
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
