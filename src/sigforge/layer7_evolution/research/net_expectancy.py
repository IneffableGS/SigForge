"""Offline net-return labels and provisional diagnostics for linear perpetuals.

This module has no data access, model registration, trading gate or order path.
Inputs must be single-position ledger extracts with independently verified
settlement calendars. All returns and uncertainty are fractions of total entry
notional. No outcome is removed on the basis of its sign or size.
"""

from __future__ import annotations

import hashlib
import math
import warnings
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from numbers import Real
from typing import Any

import numpy as np

from sigforge.contracts.feature_label_time import (
    FeatureLabelTimeRecord, validate_feature_label_times, validate_train_test_time_isolation,
)
from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.series import DAY_MS
from sigforge.layer7_evolution.research.ai_model_benchmark import compute_probability_calibration
from sigforge.layer7_evolution.research.bootstrap import cluster_bootstrap
from sigforge.layer7_evolution.research.holding_contract import BASELINE_RULES, EXIT_RULES, HORIZONS


_HOUR = DAY_MS // 24
_QUANTILES = (0.05, 0.50, 0.95)
_SEED = 20261218
_VERSION = "net-expectancy/2"


def _finite(x: Any) -> bool:
    return isinstance(x, Real) and not isinstance(x, bool) and math.isfinite(x)


def _clock(ms: Any) -> bool:
    return type(ms) is int and 0 <= ms <= np.iinfo(np.int64).max


def _name(s: Any) -> bool:
    return isinstance(s, str) and bool(s.strip()) and s.strip() == s


def _sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _receipt_digest(record: NetLabel | NetForecast) -> str:
    """Consistency fingerprint, never a signature or an approval."""
    payload = asdict(record)
    del payload["receipt_sha256"]
    return hashlib.sha256(canonical_json(payload).encode()).hexdigest()


@dataclass(frozen=True)
class ForecastKey:
    """Never pool books, horizons, directions, exit rules or cost vintages."""

    book: str
    side: int
    horizon_h: int
    exit_rule: str
    cost_version: str
    feature_version: str
    source_model: str

    def __post_init__(self) -> None:
        if (not _name(self.book) or type(self.side) is not int or self.side not in (-1, 1)
                or type(self.horizon_h) is not int or self.horizon_h not in HORIZONS.get(self.book, ())
                or self.exit_rule not in EXIT_RULES[self.book]
                or not all(map(_name, (self.cost_version, self.feature_version, self.source_model)))
                or ":" in self.source_model
                or (self.source_model == "STRUCTURE") != (self.exit_rule not in BASELINE_RULES)):
            raise ValueError("INVALID_FORECAST_KEY")

    @property
    def embargo_ms(self) -> int:
        return max(HORIZONS[self.book]) * _HOUR


@dataclass(frozen=True)
class SignalFeatures:
    """Features frozen before entry. The condition is assigned at decision time."""

    key: ForecastKey
    symbol: str
    decision_ms: int
    available_at_ms: int
    feature_names: tuple[str, ...]
    values: tuple[float, ...]
    condition: str
    snapshot_sha256: str

    def __post_init__(self) -> None:
        if not (_clock(self.available_at_ms) and _clock(self.decision_ms)
                and self.available_at_ms <= self.decision_ms):
            raise ValueError("LOOKAHEAD_FEATURE")
        if (not isinstance(self.key, ForecastKey) or not _name(self.symbol) or not _name(self.condition)
                or not isinstance(self.feature_names, tuple) or not isinstance(self.values, tuple)
                or not self.feature_names or not all(map(_name, self.feature_names))
                or len(set(self.feature_names)) != len(self.feature_names)
                or len(self.feature_names) != len(self.values) or not all(map(_finite, self.values))
                or ":" in self.symbol or not _sha256(self.snapshot_sha256)):
            raise ValueError("INVALID_FEATURE_SNAPSHOT")

    @property
    def signal_id(self) -> str:
        return f"{self.key.source_model}:{self.symbol}:{self.decision_ms}:{self.snapshot_sha256}"


