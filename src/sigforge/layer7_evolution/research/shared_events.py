"""Opt-in IOC event handling for the existing shared-capital research loop.

One signed target-weight tape per book. An absent instruction means hold.
All order sizes are signed contracts, volumes are base asset, money is quote.
There is no venue I/O, replay entry point, executable decision or live default.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from numbers import Integral
from typing import Any, Protocol

import numpy as np

from sigforge.contracts.funding_semantics import FundingIndex
from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.volatility_trend import atr

from .gianluca_wave_expectancy.config import PerpetualVenueConstraint
from .gianluca_wave_expectancy.margin import compute_isolated_liquidation_price
from .holding_contract import EXIT_RULES, HORIZONS
from .intraday_structure_timing import trail_stop
from .planned_risk import Candidate, Exposure, RiskBudget, account_risk, allocate_increases

_HOUR = 3_600_000
_DAY = 24 * _HOUR


class _BarPanel(Protocol):
    symbol: str
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray


@dataclass(frozen=True)
class OrderTerms:
    available_at_ms: int
    score: float
    stop: float | None = None
    target: float | None = None
    limit: float | None = None
    group: str | None = None
    beta: float | None = None
    horizon_hours: int | None = None
    signal_id: str = ""
    requires_beta: bool = False
    trail_multiple: float | None = None
    book: str | None = None
    exit_rule: str | None = None

    def __post_init__(self) -> None:
        if (not isinstance(self.available_at_ms, Integral) or isinstance(self.available_at_ms, bool)
                or not math.isfinite(self.score)):
            raise ValueError("invalid instruction")
        for p in (self.stop, self.target, self.limit):
            if p is not None and (not math.isfinite(p) or p <= 0):
                raise ValueError("invalid protection or limit")
        if self.beta is not None and not math.isfinite(self.beta):
            raise ValueError("non-finite beta")
        if type(self.requires_beta) is not bool:
            raise ValueError("invalid beta contract")
        if self.book not in (None, "CS", "INTRA"):
            raise ValueError("UNKNOWN_INSTRUCTION_BOOK")
        if self.exit_rule is not None and (
            self.exit_rule not in EXIT_RULES.get(self.book, ())
            or type(self.horizon_hours) is not int or self.horizon_hours not in HORIZONS[self.book]
            or (self.exit_rule == "FIXED" and any(x is not None for x in (self.stop, self.target, self.trail_multiple)))
        ):
            raise ValueError("INVALID_EXECUTION_LABEL_CONTRACT")
        if self.trail_multiple is not None and (
            not 0 < self.trail_multiple < math.inf or self.stop is None or self.target is not None
        ):
            raise ValueError("invalid trailing contract")


@dataclass(frozen=True)
class SharedExecution:
    book: str
    budget: RiskBudget
    terms: Mapping[tuple[int, str], OrderTerms]  # (bar close UTC ms, symbol)
    marks: Mapping[str, _BarPanel]
    settlement_marks: Mapping[str, Sequence[tuple[int, float]]]
    status: Mapping[str, Sequence[str]]  # known at the corresponding open
    maintenance_fraction: Mapping[str, float]
    liquidation_fee_bps: float
    contract_sha256: str  # caller binds the applicable cost, status and margin sources
    data_sha256: str
    delay_bars: int = 1  # full bars *after* the decision
    price_bounds: Mapping[str, tuple[float, float]] | None = None

    def __post_init__(self) -> None:
        if self.book not in ("CS", "INTRA") or type(self.delay_bars) is not int or self.delay_bars < 1:
            raise ValueError("invalid book or execution delay")
        if not 0 <= self.liquidation_fee_bps < 10_000:
            raise ValueError("invalid liquidation fee")
        for digest in (self.contract_sha256, self.data_sha256):
            if not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("missing execution source fingerprint")


@dataclass
class _Position:
    qty: float
    entry: float
    opened: int
    terms: OrderTerms
    funding: float = 0.0
    pending_exit: str | None = None


def _digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def _tick(p: float, tick: float, side: int, slip: float) -> float:
    price = Decimal(str(p)) * (1 + side * Decimal(str(slip)))
    step = Decimal(str(tick))
    mode = ROUND_CEILING if side > 0 else ROUND_FLOOR
    result = float((price / step).to_integral_value(rounding=mode) * step)
    if result <= 0 or not math.isfinite(result):
        raise ValueError("BLOCKED_NONPOSITIVE_FILL_PRICE")
    return result


def _floor(q: float, step: float) -> float:
    return float((Decimal(str(q)) // Decimal(str(step))) * Decimal(str(step)))


def _contracts(a: float, b: float) -> float:
    """Preserve decimal lot steps across additions, partial exits and rebalance deltas."""
    return float(Decimal(str(a)) + Decimal(str(b)))


class _EventAccount:
    """Strict bar adapter. The outer engine owns the simulation clock and metrics."""

    def __init__(
        self, execution: SharedExecution, spec: Any, ts: np.ndarray, bar_ms: int,
        panels: Mapping[str, _BarPanel], signals: Mapping[str, np.ndarray],
        precision: Mapping[str, Any], rates: Mapping[str, FundingIndex],
        calendar: Mapping[str, Sequence[int]],
    ) -> None:
        self.x, self.spec, self.ts, self.bar_ms = execution, spec, ts, bar_ms
        self.symbols = sorted(spec.symbols)
        self.panels, self.signals = panels, signals
        self.fee = spec.fee_bps / 10_000
        self.slip = spec.slippage_bps / 10_000
        if (not 0 <= self.fee < 1 or not 0 <= self.slip < 1
                or not 0 < spec.initial_equity < math.inf or spec.max_volume_participation is None
                or not all(0 < v < math.inf for v in (spec.max_weight_per_asset,
                                                        spec.max_gross_leverage, spec.max_net_exposure))
                or bar_ms > _HOUR or _HOUR % bar_ms or int(ts[0]) % bar_ms):
            raise ValueError("BLOCKED_COST_CAPACITY_OR_CLOCK")
        self.budget = replace(
            execution.budget, max_symbol=min(execution.budget.max_symbol, spec.max_weight_per_asset),
            max_gross=min(execution.budget.max_gross, spec.max_gross_leverage),
            max_net=min(execution.budget.max_net, spec.max_net_exposure),
        )
        self.max_hours = 168 if execution.book == "CS" else 24
        self.cash = self.peak = self.previous = self.stress_previous = float(spec.initial_equity)
        self.halted = False
        self.positions: dict[str, _Position] = {}
        self.counts: dict[tuple[int, str], int] = defaultdict(int)
        self.venue: dict[str, PerpetualVenueConstraint] = {}
        self.k: dict[str, float] = {}
        self.by_time: dict[int, list[tuple[str, float, float]]] = defaultdict(list)
        self.intervals: set[float] = set()
        self.by_open: dict[int, dict[str, OrderTerms]] = defaultdict(dict)
        self.fills: list[dict] = []
        self.orders: list[dict] = []
        self.trails: dict[str, np.ndarray] = {}
        self.closed_at: dict[str, int] = {}
        self.funding: list[dict] = []
        self.partial = 0
        self.cost = 0.0
        self._validate(precision, rates, calendar)

    def _validate(self, precision: Mapping[str, Any], rates: Mapping[str, FundingIndex],
                  calendar: Mapping[str, Sequence[int]]) -> None:
        x = self.x
        for table in (self.panels, self.signals, x.status, x.maintenance_fraction, x.marks,
                      x.settlement_marks, rates, calendar):
            if set(table) != set(self.symbols):
                raise ValueError("BLOCKED_SYMBOL_COVERAGE")
        instructions = []
        for (t, s), term in sorted(x.terms.items()):
            if term.book is not None and term.book != x.book:
                raise ValueError("WRONG_INSTRUCTION_BOOK")
            if (s not in self.symbols or not isinstance(t, Integral) or t % self.bar_ms
                    or term.available_at_ms > t or term.available_at_ms <= 0):
                raise ValueError("LATE_OR_UNALIGNED_DECISION")
            index = int((t - self.ts[0]) // self.bar_ms) - 1
            if not self.spec.vol_window <= index < len(self.ts):
                raise ValueError("INVALID_DECISION_WINDOW")
            if term.requires_beta and (self.budget.max_abs_beta is None or term.beta is None):
                raise ValueError("BN_REQUIRES_EXECUTION_BETA_GATE")
            if term.trail_multiple is not None:
                if self.x.book != "INTRA" or self.bar_ms != _HOUR // 4:
                    raise ValueError("TRAIL_REQUIRES_15M_CLOCK")
                if s not in self.trails:
                    trade = self.panels[s]
                    self.trails[s] = atr(trade.high, trade.low, trade.close, length=14)
                if not float(self.trails[s][index]) > 0:
                    raise ValueError("TRAIL_REQUIRES_ATR_WARMUP")
            if term.horizon_hours is not None and (
                type(term.horizon_hours) is not int or not 1 <= term.horizon_hours <= self.max_hours
            ):
                raise ValueError("INVALID_HOLDING_LIMIT")
            fill_index = index + 1 + x.delay_bars
            self.by_open[fill_index][s] = term
            instructions.append([int(t), s, float(self.signals[s][index]), asdict(term)])
        lo, hi = int(self.ts[0]), int(self.ts[-1]) + self.bar_ms + 1
        for s in self.symbols:
            rec = precision["resolutions"][s]["record"]
            if rec is None or not rec["source"] or not re.fullmatch("[0-9a-f]{64}", rec["source_sha256"]):
                raise ValueError("BLOCKED_PRECISION_PROVENANCE")
            if not all(math.isfinite(rec[f]) for f in (
                "point_value", "qty_step", "min_qty", "min_notional", "tick_size"
            )):
                raise ValueError("BLOCKED_PRECISION_NONFINITE")
            self.venue[s] = PerpetualVenueConstraint(
                s, rec["tick_size"], rec["qty_step"], rec["min_qty"], rec["min_notional"],
                maintenance_margin_rate=x.maintenance_fraction[s],
            )
            self.k[s] = rec["point_value"]
            if x.price_bounds is not None:
                floor, ceiling = x.price_bounds.get(s, (0, 0))
                if not 0 < floor < ceiling < math.inf:
                    raise ValueError("BLOCKED_PRICE_LIMITS")
            if (len(x.status[s]) != len(self.ts)
                    or set(x.status[s]) - {"TRADING", "HALTED", "DELISTED", "NOT_LISTED"}):
                raise ValueError("UNKNOWN_TRADING_STATUS")
            for p in (self.panels[s], x.marks[s]):
                if (p.symbol != s or any(
                    a.shape != self.ts.shape or not np.isfinite(a).all() or np.any(a <= 0)
                    for a in (p.open, p.close, p.high, p.low)
                ) or np.any(p.high < np.maximum(p.open, p.close))
                        or np.any(p.low > np.minimum(p.open, p.close))):
                    raise ValueError("INVALID_MARK_OR_TRADE_PANEL")
            volume = self.panels[s].volume
            if volume.shape != self.ts.shape or not np.isfinite(volume).all() or np.any(volume < 0):
                raise ValueError("INVALID_VOLUME")
            sig = self.signals[s]
            if sig.shape != self.ts.shape or not np.isfinite(sig).all() or np.any(np.abs(sig) > 1):
                raise ValueError("INVALID_TARGET_WEIGHT")
            for i in np.flatnonzero(sig):
                if (int(self.ts[i]) + self.bar_ms, s) not in x.terms:
                    raise ValueError("MISSING_TARGET_INSTRUCTION")
            expected = FundingIndex([(t, 0.0) for t in calendar[s]]).window(lo, hi)
            observed = rates[s].window(lo, hi)
            marks = FundingIndex(x.settlement_marks[s]).window(lo, hi)
            times = [t for t, _ in expected]
            if not times or times != [t for t, _ in observed] or times != [t for t, _ in marks]:
                raise ValueError("BLOCKED_SETTLEMENT_COVERAGE")
            if any(t % self.bar_ms for t in times) or any(m <= 0 for _, m in marks):
                raise ValueError("BLOCKED_SETTLEMENT_MARK_OR_NEED_FINER_CLOCK")
            self.intervals.update((b - a) / _HOUR for a, b in zip(times, times[1:]))
            for (t, r), (_, mark) in zip(observed, marks, strict=True):
                self.by_time[t].append((s, r, mark))
        self.calendar_digest = _digest(sorted(self.by_time.items()))
        self.settings = {
            "mode": "DELAYED_OPEN_IOC/1", "book": x.book, "delay_bars": x.delay_bars,
            "budget": asdict(self.budget), "targets_sha256": _digest(instructions),
            "margin": dict(x.maintenance_fraction), "liquidation_fee_bps": x.liquidation_fee_bps,
            "price_bounds": x.price_bounds, "contract_sha256": x.contract_sha256,
            "data_sha256": x.data_sha256, "calendar_sha256": self.calendar_digest,
            "precision_sha256": _digest(precision),
        }

    def _equity(self, i: int, *, close: bool = False) -> float:
        return self.cash + math.fsum(
            p.qty * self.k[s] * (float((self.x.marks[s].close if close else self.x.marks[s].open)[i]) - p.entry)
            for s, p in self.positions.items()
        )

    def _settle(self, t: int) -> None:
        for s, rate, mark in self.by_time.get(t, ()):
            p = self.positions.get(s)
            if p is None:
                continue
            amount = -p.qty * self.k[s] * mark * rate
            self.cash += amount
            p.funding += amount
            self.funding.append({
                "symbol": s, "settlement_ts_ms": t, "cashflow_usdt": amount,
                "funding_rate": rate, "mark": mark, "signed_qty": p.qty, "point_value": self.k[s],
            })

    def _notice(self, s: str, status: str, **kwargs: Any) -> None:
        self.orders.append({"symbol": s, "event_ms": self.now, "status": status, **kwargs})

    def _tradable(self, s: str, price: float) -> bool:
        if self.x.status[s][self.i] != "TRADING":
            return False
        if self.x.price_bounds is None:
            return True
        lo, hi = self.x.price_bounds[s]
        return lo <= price <= hi

    def _price(self, s: str, raw: float, side: int) -> float:
        return _tick(raw, self.venue[s].tick_size, side, self.slip)

    def _exposure(self, s: str, p: _Position, mark: float) -> Exposure:
        return Exposure(
            self.x.book, s, p.qty, mark, self.k[s],
            self.fee + self.slip + self.venue[s].tick_size / mark,
            p.terms.stop, beta=p.terms.beta, group=p.terms.group,
        )

    def _fill(
        self, s: str, qty: float, raw: float, reason: str, *,
        terms: OrderTerms | None = None, decision: int | None = None,
    ) -> float:
        """Fill at most the remaining prior-volume capacity. IOC cancels the rest."""
        price = self._price(s, raw, 1 if qty > 0 else -1)
        forced = reason == "ISOLATED_LIQUIDATION"
        actual = min(abs(qty), _floor(self.capacity[s], self.venue[s].step_size))
        if not self._tradable(s, price):
            actual = 0.0
        if forced:
            if not self._tradable(s, price):
                raise ValueError("BLOCKED_LIQUIDATION_PATH")
            actual = abs(qty)  # forced sale outside voluntary participation limits
        units = actual * self.k[s]
        notional = units * price
        if terms is not None and (actual < self.venue[s].min_qty or notional < self.venue[s].min_notional):
            self._notice(s, "IOC_CANCELLED", released=abs(qty))
            return 0.0
        if actual == 0:
            self._notice(s, "EXIT_PENDING", reason=reason)
            return 0.0
        self.capacity[s] = max(0.0, self.capacity[s] - actual)
        delta = math.copysign(actual, qty)
        prev = self.positions.get(s)
        realized = 0.0
        if terms is not None:
            if prev is None:
                self.positions[s] = _Position(delta, price, self.now, terms)
                if self.x.book == "INTRA":
                    self.counts[self.now // _DAY, s] += 1
            else:
                if prev.qty * delta <= 0:
                    raise ValueError("increases require completed reduction")
                prev.entry = (prev.entry * prev.qty + price * delta) / (prev.qty + delta)
                prev.qty = _contracts(prev.qty, delta)
        else:
            if prev is None or prev.qty * delta >= 0 or actual > abs(prev.qty):
                raise ValueError("invalid reduce-only delta")
            realized = -delta * self.k[s] * (price - prev.entry)
            prev.funding *= 1 - actual / abs(prev.qty)
            prev.qty = _contracts(prev.qty, delta)
            if abs(prev.qty) < self.venue[s].step_size * 1e-8:
                del self.positions[s]
                self.closed_at[s] = self.now
        fee = notional * (self.fee + (self.x.liquidation_fee_bps / 10_000 if forced else 0))
        slip = units * abs(raw - price)
        self.cash += realized - fee
        self.cost += fee + slip
        contract = (terms or prev.terms)
        self.fills.append({
            "symbol": s, "fill_ts_ms": self.now, "fill_bar": self.i,
            "decision_ts_ms": decision, "side": "buy" if delta > 0 else "sell",
            "filled_qty": delta, "point_value": self.k[s], "fill_price": price,
            "reference_price": raw, "notional_usdt": notional, "fee_usdt": fee,
            "slippage_usdt": slip, "realized_pnl_usdt": realized, "reason": reason,
            "signal_id": contract.signal_id,
            "book": self.x.book, "exit_rule": contract.exit_rule, "horizon_hours": contract.horizon_hours,
            "post_position_qty": self.positions[s].qty if s in self.positions else 0.0,
            "available_at_ms": self.now if self.now % self.bar_ms == 0 else self.now + 1,
            "time_resolution": "BAR_ONLY" if self.now % self.bar_ms else "BOUNDARY",
        })
        partial = abs(qty) - actual > self.venue[s].step_size * 1e-8
        self.partial += int(partial)
        self._notice(s, "PARTIAL_CANCELLED" if partial else "FILLED", filled=delta,
                     released=abs(qty) - actual, reason=reason)
        return delta

    def _exit(self, s: str, raw: float, reason: str) -> None:
        self._fill(s, -self.positions[s].qty, raw, reason)
        if s in self.positions:
            self.positions[s].pending_exit = reason

    def _tighten(self, s: str) -> None:
        """Only a fully elapsed observation after entry can tighten future protection."""
        pos = self.positions[s]
        multiple = pos.terms.trail_multiple
        j = self.i - 1 - self.x.delay_bars
        if multiple is None or j < 0 or int(self.ts[j]) < pos.opened or pos.pending_exit:
            return
        if self.x.status[s][j] != "TRADING":
            return
        current = pos.terms.stop
        level = trail_stop(side=1 if pos.qty > 0 else -1, stop=current,
                           closed_price=float(self.panels[s].close[j]),
                           atr=float(self.trails[s][j]), multiple=multiple)
        if level != current:
            pos.terms = replace(pos.terms, stop=level)
            self._notice(s, "TIGHTEN_STOP", previous=current, stop=level,
                         decision_ts_ms=int(self.ts[j])+self.bar_ms)

    def _protect(self, s: str, *, intrabar: bool) -> bool:
        """A gap uses the executable open. Unknown within-bar order is adverse first."""
        pos, i = self.positions[s], self.i
        long = pos.qty > 0
        trade, mark = self.panels[s], self.x.marks[s]
        if self.x.status[s][i] in {"NOT_LISTED", "DELISTED"}:
            raise ValueError(f"BLOCKED_DELIST_VALUATION:{s}")
        wallet = abs(pos.qty) * self.k[s] * pos.entry + pos.funding
        liq = compute_isolated_liquidation_price(
            "long" if long else "short", entry_price=pos.entry, qty=abs(pos.qty) * self.k[s],
            isolated_wallet_balance=wallet, constraint=self.venue[s],
        )
        risk_mark = float((mark.low if long else mark.high)[i] if intrabar else mark.open[i])
        hit = risk_mark <= liq if long else risk_mark >= liq
        price = float(trade.open[i])
        adverse = float((trade.low if long else trade.high)[i]) if intrabar else price
        favorable = float((trade.high if long else trade.low)[i]) if intrabar else price
        stop, target = pos.terms.stop, pos.terms.target
        if hit:
            self._exit(s, adverse, "ISOLATED_LIQUIDATION")
        elif pos.pending_exit:
            if not intrabar:
                self._exit(s, price, pos.pending_exit)
        elif stop is not None and (adverse <= stop if long else adverse >= stop):
            self._exit(s, stop if intrabar else price, "STOP" if intrabar else "STOP_GAP")
        elif target is not None and (favorable >= target if long else favorable <= target):
            self._exit(s, target if intrabar else price, "TARGET")
        elif not intrabar and self.halted:
            self._exit(s, price, "RISK_EXIT")
        elif not intrabar and self.now - pos.opened >= (pos.terms.horizon_hours or self.max_hours) * _HOUR:
            self._exit(s, price, "TIME_EXIT")
        else:
            return False
        return True

    def _rebalance(self, blocked: set[str]) -> None:
        """Collect, reduce, reserve all same-clock increases, then acknowledge fills."""
        i = self.i
        decisions = self.by_open.get(i, {})
        if not decisions:
            return
        j = i - 1 - self.x.delay_bars
        decision = int(self.ts[j]) + self.bar_ms
        desired = {}
        for s, term in sorted(decisions.items()):
            if s in blocked or self.closed_at.get(s, -1) >= decision:
                self._notice(s, "EXIT_PRIORITY")
                continue
            px = float(self.panels[s].open[i])
            ref = float(self.panels[s].close[j])
            weight = float(self.signals[s][j])
            # The old close only bounds the size. It is never a fill price.
            want = weight * max(self.decision_cash[j], 0.0) / (ref * self.k[s])
            want = math.copysign(_floor(abs(want), self.venue[s].step_size), want)
            held = self.positions.get(s)
            if held is not None:
                if weight and held.terms.exit_rule == "FIXED":
                    # A later signal, including one decided before the fill,
                    # cannot resize or reverse the fixed path. Hard exits remain.
                    self._notice(s, "FIXED_HOLD", decision_ts_ms=decision)
                    continue
                if weight and held.terms.exit_rule != term.exit_rule:
                    self._notice(s, "EXIT_RULE_CHANGE", decision_ts_ms=decision)
                    continue
                if held.qty * want <= 0:
                    self._exit(s, px, "TARGET_EXIT")
                    # A reversal requires a fresh decision after the confirmed exit.
                    continue
                if abs(want) < abs(held.qty):
                    self._fill(s, _contracts(want, -held.qty), px, "REDUCE", decision=decision)
                    continue
                if (term.stop != held.terms.stop or term.target != held.terms.target
                        or term.horizon_hours != held.terms.horizon_hours
                        or term.group != held.terms.group or term.trail_multiple != held.terms.trail_multiple
                        or term.requires_beta != held.terms.requires_beta):
                    self._notice(s, "PROTECTION_CHANGE")
                    continue
                held.terms = replace(held.terms, beta=term.beta)
                want = _contracts(want, -held.qty)
            if want:
                desired[s] = want

        candidates = []
        for s, qty in sorted(desired.items()):
            term = decisions[s]
            side = 1 if qty > 0 else -1
            raw = float(self.panels[s].open[i])
            entry = self._price(s, raw, side)
            mark = float(self.x.marks[s].open[i])
            if self.halted or not self._tradable(s, entry):
                self._notice(s, "HALTED_OR_RESTRICTED")
                continue
            if term.limit is not None and side * (entry - term.limit) > 0:
                self._notice(s, "LIMIT_UNFILLED")
                continue
            friction = self.fee + self.slip + self.venue[s].tick_size / mark
            if ((term.stop is not None and min(side*(entry-term.stop), side*(raw-term.stop)) <= 0)
                    or (term.target is not None and (side * (term.target - raw) <= 0
                        or side * (term.target - entry) <= (entry + term.target) * friction))):
                self._notice(s, "GAP_INVALID")
                continue
            # The limit order is IOC. Size against a completed volume observation,
            # then cap actual fills using the latest fully available closed volume.
            units = float(self.panels[s].volume[j - 1]) * self.spec.max_volume_participation
            lot = Exposure(
                self.x.book, s, qty, mark, self.k[s], friction, term.stop,
                self.fee, term.beta, term.group, entry,
                impact_fraction=abs(entry - mark) / max(entry, mark),
            )
            candidates.append(Candidate(lot, term.score, units * mark, self.venue[s]))
        if not candidates:
            return
        live = [self._exposure(s, p, float(self.x.marks[s].open[i]))
                for s, p in self.positions.items()]
        plans = allocate_increases(
            candidates, equity=self._equity(i), current=live, pending=(), budget=self.budget,
            filled_today={s: self.counts[self.now // _DAY, s] for s in self.symbols},
        )
        # The bounded IOC model knows capacity before acknowledgements. Do not
        # send any leg of a neutral batch whose actual fills would breach beta.
        if self.budget.max_abs_beta is not None:
            projected = list(live)
            for plan in plans:
                lot = plan.candidate.lot
                venue = plan.candidate.venue
                size = min(abs(plan.quantity), _floor(self.capacity[lot.symbol], venue.step_size))
                if size > 0 and size >= venue.min_qty and size*lot.entry*lot.multiplier >= venue.min_notional:
                    projected.append(replace(lot, quantity=math.copysign(size, lot.quantity)))
            check = account_risk(projected, self.budget)
            available = self._equity(i) - check.entry_debit
            if check.beta_usdt is None or abs(check.beta_usdt) > self.budget.max_abs_beta*available + 1e-9:
                for plan in plans:
                    self._notice(plan.candidate.lot.symbol, "BETA_INCOMPLETE_BATCH")
                return
        for plan in plans:
            self._notice(plan.candidate.lot.symbol, plan.reason, reserved=plan.quantity,
                         decision_ts_ms=decision)
        for plan in plans:
            if plan.quantity:
                s = plan.candidate.lot.symbol
                self._fill(s, plan.quantity, float(self.panels[s].open[i]), "OPEN_OR_INCREASE",
                           terms=decisions[s], decision=decision)
        if self.budget.max_abs_beta is not None:
            lots = [self._exposure(s, p, float(self.x.marks[s].open[i]))
                    for s, p in self.positions.items()]
            beta = account_risk(lots, self.budget).beta_usdt
            if beta is None or abs(beta) > self.budget.max_abs_beta * self._equity(i) + 1e-9:
                self.halted = True
                self._notice("*", "BETA_BREACH_AFTER_PARTIAL")

    def step(self, i: int) -> dict:
        """Process one bar of the common loop, including the last closing boundary."""
        if i == self.spec.vol_window:
            self.decision_cash: dict[int, float] = {}
        self.i, self.now = i, int(self.ts[i])
        first, f0 = len(self.fills), len(self.funding)
        self.capacity = {
            s: float(self.panels[s].volume[i - 2]) * self.spec.max_volume_participation / self.k[s]
            for s in self.symbols
        }
        # The preceding bar already booked boundary funding before its close
        # decision. At the very first open there are no inherited positions.
        if self.spec.max_drawdown_halt is not None and (
            1 - self._equity(i) / self.peak >= self.spec.max_drawdown_halt
        ):
            self.halted = True
        for s in sorted(self.positions):
            self._tighten(s)
        blocked = {s for s in sorted(self.positions) if self._protect(s, intrabar=False)}
        self._rebalance(blocked)
        # Without ticks the breach time is unknown. Record a bar-only event
        # immediately before close, never an observable intra-bar forecast.
        self.now += self.bar_ms - 1
        for s in sorted(self.positions):
            self._protect(s, intrabar=True)
        self.now += 1
        self._settle(self.now)
        if i == len(self.ts) - 1:
            if self.spec.liquidate_at_end:
                for s in sorted(self.positions):
                    self._exit(s, float(self.panels[s].close[i]), "terminal_liquidation")
                if self.positions:
                    raise ValueError("BLOCKED_TERMINAL_UNFILLED")
            for idx in sorted(self.by_open):
                if idx >= len(self.ts):
                    for s in sorted(self.by_open[idx]):
                        self._notice(s, "EXPIRED_AT_END")
        eq = self._equity(i, close=True)
        self.peak = max(self.peak, eq)
        if self.spec.max_drawdown_halt is not None and 1 - eq / self.peak >= self.spec.max_drawdown_halt:
            self.halted = True
        lots = [self._exposure(s, p, float(self.x.marks[s].close[i]))
                for s, p in self.positions.items()]
        risk = account_risk(lots, self.budget)
        if eq <= 0 or eq - self.cost <= 0:
            raise ValueError("BLOCKED_INSOLVENT_BASE_OR_COST_STRESS")
        # Same executed quantities, additive extra variable costs. Funding is not doubled.
        stress = eq - self.cost
        period = {
            "bar": i, "ts_ms": self.now, "equity": eq, "cash": self.cash,
            "net_return": eq / self.previous - 1,
            "net_return_2x_cost": stress / self.stress_previous - 1,
            "gross_exposure": risk.gross / eq, "net_exposure": risk.net / eq,
            "planned_loss_usdt": risk.loss, "margin_usdt": risk.margin,
            "turnover_notional": math.fsum(f["notional_usdt"] for f in self.fills[first:]),
            "fee_usdt": math.fsum(f["fee_usdt"] for f in self.fills[first:]),
            "slippage_usdt": math.fsum(f["slippage_usdt"] for f in self.fills[first:]),
            "funding_usdt": math.fsum(f["cashflow_usdt"] for f in self.funding[f0:]),
            "halted": self.halted,
        }
        self.previous, self.stress_previous = eq, stress
        self.decision_cash[i] = eq
        self.decision_cash.pop(i - self.x.delay_bars - 1, None)
        return period
