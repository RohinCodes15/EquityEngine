# Handoff

## Current state

The scaffold from the first session still stands (FastAPI app, CP-SAT solver, Next.js page; none of it verified by execution except the ingest tests below). Two data sessions added a real-data ingestion pipeline: surplus inventory (section 1) and school records plus demand requests (section 2). No frontend, optimizer, commit, push or deployment work was done, and no git repository exists yet.

## 1. Surplus inventory

### Ingestion results (retrieved 2026-12-09 UTC)

| Source | Type | Rows found | Included | Excluded | Availability today |
| --- | --- | --- | --- | --- | --- |
| `olympia_sd_surplus_items` (Olympia SD, WA, HTML) | school district page | 21 | 8 | 13 | historical (list said "available until 6-27-26") |
| `hilldale_ok_2025_surplus_list` (Hilldale, OK, PDF) | school district list | 55 | 3 | 52 | historical (dated only "2025") |
| `eastmont_206_surplus_2020_06_08` (Eastmont SD 206, WA, PDF) | board record | 365 | 79 | 286 | historical (memo dated 2020-06-08) |
| `gsa_auctions_active` (GSA Auctions API, JSON) | federal surplus listing | 46 | 32 | 14 | current (auction end dates in the future) |

- Included records: 122 total (32 current, 90 historical). Categories: furniture 55, computers_it 36, audio_visual 13, science_shop_lab 10, facility_kitchen_hvac 8.
- The "100 records" target is met only on a loose reading. 22 of the 32 GSA records are separate lots of the same 336-unit Cisco phone item. Counting distinct (source, description, quantity, location) gives 101, and that is an upper bound because some Eastmont rows repeat across page breaks.
- Only 4 sources were usable. 79 of 122 records come from one 2020 district memo, so the data is thin and skewed to one district and one year.
- Only the GSA records are current, and they are federal surplus, not school inventory. No school source verified as currently available as of today.
- Most records have no stated condition (99 of 122 are `condition_class` "unknown").
- Validation: `python -m app.data.ingest.validate` passes (no duplicate `record_id`, no missing required fields, record counts match manifests, 5 categories). 9 unit tests in `backend/tests/test_ingest_validate.py` pass. A random spot-check of 14 records against the raw files matched, but that check is loose (it confirms description words and quantity on the right page, not the exact row). A `--offline` rerun reproduced the outputs byte for byte.
- Independent re-check this session: the validator, row counts, category counts and distinct-record count above were re-run and confirmed.

### Where things are

- Raw downloads: `data/raw/<source_id>/` (exact bytes, never edited).
- Normalized: `data/normalized/inventory.csv`, `inventory.jsonl`; dropped rows with reasons in `data/normalized/excluded.csv`.
- Provenance: `data/manifests/<source_id>.json` (URL, retrieval time, HTTP status, sha256, robots result, extraction method, row counts) and `data/manifests/summary.json`.
- Scripts: `backend/app/data/ingest/` (one module per source, plus `common.py`, `schema.py`, `classify.py`, `validate.py`, `spot_check.py`, `run_all.py`).
- Setup: a project-local venv at `backend/.venv` (pydantic, pypdf, pytest). `pypdf` is declared as the optional `ingest` extra in `backend/pyproject.toml`.

Reproduce (from `backend/`):

```bash
. .venv/bin/activate
python -m app.data.ingest.run_all            # re-download and regenerate
python -m app.data.ingest.run_all --offline  # reuse stored raw files
python -m app.data.ingest.validate
python -m app.data.ingest.spot_check --n 14 --seed 7
python -m pytest tests/test_ingest_validate.py
```

## 2. NCES school records and demand requests (retrieved 2026-12-08/09)

