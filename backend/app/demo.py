"""The demo scenario shown in the web app.

Real data: one surplus lot of used wireless access points (GSA auction) against the Oklahoma
school districts whose E-Rate Form 470 requests it can fill. The lot can be scaled up as a
"what if" so you can see how each method behaves as supply grows.

Compares first-come-first-served (requests served in date order) with EquityEngine
(fairness first: maximize the smallest share any district receives, then total units).

    python -m app.demo                       # print a summary
    python -m app.demo --export PATH.json    # write the snapshots the frontend uses
"""

import argparse
import csv
import json
from pathlib import Path

from app.optimization.baselines.algorithms import run_baseline
from app.optimization.baselines.benchmark import real_arrival_order
from app.optimization.engine import solve
from app.optimization.loader import DEMAND_CSV, INVENTORY_CSV, load_problem
from app.optimization.models import Problem, SolveConfig
from app.optimization.results import Decision

SCENARIO = "current"
WHAT_IF_SHARES = (0.05, 0.10, 0.25, 0.50, 1.0)  # supply as a share of total demand


def _rows(path: Path, key: str) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return {row[key]: row for row in csv.DictReader(handle)}


def _with_supply(problem: Problem, units: int) -> Problem:
    """The same problem with the (single) lot resized to `units`."""
    lots = tuple(lot.model_copy(update={"quantity": units}) for lot in problem.lots)
    return problem.model_copy(update={"lots": lots})


def _by_entity(decisions: tuple[Decision, ...]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for d in decisions:
        totals[d.entity_id] = totals.get(d.entity_id, 0) + d.quantity
    return totals


def _summary(received: dict[str, int], demand: dict[str, int]) -> dict[str, object]:
    shares = [received.get(e, 0) / q for e, q in demand.items()]
    return {
        "units": sum(received.values()),
        "districts_served": sum(1 for e in demand if received.get(e, 0) > 0),
        "min_share_pct": round(100 * min(shares), 1),
        "shipments": len(received),
    }


def run_scenario(problem: Problem, supply: int, arrival: tuple[str, ...]) -> dict[str, object]:
    scaled = _with_supply(problem, supply)
    fcfs = _by_entity(run_baseline("fcfs", scaled, SCENARIO, arrival).decisions)
    engine = _by_entity(solve(scaled, SolveConfig(preset="fairness_first")).decisions)
    demand: dict[str, int] = {}
    for r in scaled.requests:
        demand[r.entity_id] = demand.get(r.entity_id, 0) + r.quantity
    return {
        "supply": supply,
        "fcfs": {"summary": _summary(fcfs, demand), "by_district": fcfs},
        "engine": {"summary": _summary(engine, demand), "by_district": engine},
    }


def build_demo() -> dict[str, object]:
    problem = load_problem(SCENARIO)
    arrival = real_arrival_order(problem)
    demand_rows = _rows(DEMAND_CSV, "request_id")
    lot = problem.lots[0]
    lot_row = _rows(INVENTORY_CSV, "record_id")[lot.lot_id]

    districts: dict[str, dict[str, object]] = {}
    for r in problem.requests:
        row = demand_rows[r.request_id]
        d = districts.setdefault(
            r.entity_id,
            {"id": r.entity_id, "name": row["requester_name"].strip(), "city": row["city"].strip(),
             "state": row["state"].strip(), "demand": 0, "first_request": row["request_date"]},
        )
        d["demand"] = int(d["demand"]) + r.quantity  # type: ignore[call-overload]
        d["first_request"] = min(str(d["first_request"]), row["request_date"])

    total_demand = sum(r.quantity for r in problem.requests)
    levels = [lot.quantity] + [round(total_demand * s) for s in WHAT_IF_SHARES]
    return {
        "lot": {
            "description": lot_row["description"],
            "location": lot_row["location"],
            "source": lot_row["publisher"],
            "real_units": lot.quantity,
        },
        "device_type": lot.device_type,
        "total_demand": total_demand,
        "districts": sorted(districts.values(), key=lambda d: str(d["first_request"])),
        "scenarios": [run_scenario(problem, units, arrival) for units in levels],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--export", type=Path, help="write the demo JSON here")
    args = parser.parse_args()
    demo = build_demo()
    if args.export:
        args.export.write_text(json.dumps(demo, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {args.export}")
    for s in demo["scenarios"]:  # type: ignore[attr-defined]
        print(s["supply"], "fcfs", s["fcfs"]["summary"], "| engine", s["engine"]["summary"])


if __name__ == "__main__":
    main()
