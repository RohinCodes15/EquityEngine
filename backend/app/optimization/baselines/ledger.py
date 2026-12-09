"""Options (request, source) and the working ledger shared by all baselines.

The Problem and Prepared inputs are never modified. The Ledger is the private, mutable working
state of one run: remaining stock, remaining demand and remaining budgets.
"""

from collections import defaultdict
from dataclasses import dataclass

from app.optimization.models import GEO_RANK, TIER_RANK, DemandRequest, GeoTier, Tier
from app.optimization.prepare import Prepared
from app.optimization.results import Decision, DecisionKind

PURCHASE_TIER_RANK = len(TIER_RANK)  # offers rank after every transfer tier
PURCHASE_GEO_RANK = len(GEO_RANK)


@dataclass(frozen=True)
class Option:
    """One way to serve a request: a lot transfer or an offer purchase."""

    request: DemandRequest
    kind: DecisionKind
    source_id: str
    unit_cost_cents: int | None
    tier: Tier | None
    geo_tier: GeoTier | None
    flags: tuple[str, ...]

    @property
    def tier_rank(self) -> int:
        return PURCHASE_TIER_RANK if self.tier is None else TIER_RANK[self.tier]

    @property
    def geo_rank(self) -> int:
        return PURCHASE_GEO_RANK if self.geo_tier is None else GEO_RANK[self.geo_tier]


@dataclass(frozen=True)
class OptionBook:
    """Every option of a prepared problem, grouped by request in each baseline's source order.

    transfers: ordered by (tier rank, geography rank, lot_id).
    purchases: ordered by (known price ascending, unknown last, offer_id).
    """

    transfers: dict[str, tuple[Option, ...]]
    purchases: dict[str, tuple[Option, ...]]

    @property
    def all_options(self) -> tuple[Option, ...]:
        return tuple(
            option
            for table in (self.transfers, self.purchases)
            for options in table.values()
            for option in options
        )


def _price_key(option: Option) -> tuple[bool, int, str]:
    cost = option.unit_cost_cents
    return (cost is None, cost or 0, option.source_id)


def build_options(prep: Prepared) -> OptionBook:
    requests = prep.request_by_id
    transfers: dict[str, list[Option]] = defaultdict(list)
    for pair in prep.pairs:
        transfers[pair.request_id].append(
            Option(
                request=requests[pair.request_id],
                kind="transfer",
                source_id=pair.lot_id,
                unit_cost_cents=pair.unit_cost_cents,
                tier=pair.tier,
                geo_tier=pair.geo_tier,
                flags=pair.flags,
            )
        )
    purchases: dict[str, tuple[Option, ...]] = {}
    for request in prep.requests:
        purchases[request.request_id] = tuple(
            sorted(
                (
                    Option(request, "purchase", o.offer_id, o.unit_price_cents, None, None, ())
                    for o in prep.offers
                    if o.device_type == request.device_type
                ),
                key=_price_key,
            )
        )
    ordered = {
        rid: tuple(sorted(opts, key=lambda o: (o.tier_rank, o.geo_rank, o.source_id)))
        for rid, opts in transfers.items()
    }
    return OptionBook(transfers=ordered, purchases=purchases)


class Ledger:
    """Allocates units option by option while respecting stock, demand and budgets."""

    def __init__(self, prep: Prepared) -> None:
        self._lot_left = {lot.lot_id: lot.quantity for lot in prep.lots}
        self._offer_left = {o.offer_id: o.capacity for o in prep.offers}
        self._request_left = {r.request_id: r.quantity for r in prep.requests}
        self._global_left = prep.global_budget_cents
        self._entity_left = dict(prep.entity_budgets)
        self._decisions: list[Decision] = []

    @property
    def decisions(self) -> tuple[Decision, ...]:
        return tuple(self._decisions)

    def request_left(self, request_id: str) -> int:
        return self._request_left[request_id]

    def _source_left(self, option: Option) -> int:
        table = self._lot_left if option.kind == "transfer" else self._offer_left
        return table[option.source_id]

    def _affordable(self, option: Option) -> int | None:
        """Most units the budgets allow; None means no budget limits this option."""
        cost = option.unit_cost_cents
        has_budget = self._global_left is not None or option.request.entity_id in self._entity_left
        if cost is None:
            if has_budget:
                raise ValueError("a budget is set but an option cost is unknown (guard missed)")
            return None
        if cost == 0:
            return None
        limits: list[int] = []
        if self._global_left is not None:
            limits.append(self._global_left // cost)
        entity_left = self._entity_left.get(option.request.entity_id)
        if entity_left is not None:
            limits.append(entity_left // cost)
        return min(limits) if limits else None

    def allocate(self, option: Option, rule: str) -> int:
        """Take as many units as demand, stock and budget allow; return the units taken."""
        request = option.request
        units = min(self._request_left[request.request_id], self._source_left(option))
        affordable = self._affordable(option)
        if affordable is not None:
            units = min(units, affordable)
        if units <= 0:
            return 0
        cost = None if option.unit_cost_cents is None else option.unit_cost_cents * units
        self._request_left[request.request_id] -= units
        if option.kind == "transfer":
            self._lot_left[option.source_id] -= units
        else:
            self._offer_left[option.source_id] -= units
        if cost is not None:
            self._charge(request.entity_id, cost)
        self._decisions.append(self._decision(option, units, cost, rule))
        return units

    def _charge(self, entity_id: str, cost: int) -> None:
        if self._global_left is not None:
            self._global_left -= cost
        if entity_id in self._entity_left:
            self._entity_left[entity_id] -= cost

    @staticmethod
    def _decision(option: Option, units: int, cost: int | None, rule: str) -> Decision:
        request = option.request
        return Decision(
            kind=option.kind,
            lot_id=option.source_id if option.kind == "transfer" else None,
            offer_id=option.source_id if option.kind == "purchase" else None,
            request_id=request.request_id,
            entity_id=request.entity_id,
            device_type=request.device_type,
            quantity=units,
            unit_cost_cents=option.unit_cost_cents,
            cost_cents=cost,
            tier=option.tier,
            flags=option.flags,
            reasons=(f"{rule}: {units} of {request.quantity} units requested",),
        )