@dataclass(frozen=True)
class NetLabel:
    signal: SignalFeatures
    entry_ms: int
    exit_ms: int
    available_at_ms: int
    entry_notional: float
    gross_pnl: float
    fees: float
    funding_cashflow: float
    path_sha256: str
    exit_trigger_ms: int
    exit_reason: str
    execution_shortfall: float | None = None
    receipt_sha256: str = ""

    def checked_receipt(self) -> str:
        """Detect stale derived values or reassigned features after ledger reconciliation."""
        if self.receipt_sha256 != _receipt_digest(self):
            raise ValueError("INVALID_LABEL_RECEIPT")
        return self.receipt_sha256

    @property
    def scheduled_exit_ms(self) -> int:
        return self.entry_ms + self.signal.key.horizon_h * _HOUR

    @property
    def clock(self) -> FeatureLabelTimeRecord:
        s = self.signal
        return FeatureLabelTimeRecord(s.available_at_ms, s.decision_ms, self.available_at_ms, s.symbol)

    @property
    def gross_return(self) -> float:
        return self.gross_pnl / self.entry_notional

    @property
    def net_return(self) -> float:
        return (self.gross_pnl - self.fees + self.funding_cashflow) / self.entry_notional

    @property
    def variable_cost(self) -> float | None:
        """Matched extra quote debit for same-fill 2x stress, excluding funding."""
        return None if self.execution_shortfall is None else self.fees + self.execution_shortfall

    def __post_init__(self) -> None:
        key = self.signal.key
        if (not all(map(_clock, (self.entry_ms, self.exit_ms, self.available_at_ms)))
                or not self.signal.decision_ms < self.entry_ms < self.exit_ms <= self.available_at_ms
                or not validate_feature_label_times([self.clock]).valid):
            raise ValueError("NON_CAUSAL_EXECUTION")
        if (not _clock(self.exit_trigger_ms) or not _name(self.exit_reason)
                or not self.entry_ms <= self.exit_trigger_ms <= min(self.exit_ms, self.scheduled_exit_ms)):
            raise ValueError("INVALID_EXIT_TRIGGER")
        if key.exit_rule == "FIXED" and (
            self.exit_ms != self.scheduled_exit_ms or self.exit_reason != "TIME_EXIT"
        ):
            raise ValueError("FIXED_HORIZON_EXCEPTION")
        if (not all(map(_finite, (self.entry_notional, self.fees, self.gross_pnl, self.funding_cashflow)))
                or not _sha256(self.path_sha256) or self.entry_notional <= 0 or self.fees < 0 or not _finite(self.net_return)
                or (self.execution_shortfall is not None
                    and (not _finite(self.execution_shortfall) or self.execution_shortfall < 0))):
            raise ValueError("INVALID_NET_LABEL")


def _check_protection(
    fills: Sequence[Mapping[str, Any]], key: ForecastKey, entry_price: float,
) -> None:
    """Validate the frozen protection of the actual opening fill across the path."""
    fields = ("effective_stop", "effective_target", "trail_multiple")
    previous_stop = None
    for row in fills:
        if any(field not in row for field in fields):
            raise ValueError("MISSING_PROTECTION_CONTRACT")
        stop, target, trail = (row[field] for field in fields)
        if key.exit_rule in BASELINE_RULES:
            if any(v is not None for v in (stop, target, trail)):
                raise ValueError("UNEXPECTED_BASELINE_PROTECTION")
            continue
        if not _finite(stop) or stop <= 0 or (previous_stop is None and key.side * (entry_price - stop) <= 0):
            raise ValueError("INVALID_STOP_PROTECTION")
        if key.exit_rule == "ATR_TRAIL":
            if (target is not None or not _finite(trail) or trail <= 0 or trail != fills[0]["trail_multiple"]
                    or (previous_stop is not None and key.side * (stop - previous_stop) < 0)):
                raise ValueError("INVALID_TRAIL_PROTECTION")
        elif (trail is not None or stop != fills[0]["effective_stop"] or not _finite(target)
              or target <= 0 or target != fills[0]["effective_target"] or key.side * (target - entry_price) <= 0
              or (key.exit_rule == "FIXED_2R" and not math.isclose(
                  target, entry_price + 2 * (entry_price - stop), rel_tol=1e-12,
              ))):
            raise ValueError("INVALID_FROZEN_PROTECTION")
        previous_stop = stop


def _check_instruction(signal: SignalFeatures, row: Mapping[str, Any], ts: int, entry: int) -> None:
    """A later increase belongs to the original position but has its own decision."""
    decision = row.get("decision_ts_ms")
    identity = row.get("instruction_signal_id")
    if ts == entry:
        if decision != signal.decision_ms or identity != signal.signal_id:
            raise ValueError("OPENING_SIGNAL_MISMATCH")
        return
    if not _clock(decision) or not signal.decision_ms < decision < ts or not _name(identity):
        raise ValueError("INVALID_INCREASE_SIGNAL")
    prefix = f"{signal.key.source_model}:{signal.symbol}:{decision}:"
    if not identity.startswith(prefix) or not _sha256(identity[len(prefix):]):
        raise ValueError("INVALID_INCREASE_SIGNAL")