| Source | License evidence | Found | Ingested | Excluded | Status |
| --- | --- | --- | --- | --- | --- |
| NCES CCD 2024-25 (4 CCD files plus EDGE geocodes), WA and OK | IES notice: public domain, may be used without permission; citation required | 4,354 schools | 4,354 | 0 | n/a |
| USAC E-Rate Form 470, FY2026 and FY2027, WA and OK | dataset metadata: license "Public Domain", provenance "official" | 6,177 rows | 2,328 | 3,849 | 2,105 historical, 223 outstanding per source, 0 unverified |
| DonorsChoose mirror on Hugging Face (`udayl/donors_choose_data`) | no license tag, README returns 404 | not downloaded | 0 | n/a | blocked |

- Schools: WA 2,566, OK 1,788, all data year 2024. Surplus districts: Olympia 20 (LEAID 5306180), Eastmont 12 (5302310), Hilldale 3 (4014520).
- Demand: 2,328 requests (target was 500). OK computers_it 778, OK other 898, WA computers_it 337, WA other 315. Only Form 470 lines of service type "Internal Connections" counted in "Each" units with a stated quantity were kept.
- "Outstanding" means the Form 470 28-day minimum bidding window (`allowable_contract_date`) had not ended as of retrieval. It does not mean the equipment is still needed. No demand is verified as unmet.
- Verified this session by re-running: `validate_demand` PASS, `validate` PASS, 23 tests pass (9 old, 14 new), counts above match the CSVs, `inventory.csv` unchanged. A row-level spot-check of 20 records per group matched, but it reuses the pipeline's own line hash and description builder, so the description match is not fully independent.
- Null counts, demand (of 2,328): `unit_price`, `total_price`, `derived_total_price`, `currency` always null (Form 470 has no prices); `ncessch` 2,313; `leaid` 626; `entities_served` 1,879; lat/lon 19; `manufacturer_text` 3; `join_note` 793.
- Null counts, schools (of 4,354): `title_i_status` and `magnet` always null (not in the 2024-25 files used); `free_or_reduced_price_lunch` 214; `enrollment` 32; `virtual` 30; grade range 29.
- Joins: only 15 requests carry an `ncessch`; 1,702 carry a LEAID (155 from source codes, 66 from exact names, 1,481 from a heuristic that strips generic words, requires unique name stems in the state and a matching city). Treat the 1,481 as lower confidence. The Eastmont and Hilldale findings depend on it.
- Licensing: NCES and USAC data are public domain. The Urban Institute API was skipped because its robots.txt has `Disallow: /api/`. Not reviewed: USAC portal terms-of-use page, Urban Institute ODC-By text, official DonorsChoose terms (Cloudflare-blocked).

### Compatibility with surplus inventory (`data/manifests/compatibility.json`)

- Category: only computers_it overlaps, and not like-for-like. Inventory is Chromebooks, phones and desktops (8,985 units); demand is network gear (switches, access points, routers; 88,085 units). Furniture, audio-visual, science and kitchen inventory has no demand. 1,213 requests are `other` (cabling, racks, firewalls, power backup).
- Geography: WA and OK are the only states with both inventory and demand. Hilldale has 6 requests (4 comparable, 277 units) and Eastmont has 4 (3 comparable, 706 units); all historical, none outstanding. Olympia has 0 joined requests (not investigated).
- Field gaps: no price on either side, no make, model or condition requirement in demand, inventory has no `ncessch` or LEAID, and one demand quantity covers a whole Form 470 service line that may span several schools.
- Units: quantities are whole integers, all kept lines are "Each".
- Bottom line: the data can be joined by state and district, but supply and demand do not match well. Chromebook surplus does not meet network-equipment demand. A matching demo needs a demand source for end-user devices and furniture (for example DonorsChoose with a verified license) or a deliberate scope decision.

Reproduce (from `backend/`; an online `run_all` re-downloads about 280 MB including a 212 MB zip):

```bash
. .venv/bin/activate
python -m app.data.ingest.run_all --offline
python -m app.data.ingest.validate_demand
python -m app.data.ingest.spot_check_demand --n 20 --seed 11 --only comparable
python -m app.data.ingest.compatibility
python -m pytest tests/test_ingest_validate.py tests/test_ingest_demand.py
```

