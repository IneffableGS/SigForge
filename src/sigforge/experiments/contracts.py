"""Experiment 0 typed models + canonical fingerprint helpers.

Research/experiment plane only. These objects never carry certification or
authority semantics and this module must never import certification /
execution / strategy authority modules.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

QualityStatus = Literal[
    "READY",
    "DATA_UNAVAILABLE",
    "DATA_INVALID",
    "INSUFFICIENT_HISTORY",
    "STALE_DATA",
]


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def canonical_fingerprint(payload: dict[str, Any]) -> str:
    return sha256_hex(canonical_json(_jsonable(payload)))


@dataclass(frozen=True)
class ExperimentalStrategyDefinition:
    """Human-approved frozen definition for one one-shot experiment."""

    experiment_id: str
    strategy_id: str
    strategy_version: str
    symbol: str = "SOLUSDT"
    timeframe: str = "5m"
    ma_fast: int = 5
    ma_slow: int = 20
    leverage: int = 5
    margin_cap_usdt: Decimal = Decimal("10")
    notional_cap_usdt: Decimal = Decimal("50")
    tp_pct: Decimal = Decimal("0.01")
    sl_pct: Decimal = Decimal("0.005")
    max_holding_seconds: int = 1800

    def fingerprint(self) -> str:
        return canonical_fingerprint(
            {
                "experiment_id": self.experiment_id,
                "strategy_id": self.strategy_id,
                "strategy_version": self.strategy_version,
                "symbol": self.symbol,
                "timeframe": self.timeframe,
                "ma_fast": self.ma_fast,
                "ma_slow": self.ma_slow,
                "leverage": self.leverage,
                "margin_cap_usdt": self.margin_cap_usdt,
                "notional_cap_usdt": self.notional_cap_usdt,
                "tp_pct": self.tp_pct,
                "sl_pct": self.sl_pct,
                "max_holding_seconds": self.max_holding_seconds,
            }
        )

    @property
    def pre_leverage_notional_usdt(self) -> Decimal:
        """The layer5 ``EntrySpec.notional_usdt`` value for this definition.

        Dimensional contract (Sprint fix — Experiment 0 minimum live fix):
        ``notional_cap_usdt`` is the **total position notional** the
        experiment declares (<= 50 USDT). The frozen layer5 sizing
        (``risk/sizing.py``, ``portfolio/engine.py::_size_fixed_notional``)
        interprets ``EntrySpec.notional_usdt`` as the **pre-leverage amount**
        and submits ``entry.notional_usdt * leverage`` as the venue notional.
        The two must agree, so the intent carries
        ``notional_cap_usdt / leverage`` and the executed notional is exactly
        the declared cap (leverage 5 -> 50/5 = 10 -> 50 USDT, margin 10 USDT).

        Derived accessor only: it is not a dataclass field, so the frozen
        definition fingerprint is unchanged.
        """
        return Decimal(str(self.notional_cap_usdt)) / Decimal(int(self.leverage))


@dataclass(frozen=True)
class ExperimentalStrategyDecision:
    """One event-based strategy decision with full provenance (LONG/SHORT)."""

    experiment_id: str
    strategy_id: str
    strategy_version: str
    strategy_fingerprint: str
    market_data_fingerprint: str
    symbol: str
    timeframe: str
    signal_candle_open_time: int
    signal_candle_close_time: int
    action: Literal["LONG", "SHORT"]
    ma_fast_period: int
    ma_slow_period: int
    previous_ma_fast: float
    previous_ma_slow: float
    current_ma_fast: float
    current_ma_slow: float
    reason: str
    signal_identity: str = ""
    decision_fingerprint: str = ""
    # Additive (GATE-E1): derived intent risk contract + extra intent
    # provenance. None/empty keeps the legacy MA-cross behaviour byte-identical.
    intent_confidence: Decimal | None = None
    intent_size_pct_equity: Decimal | None = None
    intent_risk_budget_pct: Decimal | None = None
    intent_provenance: dict[str, Any] = field(default_factory=dict)

    def _canonical_content(self) -> dict[str, Any]:
        return {
            "strategy_fingerprint": self.strategy_fingerprint,
            "market_data_fingerprint": self.market_data_fingerprint,
            "signal_candle_open_time": self.signal_candle_open_time,
            "signal_candle_close_time": self.signal_candle_close_time,
            "ma_fast_period": self.ma_fast_period,
            "ma_slow_period": self.ma_slow_period,
            "previous_ma_fast": self.previous_ma_fast,
            "previous_ma_slow": self.previous_ma_slow,
            "current_ma_fast": self.current_ma_fast,
            "current_ma_slow": self.current_ma_slow,
            "action": self.action,
            "reason": self.reason,
        }

    def _compute_decision_fingerprint(self) -> str:
        return canonical_fingerprint(self._canonical_content())

    def _compute_signal_identity(self) -> str:
        raw = "|".join(
            [
                self.experiment_id,
                self.strategy_fingerprint,
                self.market_data_fingerprint,
                str(self.signal_candle_close_time),
                self.action,
            ]
        )
        return sha256_hex(raw)


class ExperimentalDecisionLike(Protocol):
    """Structural contract consumed by the experiment lifecycle/intent seam.

    Both the legacy MA-cross ``ExperimentalStrategyDecision`` and the
    signal-driven ``ExperimentalSignalDecision`` satisfy it; nothing here
    carries certification, candidate or production authority semantics.
    """

    experiment_id: str
    action: Literal["LONG", "SHORT"]
    reason: str
    strategy_fingerprint: str
    market_data_fingerprint: str
    decision_fingerprint: str
    signal_identity: str
    intent_confidence: Decimal | None
    intent_size_pct_equity: Decimal | None
    intent_risk_budget_pct: Decimal | None
    intent_provenance: dict[str, Any]


@dataclass(frozen=True)
class ExperimentalEvaluation:
    """Strategy evaluation result: LONG/SHORT/HOLD/NO_DECISION."""

    action: Literal["LONG", "SHORT", "HOLD", "NO_DECISION"]
    reason: str
    decision: ExperimentalStrategyDecision | None = None


@dataclass(frozen=True)
class ExperimentalMarketDataSnapshot:
    """Typed, immutable, closed-candle market snapshot for Experiment 0."""

    symbol: str
    timeframe: str
    closed_bars: tuple[dict[str, float | int], ...]
    latest_closed_open_time: int | None
    latest_closed_close_time: int | None
    source: str
    source_provenance: str
    quality_status: QualityStatus
    reason: str = ""
    observed_at: int = 0
    fingerprint: str = ""

    @property
    def ready(self) -> bool:
        return self.quality_status == "READY"

    def _canonical_content(self) -> str:
        payload = {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "closed_bars": self.closed_bars,
            "source": self.source,
            "source_provenance": self.source_provenance,
            "quality_status": self.quality_status,
            "reason": self.reason,
        }
        return canonical_json(payload)

    def compute_fingerprint(self) -> str:
        # observed_at is intentionally excluded: identical market state must
        # yield the same fingerprint regardless of capture time.
        return sha256_hex(self._canonical_content())