def _funding_cashflow(
    funding_events: Sequence[Mapping[str, Any]], times: tuple[int, ...],
    fill_times: list[int], positions: list[float], point: float,
) -> float:
    """Settlement precedes every same-ms fill, even a partial reduction or exit."""
    amounts = []
    for row, ts in zip(funding_events, times, strict=True):
        qty, k, mark, rate, cash = (row.get(field) for field in (
            "signed_qty", "point_value", "mark", "funding_rate", "cashflow_usdt",
        ))
        prior = positions[bisect_left(fill_times, ts) - 1]
        if (not all(map(_finite, (qty, k, mark, rate, cash))) or k != point or mark <= 0
                or not math.isclose(qty, prior, rel_tol=1e-12)):
            raise ValueError("INVALID_FUNDING_POSITION_OR_TERMS")
        expected = -qty * k * mark * rate
        if not _finite(expected) or not math.isclose(cash, expected, rel_tol=1e-12):
            raise ValueError("FUNDING_CASHFLOW_MISMATCH")
        amounts.append(cash)
    return math.fsum(amounts)


def realize_label(
    signal: SignalFeatures, fills: Sequence[Mapping[str, Any]], funding_events: Sequence[Mapping[str, Any]], *,
    expected_funding_ms: Sequence[int], available_at_ms: int,
) -> NetLabel:
    """One complete round trip, including partial fills, never a sign reversal.

    The effective fill price already includes slippage. Fees are actual amounts.
    Funding receipts must reconcile with the pre-boundary position. The caller
    supplies its independent calendar restricted to (entry, exit]. An explicit
    empty tuple certifies that no settlement fell there. Missing calendars fail.
    """
    if not fills or len(fills) < 2 or not _clock(available_at_ms):
        raise ValueError("INCOMPLETE_PATH")

    def timestamp(row: Mapping[str, Any], field: str) -> int:
        ts = row.get(field)
        known = row.get("available_at_ms")
        if (row.get("symbol") != signal.symbol or not (_clock(ts) and _clock(known))
                or not signal.decision_ms < ts <= known <= available_at_ms):
            raise ValueError("INVALID_LEDGER_TIME_OR_SYMBOL")
        return ts

    key = signal.key
    # A typed execution path cannot be relabelled based on its eventual duration.
    if any(
        type(row.get("horizon_hours")) is not int
        or (row.get("book"), row.get("horizon_hours"), row.get("exit_rule"))
        != (key.book, key.horizon_h, key.exit_rule) for row in fills
    ):
        raise ValueError("FILL_LABEL_CONTRACT_MISMATCH")
    if any(row.get("signal_id") != signal.signal_id for row in fills):
        raise ValueError("FILL_SIGNAL_MISMATCH")
    decision = fills[0].get("decision_ts_ms")
    if not _clock(decision) or decision != signal.decision_ms:
        raise ValueError("FILL_DECISION_MISMATCH")
    entry = timestamp(fills[0], "fill_ts_ms")
    exit_at = timestamp(fills[-1], "fill_ts_ms")
    scheduled = entry + key.horizon_h * _HOUR
    if any(not _clock(row.get("scheduled_exit_ms")) or row["scheduled_exit_ms"] != scheduled for row in fills):
        raise ValueError("EXIT_SCHEDULE_MISMATCH")
    if key.exit_rule == "FIXED" and exit_at != scheduled:
        raise ValueError("FIXED_HORIZON_EXCEPTION")
    point = fills[0].get("point_value")
    qty, max_size = 0.0, 0.0
    last = entry
    entries, pnl, fees, shortfalls = [], [], [], []
    fill_times, positions = [], []
    exit_trigger = None
    for idx, row in enumerate(fills):
        ts = timestamp(row, "fill_ts_ms")
        q, px, fee, k = (row.get(f) for f in ("filled_qty", "fill_price", "fee_usdt", "point_value"))
        if (not all(map(_finite, (q, px, fee, k))) or q == 0 or px <= 0 or fee < 0 or k != point or k <= 0
                or ts < last or ("side" in row and row["side"] != ("buy" if q > 0 else "sell"))):
            raise ValueError("INVALID_FILL")
        if "reference_price" in row:
            ref = row["reference_price"]
            if not _finite(ref) or ref <= 0:
                raise ValueError("INVALID_REFERENCE_PRICE")
            shortfall = abs(q) * k * abs(px - ref)
            claimed = row.get("slippage_usdt", shortfall)
            if (not _finite(shortfall) or not _finite(claimed) or claimed < 0
                    or not math.isclose(shortfall, claimed, rel_tol=1e-12, abs_tol=1e-12)):
                raise ValueError("SLIPPAGE_RECONCILIATION_FAILED")
            shortfalls.append(shortfall)
        # Older receipts can report slippage without a reference price.
        # Their net fills remain usable, but a matched 2x stress stays unknown.
        opening = key.side * q > 0
        reason = row.get("reason")
        trigger = row.get("exit_trigger_ms")
        if key.exit_rule == "FIXED" and (
            ts != (entry if opening else scheduled) or (not opening and reason != "TIME_EXIT")
        ):
            raise ValueError("FIXED_HORIZON_EXCEPTION")
        if opening:
            if (reason != "OPEN_OR_INCREASE" or trigger is not None or exit_trigger is not None
                    or ts >= scheduled or (ts != entry and key.exit_rule != "RANK_BUFFER")):
                raise ValueError("INVALID_OPEN_OR_INCREASE")
            _check_instruction(signal, row, ts, entry)
            entries.append(abs(q) * k * px)
        else:
            # Partial exits retain the first exit request, including across a
            # halt. An ordinary rebalance reduction is not a full exit request.
            if not _clock(trigger) or not entry <= trigger <= min(ts, scheduled):
                raise ValueError("INVALID_EXIT_TRIGGER")
            if reason == "REDUCE":
                if ts != trigger or exit_trigger is not None or idx == len(fills) - 1:
                    raise ValueError("INVALID_EXIT_REASON")
            else:
                if exit_trigger is None and trigger < last:
                    raise ValueError("INVALID_EXIT_TRIGGER")
                if (reason not in ("TIME_EXIT", "TARGET_EXIT", "RISK_EXIT", "ISOLATED_LIQUIDATION",
                                   "STOP", "STOP_GAP", "TARGET", "terminal_liquidation")
                        or (reason == "TIME_EXIT" and trigger != scheduled)
                        or (reason in ("STOP", "STOP_GAP") and row.get("effective_stop") is None)
                        or (reason == "TARGET" and row.get("effective_target") is None)):
                    raise ValueError("INVALID_EXIT_REASON")
                if exit_trigger is not None and trigger != exit_trigger:
                    raise ValueError("INCONSISTENT_EXIT_TRIGGER")
                exit_trigger = trigger
        qty += q
        max_size = max(max_size, abs(q))
        reported = row.get("post_position_qty", qty)
        if not _finite(reported) or not math.isclose(qty, reported, rel_tol=0.0, abs_tol=math.ulp(max_size) * (idx + 1)):
            raise ValueError("POSITION_MISMATCH")
        if idx < len(fills) - 1 and key.side * qty <= 0:
            raise ValueError("REOPEN_OR_REVERSAL")
        fill_times.append(ts)
        positions.append(reported)
        pnl.append(-q * k * (px - fills[0]["fill_price"]))
        fees.append(fee)
        last = ts
    if exit_trigger is None or not math.isclose(math.fsum(r["filled_qty"] for r in fills), 0.0,
                                                 abs_tol=math.ulp(max_size) * len(fills)):
        raise ValueError("UNCLOSED_POSITION")
    _check_protection(fills, key, fills[0]["fill_price"])
    if expected_funding_ms is None or funding_events is None:
        raise ValueError("MISSING_FUNDING")
    times = tuple(timestamp(r, "settlement_ts_ms") for r in funding_events)
    expected = tuple(expected_funding_ms)
    if (times != expected or not all(map(_clock, expected)) or tuple(sorted(set(times))) != times
            or any(not entry < ts <= exit_at for ts in times)):
        raise ValueError("INVALID_FUNDING")
    cashflow = _funding_cashflow(funding_events, times, fill_times, positions, point)
    digest = hashlib.sha256(canonical_json((fills, funding_events, expected)).encode()).hexdigest()
    result = NetLabel(signal, entry, exit_at, available_at_ms, math.fsum(entries), math.fsum(pnl),
                      math.fsum(fees), cashflow, digest, exit_trigger, fills[-1]["reason"],
                      math.fsum(shortfalls) if len(shortfalls) == len(fills) else None)
    return replace(result, receipt_sha256=_receipt_digest(result))


