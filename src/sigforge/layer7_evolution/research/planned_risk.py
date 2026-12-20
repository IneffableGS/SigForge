"""One-way, fully collateralized research reservations for the shared account.

Only *increases* enter this function, after reductions and confirmed cancellations.
Quantities are signed contracts. All fractions are unlevered equity or unit
notional fractions. No Kelly, learned sizing or automatic EVT fallback here.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from numbers import Integral

from .gianluca_wave_expectancy.config import PerpetualVenueConstraint
from .gianluca_wave_expectancy.margin import quantize_order_quantity


@dataclass(frozen=True)
class RiskBudget:
    stress_loss: float  # explicitly supplied stress in lieu of a stop
    gap_fraction: float
    trade_loss: float = 0.005
    max_loss: float = 0.02
    max_gross: float = 1.0
    max_net: float = 1.0
    max_symbol: float = 0.25
    max_positions: int = 8
    max_intra: int = 3
    daily_opens: int = 3
    scale_down: bool = True
    split_sleeves: bool = False
    max_abs_beta: float | None = None
    group_cap: float | None = None

    def __post_init__(self) -> None:
        limits = ((self.stress_loss, math.inf), (self.trade_loss, 0.005),
                  (self.max_loss, 0.02), (self.max_gross, 1), (self.max_net, 1),
                  (self.max_symbol, 0.25))
        for x, cap in limits:
            if not math.isfinite(x) or not 0 < x <= cap:
                raise ValueError("invalid or excessive risk limit")
        if not math.isfinite(self.gap_fraction) or self.gap_fraction < 0:
            raise ValueError("invalid gap buffer")
        for x, cap in ((self.max_abs_beta, 0.05), (self.group_cap, 1)):
            if x is not None and not 0 < x <= cap:
                raise ValueError("invalid beta or group limit")
        for n, cap in ((self.max_positions, 8), (self.max_intra, 3), (self.daily_opens, 3)):
            if type(n) is not int or not 1 <= n <= cap:
                raise ValueError("invalid count limit")
        if type(self.scale_down) is not bool or type(self.split_sleeves) is not bool:
            raise ValueError("invalid allocation policy")


@dataclass(frozen=True)
class Exposure:
    book: str
    symbol: str
    quantity: float
    mark: float
    multiplier: float
    exit_fraction: float
    stop: float | None = None
    entry_fraction: float = 0.0  # prospective fees only
    beta: float | None = None
    group: str | None = None
    entry: float | None = None  # conservative executable price, only on increases
    impact_fraction: float = 0.0  # deducted from equity, already in the fill-to-stop distance
    isolated_wallet: float | None = None  # locked quote, including accrued funding, for live positions

    def __post_init__(self) -> None:
        if self.book not in ("CS", "INTRA") or not self.symbol.strip():
            raise ValueError("unknown book or symbol")
        for x in (self.mark, self.multiplier, abs(self.quantity), self.stop, self.entry):
            if x is not None and (not math.isfinite(x) or x <= 0):
                raise ValueError("invalid exposure")
        if any(not math.isfinite(x) or x < 0 for x in (
                self.exit_fraction, self.entry_fraction, self.impact_fraction)):
            raise ValueError("invalid friction")
        if self.beta is not None and not math.isfinite(self.beta):
            raise ValueError("invalid beta")
        if self.isolated_wallet is not None and (
            self.entry is not None or not math.isfinite(self.isolated_wallet) or self.isolated_wallet < 0
        ):
            raise ValueError("invalid isolated wallet")

    @property
    def notional(self) -> float:
        return abs(self.quantity) * self.unit

    @property
    def unit(self) -> float:
        return self.multiplier * self.mark

    @property
    def entry_unit(self) -> float:
        return self.multiplier * (self.entry or self.mark)

    @property
    def debit_per_contract(self) -> float:
        return self.entry_fraction * self.entry_unit + self.impact_fraction * max(self.unit, self.entry_unit)

    def loss_per_contract(self, budget: RiskBudget) -> float:
        basis = max(self.unit, self.entry_unit)
        distance = basis * (budget.stress_loss + self.impact_fraction)
        if self.stop is not None:
            side = 1 if self.quantity > 0 else -1
            distance = self.multiplier * max(
                0.0, side * ((self.entry or self.mark) - self.stop), side * (self.mark - self.stop),
            )
        return distance + basis * (self.exit_fraction + budget.gap_fraction) + self.entry_unit * self.entry_fraction


@dataclass(frozen=True)
class AccountRisk:
    loss: float
    gross: float
    net: float
    margin: float
    entry_debit: float
    beta_usdt: float | None
    entry_fees: float


def account_risk(lots: Sequence[Exposure], budget: RiskBudget) -> AccountRisk:
    """Value remaining loss at current marks, including working increases."""
    loss = math.fsum(abs(x.quantity) * x.loss_per_contract(budget) for x in lots)
    gross = math.fsum(x.notional for x in lots)
    net = math.fsum(x.quantity * x.unit for x in lots)
    debit = math.fsum(abs(x.quantity) * x.debit_per_contract for x in lots)
    fees = math.fsum(abs(x.quantity) * x.entry_fraction * x.entry_unit for x in lots)
    margin = math.fsum(x.isolated_wallet if x.isolated_wallet is not None
                       else abs(x.quantity) * x.entry_unit for x in lots)
    beta = None
    if all(x.beta is not None for x in lots):
        beta = math.fsum(x.quantity * x.unit * float(x.beta) for x in lots)
    return AccountRisk(loss, gross, net, margin, debit, beta, fees)


def limit_breach(
    lots: Sequence[Exposure], budget: RiskBudget, *, equity: float, cash: float,
) -> str | None:
    """Check every constraint after all entry debits, including on residual holdings."""
    after = account_risk(lots, budget)
    remaining = equity - after.entry_debit
    if (after.loss > budget.max_loss * remaining + 1e-9
            or after.gross > budget.max_gross * remaining + 1e-9
            or abs(after.net) > budget.max_net * remaining + 1e-9
            or after.margin + after.entry_fees > cash + 1e-9):
        return "BATCH_LIMIT"
    if budget.max_abs_beta is not None and (
        after.beta_usdt is None or abs(after.beta_usdt) > budget.max_abs_beta * remaining + 1e-9
    ):
        return "BATCH_BETA"
    for symbol in sorted({y.symbol for y in lots}):
        same = [y for y in lots if y.symbol == symbol]
        if math.fsum(y.notional for y in same) > budget.max_symbol * remaining + 1e-9:
            return "BATCH_SYMBOL"
        for book in {y.book for y in same}:
            used = math.fsum(abs(y.quantity) * y.loss_per_contract(budget) for y in same if y.book == book)
            if used > budget.trade_loss * remaining + 1e-9:
                return "BATCH_TRADE"
    if budget.group_cap is not None:
        for group in {y.group for y in lots}:
            used = math.fsum(y.notional for y in lots if y.group == group)
            if not group or used > budget.group_cap * remaining + 1e-9:
                return "BATCH_GROUP"
    if budget.split_sleeves:
        for book in {y.book for y in lots}:
            used = account_risk([y for y in lots if y.book == book], budget).loss
            if used > budget.max_loss * remaining * 0.5 + 1e-9:
                return "BATCH_SLEEVE"
    return None


@dataclass(frozen=True)
class Candidate:
    lot: Exposure
    score: float  # higher is better, already oriented to the candidate's side
    liquidity_usdt: float
    venue: PerpetualVenueConstraint

    def __post_init__(self) -> None:
        if self.venue.symbol != self.lot.symbol:
            raise ValueError("wrong precision")
        if self.lot.isolated_wallet is not None:
            raise ValueError("new orders cannot supply a live isolated wallet")
        if not math.isfinite(self.score) or not math.isfinite(self.liquidity_usdt) or self.liquidity_usdt < 0:
            raise ValueError("invalid score or liquidity")
        if not all(math.isfinite(v) for v in (self.venue.step_size, self.venue.tick_size,
                                               self.venue.min_qty, self.venue.min_notional)):
            raise ValueError("non-finite venue constraint")


@dataclass(frozen=True)
class Allocation:
    candidate: Candidate
    quantity: float
    reason: str

    @property
    def reserved(self) -> Exposure | None:
        return self.remaining(0)

    def remaining(self, filled: float) -> Exposure | None:
        """Only confirmed fills or a cancellation can release this reservation."""
        if (not math.isfinite(filled) or filled * self.quantity < 0
                or abs(filled) > abs(self.quantity)):
            raise ValueError("invalid signed fill")
        if self.quantity == filled:
            return None
        return replace(self.candidate.lot, quantity=self.quantity - filled)


def _size(
    order: Candidate, lots: Sequence[Exposure], budget: RiskBudget, equity: float,
    counts: Mapping[str, int], n_confirmed: int, cash: float,
) -> Allocation:
    x = order.lot
    side = 1 if x.quantity > 0 else -1
    fill = x.entry or x.mark
    same = [y for y in lots if y.symbol == x.symbol]
    symbols = {y.symbol for y in lots}
    intra = {y.symbol for y in lots if y.book == "INTRA"}

    def reject(reason: str) -> Allocation:
        return Allocation(order, 0.0, reason)

    if equity <= 0:
        return reject("NO_EQUITY")
    if x.stop is not None and side * (fill - x.stop) <= 0:
        return reject("INVALID_STOP")
    if any(y.quantity * side < 0 for y in same):
        return reject("EXIT_FIRST")
    if len(symbols | {x.symbol}) > budget.max_positions:
        return reject("POSITION_LIMIT")
    if x.book == "INTRA":
        if len(intra | {x.symbol}) > budget.max_intra:
            return reject("POSITION_LIMIT")
        if x.symbol not in intra and counts.get(x.symbol, 0) >= budget.daily_opens:
            return reject("DAILY_LIMIT")
    if budget.max_abs_beta is not None and any(y.beta is None for y in (*lots, x)):
        return reject("MISSING_BETA")
    if budget.group_cap is not None and any(not y.group for y in (*lots, x)):
        return reject("MISSING_GROUP")

    # Each linear constraint is usage + q * incremental <= cap * (equity - entry debit).
    risk = account_risk(lots, budget)
    available = equity - risk.entry_debit
    loss = x.loss_per_contract(budget)
    debit = x.debit_per_contract
    unit = x.unit
    # Only confirmed positions hedge. Opposite pending orders can fail independently.
    same_side = math.fsum(side * y.quantity * y.unit for j, y in enumerate(lots)
                          if j < n_confirmed or side * y.quantity > 0)
    bounds = [
        (budget.max_gross, risk.gross, unit),
        (budget.max_net, same_side, unit),
        (budget.max_symbol, math.fsum(y.notional for y in same), unit),
        (budget.max_loss, risk.loss, loss),
        (budget.trade_loss, account_risk([y for y in same if y.book == x.book], budget).loss, loss),
    ]
    if budget.split_sleeves:
        used = account_risk([y for y in lots if y.book == x.book], budget).loss
        bounds.append((budget.max_loss * 0.5, used, loss))
    if budget.group_cap is not None:
        used = math.fsum(y.notional for y in lots if y.group == x.group)
        bounds.append((budget.group_cap, used, unit))
    capacity = min((cap * available - used) / (increment + cap * debit)
                   for cap, used, increment in bounds if increment + cap * debit > 0)
    free = cash - risk.margin - risk.entry_fees
    collateral = free / (x.entry_unit * (1 + x.entry_fraction))
    limit = min(abs(x.quantity), order.liquidity_usdt / unit, capacity, collateral)
    if limit <= 0:
        return reject("NO_CAPACITY")
    if not budget.scale_down and limit < abs(x.quantity):
        return reject("OVER_LIMIT")
    price = fill * x.multiplier
    # Avoid losing a second lot when the monetary conversion is just under
    # a valid decimal step. The venue quantizer uses Decimal internally.
    notional = Decimal(str(limit)) * Decimal(str(price))
    qty, _, why = quantize_order_quantity(notional, price, order.venue)
    if why:
        return reject(why)
    if qty > limit + 1e-12:
        return reject("QUANTIZATION")
    return Allocation(order, qty * side, "SCALED" if qty < abs(x.quantity) else "RESERVED")


def allocate_increases(
    candidates: Sequence[Candidate], *, equity: float,
    current: Sequence[Exposure], pending: Sequence[Exposure], budget: RiskBudget,
    filled_today: Mapping[str, int], cash: float | None = None,
) -> tuple[Allocation, ...]:
    """Deterministic single-clock batch with an atomic post-rounding recheck.

    An opposite book must first be reconciled by the netting ledger. A working
    increase blocks another request in its symbol. Reductions bypass this gate.
    """
    if cash is None:
        if any(y.isolated_wallet is not None for y in current):
            raise ValueError("isolated wallets require the cash balance")
        cash = equity  # flat account or mark-only sizing exercise
    if not math.isfinite(equity) or not math.isfinite(cash) or any(
        not isinstance(n, Integral) or isinstance(n, bool) or n < 0 for n in filled_today.values()
    ):
        raise ValueError("invalid account or daily fills")
    if len({c.lot.symbol for c in candidates}) != len(candidates):
        raise ValueError("net to one candidate per symbol before reservation")
    lots = [*current, *pending]
    books = {y.book for y in lots} | {c.lot.book for c in candidates}
    if len(books) > 1 and not budget.split_sleeves:
        raise ValueError("independent sleeve budgets required")
    # No comparison of raw 4h and 7d scores. Each book has a separate risk slice.
    ordered = sorted(candidates, key=lambda c: (
        c.lot.book, -c.score, -c.liquidity_usdt, c.lot.symbol,
    ))
    plans = []
    for order in ordered:
        if any(x.symbol == order.lot.symbol for x in pending):
            row = Allocation(order, 0.0, "ORDER_PENDING")
        else:
            row = _size(order, lots, budget, equity, filled_today, len(current), cash)
        plans.append(row)
        if row.reserved is not None:
            lots.append(row.reserved)
    # A later order's fee can tighten an earlier per-trade cap. Re-size against
    # the conservative final denominator before the atomic batch check.
    debit = account_risk(lots, budget).entry_debit
    if debit and budget.scale_down:
        lots = [*current, *pending]
        for i, row in enumerate(plans):
            if not row.quantity:
                continue
            reserved_debit = abs(row.quantity) * row.candidate.lot.debit_per_contract
            prior_debit = account_risk(lots, budget).entry_debit
            later = max(0., debit - prior_debit - reserved_debit)
            capped = replace(row.candidate, lot=replace(row.candidate.lot, quantity=row.quantity))
            adjusted = _size(capped, lots, budget, equity - later, filled_today, len(current), cash)
            if adjusted.quantity != row.quantity:
                plans[i] = replace(row, quantity=adjusted.quantity,
                                   reason="SCALED" if adjusted.quantity else adjusted.reason)
            if plans[i].reserved is not None:
                lots.append(plans[i].reserved)
    remaining = equity - account_risk(lots, budget).entry_debit
    violation = limit_breach(lots, budget, equity=equity, cash=cash)
    for side in (1, -1):
        worst = math.fsum(side * y.quantity * y.unit for j, y in enumerate(lots)
                          if j < len(current) or side * y.quantity > 0)
        if worst > budget.max_net * remaining + 1e-9:
            violation = "BATCH_LIMIT"
    if violation:
        return tuple(replace(row, quantity=0.0, reason=violation) if row.quantity else row
                     for row in plans)
    return tuple(plans)
