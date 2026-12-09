"""Plain-integer snapshot of one CP-SAT solution."""

from dataclasses import dataclass

from ortools.sat.python import cp_model

from app.optimization.model_builder import Built


@dataclass(frozen=True)
class SolutionValues:
    x: dict[tuple[str, str], int]  # (lot_id, request_id) -> units transferred
    y: dict[tuple[str, str], int]  # (offer_id, request_id) -> units purchased
    u: dict[str, int]  # request_id -> unmet units
    m: int  # model's minimum-fairness variable in basis points
    by_index: dict[int, int]  # variable index -> value, used for solver hints


def read_values(solver: cp_model.CpSolver, built: Built) -> SolutionValues:
    return SolutionValues(
        x={k: solver.value(v) for k, v in built.x.items()},
        y={k: solver.value(v) for k, v in built.y.items()},
        u={k: solver.value(v) for k, v in built.u.items()},
        m=solver.value(built.m),
        by_index={v.index: solver.value(v) for v in built.all_vars},
    )
