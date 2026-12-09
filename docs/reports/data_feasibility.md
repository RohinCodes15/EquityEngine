# Data Feasibility: Supply-Demand Matching

**Verdict: CONDITIONAL GO**, and a weak one. The data supports a narrow network-equipment demo. It does not support the claim that current public data shows verified school-to-school redistribution.

All numbers below come from `data/matching/summary.json`, produced by `python -m app.data.matching.run_matching` (as-of date 2026-12-09, the retrieval date the demand ingest used). No record was created or altered by the matcher.

## Decision criteria (set before reading the results)

- GO: at least 3 device types each have at least one `verified_current` pair.
- NO GO: zero compatible pairs of any tier.
- CONDITIONAL GO: anything between.

Observed: 1 device type overlaps, 0 verified pairs, 37 candidate pairs, 272 replay pairs. That lands in CONDITIONAL GO. The 0 verified result is not a coding artifact: no inventory row states a working or fair condition for the one overlapping type (see "Condition").

## Inputs

| | Records | Units | Notes |
| --- | --- | --- | --- |
| Surplus inventory (`inventory.csv`) | 122 | 9,356 | 4 sources; 32 current (federal GSA), 90 historical. 365 further source rows were excluded earlier as unusable or lacking a quantity. |
| Demand (`demand_requests.csv`) | 2,328 | 183,580 | USAC E-Rate Form 470, WA and OK only; 223 outstanding per source, 2,105 historical. |
| Schools (`schools.csv`) | 4,354 | n/a | NCES 2024-25, WA and OK. Not used for matching (see limitations). |

Pairs examined: 122 x 2,328 = 284,016.

## Matching rules

Implemented in `backend/app/data/matching/match.py`. A pair must pass every hard filter, in this order:

1. **Category and specification (device type).** Both rows must classify to the same device type by keyword rules in `device_types.py`. A row that matches no rule is `other_unclassified` and never matches. Types: wireless access point, network switch, router, firewall, VoIP phone, Chromebook, laptop, desktop, tablet, printer, projector, display, desk, chair, table, shelving, charging cart.
2. **Quantity.** Both must be positive whole numbers. Fill is `min(supply, demand)`; `partial_fill` is flagged when supply is smaller.
3. **Condition.** `poor` is rejected. `working` or `fair` counts as stated usable. Anything else (including a bare "used") is `usable_unverified`.
4. **Manufacturer specification.** If demand names a brand without "or equivalent" or "no preference" and it differs from the supply brand, the pair is rejected. "No preference" or the supply brand named is `stated_compatible`. A different brand with "or equivalent" is `equivalence_unverified` (the district would have to accept the supply as equivalent; the data cannot say).
5. **Geography.** Same state or bordering state is kept. A distant or unknown state is rejected. Only WA and OK borders are encoded, because demand exists only there. Supply has a city and state but no coordinates, so this is state-level, not distance.
6. **Dates.** A pair is "current" only if the supply is marked current with an end date on or after the as-of date AND the demand is outstanding per source with a window ending on or after it.

Tiers:

- `verified_current`: current pair, stated usable condition, stated manufacturer compatibility, same or bordering state.
- `candidate_current`: current pair that passes every hard filter but has an unverified condition or specification.
- `historical_replay`: at least one side is historical. This is a counterfactual ("could this lot have served that past request"), not an opportunity.

A match is a compatible pair, not an allocation. One supply lot appears in many pairs and the pairs are not de-conflicted. That is the optimizer's job.

## Results

| Tier | Pairs | Distinct supply records | Distinct demand requests | Demand units in pairs |
| --- | --- | --- | --- | --- |
| verified_current | 0 | 0 | 0 | 0 |
| candidate_current | 37 | 1 | 37 | 10,619 |
| historical_replay | 272 | 1 | 272 | 28,570 |

All 309 pairs involve one supply row: GSA lot `saleNo=3-1-QSC-I-27-110;lotNo=003`, 216 used Cisco Aironet wireless access points in Aurora, CO, auction ending 2026-12-14. All demand in the pairs is Oklahoma wireless access point requests. Washington requests were rejected as geographically distant.

Rejections (of 284,016 pairs): device type mismatch 108,454; device type unclassified 175,075; geographically distant 153; manufacturer brand required and different 25; usable-condition rejection 0 (no inventory row is marked poor). The 309 pairs that passed make up the rest.

### Current candidate detail (37 pairs, all Oklahoma)

