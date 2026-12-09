"""Status names shared by the result models."""

from typing import Literal

StageStatus = Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "MODEL_INVALID", "UNKNOWN", "SKIPPED"]
OverallStatus = Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN", "BUDGET_NOT_EVALUABLE"]
# Which limit stopped a stage that did not finish: the reproducible deterministic-time limit, the
# machine-dependent wall-time limit, or neither could be identified.
LimitHit = Literal["deterministic_time", "wall_time", "unknown"]
