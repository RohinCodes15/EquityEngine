"""Run the engine on the real matched data and write JSON under data/optimization/.

Usage (from backend/):
    python -m app.optimization.run_optimize --scenario current|historical_replay \
        [--mode staged|weighted] [--priority fairness,fulfillment,cost] \
        [--weights fulfillment=1,cost=1,fairness=1] [--floor-bps N] [--out PATH]

A relative --out is resolved against the repository root and must stay inside
data/optimization/. Wall time is printed for information and is not written to the JSON.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast, get_args

from pydantic import ValidationError

from app.optimization.engine import ModelInvalidError, solve
from app.optimization.loader import ROOT, LoaderError, load_problem
from app.optimization.model_builder import ModelTooLargeError
from app.optimization.models import DEFAULT_PRIORITY, Objective, Scenario, SolveConfig, Weights
from app.optimization.results import Result

OUT_DIR = ROOT / "data" / "optimization"
DEFAULT_OUT_NAMES: dict[str, str] = {"current": "current.json", "historical_replay": "replay.json"}


def parse_weights(text: str) -> Weights:
    values: dict[str, int] = {}
    for part in text.split(","):
        key, sep, raw = part.partition("=")
        if not sep or key.strip() not in {"fulfillment", "cost", "fairness"}:
            raise ValueError(f"bad weight {part!r}; use fulfillment=N,cost=N,fairness=N")
        values[key.strip()] = int(raw)
    return Weights(**values)


def parse_priority(text: str) -> tuple[Objective, ...]:
    allowed = get_args(Objective)
    parts = [p.strip() for p in text.split(",")]
    for part in parts:
        if part not in allowed:
            raise ValueError(f"bad priority {part!r}; choose from {list(allowed)}")
    return cast(tuple[Objective, ...], tuple(parts))


def resolve_out_path(raw: str) -> Path:
    path = Path(raw)
    resolved = (path if path.is_absolute() else ROOT / path).resolve()
    if not resolved.is_relative_to(OUT_DIR.resolve()):
        raise ValueError(f"--out must stay inside {OUT_DIR}, got {resolved}")
    if resolved.suffix != ".json":
        raise ValueError("--out must end in .json")
    return resolved


def summarize(result: Result) -> list[str]:
    lines = [f"scenario={result.scenario} mode={result.mode} status={result.status}"]
    for stage in result.stages:
        detail = stage.skipped_reason or f"objective={stage.objective}"
        lines.append(
            f"  stage {stage.name}: {stage.status} {detail} "
            f"det_time={stage.deterministic_time} wall={stage.wall_time_seconds:.3f}s"
        )
    lines.append(
        f"  units: transferred={result.units_transferred} purchased={result.units_purchased} "
        f"unmet={result.units_unmet} of demand={result.total_demand_units}"
    )
    lines.append(f"  min_fairness_bps={result.min_fairness_bps} warnings={len(result.warnings)}")
    return lines


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    parser.add_argument("--scenario", required=True, choices=get_args(Scenario))
    parser.add_argument("--mode", default="staged", choices=["staged", "weighted"])
    parser.add_argument("--priority", default=None)
    parser.add_argument("--weights", default="fulfillment=1,cost=1,fairness=1")
    parser.add_argument("--floor-bps", type=int, default=None)
    parser.add_argument("--out", default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        out = resolve_out_path(args.out or str(OUT_DIR / DEFAULT_OUT_NAMES[args.scenario]))
        config = SolveConfig(
            scenario=args.scenario,
            mode=args.mode,
            priority=parse_priority(args.priority) if args.priority else DEFAULT_PRIORITY,
            weights=parse_weights(args.weights),
            floor_bps=args.floor_bps,
        )
        result = solve(load_problem(config.scenario), config)
    except (
        ValueError,
        ValidationError,
        LoaderError,
        ModelTooLargeError,
        ModelInvalidError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(result.to_json() + "\n", encoding="utf-8")
    print("\n".join(summarize(result)))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