@dataclass(frozen=True)
class TrainingWindow:
    """UTC half-open windows across *all* symbols. No post-test training rows."""

    train_start_ms: int
    train_end_ms: int
    evaluation_start_ms: int
    evaluation_end_ms: int

    def __post_init__(self) -> None:
        times = self.train_start_ms, self.train_end_ms, self.evaluation_start_ms, self.evaluation_end_ms
        if not all(map(_clock, times)) or not times[0] < times[1] <= times[2] < times[3]:
            raise ValueError("INVALID_TRAINING_WINDOW")


def binary_expectancy(p: float, gain: float, loss: float, cost: float) -> float:
    """Simplified gross binary payoffs. Never subtract cost again from NetLabel."""
    if (not all(map(_finite, (p, gain, loss, cost))) or not 0 <= p <= 1 or gain < 0 or loss < 0):
        raise ValueError("INVALID_PAYOFF")
    return p * gain - (1 - p) * loss - cost


@dataclass(frozen=True)
class TrainingReceipt:
    """One successful exploratory fit. The digest includes every mature label in order."""

    window: TrainingWindow
    fit_sha256: str
    model_version: str
    source_model: str
    condition: str
    embargo_ms: int
    latest_available_ms: int
    n_mature: int
    n_condition: int
    n_blocks: int
    block_ms: int
    n_boot: int
    seed: int


