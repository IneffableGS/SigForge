"""Two virtual sleeves on a one-way research account. No alpha activation.

A caller supplies confirmed account changes in exchange order. Internal trades
clear at the event mark. Only the residual reaches the simulated external book.
Cashflows and fees here describe actual ledger entries, never assumed rates.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .tail_scenarios import HistoricalScenarios, empirical_var_es

_EPS = 1e-10


@dataclass(frozen=True)
class Sleeves:
    cs: float = 0.0
    intra: float = 0.0

    def __post_init__(self) -> None:
        if not all(math.isfinite(x) for x in (self.cs, self.intra, self.total)):
            raise ValueError("NONFINITE_ALLOCATION")

    @property
    def total(self) -> float:
        return self.cs + self.intra

    @property
    def gross(self) -> float:
        return abs(self.cs) + abs(self.intra)

    def __add__(self, other: Sleeves) -> Sleeves:
        return Sleeves(self.cs + other.cs, self.intra + other.intra)

    def __sub__(self, other: Sleeves) -> Sleeves:
        return Sleeves(self.cs - other.cs, self.intra - other.intra)

    def times(self, k: float) -> Sleeves:
        return Sleeves(self.cs*k, self.intra*k)

    def distribute(self, amount: float) -> Sleeves:
        """Split signed cash or size by same-direction absolute increments."""
        if abs(self.total) < _EPS:
            if amount != 0:
                raise ValueError("UNBACKED_CASHFLOW")
            return Sleeves()
        if self.cs*self.intra < 0:
            return Sleeves(amount, 0) if self.cs*self.total > 0 else Sleeves(0, amount)
        cs = amount * (self.cs / self.total)
        return Sleeves(cs, amount-cs)


@dataclass(frozen=True)
class SleeveState:
    symbol: str
    event_ms: int
    mark: float
    multiplier: float
    quantity: Sleeves = Sleeves()
    outstanding: Sleeves = Sleeves()
    net_pnl: Sleeves = Sleeves()
    fees: Sleeves = Sleeves()
    funding: Sleeves = Sleeves()
    adjustment: float = 0.0

    def __post_init__(self) -> None:
        if (not self.symbol.strip() or type(self.event_ms) is not int or self.event_ms < 0
                or not 0 < self.mark < math.inf or not 0 < self.multiplier < math.inf
                or self.outstanding.cs * self.outstanding.intra < 0
                or not math.isfinite(self.adjustment)):
            raise ValueError("INVALID_SLEEVE_STATE")

    @property
    def virtual_notional(self) -> float:
        return self.quantity.gross * self.mark * self.multiplier

    @property
    def reserved_notional(self) -> float:
        return self.outstanding.gross * self.mark * self.multiplier


@dataclass(frozen=True)
class NetPlan:
    before: SleeveState
    internal: Sleeves
    external: Sleeves
    new_delta: float

    @property
    def authorizes_orders(self) -> bool:
        return False


def net_plan(before: SleeveState, targets: Sleeves, *, account_qty: float) -> NetPlan:
    if not math.isclose(before.quantity.total, account_qty, rel_tol=0, abs_tol=_EPS):
        raise ValueError("UNRECONCILED_START_POSITION")
    changes = targets - before.quantity - before.outstanding
    required = targets.total - account_qty - before.outstanding.total
    if before.outstanding.gross > _EPS and changes.gross > _EPS:
        # Do not assume a cancel or double spend unconfirmed reservations.
        raise ValueError("ACKNOWLEDGE_OR_CANCEL_WORKING_ORDER_FIRST")
    external = changes.distribute(required) if abs(required) >= _EPS else Sleeves()
    internal = changes - external
    if not math.isclose(internal.total, 0, rel_tol=0, abs_tol=_EPS):
        raise ValueError("INTERNAL_TRANSFER_IMBALANCE")
    return NetPlan(before, internal, before.outstanding + external, external.total)


def reconcile(
    plan: NetPlan, *, event_ms: int, mark: float, filled_qty: float, fill_price: float | None,
    fee: float, funding: float, cancelled: bool, account_qty: float, account_pnl_delta: float,
) -> SleeveState:
    """Reconcile one mark-to-market interval, before considering any next target.

    Funding belongs to positions before boundary fills. Costs embedded in fill
    price enter exactly once. cancelled=True requires a confirmed cancellation
    of the remaining quantity. A zero-fill uncancelled request remains reserved.
    """
    prev = plan.before
    if (type(event_ms) is not int or event_ms < prev.event_ms or type(cancelled) is not bool
            or not all(math.isfinite(x) for x in (mark, filled_qty, fee, funding, account_qty, account_pnl_delta))
            or mark <= 0 or fee < 0 or not math.isclose(plan.internal.total, 0, rel_tol=0, abs_tol=_EPS)
            or plan.external.cs * plan.external.intra < 0):
        raise ValueError("INVALID_ACCOUNT_EVENT")
    if filled_qty:
        if (fill_price is None or not 0 < fill_price < math.inf or filled_qty*plan.external.total <= 0
                or abs(filled_qty) > abs(plan.external.total) + _EPS):
            raise ValueError("UNEXPECTED_FILL")
    elif fee or fill_price is not None:
        raise ValueError("FICTITIOUS_FILL_COST")
    fills = plan.external.distribute(filled_qty)
    pending = plan.external - fills
    if cancelled or pending.gross <= _EPS:
        pending = Sleeves()
    after = prev.quantity + plan.internal + fills
    if not math.isclose(after.total, account_qty, rel_tol=0, abs_tol=_EPS):
        raise ValueError("UNRECONCILED_END_POSITION")
    allocated_funding = prev.quantity.distribute(funding)
    charged = fills.distribute(fee)
    move = prev.quantity.times(prev.multiplier * (mark - prev.mark))
    execution = fills.times(prev.multiplier * (mark - (fill_price or mark)))
    delta = move + execution + allocated_funding - charged
    residual = account_pnl_delta - delta.total
    if abs(residual) > 1e-8:
        raise ValueError("ACCOUNT_PNL_MISMATCH")
    return SleeveState(prev.symbol, event_ms, mark, prev.multiplier, after, pending,
                       prev.net_pnl + delta, prev.fees + charged, prev.funding + allocated_funding,
                       prev.adjustment + residual)


def incremental_es(base: HistoricalScenarios, combined: HistoricalScenarios) -> dict[str, float]:
    """Finite change of ES on the identical joint paths. Never sum marginal ES."""
    keys = ("data_version", "market_sha256", "cost_version", "as_of_ms", "horizon_ms", "step_ms", "alpha",
            "first_end_ms", "last_end_ms", "n_paths")
    if (not base.is_current() or not combined.is_current()
            or any(getattr(base, k) != getattr(combined, k) for k in keys)
            or tuple(s for s, _ in base.weights) != tuple(s for s, _ in combined.weights)):
        raise ValueError("INCOMPARABLE_SCENARIOS")
    for item in (base, combined):
        if (len(item.losses) != item.n_paths
                or not math.isclose(empirical_var_es(item.losses, item.alpha)[1], item.es,
                                    rel_tol=1e-10, abs_tol=1e-12)):
            raise ValueError("UNVERIFIED_SCENARIO_LOSSES")
    return {"base_es": base.es, "combined_es": combined.es, "incremental_es": combined.es - base.es}
