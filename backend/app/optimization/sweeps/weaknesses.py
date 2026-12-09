"""Weaknesses computed from the data. Each item is fixed prose with {placeholders} plus the
computed values; the markdown only fills the placeholders. No number is typed by hand.

Runtime-derived items live in a separate list (key prefix "runtime") because they vary by run.
"""

from collections.abc import Mapping, Sequence

from app.optimization.sweeps.methods import ENGINE_DEFAULT_NAME, ENGINE_FULFILLMENT_FIRST_NAME

LOT_USING_BASELINES: tuple[str, ...] = ("fcfs", "cost_first", "highest_need_first")


def _total(cell: Mapping[str, object]) -> int:
    return sum(int(str(cell[k])) for k in ("win", "tie", "loss", "not_comparable"))


def _item(item_id: str, statement: str, **values: object) -> dict[str, object]:
    return {"id": item_id, "statement": statement, "values": values}


def _pooled(verdict: Mapping[str, object], engine: str, baseline: str, metric: str) -> dict:  # type: ignore[type-arg]
    return verdict["pooled"][engine][baseline][metric]  # type: ignore[index,no-any-return]


def _loss_item(
    verdict: Mapping[str, object], engine: str, baseline: str, metric: str, template: str, key: str
) -> dict[str, object]:
    cell = _pooled(verdict, engine, baseline, metric)
    return _item(
        key,
        template,
        engine=engine,
        baseline=baseline,
        loss=cell["loss"],
        win=cell["win"],
        tie=cell["tie"],
        n=_total(cell),
        mean_paired_difference=cell["mean_paired_difference"],
        ci95_low=cell["ci95_low"],
        ci95_high=cell["ci95_high"],
    )


UNITS_TEMPLATE = (
    "{engine} fulfils fewer units than {baseline} in {loss} of {n} unique synthetic instances "
    "(wins {win}, ties {tie}); mean paired difference {mean_paired_difference} units, "
    "95% CI [{ci95_low}, {ci95_high}]."
)
SHIPMENTS_TEMPLATE = (
    "{engine} makes more shipments than {baseline} in {loss} of {n} unique synthetic instances "
    "(fewer in {win}, equal in {tie}); mean paired difference {mean_paired_difference} "
    "shipments, 95% CI [{ci95_low}, {ci95_high}]."
)
COST_TEMPLATE = (
    "{engine} has a higher cost per fulfilled unit than {baseline} in {loss} of {n} unique "
    "synthetic instances (lower in {win}, equal in {tie}); mean paired difference "
    "{mean_paired_difference} cents per unit, 95% CI [{ci95_low}, {ci95_high}]."
)
FAIRNESS_TEMPLATE = (
    "{engine} has a lower min_fairness_bps than {baseline} in {loss} of {n} unique synthetic "
    "instances (higher in {win}, equal in {tie}); mean paired difference "
    "{mean_paired_difference} bps, 95% CI [{ci95_low}, {ci95_high}]."
)


def _pooled_items(verdict: Mapping[str, object]) -> list[dict[str, object]]:
    items = [
        _loss_item(verdict, e, "cost_first", "units_fulfilled", UNITS_TEMPLATE, f"units_{e}")
        for e in (ENGINE_DEFAULT_NAME, ENGINE_FULFILLMENT_FIRST_NAME)
    ]
    items += [
        _loss_item(
            verdict,
            ENGINE_DEFAULT_NAME,
            b,
            "number_of_shipments",
            SHIPMENTS_TEMPLATE,
            f"shipments_{b}",
        )
        for b in LOT_USING_BASELINES
    ]
    items += [
        _loss_item(
            verdict,
            e,
            "cost_first",
            "cost_per_fulfilled_unit_cents",
            COST_TEMPLATE,
            f"cost_per_unit_{e}",
        )
        for e in (ENGINE_DEFAULT_NAME, ENGINE_FULFILLMENT_FIRST_NAME)
    ]
    items += [
        _loss_item(
            verdict,
            ENGINE_FULFILLMENT_FIRST_NAME,
            b,
            "min_fairness_bps",
            FAIRNESS_TEMPLATE,
            f"fairness_{ENGINE_FULFILLMENT_FIRST_NAME}_{b}",
        )
        for b in LOT_USING_BASELINES
    ]
    return items


