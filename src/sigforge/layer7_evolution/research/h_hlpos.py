"""H-HLPOS-24H evaluator (frozen with docs/research/2026-10-25-h-hlpos-24h-preregistration.md).

Feature: the 24h change of the smart cohort's net positioning ratio
``net / (long + short)`` on a coin, read from Hyperliquid snapshots
(``layer1_data.hyperliquid_positioning``). Decision ``E`` = the first
snapshot in [00:00, 01:00) UTC of each day; ``E-24h`` = the first snapshot in
the same hour window of the previous day. Signal: +1 if the change is > 0,
-1 if < 0, no trade if 0 or either snapshot is missing.

Return: Binance spot 1h closes (universe v2 bars). Entry = close of the first
1h bar starting at or after the snapshot time; exit = close of the bar 24 bars
later. ``net = dir * (exit / entry - 1) * 1e4 - base_round_trip_cost_bps()``.

Nothing is fitted, so every decision after the freeze is out of sample. The
gate is evaluated once, when ``MIN_DECISIONS`` pooled decisions exist; before
that the verdict is ``EVIDENCE MISSING``.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

from sigforge.layer7_evolution.research.validation import base_round_trip_cost_bps
from sigforge.layer7_evolution.research.wave2a import PanelTrade
from sigforge.layer7_evolution.research.wave2b import time_block_bootstrap_mean_ci

UNIT_ID = "H-HLPOS-24H"
COHORT = "smart"
COINS = {"BTC": "BTC/USDT", "ETH": "ETH/USDT"}
HORIZON_BARS = 24
MIN_DECISIONS = 120
MIN_TRADES = 50
MIN_CI_LOW_BPS = 22.0
BLOCK_SIZE = 3
SEED = 0
N_BOOT = 2000


def net_ratio(row: dict) -> float | None:
    gross = (row.get("long_notional") or 0.0) + (row.get("short_notional") or 0.0)
    return None if gross <= 0 else float(row["net_notional"]) / gross


def daily_decision_snapshots(rows: Iterable[dict]) -> dict[str, dict]:
    """date -> the first snapshot row in [00:00, 01:00) UTC of that date."""
    out: dict[str, dict] = {}
    for row in sorted(rows, key=lambda r: r["snapshot_at"]):
        at = datetime.fromisoformat(row["snapshot_at"]).astimezone(timezone.utc)
        if at.hour == 0:
            out.setdefault(at.date().isoformat(), row)
    return out


def build_trades(
    positioning: dict[str, list[dict]],
    bars: dict[str, list[dict]],
    *,
    freeze_at: datetime,
) -> list[PanelTrade]:
    """positioning: coin -> cohort rows; bars: symbol -> 1h bars (ts ISO, close)."""
    cost = base_round_trip_cost_bps()
    trades: list[PanelTrade] = []
    for coin, symbol in COINS.items():
        daily = daily_decision_snapshots(positioning.get(coin, []))
        closes = {b["ts"]: float(b["close"]) for b in bars.get(symbol, [])}
        for day, row in sorted(daily.items()):
            at = datetime.fromisoformat(row["snapshot_at"]).astimezone(timezone.utc)
            if at < freeze_at:
                continue
            prev = daily.get((at.date() - timedelta(days=1)).isoformat())
            now_ratio, prev_ratio = net_ratio(row), (net_ratio(prev) if prev else None)
            if now_ratio is None or prev_ratio is None or now_ratio == prev_ratio:
                continue
            direction = 1 if now_ratio > prev_ratio else -1
            entry_ts = at.replace(minute=0, second=0, microsecond=0)
            if entry_ts < at:
                entry_ts += timedelta(hours=1)
            p_in = closes.get(entry_ts.isoformat())
            p_out = closes.get((entry_ts + timedelta(hours=HORIZON_BARS)).isoformat())
            if p_in is None or p_out is None:
                continue
            gross = direction * (p_out / p_in - 1.0) * 1e4
            trades.append(PanelTrade(symbol=symbol, timestamp=int(at.timestamp()), direction=direction,
                                     regime="all", gross_bps=gross, net_bps=gross - cost, mae_bps=None))
    return trades


def evaluate(trades: Sequence[PanelTrade]) -> dict[str, Any]:
    n = len(trades)
    base = {"unit_id": UNIT_ID, "n_trades": n, "min_decisions": MIN_DECISIONS,
            "cost_bps": base_round_trip_cost_bps()}
    if n < MIN_DECISIONS:
        return {**base, "verdict": "EVIDENCE MISSING",
                "reason": f"{n} of {MIN_DECISIONS} pooled decisions"}
    low, mean, high = time_block_bootstrap_mean_ci(trades, block_size=BLOCK_SIZE, seed=SEED, n_boot=N_BOOT)
    passed = n >= MIN_TRADES and mean is not None and mean > 0 and low is not None and low >= MIN_CI_LOW_BPS
    return {**base, "verdict": "PASS" if passed else "FAIL", "net_edge_bps": mean, "ci_low_bps": low,
            "ci_high_bps": high, "gross_mean_bps": sum(t.gross_bps for t in trades) / n,
            "n_long": sum(1 for t in trades if t.direction > 0), "n_short": sum(1 for t in trades if t.direction < 0)}