@dataclass(frozen=True)
class NetForecast:
    """Unqualified mathematical output. Neither calibration nor a trading signal."""

    signal: SignalFeatures
    training_end: int
    model_version: str
    fit_sha256: str
    status: str
    p_profit: float | None = None
    expected_net_return: float | None = None
    quantiles: tuple[float, ...] = ()
    uncertainty: float | None = None
    baseline_p_profit: float | None = None
    baseline_quantiles: tuple[float, ...] = ()
    baseline_expected_net_return: float | None = None
    intercept: float | None = None
    contributions: tuple[tuple[str, float], ...] = ()
    training_receipt: TrainingReceipt | None = None
    receipt_sha256: str = ""
    authorizes_orders: bool = field(default=False, init=False)
    probability_gate: bool = field(default=False, init=False)

    @property
    def horizon(self) -> int:
        return self.signal.key.horizon_h

    def robust_return(self, kappa: float = 1.0) -> float | None:
        if not _finite(kappa) or kappa < 0:
            raise ValueError("INVALID_KAPPA")
        if (self.status != "UNCALIBRATED" or not _finite(self.expected_net_return)
                or not _finite(self.uncertainty) or self.uncertainty < 0):
            return None
        result = self.expected_net_return - kappa * self.uncertainty
        return result if _finite(result) else None

    def research_edge(
        self, *, symbol: str, side: int, horizon_h: int, as_of_ms: int,
        directional_es: float | None, risk_status: str, kappa: float = 1.0,
    ) -> float | None:
        """Diagnostic only. Do not rank across horizons or use for trade gating."""
        robust = self.robust_return(kappa)
        if (robust is None or risk_status != "OK" or not _finite(directional_es) or directional_es <= 0
                or type(side) is not int or type(horizon_h) is not int or not _clock(as_of_ms)
                or (symbol, side, horizon_h, as_of_ms) != (
                    self.signal.symbol, self.signal.key.side, self.horizon, self.signal.decision_ms
                )):
            return None
        edge = robust / (directional_es + 1e-12)
        return edge if math.isfinite(edge) else None



