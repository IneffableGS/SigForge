"""Causal virtual outcomes for INTRA comparisons only.

The same replay as the study must supply fills (including slippage), total
fees and signed funding. No order, account, risk reservation or funding
schedule is created here. No fills means no observed trade return.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from sigforge.indicators.series import MINUTE_MS
from sigforge.layer7_evolution.research.intraday_backtest import _close_slice_pnl
from sigforge.layer7_evolution.research.intraday_structure_timing import TimingSignal
from sigforge.layer7_evolution.research.volume_profile import BAR_MS


@dataclass(frozen=True)
class VirtualResult:
    signal_id: str
    disposition: str
    symbol: str
    decision_ms: int
    entry_ms: int
    exit_ms: int
    available_at_ms: int
    entry_price: float
    exit_price: float
    quantity: float
    multiplier: float
    fees: float
    funding_cashflow: float
    gross_pnl: float
    net_pnl: float


@dataclass(frozen=True)
class Unfilled:
    signal_id: str
    disposition: str
    event_ms: int
    available_at_ms: int
    reason: str
    symbol: str
    decision_ms: int


@dataclass(frozen=True)
class VirtualHistory:
    settled: tuple[VirtualResult, ...]  # sorted by publication then ID
    prefix: tuple[VirtualResult, ...]   # original signal order until first unresolved
    pending: tuple[str, ...]
    unfilled: tuple[Unfilled, ...]

    @property
    def status(self) -> str:
        if self.pending:
            return "UNRESOLVED"
        return "AVAILABLE" if self.settled else "NO_HISTORY"

    @property
    def previous(self) -> VirtualResult | None:
        return self.settled[-1] if self.status == "AVAILABLE" else None


@dataclass(frozen=True)
class GianlucaComparison:
    """Legacy Q1..Q5 and optional Q6. No score is used for core eligibility."""

    factors: tuple[bool | None, ...]
    five: int | None
    six: int | None
    loss_skip: bool | None
    exhausted: bool


class VirtualTracker:
    """Use a separate instance per study. Register all candidates before settling."""

    def __init__(self) -> None:
        self._signals: dict[str, tuple[TimingSignal, str]] = {}
        self._terminal: dict[str, VirtualResult | Unfilled] = {}

    def register(self, signal: TimingSignal, *, disposition: str) -> None:
        if disposition not in {"ACCEPTED", "RISK_REJECTED", "LOSS_SKIPPED"}:
            raise ValueError("UNKNOWN_DISPOSITION")
        if not signal.risk_valid and disposition != "RISK_REJECTED":
            raise ValueError("RISK_REJECTED")
        if (not signal.signal_id or not signal.symbol or signal.side not in (1, -1)
                or type(signal.decision_ms) is not int):
            raise ValueError("INVALID_SIGNAL")
        if signal.signal_id in self._signals:
            raise ValueError("DUPLICATE_SIGNAL")
        self._signals[signal.signal_id] = signal, disposition

    def _validate(self, signal_id: str, event_ms: int, available_at_ms: int) -> tuple[TimingSignal, str]:
        if signal_id not in self._signals:
            raise ValueError("UNKNOWN_SIGNAL")
        if signal_id in self._terminal:
            raise ValueError("ALREADY_TERMINAL")
        signal, disposition = self._signals[signal_id]
        if (type(event_ms) is not int or type(available_at_ms) is not int
                or not signal.decision_ms <= event_ms <= available_at_ms):
            raise ValueError("INVALID_PUBLICATION")
        return signal, disposition

    def cancel(self, signal_id: str, *, event_ms: int, available_at_ms: int, reason: str) -> None:
        signal, disposition = self._validate(signal_id, event_ms, available_at_ms)
        if not reason.strip():
            raise ValueError("MISSING_REASON")
        self._terminal[signal_id] = Unfilled(signal_id, disposition, event_ms, available_at_ms, reason,
                                             signal.symbol, signal.decision_ms)

    def settle(self, signal_id: str, *, entry_ms: int, exit_ms: int, available_at_ms: int,
               entry_price: float, exit_price: float, quantity: float, multiplier: float,
               fees: float, funding_cashflow: float) -> None:
        """One terminal observation per signal. Use quantity-weighted fills on partial exits."""
        signal, disposition = self._validate(signal_id, exit_ms, available_at_ms)
        if type(entry_ms) is not int or not signal.decision_ms < entry_ms <= exit_ms:
            raise ValueError("INVALID_FILL_CLOCK")
        if (not all(math.isfinite(v) and v > 0 for v in (entry_price, exit_price, quantity, multiplier))
                or not math.isfinite(fees) or fees < 0 or not math.isfinite(funding_cashflow)):
            raise ValueError("INVALID_ECONOMICS")
        side = "long" if signal.side == 1 else "short"
        gross = _close_slice_pnl(side, entry_price, exit_price, quantity, multiplier)
        net = gross - fees + funding_cashflow
        if not math.isfinite(net):
            raise ValueError("INVALID_ECONOMICS")
        self._terminal[signal_id] = VirtualResult(
            signal_id, disposition, signal.symbol, signal.decision_ms, entry_ms, exit_ms, available_at_ms,
            entry_price, exit_price, quantity, multiplier, fees, funding_cashflow, gross, net,
        )

    def as_of(self, decision_ms: int, *, symbol: str | None = None,
              prior_batch_only: bool = False) -> VirtualHistory:
        """Do not expose any outcome or exit fact before its publication."""
        if type(decision_ms) is not int:
            raise ValueError("INVALID_CLOCK")
        keys = sorted((s.decision_ms, key) for key, (s, _) in self._signals.items()
                      if (symbol is None or symbol == s.symbol)
                      and (s.decision_ms < decision_ms or
                           (not prior_batch_only and s.decision_ms == decision_ms)))
        settled, prefix, pending, unfilled = [], [], [], []
        for _, key in keys:
            result = self._terminal.get(key)
            if result is None or result.available_at_ms > decision_ms:
                pending.append(key)
            elif isinstance(result, Unfilled):
                unfilled.append(result)
            else:
                settled.append(result)
                if not pending:
                    prefix.append(result)
        settled.sort(key=lambda item: (item.available_at_ms, item.signal_id))
        unfilled.sort(key=lambda item: (item.available_at_ms, item.signal_id))
        return VirtualHistory(tuple(settled), tuple(prefix), tuple(pending), tuple(unfilled))

    def gianluca(self, signal: TimingSignal, *, atr_percentile: float, regime_age: int | None,
                 loss_filter: bool = False) -> GianlucaComparison:
        """Per-symbol legacy controls using only previously submitted batches.

        Match the reference's non-winning (<=0) convention and UTC open-hour
        session. Missing features stay unavailable. The optional loss filter
        can only propose a skip in a comparison arm.
        """
        hist = self.as_of(signal.decision_ms, symbol=signal.symbol, prior_batch_only=True)
        prev = hist.previous
        recovery = None if hist.pending else bool(
            len(hist.settled) >= 2 and hist.settled[-2].net_pnl <= 0 < hist.settled[-1].net_pnl
        )
        hour = ((signal.decision_ms // BAR_MS - 1) * BAR_MS // (60 * MINUTE_MS)) % 24
        parts = (
            51 <= atr_percentile <= 75 if 0 <= atr_percentile <= 100 else None,
            recovery,
            regime_age <= 30 if regime_age is not None and regime_age >= 0 else None,
            signal.volume_contracted,
            13 <= hour < 21,
            signal.leg_count <= 2 and not signal.exhausted,
        )
        five = None if None in parts[:5] else sum(bool(part) for part in parts[:5])
        six = None if five is None else five + int(parts[5])
        skip = False
        if loss_filter:
            skip = None if hist.pending else bool(prev and prev.net_pnl <= 0)
        return GianlucaComparison(parts, five, six, skip, signal.exhausted)