def _savings_item(verdict: Mapping[str, object]) -> dict[str, object]:
    summary = verdict["pooled_savings_vs_baseline"][ENGINE_DEFAULT_NAME]["cost_first"]  # type: ignore[index]
    return _item(
        "savings_not_like_for_like",
        "Against cost_first, {engine} fulfils a different number of units in {n_not} of {n_all} "
        "unique synthetic instances, so its pairwise savings are not like-for-like there "
        "(mean savings {mean_savings} cents when units differ, mean units difference {mean_units}).",
        engine=ENGINE_DEFAULT_NAME,
        n_not=summary["n_not_like_for_like"],
        n_all=int(str(summary["n_not_like_for_like"])) + int(str(summary["n_like_for_like"])),
        mean_savings=summary["mean_savings_not_like_for_like_cents"],
        mean_units=summary["mean_units_difference_not_like_for_like"],
    )


def _weights_item(fairness_section: Mapping[str, object]) -> dict[str, object]:
    rows = [r for r in fairness_section["tradeoff_curve"] if r["mode"] == "weighted"]  # type: ignore[attr-defined]
    by_cost: dict[int, list[object]] = {}
    for row in rows:
        by_cost.setdefault(int(row["w_cost"]), []).append(row["mean_units_fulfilled"])
    ranges: dict[int, tuple[object, object]] = {}
    for wc, vals in by_cost.items():
        present = [float(str(v)) for v in vals if v is not None]
        known = [v for v in vals if v is not None]
        if present:
            ranges[wc] = (
                min(known, key=lambda v: float(str(v))),
                max(known, key=lambda v: float(str(v))),
            )
    low = ranges.get(1, (None, None))
    zero = ranges.get(0, (None, None))
    return _item(
        "weighted_exchange_rate",
        "Weighted mode with w_fulfillment={w_fulfillment}: mean units fulfilled across the "
        "w_fairness settings ranges from {cost1_min} to {cost1_max} when w_cost=1 versus "
        "{cost0_min} to {cost0_max} when w_cost=0. The weights imply an exchange rate between "
        "units, cents and basis points, and a cost weight that outweighs the unit weight leaves "
        "demand unmet.",
        w_fulfillment=fairness_section["w_fulfillment"],
        cost1_min=low[0],
        cost1_max=low[1],
        cost0_min=zero[0],
        cost0_max=zero[1],
    )


def _status_item(counts: Mapping[str, object]) -> dict[str, object]:
    return _item(
        "engine_not_optimal",
        "Of {engine_runs} engine runs in the synthetic sweeps and scale stress test, "
        "{not_optimal} did not finish OPTIMAL within the deterministic-time limit "
        "(status FEASIBLE or UNKNOWN); the allocation is feasible but not proven optimal.",
        engine_runs=counts["engine_runs"],
        not_optimal=counts["engine_not_optimal"],
    )


def build_weaknesses(
    verdict: Mapping[str, object],
    fairness_section: Mapping[str, object],
    counts: Mapping[str, object],
) -> list[dict[str, object]]:
    return [
        *_pooled_items(verdict),
        _savings_item(verdict),
        _weights_item(fairness_section),
        _status_item(counts),
    ]


def build_runtime_weaknesses(
    growth: Mapping[str, Sequence[Mapping[str, object]]],
) -> list[dict[str, object]]:
    """Runtime growth from the smallest to the largest scale size (median seconds)."""
    items = []
    for method in (ENGINE_DEFAULT_NAME, ENGINE_FULFILLMENT_FIRST_NAME, "cost_first"):
        series = growth.get(method)
        if not series:
            continue
        first, last = series[0], series[-1]
        items.append(
            _item(
                f"runtime_growth_{method}",
                "{method} median runtime grows from {first_seconds} s at {first_size} to "
                "{last_seconds} s at {last_size} (ratio {ratio}).",
                method=method,
                first_size=first["size"],
                first_seconds=first["median_seconds"],
                last_size=last["size"],
                last_seconds=last["median_seconds"],
                ratio=last["ratio_to_smallest"],
            )
        )
    return items
