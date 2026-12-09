"""Canonical SHA-256 digest of a prepared problem.

The digest covers everything the constraints depend on: scenario, lots, requests, offers,
eligible pairs, the global budget and the entity budgets. Two runs got identical constraints
only if their digests are equal.
"""

import hashlib
import json

from app.optimization.models import Problem, Scenario
from app.optimization.prepare import Prepared, prepare


def canonical_form(prep: Prepared) -> dict[str, object]:
    return {
        "scenario": prep.scenario,
        "lots": [lot.model_dump(mode="json") for lot in prep.lots],
        "requests": [r.model_dump(mode="json") for r in prep.requests],
        "offers": [o.model_dump(mode="json") for o in prep.offers],
        "pairs": [p.model_dump(mode="json") for p in prep.pairs],
        "global_budget_cents": prep.global_budget_cents,
        "entity_budgets": sorted(prep.entity_budgets.items()),
    }


def prepared_digest(prep: Prepared) -> str:
    text = json.dumps(canonical_form(prep), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def problem_digest(problem: Problem, scenario: Scenario) -> str:
    """Digest of prepare(problem, scenario): what an algorithm called with these arguments sees."""
    return prepared_digest(prepare(problem, scenario))
