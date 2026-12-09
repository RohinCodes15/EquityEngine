# EquityEngine: Dev Winter of Creativity Submission

## Title and domain

**EquityEngine: got extra stuff? Share it fairly.**

- Primary domain: **Social Impact & Public Innovation**
- Also touches: Education & Learning Innovation, Sustainability (reuse instead of e-waste), Data Science & Research

## The problem

Every year, school districts and government agencies get rid of working equipment: Wi-Fi access points, Chromebooks, desks. At the same time, nearby districts file public requests for the same kind of equipment. The two sides rarely meet. When surplus is given away, it usually goes to whoever asks first or bids highest, so small rural districts with less staff time often end up with nothing.

## Motivation

The data to fix this is already public: federal surplus auctions (GSA), district surplus lists, the E-Rate Form 470 requests schools file for network equipment (USAC), and school records (NCES). Nobody connects them. We wanted to show that open data plus a fair allocation method can get the same equipment to many more schools.

## Who it is for

- School district technology and operations staff who give away or request equipment
- State education agencies and nonprofits that coordinate donations
- Federal and local surplus programs that want their surplus to reach schools

## The solution

EquityEngine does three things:

1. **Finds surplus.** It downloads and cleans surplus lists from school districts and live GSA federal auctions.
2. **Matches it to need.** It matches each surplus lot to district requests for the same kind of device, checking condition, location and dates.
3. **Allocates fairly.** An optimizer first raises the smallest share any district receives, then ships as many units as possible. Every decision comes with a plain-language reason (for example, "fills 8.5% of request (7 of 82 units)").

**Result on real data:** one federal lot of 216 used Cisco Wi-Fi access points against 33 Oklahoma school districts that asked for about 10,600 of them.

| | First come, first served | EquityEngine |
| --- | --- | --- |
| Units shipped | 216 | 216 |
| Districts that get equipment | 4 of 33 | 33 of 33 |

The same equipment reaches eight times as many districts.

## Key features

- **See it happen:** press "First come, first served" or "Fair share" and watch 216 real Wi-Fi boxes go out to 33 real school districts, with a live counter of schools helped. Try bigger "what if" amounts too.
- **Make your own fair share plan:** anyone can type what they are giving away and which schools need it, get a fair split instantly, compare it with first come, first served, and copy the plan to send
- Real public data pipeline: 122 surplus lots, 2,328 district requests, 4,354 schools (Washington and Oklahoma), with download records (source URL, date, checksum) for every file
- Explainable optimizer: reasons for every allocation, a cause for every unmet request, and warnings when data is uncertain (unknown condition, unknown cost)
- Fairness, fulfillment and cost objectives in a configurable priority order, plus budget limits
- Benchmarked against four simple methods (first come first served, cheapest first, largest request first, buy-only) on real and synthetic data
- 624 automated tests

## Technologies

- **Optimization:** Google OR-Tools CP-SAT (integer programming), solved in stages (fairness, then fulfillment, then cost)
- **Backend:** Python, FastAPI, Pydantic
- **Frontend:** Next.js, React, TypeScript (a static page)
- **Data:** NCES Common Core of Data 2024-25, USAC E-Rate Form 470 (FY2026-27), GSA Auctions API, public surplus lists from Olympia SD, Eastmont SD 206 and Hilldale Public Schools
- **Testing:** pytest

## How it differs from existing approaches

- Surplus today is handled by auctions (highest bidder wins) or first-come lists. Neither looks at who needs it most or how widely it is shared.
- Donation platforms list items but leave matching to people. EquityEngine matches supply to filed requests automatically.
- The optimizer guarantees the best possible minimum share for every district and explains each decision, rather than a black-box ranking.

## Real-world relevance

- States or surplus programs could run it whenever a large lot becomes available, to decide how to split it.
- The same method works for any shared, scarce resource: textbooks, lab equipment, devices for families, disaster relief supplies.
- Reusing equipment keeps it out of landfills and saves school budgets.

## Current status

**Working today:** the data pipeline, matching, the optimizer, the comparison benchmark, the API (`GET /demo`, `POST /plan`) and the web demo.

**Limits we are open about:**
- Only Wi-Fi access points have both real surplus and real demand right now. Most surplus is Chromebooks and furniture, while E-Rate requests are for network gear.
- The public data has no prices or shipping costs, so the demo compares units and fairness, not cost. The engine supports costs and budgets, which are tested on synthetic data.
- The GSA lot is an auction, so a real transfer would mean winning the bid.

## Future improvements

- A map of districts and shipments
- Shipping cost estimates by distance, so the cost objective runs on real data
- A demand source for Chromebooks and furniture, so more surplus can be matched
- A form where districts can post surplus and requests directly

## Links

- Source code: https://github.com/RohinCodes15/EquityEngine
- Live demo: _add the deployed URL_
- Demo video: _add the video link_
- Setup instructions: see [README.md](README.md)
- Data feasibility study: [docs/reports/data_feasibility.md](docs/reports/data_feasibility.md)
- Benchmark results: [docs/reports/benchmark_analysis.md](docs/reports/benchmark_analysis.md)

## External resources and AI disclosure

- **Open-source libraries:** OR-Tools (Apache 2.0), FastAPI, Pydantic, Next.js, React, pypdf, pytest.
- **Data:** NCES and USAC data are public domain. GSA Auctions data comes from its public API. District surplus lists are public documents. Details are in [data/LICENSES.md](data/LICENSES.md).
- **AI tools:** AI coding assistants (Claude Code) were used to help write code, tests and documentation. The team chose the problem, the data sources, the fairness approach and the scope, and reviewed and ran the results. _Team: edit this to describe exactly who did what._