def _fit_parameters(
    model: str, x: np.ndarray, y: np.ndarray, weights: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float, float, float, float]:
    """Weighted refit of all parameters including each resample's standardization."""
    win = y > 0
    n = weights.sum()
    wins = weights[win].sum()
    p = (wins + 1) / (n + 2)  # Beta(1,1), conditional on the pre-entry state
    if model == "empirical":
        return np.zeros(x.shape[1]), np.zeros(x.shape[1]), np.average(y, weights=weights), p, 0.0, 0.0

    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression, Ridge

    center = np.average(x, axis=0, weights=weights)
    scale = np.sqrt(np.average((x - center) ** 2, axis=0, weights=weights))
    scale[scale == 0] = 1
    target = y
    gain = nonpositive = 0.0
    if model == "logistic":
        if not 0 < wins < n:
            raise ValueError("ONE_CLASS_RESAMPLE")
        reg = LogisticRegression(C=1.0, solver="lbfgs", max_iter=300, tol=1e-9)
        target = win
        gain = np.average(y[win], weights=weights[win])
        nonpositive = np.average(y[~win], weights=weights[~win])
    else:
        reg = Ridge(alpha=1.0, fit_intercept=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        reg.fit((x - center) / scale, target, sample_weight=weights)
    return center, np.ravel(reg.coef_) / scale, float(np.ravel(reg.intercept_)[0]), p, gain, nonpositive


@dataclass(frozen=True, eq=False)
class Forecaster:
    key: ForecastKey
    window: TrainingWindow
    model: str
    condition: str
    feature_names: tuple[str, ...]
    fit_sha256: str
    n_train: int
    n_blocks: int
    block_ms: int
    status: str
    reason: str
    parameters: tuple[np.ndarray, ...] = ()
    quantiles: tuple[float, ...] = ()
    baseline_p_profit: float | None = None
    baseline_quantiles: tuple[float, ...] = ()
    baseline_expected_net_return: float | None = None
    training_receipt: TrainingReceipt | None = None

    def predict(self, signal: SignalFeatures) -> NetForecast:
        """Intercept plus contributions is net return for Ridge, log odds for Logistic."""
        if (signal.key != self.key or self.condition != signal.condition
                or self.feature_names and self.feature_names != signal.feature_names
                or not self.window.evaluation_start_ms <= signal.decision_ms < self.window.evaluation_end_ms):
            raise ValueError("INCOMPATIBLE_OR_OUT_OF_WINDOW_SIGNAL")
        common = (signal, self.window.train_end_ms, f"{_VERSION}/{self.model}", self.fit_sha256)
        if self.status != "FITTED":
            return NetForecast(*common, self.status)
        center, slope, intercept, p, gain, nonpositive = self.parameters
        with np.errstate(over="raise", invalid="raise"):
            try:
                parts = (np.asarray(signal.values, dtype=float) - center) * slope
                mu = intercept + parts.sum(axis=1)
                if self.model == "logistic":
                    p = np.exp(-np.logaddexp(0.0, -mu))
                    mu = p * gain + (1 - p) * nonpositive
                se = float(np.std(mu[1:], ddof=1))
                if not np.isfinite(mu).all() or not _finite(se):
                    raise FloatingPointError
            except FloatingPointError:
                return NetForecast(*common, "INVALID_NUMERICS")
        forecast = NetForecast(
            *common, "UNCALIBRATED", float(p[0]), float(mu[0]), self.quantiles, se,
            self.baseline_p_profit, self.baseline_quantiles, self.baseline_expected_net_return,
            float(intercept[0]),
            tuple(zip(self.feature_names, parts[0].tolist(), strict=True)), self.training_receipt,
        )
        return replace(forecast, receipt_sha256=_receipt_digest(forecast))


def _time_blocks(times: np.ndarray, start: int, end: int, block_ms: int) -> np.ndarray:
    """Merge an incomplete final block into its predecessor."""
    n_full = (end - start) // block_ms
    return np.minimum((times - start) // block_ms, max(0, n_full - 1))


def fit_forecaster(
    rows: Sequence[NetLabel], *, key: ForecastKey, window: TrainingWindow, model: str,
    condition: str, n_boot: int = 2000, seed: int = _SEED,
) -> Forecaster:
    """Fit one pre-specified mathematical baseline, never tune or select.

    The unconditional benchmark uses the whole training split. The conditional
    model uses a state frozen before entry. Ridge predicts net return alongside
    the smoothed empirical probability. Logistic mixes *realized net* outcome
    means. All quantiles are ordered empirical state quantiles, never fitted
    quantile regression. Refits use whole common UTC blocks with replacement.
    """
    if (model not in {"empirical", "ridge", "logistic"} or not _name(condition)
            or type(n_boot) is not int or n_boot < 2 or type(seed) is not int or seed < 0):
        raise ValueError("INVALID_FIT_CONFIGURATION")
    if window.evaluation_start_ms - window.train_end_ms < key.embargo_ms:
        raise ValueError("INSUFFICIENT_EMBARGO")

    # Filter on clocks first. Even the fingerprint must ignore future outcomes.
    train = sorted(
        (r for r in rows if window.train_start_ms <= r.signal.decision_ms < window.train_end_ms
         and r.available_at_ms < window.train_end_ms),
        key=lambda r: (r.signal.decision_ms, r.signal.symbol),
    )
    names = train[0].signal.feature_names if train else ()
    if any(r.signal.key != key or r.signal.feature_names != names for r in train):
        raise ValueError("INCOMPATIBLE_LABELS")
    if len({(r.signal.decision_ms, r.signal.symbol) for r in train}) != len(train):
        raise ValueError("DUPLICATE_SIGNAL")
    boundary = FeatureLabelTimeRecord(
        window.evaluation_start_ms, window.evaluation_start_ms, window.evaluation_end_ms,
    )
    if not validate_train_test_time_isolation(
        [r.clock for r in train], [boundary], embargo_ms=key.embargo_ms,
    ).valid:
        raise ValueError("TEMPORAL_OVERLAP")

    spec = (_VERSION, asdict(key), asdict(window), model, condition, seed, n_boot)
    digest = hashlib.sha256(canonical_json(spec).encode())
    for row in train:
        digest.update(row.checked_receipt().encode())

    group = [r for r in train if r.signal.condition == condition]
    times = np.asarray([r.signal.decision_ms for r in group], dtype=np.int64)
    duration = max((r.available_at_ms - r.signal.decision_ms for r in group), default=0)
    block_ms = max(duration, key.embargo_ms)
    buckets = _time_blocks(times, window.train_start_ms, window.train_end_ms, block_ms)
    blocks, inverse = np.unique(buckets, return_inverse=True)
    m = len(blocks)
    common = (key, window, model, condition, names, digest.hexdigest(), len(group), m, block_ms)
    if m < 3:
        return Forecaster(*common, "INSUFFICIENT", "TOO_FEW_TIME_BLOCKS")
    x = np.asarray([r.signal.values for r in group], dtype=float)
    y = np.asarray([r.net_return for r in group])
    baseline = np.asarray([r.net_return for r in train])
    if model == "logistic" and len(np.unique(y > 0)) < 2:
        return Forecaster(*common, "INSUFFICIENT", "ONE_OUTCOME_CLASS")
    if model != "empirical" and not np.any(x != x[0]):
        return Forecaster(*common, "INSUFFICIENT", "CONSTANT_DESIGN")
    rng = np.random.default_rng(seed)
    try:
        with np.errstate(invalid="raise", over="raise", divide="raise"):
            fits = [_fit_parameters(model, x, y, np.ones(len(group)))]
            for _ in range(n_boot):
                counts = np.bincount(rng.integers(0, m, size=m), minlength=m)
                fits.append(_fit_parameters(model, x, y, counts[inverse]))
            arrays = tuple(np.asarray(a, dtype=float) for a in zip(*fits, strict=True))
            for arr in arrays:
                if not np.isfinite(arr).all():
                    raise FloatingPointError
                arr.flags.writeable = False
            q = tuple(np.quantile(y, _QUANTILES).tolist())
            q0 = tuple(np.quantile(baseline, _QUANTILES).tolist())
    except ImportError:
        return Forecaster(*common, "BLOCKED", "MISSING_PREDICTION_EXTRA")
    except (ArithmeticError, np.linalg.LinAlgError, ValueError, Warning) as exc:
        # Dropping a failed bootstrap fit would condition away model uncertainty.
        reason = "ONE_CLASS_RESAMPLE" if str(exc) == "ONE_CLASS_RESAMPLE" else type(exc).__name__
        return Forecaster(*common, "INSUFFICIENT", f"FIT_OR_RESAMPLE_FAILED/{reason}")
    receipt = TrainingReceipt(
        window, digest.hexdigest(), f"{_VERSION}/{model}", key.source_model, condition, key.embargo_ms,
        max(r.available_at_ms for r in train), len(train), len(group), m, block_ms, n_boot, seed,
    )
    return Forecaster(*common, "FITTED", "EXPLORATORY_ONLY", arrays, q,
                      float(np.mean(baseline > 0)), q0, float(baseline.mean()), receipt)



def _calibration_line(y: np.ndarray, p: np.ndarray) -> tuple[str, float | None, float | None]:
    """Diagnostic joint intercept/slope on log odds. Never recalibrate a prediction."""
    if (np.unique(y).size < 2 or np.unique(p).size < 2 or np.any((p <= 0) | (p >= 1))
            or p[y].max() <= p[~y].min() or p[~y].max() <= p[y].min()):
        return "UNIDENTIFIABLE", None, None
    try:
        from sklearn.exceptions import ConvergenceWarning
        from sklearn.linear_model import LogisticRegression

        z = np.log(p / (1 - p))
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            reg = LogisticRegression(C=np.inf, solver="lbfgs", max_iter=300, tol=1e-10)
            reg.fit(z[:, None], y)
        intercept, slope = float(reg.intercept_[0]), float(reg.coef_[0, 0])
        if not all(map(_finite, (intercept, slope))):
            raise FloatingPointError
        return "DIAGNOSTIC_ONLY", intercept, slope
    except (ImportError, ArithmeticError, ValueError, Warning):
        return "BLOCKED", None, None


def _scores(returns: np.ndarray, prob: np.ndarray, quantiles: np.ndarray, mu: np.ndarray) -> dict[str, Any]:
    y = returns > 0
    if (not np.isfinite(mu).all() or not np.isfinite(prob).all() or not np.isfinite(quantiles).all()
            or quantiles.shape != (len(y), len(_QUANTILES)) or np.any(np.diff(quantiles, axis=1) < 0)):
        raise ValueError("INVALID_OR_CROSSING_QUANTILES")
    result = compute_probability_calibration(y.tolist(), prob.tolist())
    status, intercept, slope = _calibration_line(y, prob)
    error = returns[:, None] - quantiles
    loss = np.maximum(np.asarray(_QUANTILES) * error, (np.asarray(_QUANTILES) - 1) * error)
    return {
        **result, "calibration_status": status, "calibration_intercept": intercept, "calibration_slope": slope,
        "mean_squared_error": float(np.mean((returns - mu) ** 2)),
        "mean_absolute_error": float(np.mean(np.abs(returns - mu))),
        "quantile_levels": _QUANTILES, "pinball_loss": tuple(loss.mean(axis=0).tolist()),
        "interval_coverage": float(np.mean((returns >= quantiles[:, 0]) & (returns <= quantiles[:, -1]))),
        "interval_width": float(np.mean(quantiles[:, -1] - quantiles[:, 0])),
        "crossings": 0, "crps": None, "crps_reason": "NO_FULL_DISTRIBUTION",
    }


def diagnose_forecasts(
    pairs: Sequence[tuple[NetForecast, NetLabel]], *, evaluated_at_ms: int,
    n_boot: int = 2000, seed: int = _SEED,
) -> dict[str, Any]:
    """Score the same matured observations against their own training benchmark.

    Positive paired score differences favor the candidate. Confidence intervals
    resample common time buckets, not individual assets. No calibration is
    applied to predictions. Proper scores cannot validate a net decision rule.
    """
    if (not _clock(evaluated_at_ms) or type(n_boot) is not int or n_boot < 2
            or type(seed) is not int or seed < 0):
        raise ValueError("INVALID_EVALUATION_CONFIGURATION")
    if not pairs:
        return {"status": "INSUFFICIENT", "n_obs": 0, "probability_gate": False,
                "formal_gate": "NOT_RUN", "training_receipts": [], "unverified_predictions": 0}
    pairs = sorted(pairs, key=lambda pair: (pair[0].signal.decision_ms, pair[0].signal.symbol))
    forecasts, labels = zip(*pairs, strict=True)
    first = forecasts[0]
    key = first.signal.key
    seen, cutoffs = set(), {}
    receipts = {}
    unverified = 0
    for f, outcome in pairs:
        s = f.signal
        if (s != outcome.signal or s.key != key or f.model_version != first.model_version
                or s.feature_names != first.signal.feature_names or f.robust_return() is None
                or not _clock(f.training_end) or f.training_end + key.embargo_ms > s.decision_ms
                or outcome.available_at_ms > evaluated_at_ms
                or cutoffs.setdefault(s.decision_ms, f.training_end) != f.training_end):
            raise ValueError("INCOMPATIBLE_OR_IMMATURE_FORECAST")
        outcome.checked_receipt()
        # Hand-supplied predictions are useful for descriptive calibration.
        # Never attribute them to an earlier fit after the scores change.
        receipt = f.training_receipt
        if (isinstance(receipt, TrainingReceipt) and receipt.fit_sha256 == f.fit_sha256
                and receipt.model_version == f.model_version and receipt.source_model == key.source_model
                and receipt.condition == s.condition and receipt.latest_available_ms < f.training_end
                and receipt.window.train_end_ms == f.training_end
                and receipt.window.evaluation_start_ms <= s.decision_ms < receipt.window.evaluation_end_ms
                and f.receipt_sha256 == _receipt_digest(f)):
            receipts[receipt.fit_sha256] = receipt
        else:
            unverified += 1
        if (s.decision_ms, s.symbol) in seen:
            raise ValueError("DUPLICATE_FORECAST")
        seen.add((s.decision_ms, s.symbol))

    net = np.array([row.net_return for row in labels])
    p = np.array([f.p_profit for f in forecasts], dtype=float)
    p0 = np.array([f.baseline_p_profit for f in forecasts], dtype=float)
    mu = np.array([f.expected_net_return for f in forecasts], dtype=float)
    mu0 = np.array([f.baseline_expected_net_return for f in forecasts], dtype=float)
    model = _scores(net, p, np.array([f.quantiles for f in forecasts]), mu)
    baseline = _scores(net, p0, np.array([f.baseline_quantiles for f in forecasts]), mu0)
    y = net > 0
    block = max(key.embargo_ms, max(r.available_at_ms - r.signal.decision_ms for r in labels))
    times = np.array([r.signal.decision_ms for r in labels], dtype=np.int64)
    start = int(times[0] // DAY_MS) * DAY_MS
    end = (int(times[-1] // DAY_MS) + 1) * DAY_MS
    groups = _time_blocks(times, start, end, block).astype(str).tolist()

    def log_loss(prob: np.ndarray) -> np.ndarray:
        safe = np.clip(prob, 1e-15, 1 - 1e-15)
        return -np.log(np.where(y, safe, 1 - safe))

    gains = {
        "brier": (p0 - y) ** 2 - (p - y) ** 2, "log_loss": log_loss(p0) - log_loss(p),
        "mean_squared_error": (net - mu0) ** 2 - (net - mu) ** 2,
    }
    intervals = {}
    for name, values in gains.items():
        interval = cluster_bootstrap(values.tolist(), groups, n_boot=n_boot, seed=seed).to_dict()
        # This legacy bootstrap field measures Pr(replicate_mean <= 0).
        interval["fraction_nonpositive"] = interval.pop("p_positive")
        intervals[name] = interval
    return {
        "status": "DIAGNOSTIC_ONLY", "model": model, "baseline": baseline,
        "n_obs": len(labels), "model_version": first.model_version, "horizon_h": key.horizon_h,
        "block_ms": block, "n_blocks": len(set(groups)), "paired_loss_reduction": intervals,
        "forecast_key": asdict(key), "training_receipts": [asdict(r) for r in receipts.values()],
        "unverified_predictions": unverified, "formal_gate": "NOT_RUN",
        "probability_gate": False, "net_decision_validation": "NOT_RUN",
    }