Outputs: `data/normalized/` (`schools.csv/.jsonl`, `demand_requests.csv/.jsonl`, `demand_excluded.csv`), `data/manifests/` (one JSON per source, `summary.json`, `compatibility.json`), license quotes in `data/LICENSES.md`.

## 3. Supply-demand matching and feasibility verdict

Verdict: **CONDITIONAL GO** (weak). Full evidence in `docs/reports/data_feasibility.md`.

- Code: `backend/app/data/matching/` (`device_types.py`, `match.py`, `run_matching.py`). Tests: `backend/tests/test_matching.py` (9 pass, synthetic fixtures only). Outputs: `data/matching/` (`matches.csv`, `unmatched_inventory.csv`, `unmatched_demand.csv`, `summary.json`). Two consecutive runs were byte-identical.
- Rules: same device type (keyword classifier; unclassified never matches), positive quantities, condition not poor, manufacturer spec not contradicted, same or bordering state, dates current on both sides for a current match. Tiers: `verified_current`, `candidate_current`, `historical_replay` (counterfactual).
- Counts: 122 inventory records (9,356 units) x 2,328 demand requests (183,580 units) = 284,016 pairs examined. Result: 0 verified current, 37 candidate current, 272 historical replay. All 309 pairs use one supply row: a GSA auction lot of 216 used Cisco Aironet access points in Aurora, CO (auction ends 2026-12-14), against Oklahoma access-point requests.
- Why verified is 0: the lot says "Parts may be missing, and repairs may be required" and is not warranted. If "used" were accepted as usable, 5 requests would be verified (the ones naming Cisco or "No Preference").
- Unmatched: 121 of 122 inventory records, 2,019 of 2,328 demand requests.
- Structural limit: Form 470 "Internal Connections" is network gear only, while surplus is end-user devices and furniture, so Chromebook and furniture surplus cannot match this demand source at any volume.
- The 216-unit lot can cover about 2 percent of the 10,619 units in the 37 current candidate requests, and 7 of those 37 requests have contract dates before the auction ends.
- Reproduce (from `backend/`): `python -m app.data.matching.run_matching` and `python -m pytest tests/test_matching.py`.

## 4. Optimization engine (OR-Tools CP-SAT)

Scope is the CONDITIONAL GO case: the engine is generic over device types, but the only real current scenario is the one 216-unit access-point lot against 37 Oklahoma candidate requests. The data has no prices, transfer costs or supplier offers, so no costs were invented and no purchase can happen in the real runs.

- Formulation was reviewed by an Opus subagent before implementation (verdict: approve with changes). Its changes were adopted: lexicographic staged solve by default instead of a weighted sum; fairness per (requester entity, device type) normalized by what the group could ever receive; unknown costs stay `None` and are never treated as 0; a budget with any unknown cost in play returns `BUDGET_NOT_EVALUABLE`; infeasibility core from solver assumptions; deterministic time limit, one worker, fixed seed; rule-based causes for unmet demand; tie-break stages.
- Modes: `staged` (default, priority order configurable, default fairness, fulfillment, cost) and `weighted` (integer weights for fulfillment, cost, fairness; output carries the per-term breakdown and a warning that the weights imply an exchange rate between units, cents and basis points). Optional hard fairness floor, global budget and per-entity budgets.
- Output (`Result`): status per stage, decisions with reasons, unmet demand with cause, group fairness table with the bottleneck group, remaining inventory per lot, costs block (`known_cost_cents`, `units_with_unknown_cost`), zero-slack constraints, warnings, infeasibility core.
- Code: `backend/app/optimization/` (`models.py`, `results.py`, `prepare.py`, `model_builder.py`, `solution.py`, `engine.py`, `groups.py`, `explain.py`, `notices.py`, `loader.py`, `run_optimize.py`). Tests: `backend/tests/test_optimization_*.py` plus `optimization_helpers.py`.
- The old skeleton was replaced, not kept alongside: `solver.py`, `app/domain/models.py` and `tests/test_solver.py` were deleted, and `POST /plan` now takes `{problem, config}` and returns the new `Result`.

