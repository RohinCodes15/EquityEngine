"""Markdown: the four sweeps (per-point mean tables, paired comparisons, trade-off curve)."""

from collections.abc import Mapping, Sequence
from typing import Any

from app.optimization.sweeps.md_format import fill, heading, num, paired_text, paragraph, table

Report = Mapping[str, Any]
TABLE_METRICS: tuple[str, ...] = (
    "units_fulfilled",
    "min_fairness_bps",
    "jain_index",
    "cost_per_fulfilled_unit_cents",
    "total_cost_cents",
    "savings_vs_all_purchase_cents",
    "number_of_shipments",
)
PAIRED_TABLE_METRICS: tuple[str, ...] = (
    "units_fulfilled",
    "min_fairness_bps",
    "cost_per_fulfilled_unit_cents",
    "number_of_shipments",
)
FACTOR_BLURBS: dict[str, str] = {
    "budget": "Budget sweep: the global budget varies; every other factor is the base regime.",
    "supply": "Inventory-shortage sweep: total lot supply varies; every other factor is the base.",
    "transport": (
        "Transportation-cost sweep: every transfer unit cost is multiplied; the budget stays "
        "fixed in cents; every other factor is the base regime."
    ),
}


def _mean(point: Mapping[str, Any], method: str, metric: str) -> object:
    stat = point["aggregates"][method][metric]
    if stat["n_none"]:
        return f"{num(stat['mean'])} (n={num(stat['n'])}, None={num(stat['n_none'])})"
    return stat["mean"]


def _means_table(
    points: Sequence[Mapping[str, Any]], methods: Sequence[str], metric: str
) -> list[str]:
    rows = [[p["description"], *(_mean(p, m, metric) for m in methods)] for p in points]
    return heading(4, f"Mean {metric} over seeds") + table(["grid point", *methods], rows)


def _status_table(points: Sequence[Mapping[str, Any]], engines: Sequence[str]) -> list[str]:
    rows = [[p["description"], *(num(p["status_counts"][e]) for e in engines)] for p in points]
    return heading(4, "Engine statuses (count of instances)") + table(
        ["grid point", *engines], rows
    )


def _paired_tables(
    points: Sequence[Mapping[str, Any]], engines: Sequence[str], baselines: Sequence[str]
) -> list[str]:
    lines: list[str] = []
    for engine in engines:
        for metric in PAIRED_TABLE_METRICS:
            direction = points[0]["paired"][engine][baselines[0]][metric]["direction"]
            lines += heading(4, f"{engine} versus baselines: {metric} (better when {direction})")
            rows = [
                [
                    p["description"],
                    *(paired_text(p["paired"][engine][b][metric]) for b in baselines),
                ]
                for p in points
            ]
            lines += table(["grid point", *baselines], rows)
    return lines


def _transport_facts(points: Sequence[Mapping[str, Any]]) -> list[str]:
    rows = [
        [
            p["description"],
            p["facts_summary"]["mean_transfer_unit_cost_cents"]["mean"],
            p["facts_summary"]["mean_offer_price_cents"]["mean"],
            p["instances_with_transfers_costlier_than_offers"],
            p["n_instances"],
            p["facts_summary"]["budget_bps_of_serve_all_cost"]["mean"],
        ]
        for p in points
    ]
    return heading(4, "Transfer cost versus offer price at each point") + table(
        [
            "grid point",
            "mean transfer unit cost (cents)",
            "mean offer price (cents)",
            "instances where transfers cost more than offers",
            "instances",
            "budget as bps of this point's serve-all cost",
        ],
        rows,
    )


def _budget_facts(points: Sequence[Mapping[str, Any]]) -> list[str]:
    rows = [
        [
            p["description"],
            p["facts_summary"]["global_budget_cents"]["mean"],
            p["facts_summary"]["serve_all_cost_cents"]["mean"],
            p["facts_summary"]["budget_bps_of_serve_all_cost"]["mean"],
        ]
        for p in points
    ]
    return heading(4, "Budget at each point") + table(
        [
            "grid point",
            "mean budget (cents)",
            "mean serve-all cost (cents)",
            "mean budget as bps of serve-all cost",
        ],
        rows,
    )


