import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.optimization import run_optimize
from app.optimization.engine import solve
from app.optimization.loader import LoaderError, load_problem
from app.optimization.models import SolveConfig

MATCH_FIELDS = [
    "tier",
    "record_id",
    "request_id",
    "device_type",
    "supply_quantity",
    "demand_quantity",
    "geo_tier",
    "flags",
]


def _write(path: Path, fields: list[str], rows: list[dict[str, str]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _match(
    tier: str, request_id: str, demand_qty: str = "30", supply_qty: str = "216"
) -> dict[str, str]:
    return {
        "tier": tier,
        "record_id": "lot1",
        "request_id": request_id,
        "device_type": "ap",
        "supply_quantity": supply_qty,
        "demand_quantity": demand_qty,
        "geo_tier": "adjacent_state",
        "flags": "condition_unverified;partial_fill",
    }


def _files(tmp_path: Path, matches: list[dict[str, str]]) -> dict[str, Path]:
    inventory = _write(
        tmp_path / "inventory.csv",
        ["record_id", "quantity"],
        [{"record_id": "lot1", "quantity": "216"}],
    )
    demand = _write(
        tmp_path / "demand.csv",
        ["request_id", "quantity", "requester_entity_id", "requester_name"],
        [
            {
                "request_id": "now1",
                "quantity": "30",
                "requester_entity_id": "E1",
                "requester_name": "One",
            },
            {
                "request_id": "now2",
                "quantity": "40",
                "requester_entity_id": "",
                "requester_name": "Two SD",
            },
            {
                "request_id": "old1",
                "quantity": "50",
                "requester_entity_id": "E3",
                "requester_name": "Three",
            },
        ],
    )
    matches_csv = _write(tmp_path / "matches.csv", MATCH_FIELDS, matches)
    return {"inventory_csv": inventory, "demand_csv": demand, "matches_csv": matches_csv}


def _standard_matches() -> list[dict[str, str]]:
    return [
        _match("candidate_current", "now1", "30"),
        _match("candidate_current", "now2", "40"),
        _match("historical_replay", "old1", "50"),
    ]


def test_loader_current_keeps_only_current_pairs_with_unknown_costs(tmp_path: Path) -> None:
    problem = load_problem("current", **_files(tmp_path, _standard_matches()))

    assert [r.request_id for r in problem.requests] == ["now1", "now2"]
    assert {r.entity_id for r in problem.requests} == {"E1", "Two SD"}  # name when no entity id
    assert all(p.unit_cost_cents is None for p in problem.pairs)
    assert problem.offers == ()
    assert problem.pairs[0].flags == ("condition_unverified", "partial_fill")
    result = solve(problem, SolveConfig(scenario="current"))
    assert result.units_transferred == 70
    assert result.costs is not None and result.costs.units_with_unknown_cost == 70


def test_loader_replay_keeps_only_replay_pairs(tmp_path: Path) -> None:
    problem = load_problem("historical_replay", **_files(tmp_path, _standard_matches()))

    assert [r.request_id for r in problem.requests] == ["old1"]


def test_loader_rejects_quantity_disagreement(tmp_path: Path) -> None:
    files = _files(tmp_path, [_match("candidate_current", "now1", "31")])

    with pytest.raises(LoaderError, match="demand quantity mismatch"):
        load_problem("current", **files)


def test_loader_rejects_unknown_inventory_record(tmp_path: Path) -> None:
    row = _match("candidate_current", "now1")
    row["record_id"] = "ghost"
    files = _files(tmp_path, [row])

    with pytest.raises(LoaderError, match="unknown inventory record"):
        load_problem("current", **files)


def test_loader_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(LoaderError, match="not found"):
        load_problem("current", matches_csv=tmp_path / "nope.csv")


def test_plan_route_solves_and_returns_the_explainable_result() -> None:
    body = {
        "problem": {
            "lots": [{"lot_id": "L1", "device_type": "ap", "quantity": 10}],
            "requests": [
                {"request_id": "r1", "entity_id": "A", "device_type": "ap", "quantity": 6}
            ],
            "pairs": [{"lot_id": "L1", "request_id": "r1", "tier": "candidate_current"}],
        },
        "config": {"scenario": "current", "mode": "staged"},
    }

    response = TestClient(app).post("/plan", json=body)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "OPTIMAL"
    assert payload["decisions"][0]["quantity"] == 6
    assert payload["costs"]["cost_complete"] is False


def test_plan_route_rejects_invalid_problem_at_the_boundary() -> None:
    body = {
        "problem": {
            "lots": [
                {"lot_id": "L1", "device_type": "ap", "quantity": 1},
                {"lot_id": "L1", "device_type": "ap", "quantity": 2},
            ]
        }
    }

    response = TestClient(app).post("/plan", json=body)

    assert response.status_code == 422


def test_cli_out_path_must_stay_inside_data_optimization() -> None:
    assert run_optimize.resolve_out_path("data/optimization/x.json").name == "x.json"
    with pytest.raises(ValueError, match="inside"):
        run_optimize.resolve_out_path("data/normalized/x.json")
    with pytest.raises(ValueError, match="inside"):
        run_optimize.resolve_out_path("data/optimization/../matching/x.json")
    with pytest.raises(ValueError, match=r"\.json"):
        run_optimize.resolve_out_path("data/optimization/x.txt")


def test_cli_weight_and_priority_parsing() -> None:
    weights = run_optimize.parse_weights("fulfillment=5,cost=0,fairness=2")
    assert (weights.fulfillment, weights.cost, weights.fairness) == (5, 0, 2)
    with pytest.raises(ValueError):
        run_optimize.parse_weights("speed=1")
    assert run_optimize.parse_priority("cost,fairness,fulfillment") == (
        "cost",
        "fairness",
        "fulfillment",
    )
    with pytest.raises(ValueError):
        run_optimize.parse_priority("fairness,luck")


def test_cli_returns_error_code_for_bad_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    code = run_optimize.main(
        ["--scenario", "current", "--weights", "cost=0,fulfillment=0,fairness=0"]
    )

    assert code == 2
    assert "error:" in capsys.readouterr().err