### Verification evidence (re-run by the caller)

- `python -m pytest -q` from `backend/`: 148 passed (115 new optimization tests, 32 ingest and matching tests, 1 health test). Tests cover feasibility (recomputed from the Result, not trusted from the solver), fairness, infeasible scenarios (floor too high names the floor; budget with unknown costs; zero budget; one entity budget binding; empty input), inventory conservation (shipped + remaining = lot quantity and allocated + unmet = demand over 30+ seeded random problems), determinism, cost handling, tie-break, boundary validation and replay isolation.
- Real runs: `python -m app.optimization.run_optimize --scenario current --out data/optimization/current.json` and `--scenario historical_replay --out data/optimization/replay.json` (the CLI only writes inside `data/optimization/`). Re-running produced byte-identical files.
- Current scenario: status OPTIMAL, 37 requests in 33 requester-entity groups, 10,619 units demanded. 216 units shipped from the single lot (remaining 0), 0 purchased, 10,403 unmet, all `supply_exhausted`. Cost stage SKIPPED because all 37 options have unknown cost. Fairness optimum is 774 basis points; the bottleneck group is entity 139850 (Dickson Indep School Dist 77), 12 of 155 reachable units. I confirmed 774 independently with a separate integer calculation over the group caps (216 units meet 774, 775 would need 217). Every decision pair exists in `data/matching/matches.csv` with tier `candidate_current`.
- Replay scenario (counterfactual, labelled as such): OPTIMAL, 272 requests, 28,570 units demanded, 216 shipped, 28,354 unmet, fairness optimum 46 basis points (it is above 0 only because there are 212 groups for 216 units).
- Output carries these warnings: unknown cost, `condition_unverified`, `equivalence_unverified`, whole-unit rounding favours small requests, 33 tiny shipments in the current run with no shipping cost modelled.

### Limitations

- Results are quantity allocations of one lot. With 216 units for 10,619 requested, the engine can only spread a 2 percent supply thinly; this says nothing about cost-optimality because no costs exist. Fairness-first makes 33 shipments of 1 to 17 units each.
- No purchase path has been exercised on real data (no supplier offers). Purchasing is covered only by synthetic tests.
- The engine ignores contract dates and auction timing: 7 of the 37 current requests have contract dates before the 2026-12-14 auction end. The lot is a federal auction, so a "transfer" is really a bid that may not be won.
- "Fairness" is per requester entity (mostly districts), not per school.
- Budgets are read literally: any unknown cost in play blocks every budget, including an entity budget whose own options are all known.
- `ruff check .` reports 36 findings and `mypy app` reports 6 errors, all in older ingest files that were not touched. The new files are clean.
- `frontend/src/lib/api.ts` still types the old `/plan` shape and no longer matches the backend. No frontend change was made, as instructed.
- An empty `backend/app/domain/` directory remains (only `__pycache__`; the delete was blocked by a hook). Remove it by hand.
- Coverage was not measured because pytest-cov is not a declared dependency.
- `pip install -e '.[dev]'` was run in `backend/.venv` only (ortools 10.0.0 on Python 3.15.2). The `ortools` entry in `pyproject.toml` is not version-pinned.

## 5. Baseline benchmark (`docs/reports/baseline_results.json`)