def _supply_facts(points: Sequence[Mapping[str, Any]]) -> list[str]:
    rows = [
        [
            p["description"],
            p["facts_summary"]["total_lot_units"]["mean"],
            p["facts_summary"]["total_demand_units"]["mean"],
            p["facts_summary"]["lot_supply_bps_of_demand"]["mean"],
        ]
        for p in points
    ]
    return heading(4, "Supply at each point") + table(
        ["grid point", "mean lot units", "mean demand units", "mean supply as bps of demand"], rows
    )


FACT_TABLES = {"budget": _budget_facts, "supply": _supply_facts, "transport": _transport_facts}


def grid_sweep(
    sweep: Mapping[str, Any], engines: Sequence[str], baselines: Sequence[str]
) -> list[str]:
    name = sweep["sweep"]
    points = sweep["points"]
    methods = [*baselines, *engines]
    lines = heading(3, f"Sweep: {name}")
    lines += paragraph(f"{sweep['factor']}. {FACTOR_BLURBS[name]}")
    lines += paragraph(points[0]["label"])
    lines += FACT_TABLES[name](points)
    for metric in TABLE_METRICS:
        lines += _means_table(points, methods, metric)
    lines += _status_table(points, engines)
    lines += _paired_tables(points, engines, baselines)
    return lines


def fairness_sweep(sweep: Mapping[str, Any], baselines: Sequence[str]) -> list[str]:
    point = sweep["points"][0]
    lines = heading(3, "Sweep: fairness weights and priority order")
    lines += paragraph(f"{sweep['factor']}. {point['label']}")
    lines += paragraph(
        fill(
            "Weighted mode keeps w_fulfillment {w}; the grid varies w_cost and w_fairness. Staged "
            "mode runs every priority permutation. Baselines run once per instance as reference. "
            "Seeds: {s}.",
            {"w": sweep["points"][0]["w_fulfillment"], "s": point["seeds"]},
        )
    )
    curve = point["tradeoff_curve"]
    cols = [
        "method",
        "w_cost",
        "w_fairness",
        "units",
        "fulfillment bps",
        "min fairness bps",
        "Jain",
        "shipments",
        "total cost (cents)",
        "cents per unit",
    ]
    keys = [
        "units_fulfilled",
        "fulfillment_bps",
        "min_fairness_bps",
        "jain_index",
        "number_of_shipments",
        "total_cost_cents",
        "cost_per_fulfilled_unit_cents",
    ]
    rows = [
        [r["method"], r.get("w_cost"), r.get("w_fairness"), *(r[f"mean_{k}"] for k in keys)]
        for r in [*curve, *point["reference_baselines"]]
    ]
    lines += heading(4, "Trade-off curve: mean metrics per setting (baselines last)")
    lines += table(cols, rows)
    lines += heading(4, "Weighted-mode warning about the implied exchange rate")
    notes = point["weighted_mode_notes"]
    lines += table(
        [
            "config",
            "instances with the exchange-rate warning",
            "instances with cost-dominates note",
            "warning text",
        ],
        [
            [
                name,
                n["instances_with_exchange_rate_warning"],
                n["instances_with_cost_dominates_note"],
                n["exchange_rate_warning"],
            ]
            for name, n in notes.items()
        ],
    )
    engines = [r["method"] for r in curve]
    for metric in ("units_fulfilled", "min_fairness_bps", "cost_per_fulfilled_unit_cents"):
        lines += heading(4, f"Each variant versus the baselines: {metric}")
        lines += table(
            ["variant", *baselines],
            [
                [e, *(paired_text(point["paired"][e][b][metric]) for b in baselines)]
                for e in engines
            ],
        )
    lines += heading(4, "Variant statuses (count of instances)")
    lines += table(["variant", "statuses"], [[e, point["status_counts"][e]] for e in engines])
    return lines
