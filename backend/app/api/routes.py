"""HTTP routes. Request bodies are validated by pydantic at this boundary."""

from fastapi import APIRouter, HTTPException

from app.optimization.engine import ModelInvalidError, solve
from app.optimization.model_builder import ModelTooLargeError
from app.optimization.models import FrozenModel, Problem, SolveConfig
from app.optimization.results import Result

router = APIRouter()


class PlanRequest(FrozenModel):
    problem: Problem
    config: SolveConfig = SolveConfig()


@router.post("/plan", response_model=Result)
def create_plan(request: PlanRequest) -> Result:
    """Solve one scenario. INFEASIBLE and BUDGET_NOT_EVALUABLE are reported in the body."""
    try:
        return solve(request.problem, request.config)
    except ModelTooLargeError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ModelInvalidError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@router.get("/demo")
def demo() -> dict[str, object]:
    """The real-data comparison the web app shows (first come, first served vs EquityEngine)."""
    from app.demo import build_demo

    return build_demo()