Four baselines compared with the engine on identical inputs: same prepared problem, same eligible pairs, offers, budgets and scenario filter, and one shared evaluator that checks feasibility and computes every metric from the decisions (the engine's own numbers are not trusted).

- `fcfs`: requests in arrival order (real data: `request_date` ascending, then `request_id`), each served fully before the next, transfers first then cheapest purchases.
- `cost_first`: all (request, source) options sorted by unit cost, unknown last, then tier, geography, request id. When all costs are unknown it falls back to that tie-break and says so.
- `highest_need_first`: requests by units requested, largest first, served like `fcfs`.
- `purchase_only`: ignores all inventory, buys from offers only.
- Engine configs, declared before running and both reported: `engine_default` (fairness, fulfillment, cost) and `engine_fulfillment_first` (fulfillment, cost, fairness).
- Budget rule is identical for all: a budget with any unknown cost in play returns `BUDGET_NOT_EVALUABLE` with no decisions.
- Code: `backend/app/optimization/baselines/`. Tests: `backend/tests/test_baselines_*.py`. Reproduce from `backend/`: `python -m app.optimization.baselines.run_baselines` (about 93 s).

### Verification evidence (re-run by the caller)

- `python -m pytest -q`: 468 passed (148 earlier plus 320 new). New tests cover exact allocations on handmade problems, inventory conservation, no over-allocation, eligibility, budget compliance and offer capacity over 30+ seeded random problems for all four baselines, `BUDGET_NOT_EVALUABLE`, determinism, evaluator rejection of infeasible allocations, hand-calculated metrics, and the CLI output-path guard. `ruff` and `mypy` pass on the new files.
- Report check: every real-data run has zero feasibility violations, and no engine run was non-OPTIMAL (4 real-data, 120 synthetic). Two full runs matched exactly once the runtime keys were stripped.
- I recomputed first-come-first-served on the current scenario separately from the matcher and demand files: 6 shipments totalling 216 units, matching the report. The largest request is 5,122 units, consistent with `highest_need_first` making 1 shipment.

### Real data results (1 lot of 216 units, no prices, no offers, no budgets)

Units fulfilled / min fairness (basis points) / Jain index / serviceable groups with zero fulfillment / shipments:

| Run | Current (216 of 10,619 demanded) | Replay (216 of 28,570 demanded) |
| --- | --- | --- |
| fcfs | 216 / 0 / 0.1153 / 29 / 6 | 216 / 0 / 0.0257 / 205 / 7 |
| cost_first | 216 / 0 / 0.1506 / 27 / 6 | 216 / 0 / 0.0284 / 205 / 7 |
| highest_need_first | 216 / 0 / 0.0303 / 32 / 1 | 216 / 0 / 0.0047 / 211 / 1 |
| purchase_only | 0 / 0 / none / 33 / 0 | 0 / 0 / none / 212 / 0 |
| engine_default | 216 / 774 / 0.7735 / 0 / 33 | 216 / 46 / 0.1973 / 0 / 212 |
| engine_fulfillment_first | same as engine_default | same as engine_default |

- Total fulfillment is identical (216 units) for every method that can use the lot. The engine's real-data advantage is only fairness, and it pays for it with many more shipments (33 versus 6 for fcfs in the current scenario).
- `purchase_only` fulfils 0 because the data has no supplier offers.
- Both engine configs coincide because supply caps fulfillment and the cost stage is skipped (costs unknown).
- Median runtimes: baselines about 0.3 ms (current) and 2 ms (replay); engine 14 to 17 ms (current) and about 82 ms (replay).
- All transfer costs are unknown (`None`). `procurement_cost_cents` 0 with `complete: true` means nothing was purchased, not a price. Cost and budget comparisons are impossible on real data.

### Synthetic results (generated, NOT real data or real prices; 20 instances per regime, seeds 1..20)

- Regimes: scarce supply (about 25% of demand), balanced (about 60%), budget-constrained (about 40% supply, budget about 30% of the cost to serve all demand). Offer prices, transfer costs and budgets come from author-chosen generator parameters recorded in the report.
- `engine_default` wins `min_fairness_bps` and Jain against every baseline in all 20 instances of every regime. `min_fairness_bps` favours it by construction because the engine optimizes that metric first.
- `engine_default` fulfils fewer units than `cost_first` in 4, 17 and 20 of 20 instances (scarce, balanced, budget-constrained). It never loses on units to `fcfs`, `highest_need_first` or `purchase_only`.
- `engine_fulfillment_first` fulfils at least as many units as every baseline in all 60 instances. This is a check that the engine and baselines share the same feasible set, not a headline win. It loses to `cost_first` on min fairness in 2 balanced and 1 budget-constrained instances, and on Jain in 5 and 6 of those two regimes.
- Cost per fulfilled unit: `cost_first` beats `engine_default` in 11, 17 and 20 instances; `engine_fulfillment_first` loses to `cost_first` here once (balanced).
- Baselines usually make fewer shipments than the engine. The report lists every case where a baseline beats the engine (28, 43 and 26 per regime).

### Limitations

- Real data has one lot and no prices, offers or budgets, so the benchmark cannot measure procurement or transportation cost there. The data model has one per-pair unit cost, so "transportation cost" means that transfer cost.
- Synthetic instances are small and come from author-chosen parameters; 20 instances per regime and no significance test. They show behaviour on these regimes, not real-world performance.
- Cost metrics compare allocations that fulfil different numbers of units; read cost per fulfilled unit together with units fulfilled.
- Entity budgets are exercised in unit tests only, not in the synthetic regimes.
- The uniform budget rule blocks `purchase_only` when an unknown pair cost exists that it would never use.
- Coverage was not measured (pytest-cov is not installed). The synthetic generator and aggregator tests were written alongside the code, so no failing-first run was observed for those two modules.

## 6. Sensitivity analysis and stress tests (`docs/reports/benchmark_results.json`, `docs/reports/benchmark_analysis.md`)

Engine (two configs) versus the four baselines across budgets, inventory shortage, transfer cost and fairness weights, plus stress tests. Real-data scenarios and synthetic stress tests are in separate sections and never mixed. The markdown is generated from the JSON by code (no hand-typed numbers).

- Code: `backend/app/optimization/sweeps/` (grids and seeds declared in code before running). Tests: `backend/tests/test_sweeps_*.py`. Independent checker: `backend/scripts/verify_benchmark_independently.py`. Reproduce from `backend/`: `python -m app.optimization.sweeps.run_benchmark` (about 12 minutes; writes only the two report files). `baselines/synthetic.py` gained optional `GeneratorOverrides`; default output is unchanged (golden hash test) and `docs/reports/baseline_results.json` was not touched.
- Sweeps (synthetic, 10 seeds per point except the weights sweep): budget 0.05 to 2.0 of serve-all cost; supply 5% to 150% of demand; transfer cost multiplier 0 to 16; weighted-mode grid (w_fulfillment=100, w_cost in {0,1}, w_fairness in {0,1,10,100,1000}) plus all 6 staged priority orders.
- Reductions recorded in meta: the weights sweep uses 5 seeds, the largest scale size uses 2 seeds, and engine timing repeats are 1 in the sweeps, weight grid and large scale (3 for baselines and small scale).

### Verification evidence (re-run by the caller)

- `python -m pytest -q`: 623 passed (468 earlier plus 155 new). `ruff` and `mypy` clean on the new files per the implementer.
- Identical constraints: 278 of 278 instances had identical canonical problem digests across all methods, 0 digest mismatches, 0 evaluator violations, over 1,766 method runs.
- I re-read the pooled result for `engine_default` versus `cost_first` on units from the JSON: 26 wins, 9 ties, 175 losses over 210 unique instances, mean paired difference -9.06 units, 95% bootstrap CI [-11.64, -6.61]. It matches the summary below. The implementer's independent checker recomputed one instance (five methods, not `engine_fulfillment_first`) and one bootstrap CI, all matching.

### Actual results (synthetic unless stated; pooled over 210 unique instances, 95% CI)

- `engine_default` (fairness first) beats fcfs, highest_need_first and purchase_only on units, min fairness and cost per unit. It loses to `cost_first` on units (-9.1 on average; 175 of 210 losses) and on cost per unit (+4.3 cents), and wins min fairness (+3,947 bps, favoured by construction because it optimizes that metric first).
- `engine_fulfillment_first` never fulfils fewer units than any baseline (against `cost_first`: 96 wins, 114 ties, +8.6 units, -1.3 cents per unit). Its min fairness is lower than `cost_first` in 9 instances.
- Total cost against `purchase_only` goes against both engine configs because they serve more units; most pairwise savings are not like-for-like (for example 201 of 210 for `engine_default` versus `cost_first`).
- Transfers cost more than buying once the multiplier reaches 4 (40,000 bps). At multipliers 8 and 16, `engine_default` fulfils fewer units than `purchase_only` in 6 of 10 seeds (inconclusive).
- Weights sweep: `engine_default` reaches about 923 units and 6,839 bps min fairness; the best baseline reaches 1,036 bps. `engine_fulfillment_first` reaches 934 units and 2,988 bps. Weighted runs with `w_cost=1` and low `w_fairness`, and the cost-first staged orders, serve 0 units: the weights imply an exchange rate between units, cents and basis points. The engine's warning is recorded.
- Runtime: baselines about 0.0006 s; engine median in the sweeps 0.06 to 0.14 s. Scale test (engine_default): OPTIMAL at 12/40/10 and 30/100/20; at 60/200/40 FEASIBLE in 4 of 5 (hit the limit, median 23.6 s); at 120/400/60 FEASIBLE in 2 of 2 (median 70.8 s, versus 0.05 s for fcfs). `engine_fulfillment_first` stayed OPTIMAL at every size (15.0 s at the largest).
- Stress: 12 of 12 degenerate cases met their pre-declared expectations (including floor above achievable: both engines INFEASIBLE with the floor named; all-unknown costs with a budget: every method BUDGET_NOT_EVALUABLE).
- Failure cases (530 listed, 0 integrity failures): 26 engine runs not OPTIMAL (4 declared, 22 FEASIBLE: 12 weighted fairness runs, 6 scale, 4 sweep); 252 cases where the engine fulfils fewer units than a baseline; 230 where its cost per unit exceeds `cost_first`; 30 engine calls over the 5 s threshold; worst quality gap 1,082 units behind `cost_first`.
- Real data (REAL, one 216-unit lot, no costs): every method moves 216 units except `purchase_only` (0). Baselines get 0 bps min fairness (27 to 32 of 33 groups at zero in current; 205 to 211 of 212 in replay); the engine gets 774 bps (current) and 46 bps (replay) with 0 zero groups. Costs and savings are reported as None with a reason.
- What-if (NOT real supply; lot scaled to 5, 10, 25, 50, 100% of demand, quantities only): engine min fairness in the current scenario is 1,500, 2,608, 4,718, 6,417 and 10,000 bps, versus 0 for the baselines until 100%.

### Limitations

- Synthetic instances are small and use author-chosen parameters; n is 10 per grid point (5 or 2 for some), so intervals are wide and "inconclusive" is not evidence of equality. Only global budgets are swept.
- The fairness metric favours the engine by construction. Cost metrics compare allocations that fulfil different unit counts. Baselines are untuned single-pass rules, so nothing here shows the engine beats every possible heuristic.
- Fairness-first is the engine's default but costs units and money against `cost_first`, and it is slower; the fulfillment-first config is the better all-round performer on these synthetic regimes but has weaker fairness. Choosing a default is an open decision.
- At 200+ requests `engine_default` often stops FEASIBLE rather than OPTIMAL within the deterministic-time limit.
- The generated "Weaknesses" section in `benchmark_analysis.md` lists every comparison, including ones where the engine wins or the count is 0 (for example "fewer units ... in 0 of 210"). It says so, but read the counts, not the headings. The Markdown is 1,582 lines.
- Timings are machine-dependent wall clock; baselines are pure Python and the engine builds CP-SAT models, so the runtime comparison is not algorithmic.
- All costs in these results are synthetic generator parameters. No real price, auction bid or shipping cost exists in the data.

## Judgement calls to review (surplus inventory)

- Eastmont tech pages list one asset tag per row with no quantity column. Rows were counted per model (5 records, 903 Chromebooks) and flagged in `quantity_text`.
- Eastmont rows sent to "District Storage" or another school were excluded (30). Rows with a blank destination were included, which is an assumption. Pages 19 and 20 were skipped because their text order is unreliable. Location is null where no title line precedes the table.
- Hilldale: only items with an explicit leading count were included.
- GSA: only lots with an explicit "(N)" prefix were used. Six lab-equipment lots were excluded because of boilerplate saying items may be nonfunctional. The source URL keeps the public `DEMO_KEY`. Contact fields are not stored.
- Category and `condition_class` come from keyword rules in `classify.py`. Some items may be miscategorized.

## Next steps by phase

0. Decide scope from the CONDITIONAL GO verdict: either find an end-user-device and furniture demand source plus more current WA/OK supply with stated condition (see "What would move this to GO" in `docs/reports/data_feasibility.md`), or narrow the product to network equipment.
1. Data: add more verified school and board sources to reduce dependence on Eastmont, and find sources with stated condition and current availability. Decide whether the 22 repeated GSA lots should count as separate records or be grouped. Find a demand source for end-user devices and furniture so supply and demand actually match; review the heuristic LEAID joins; add `ncessch` or LEAID to surplus inventory rows (publisher to LEAID mapping exists for Olympia, Eastmont, Hilldale).
2. Setup: install backend dev dependencies (fastapi, ortools, ruff, mypy) and run `pytest -q`, `ruff check .`, `mypy app`. The two older test files fail to import until fastapi and ortools are installed. Install frontend dependencies and run typecheck and build.
3. Git: initialize the repository and make the first commit once the owner approves. Decide whether `data/raw` is committed or fetched on demand.
4. Optimization: the engine exists (section 4). Next: get real transfer or auction prices and supplier offers so the cost stage and purchasing can run on real data; model auction timing against contract dates; add shipping cost; pin the `ortools` version; sync the frontend API client to the new `/plan` shape when frontend work starts.
5. Backend: add pydantic validation for duplicate rows and unknown ids in the API.
6. Frontend: input form and plan results view with accessible markup.
7. Release: run the verification loop and a security review before any deployment.

## Blockers and open issues

- Demand data has no prices and almost no school-level IDs (15 of 2,328 requests have `ncessch`). The optimizer can only use district-level or state-level demand until that improves.
- DonorsChoose is blocked: the only reachable copy is an unofficial Hugging Face mirror with no license, and the official pages are Cloudflare-blocked for curl.
- `__pycache__` directories remain under `backend/` because a hook blocked deleting them; `.gitignore` covers them.
- Full `pytest` fails to import `tests/test_health.py` and `tests/test_solver.py` until fastapi and ortools are installed in the venv. The 23 ingest tests pass.

- Sources that failed or were not used: Rochester WA lists (404 now), Issaquah (no usable URL found; only a Google Docs export was seen), Willows USD (not looked up), boardbook.org (all 11 URLs returned HTTP 400), Chabot-Las Positas CCD lists (college district, mostly "via proper disposal" and "1 lot" rows), Omak SD (no quantity column), Sedro-Woolley SD (broken items, no quantities), Leon County SD, Broward, Marana and Escambia (403 or 404 or redirect to GovDeals or Public Surplus).
- GovDeals, PublicSurplus and Municibid were deliberately not scraped. Municibid's terms reportedly forbid automated access (not verified verbatim). The other two were not read.
- Only robots.txt was checked for each host. No site's terms of use were reviewed. The GSA signed S3 redirect returns 403 for robots.txt, so it could not be evaluated. `eastmont206.org` serves an incomplete TLS chain, so downloads fall back to `curl`, which still verifies certificates.
- The GSA data is live, so an online rerun will differ from the stored snapshot.
- `ruff` and `mypy` have not been run (not installed).
- The frontend `lint` script uses `next lint`, which needs an ESLint config that does not exist yet.
- No OR-Tools skill or agent exists. Use the official OR-Tools documentation.
- The context7 MCP server is not configured, so the `ecc:docs-lookup` agent cannot fetch documentation.
- The solver treats each school and item pair as one row, so duplicate rows overwrite each other. Input validation for this is not written yet.
