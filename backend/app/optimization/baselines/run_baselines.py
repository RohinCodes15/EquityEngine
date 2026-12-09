"""Write reports/baseline_results.json: the baseline benchmark (real data and SYNTHETIC).

Usage (from backend/):
    python -m app.optimization.baselines.run_baselines [--out reports/baseline_results.json]

The only file this command may write is <repo>/reports/baseline_results.json; any other --out is
refused before anything is computed. Runtime keys are the only non-deterministic fields.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from app.optimization.baselines.benchmark import (
    BenchmarkIntegrityError,
    build_report,
    load_real_inputs,
)
from app.optimization.engine import ModelInvalidError
from app.optimization.loader import ROOT, LoaderError
from app.optimization.model_builder import ModelTooLargeError

REPORT_PATH = ROOT / "docs" / "reports" / "baseline_results.json"


def resolve_out_path(raw: str | None) -> Path:
    resolved = (
        REPORT_PATH.resolve()
        if raw is None
        else (Path(raw) if Path(raw).is_absolute() else ROOT / raw).resolve()
    )
    if resolved != REPORT_PATH.resolve():
        raise ValueError(f"--out must be exactly {REPORT_PATH}, got {resolved}")
    return resolved


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Baseline allocation benchmark")
    parser.add_argument("--out", default=None, help="only reports/baseline_results.json is allowed")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out = resolve_out_path(args.out)
        report = build_report(real_inputs=load_real_inputs())
        text = json.dumps(report, indent=2, allow_nan=False)
    except (
        ValueError,
        ValidationError,
        LoaderError,
        OSError,
        BenchmarkIntegrityError,
        ModelTooLargeError,
        ModelInvalidError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
