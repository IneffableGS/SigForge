"""Purged, strictly-causal, signal-driven research evaluator (PHASE 10B).

The evaluator measures the economic value of a signal, not the unconditional
drift of the asset. At each sampled bar ``t`` the signal function receives only
``bars[:t+1]`` (plus auxiliary series up to ``t``), the position is entered at
the next bar open ``bars[t+1].open`` and exited ``horizon`` bars later. Costs
are subtracted once per round-trip trade. UNKNOWN data must be represented as
missing/None, never coerced to zero.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Sequence

import numpy as np

from sigforge.layer1_data.models import OHLCVBar


SignalFn = Callable[[Sequence[OHLCVBar], dict[str, Sequence[float] | None], int], int]


@dataclass(frozen=True)
class TradeRecord:
    index: int
    direction: int
    regime: str
    gross_bps: float
    net_bps: float
    mae_bps: float | None = None
    # Authoritative signal timestamp: the open time of the bar the signal was
    # produced from (bars[index]), ISO 8601 UTC. Never the execution /
    # wall-clock time. This is the temporal identity the daily IC bucket keys
    # on (`alpha.measure._signal_buckets`: str(created_at)[:10]).
    bar_timestamp: str = ""

    @property
    def created_at(self) -> str:
        """Duck-type bridge to the signal-evidence timestamp contract."""
        return self.bar_timestamp

    @property
    def bias(self) -> str:
        """Duck-type bridge to the signal bias vocabulary (`decay._bias_sign`)."""
        return "long" if self.direction == 1 else "short"

    @property
    def return_pct(self) -> float:
        """Duck-type bridge: the RAW (unsigned) forward return of the bar.

        ``gross_bps`` is direction-adjusted P&L; the directional IC definition
        is Pearson(sign(bias), forward_return), so the unsigned market return
        (gross_bps * direction) is what must be exposed here, in the same
        fraction units as ``analysis_signals.return_pct``.
        """
        return (self.gross_bps * self.direction) / 10000.0


def _bar_timestamp_iso(timestamp_ms: int | float) -> str:
    """Bar open time (epoch ms, the repo-wide OHLCVBar convention) as ISO UTC."""
    return datetime.fromtimestamp(int(timestamp_ms) / 1000, tz=timezone.utc).isoformat()


@dataclass(frozen=True)
class EvaluationResult:
    horizon: int
    window_start: int
    window_end: int
    sample_count: int
    signal_count: int
    cost_bps: float
    gross_edge_bps: float | None
    net_edge_bps: float | None
    ci_low_bps: float | None
    ci_high_bps: float | None
    win_rate: float | None
    profit_factor: float | None
    max_drawdown_bps: float | None
    per_trade_sharpe: float | None
    tail_loss_bps: float | None
    turnover: float | None
    long_count: int
    short_count: int
    long_net_bps: float | None
    short_net_bps: float | None
    regime_breakdown: dict[str, float] = field(default_factory=dict)


def causal_regime(bars: Sequence[OHLCVBar], index: int) -> str:
    """Causal regime label from only bars[0..index].

    Same thresholds as the legacy RegimeEngineV3 / dataset.py conventions so the
    diagnostic breakdown is comparable with prior production labels.
    """
    window = bars[: index + 1]
    if len(window) < 3:
        return "ranging"
    closes = [b.close for b in window]
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes)) if closes[i - 1] > 0]
    vol = float(np.std(rets[-20:])) if rets else 0.0
    mom = 0.0
    if len(closes) >= 21 and closes[-21] > 0:
        mom = closes[-1] / closes[-21] - 1
    if vol > 0.035:
        return "high_volatility"
    if abs(mom) > 0.02:
        return "trending"
    return "ranging"


def bootstrap_mean_ci(
    values: Sequence[float],
    *,
    seed: int = 0,
    n_boot: int = 2000,
) -> tuple[float, float, float]:
    """Percentile bootstrap CI (2.5/97.5) and original mean of ``values``."""
    arr = np.asarray(list(values), dtype=float)
    mean = float(arr.mean())
    if len(arr) < 2:
        return (mean, mean, mean)
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        means[i] = float(rng.choice(arr, size=len(arr), replace=True).mean())
    low = float(np.percentile(means, 2.5))
    high = float(np.percentile(means, 97.5))
    return (low, mean, high)


def evaluate_window(
    *,
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    signal_fn: SignalFn,
    horizon: int,
    cost_bps: float,
    start_idx: int,
    sampling_interval: int,
    end_idx: int | None = None,
    regime_fn: Callable[[Sequence[OHLCVBar], int], str] | None = None,
    mask: Sequence[int] | None = None,
    direction_scope: str = "both",
    funding_bps: Sequence[float | None] | None = None,
    records: list[TradeRecord] | None = None,
) -> EvaluationResult:
    """Evaluate one signal over a non-overlapping causal walk-forward window."""
    n = len(bars)
    upper = n - 1 if end_idx is None else min(end_idx, n - 1)
    last_sample = n - horizon - 2  # need bars[t+1] and bars[t+1+horizon]
    last_sample = min(last_sample, upper)
    trades: list[TradeRecord] = []
    signal_count = 0

    if last_sample >= start_idx:
        for t in range(start_idx, last_sample + 1, sampling_interval):
            signal_count += 1
            target = int(signal_fn(bars[: t + 1], aux, t))
            if mask is not None and t < len(mask) and not mask[t]:
                target = 0
            target = _apply_direction_scope(target, direction_scope)
            if target not in (-1, 1):
                continue
            entry = bars[t + 1].open
            exit_price = bars[t + 1 + horizon].close
            if entry <= 0 or exit_price <= 0:
                continue
            gross_ret = (exit_price - entry) / entry if target == 1 else (entry - exit_price) / entry
            gross_bps = gross_ret * 10000.0
            net_bps = _net_bps(gross_bps, target, cost_bps, funding_bps, t)
            if net_bps is None:
                continue  # fail-closed: UNKNOWN funding is never zero
            regime = regime_fn(bars, t) if regime_fn is not None else causal_regime(bars, t)
            record = TradeRecord(
                index=t, direction=target, regime=regime, gross_bps=gross_bps,
                net_bps=net_bps,
                bar_timestamp=_bar_timestamp_iso(bars[t].timestamp),
            )
            record = _with_mae(record, bars, t, entry, horizon)
            trades.append(record)
            if records is not None:
                records.append(record)

    return _aggregate(
        trades=trades,
        signal_count=signal_count,
        horizon=horizon,
        window_start=start_idx,
        window_end=upper,
        cost_bps=cost_bps,
    )


def evaluate_signal_array(
    *,
    bars: Sequence[OHLCVBar],
    signals: Sequence[int],
    regimes: Sequence[str] | None,
    horizon: int,
    cost_bps: float,
    start_idx: int,
    sampling_interval: int,
    end_idx: int | None = None,
    mask: Sequence[int] | None = None,
    direction_scope: str = "both",
    funding_bps: Sequence[float | None] | None = None,
    records: list[TradeRecord] | None = None,
) -> EvaluationResult:
    """Fast path: precomputed causal signal/regime arrays (no per-call slicing)."""
    n = len(bars)
    upper = n - 1 if end_idx is None else min(end_idx, n - 1)
    last_sample = n - horizon - 2
    last_sample = min(last_sample, upper)
    trades: list[TradeRecord] = []
    signal_count = 0

    if last_sample >= start_idx:
        for t in range(start_idx, last_sample + 1, sampling_interval):
            signal_count += 1
            target = int(signals[t]) if t < len(signals) else 0
            if mask is not None and t < len(mask) and not mask[t]:
                target = 0
            target = _apply_direction_scope(target, direction_scope)
            if target not in (-1, 1):
                continue
            entry = bars[t + 1].open
            exit_price = bars[t + 1 + horizon].close
            if entry <= 0 or exit_price <= 0:
                continue
            gross_ret = (exit_price - entry) / entry if target == 1 else (entry - exit_price) / entry
            gross_bps = gross_ret * 10000.0
            net_bps = _net_bps(gross_bps, target, cost_bps, funding_bps, t)
            if net_bps is None:
                continue
            regime = regimes[t] if regimes is not None and t < len(regimes) else causal_regime(bars, t)
            record = TradeRecord(
                index=t, direction=target, regime=regime, gross_bps=gross_bps,
                net_bps=net_bps,
                bar_timestamp=_bar_timestamp_iso(bars[t].timestamp),
            )
            record = _with_mae(record, bars, t, entry, horizon)
            trades.append(record)
            if records is not None:
                records.append(record)

    return _aggregate(
        trades=trades,
        signal_count=signal_count,
        horizon=horizon,
        window_start=start_idx,
        window_end=upper,
        cost_bps=cost_bps,
    )


def _apply_direction_scope(target: int, direction_scope: str) -> int:
    if direction_scope == "long" and target != 1:
        return 0
    if direction_scope == "short" and target != -1:
        return 0
    return target


def _net_bps(
    gross_bps: float,
    target: int,
    cost_bps: float,
    funding_bps: Sequence[float | None] | None,
    index: int,
) -> float | None:
    """Net bps with optional per-bar actual funding (UNKNOWN funding fails closed)."""
    if funding_bps is None:
        return gross_bps - cost_bps
    funding = funding_bps[index] if index < len(funding_bps) else None
    if funding is None:
        return None
    fund_cost = funding if target == 1 else -funding  # short receives funding
    return gross_bps - cost_bps - fund_cost


def _with_mae(
    record: TradeRecord,
    bars: Sequence[OHLCVBar],
    index: int,
    entry: float,
    horizon: int,
) -> TradeRecord:
    """Maximum adverse excursion in bps (positive loss magnitude)."""
    window = bars[index + 1 : index + 2 + horizon]
    if not window or entry <= 0:
        return record
    if record.direction == 1:
        mae = (entry - min(b.low for b in window)) / entry * 10000.0
    else:
        mae = (max(b.high for b in window) - entry) / entry * 10000.0
    return TradeRecord(
        index=record.index,
        direction=record.direction,
        regime=record.regime,
        gross_bps=record.gross_bps,
        net_bps=record.net_bps,
        mae_bps=max(0.0, mae),
        bar_timestamp=record.bar_timestamp,
    )


def _aggregate(
    *,
    trades: list[TradeRecord],
    signal_count: int,
    horizon: int,
    window_start: int,
    window_end: int,
    cost_bps: float,
) -> EvaluationResult:
    sample_count = len(trades)
    if sample_count == 0:
        return EvaluationResult(
            horizon=horizon,
            window_start=window_start,
            window_end=window_end,
            sample_count=0,
            signal_count=signal_count,
            cost_bps=cost_bps,
            gross_edge_bps=None,
            net_edge_bps=None,
            ci_low_bps=None,
            ci_high_bps=None,
            win_rate=None,
            profit_factor=None,
            max_drawdown_bps=None,
            per_trade_sharpe=None,
            tail_loss_bps=None,
            turnover=None,
            long_count=0,
            short_count=0,
            long_net_bps=None,
            short_net_bps=None,
            regime_breakdown={},
        )

    gross = [t.gross_bps for t in trades]
    net = [t.net_bps for t in trades]
    gross_edge = float(np.mean(gross))
    net_edge = float(np.mean(net))
    ci_low, _mean, ci_high = bootstrap_mean_ci(net)

    wins = [v for v in net if v > 0]
    losses = [v for v in net if v < 0]
    win_rate = len(wins) / sample_count
    profit_factor = float("inf") if not losses else (sum(wins) / abs(sum(losses)))

    cum = np.cumsum(np.asarray(net, dtype=float))
    running_max = np.maximum.accumulate(cum)
    drawdown = running_max - cum
    max_dd = float(np.max(drawdown))

    std = float(np.std(net))
    # Per-trade Sharpe-LIKE SNR: mean net bps / per-trade std. This is NOT an
    # annualized Sharpe ratio; it measures single-trade signal-to-noise.
    per_trade_sharpe = net_edge / std if std > 0 else float("nan")
    tail_loss = float(np.percentile(net, 5))

    bars_considered = max(1, window_end - window_start + 1)
    turnover = sample_count / bars_considered

    longs = [t.net_bps for t in trades if t.direction == 1]
    shorts = [t.net_bps for t in trades if t.direction == -1]
    long_net = float(np.mean(longs)) if longs else None
    short_net = float(np.mean(shorts)) if shorts else None

    regime_breakdown: dict[str, float] = {}
    for regime in sorted({t.regime for t in trades}):
        vals = [t.net_bps for t in trades if t.regime == regime]
        regime_breakdown[regime] = float(np.mean(vals))

    return EvaluationResult(
        horizon=horizon,
        window_start=window_start,
        window_end=window_end,
        sample_count=sample_count,
        signal_count=signal_count,
        cost_bps=cost_bps,
        gross_edge_bps=gross_edge,
        net_edge_bps=net_edge,
        ci_low_bps=ci_low,
        ci_high_bps=ci_high,
        win_rate=win_rate,
        profit_factor=profit_factor,
        max_drawdown_bps=max_dd,
        per_trade_sharpe=per_trade_sharpe,
        tail_loss_bps=tail_loss,
        turnover=turnover,
        long_count=len(longs),
        short_count=len(shorts),
        long_net_bps=long_net,
        short_net_bps=short_net,
        regime_breakdown=regime_breakdown,
    )
