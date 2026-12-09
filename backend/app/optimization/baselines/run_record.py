"""One scored run of one algorithm (or engine config) on one problem."""

from dataclasses import dataclass
from typing import Literal

from app.optimization.baselines.evaluation import Evaluation


@dataclass(frozen=True)
class RunRecord:
    name: str
    kind: Literal["baseline", "engine"]
    status: str
    evaluation: Evaluation
    warnings: tuple[str, ...]
    runtime_seconds_median: float