- Quantity per request: minimum 2, median 35, maximum 5,122. 32 of 37 requests are 216 units or fewer, so a single lot could fill any one of them fully. All 37 together want 10,619 units, so the 216-unit lot can cover about 2 percent of that demand.
- Specification: 5 requests state compatibility (4 name Cisco, 1 says "No Preference"); 32 say another brand "or equivalent".
- Timing: 7 of the 37 requests have an earliest contract date before the auction ends on 2026-12-14.
- The 5 stated-compatible requests: Banner School District 31 (15 units, contract date 2026-12-11), Union Indep School District 9 (312, 2026-12-31), Oklahoma City School Dist I-89 (2,561 and 5,122, 2027-01-01), Jones Academy (5, 2027-01-04). If an unverified "used" condition were accepted, these 5 would be verified (`relaxed_condition_verified_pairs` = 5).

### Condition (the reason verified is 0)

The GSA lot text (raw file `data/raw/gsa_auctions_active/auctions.json`) says: "The items are in used condition", "Parts may be missing, and repairs may be required", and "The condition of the property is not warranted." That is not a stated working condition. The lot also gives model number AIR-AP2808I-B-K9 under an "Aironet 2802 series" heading; that inconsistency is unresolved.

### Unmatched

- Inventory: 121 of 122 records (9,140 of 9,356 units) have no demand pair. By type: 23 VoIP phone lots (7,728 units; 23 separate lots each stating 336), 5 Chromebook records (903 units), furniture (5 desk records 28 units, 14 chair records 77, 14 table records 108, 3 shelving records 9), 4 display records 18 units, 5 printers, 2 charging carts, 1 mixed laptop/desktop lot (117 units), 1 desktop record (12), 1 tablet record (16), and 43 unclassified records (117 units).
- Demand: 2,019 of 2,328 requests (144,391 of 183,580 units) have no supply pair: 601 switch requests, 264 firewall, 27 router, 178 wireless access point (153 in Washington, 25 requiring a different brand), and 949 unclassified.

## Why the overlap is so small

Form 470 "Internal Connections" is network equipment (switches, access points, routers, firewalls, cabling). The surplus we found is end-user devices (Chromebooks, phones, desktops) and furniture. The two sources describe different parts of a school's equipment, so Chromebook, furniture, audio-visual and kitchen surplus cannot match this demand source at any volume. More surplus rows would not change that; a different demand source would.

## Data limitations

- Condition is stated as working or fair for none of the matched supply; 99 of 122 inventory rows have no stated condition.
- Only one supply lot is both current and in a demand category. That lot is a federal auction (bidding, price unknown, buyer handles removal by appointment, no warranty). Nothing shows a school can or will bid, and an auction is not a free transfer.
- Demand has no prices and no model or Wi-Fi generation requirement, only a manufacturer preference, so technical compatibility is unverified. The `allowable_contract_date` is the earliest contract-signing date, not a deadline. "Outstanding" means the bidding window was open, not that the need is unmet.
- Supply has no school or district identifier. Only 15 of 2,328 demand rows carry an NCES school ID, so school-level matching is not possible; 1,702 carry a district ID, 1,481 of them from a name-matching heuristic.
- Geography is state-level only. Inventory has no coordinates and the matcher adds none. Three of the four supply sources are WA and OK school districts (Eastmont, Olympia, Hilldale), all historical.
- Replay pairs are counterfactual. The 2020 and 2025 school lists contain no network equipment, so replay uses the same current GSA lot against past Oklahoma requests.
- Device-type keyword rules are heuristics. 43 of 122 inventory rows and 949 demand rows are unclassified and cannot match by design.
- Not reviewed: USAC portal terms of use, Urban Institute license text, official DonorsChoose terms.

## What would move this to GO

1. A second demand source covering end-user devices and furniture with a verified license and school identifiers, so Chromebook and furniture surplus has something to match.
2. More current supply listings in WA and OK (or bordering states) with a stated condition and a school or district identifier.
3. Evidence that districts will acquire used equipment through the channel (for example, by auction bidding).

Kill criterion: if, after adding sources 1 and 2, fewer than 3 device types have a verified current pair, narrow the product to the single network-equipment case or stop.

## Reproduce

From `backend/` with the existing venv:

```bash
. .venv/bin/activate
python -m app.data.matching.run_matching   # writes data/matching/*
python -m pytest tests/test_matching.py    # 9 tests, synthetic fixtures only
```

Outputs: `data/matching/matches.csv`, `unmatched_inventory.csv`, `unmatched_demand.csv`, `summary.json`. Two consecutive runs produced byte-identical files.
