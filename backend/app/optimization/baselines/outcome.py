"""Result type shared by the four baselines.

Decisions use the engine's own Decision model so one evaluator can score every algorithm.
"""

from typing import Literal

from app.optimization.models import FrozenModel
from app.optimization.results import Decision

BaselineStatus = Literal["COMPLETED", "BUDGET_NOT_EVALUABLE"]

FCFS = "fcfs"
COST_FIRST = "cost_first"
HIGHEST_NEED_FIRST = "highest_need_first"
PURCHASE_ONLY = "purchase_only"
ALGORITHM_NAMES: tuple[str, ...] = (FCFS, COST_FIRST, HIGHEST_NEED_FIRST, PURCHASE_ONLY)

BUDGET_NOT_EVALUABLE_WARNING = (
    "Budget(s) are not evaluable while any cost in play is unknown; nothing was allocated. "
    "Unknown cost is never treated as 0 and budgets are never enforced on known costs only."
)
NO_COST_RANKING_WARNING = (
    "cost ranking unavailable: all costs unknown, order is the fallback "
    "(tier, geography, request_id)"
)


class BaselineOutcome(FrozenModel):
    """status is COMPLETED, or BUDGET_NOT_EVALUABLE with no decisions (same rule as the engine).

    inventory_unused_units is reported by purchase_only only (it ignores every lot); the
    evaluator recomputes it from the decisions for every algorithm.
    """

    algorithm: str
    status: BaselineStatus
    decisions: tuple[Decision, ...] = ()
    warnings: tuple[str, ...] = ()
    inventory_unused_units: int | None = None
