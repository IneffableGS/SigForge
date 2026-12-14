"""Generic multi-timeframe event-driven intraday backtest engine.

Engineered as a reusable execution-research simulator supporting:
- Multi-timeframe causal alignment (daily/hourly context mapped onto 1m/5m execution bars)
- Configurable instrument specs (crypto perpetuals & futures such as NQ with tick_size/point_value/sessions)
- Account & per-trade risk sizing, daily max loss / profit target / max trades limits
- Trigger orders (``trade`` intrabar vs ``close`` bar-close) with live cancel/re-anchor & expiry
- Two-stage take profit (TP1 + TP2) with automatic stop-to-breakeven (+ transaction costs)
- Strategy hook interface (``IntradayStrategy``) decoupling generic engine mechanics from strategy logic
"""
from __future__ import annotations

import csv
import math
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr as _cagr,
    sortino as _sortino,
)
from sigforge.indicators.series import (
    DAY_MS,
    MINUTE_MS,
    OHLCVSeries,
    infer_session_tags,
    is_in_opening_blackout,
)
from sigforge.layer1_data.sources.vision_minute_klines import STORE as MINUTE_STORE

STAT_KIND_EXPLORATORY = "EXPLORATORY"


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str = "GENERIC"
    tick_size: float = 0.25
    point_value: float = 1.0
    qty_step: float = 0.0
    min_qty: float = 0.0
    commission_per_unit: float = 0.0
    commission_bps: float = 0.0
    slippage_ticks: float = 0.0
    slippage_bps: float = 0.0
    funding_bps_per_8h: float = 0.0
    session_open_utc_minutes: int | None = None
    session_close_utc_minutes: int | None = None
    opening_avoidance_minutes: int = 0

    def __post_init__(self) -> None:
        if self.tick_size <= 0:
            raise ValueError(f"tick_size must be positive, got {self.tick_size}")
        if self.point_value <= 0:
            raise ValueError(f"point_value must be positive, got {self.point_value}")
        if self.qty_step < 0 or self.min_qty < 0:
            raise ValueError("qty_step and min_qty must be non-negative")
        if (
            self.commission_per_unit < 0
            or self.commission_bps < 0
            or self.slippage_ticks < 0
            or self.slippage_bps < 0
            or self.funding_bps_per_8h < 0
        ):
            raise ValueError("commissions, slippage, and funding rate must be non-negative")


@dataclass(frozen=True)
class AccountRiskConfig:
    initial_equity: float = 100_000.0
    risk_per_trade: float = 500.0
    risk_is_fraction: bool = False
    max_daily_loss: float = 1_500.0
    daily_profit_target: float | None = None
    max_trades_per_day: int = 5
    max_total_position: float = 10.0
    max_leverage: float | None = None
    slippage_limit_ticks: float | None = None

    def __post_init__(self) -> None:
        if self.initial_equity <= 0:
            raise ValueError("initial_equity must be positive")
        if self.risk_per_trade <= 0:
            raise ValueError("risk_per_trade must be positive")
        if self.max_daily_loss <= 0:
            raise ValueError("max_daily_loss must be positive")
        if self.max_trades_per_day < 1:
            raise ValueError("max_trades_per_day must be >= 1")
        if self.max_total_position <= 0:
            raise ValueError("max_total_position must be positive")
        if self.max_leverage is not None and self.max_leverage <= 0:
            raise ValueError("max_leverage must be positive")


@dataclass
class PendingOrder:
    order_id: str
    side: str  # "long" | "short"
    trigger_price: float
    stop_loss: float
    order_type: str = "trigger"  # "trigger" | "market"
    trigger_mode: str = "trade"  # "trade" | "close"
    tp1_price: float | None = None
    tp2_price: float | None = None
    tp1_ratio: float = 0.5
    move_to_breakeven_on_tp1: bool = True
    size_multiplier: float = 1.0
    fixed_qty: float | None = None
    expires_at_bar: int | None = None
    submitted_bar: int = -1
    tag: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.side not in ("long", "short"):
            raise ValueError(f"invalid side {self.side!r}")
        if self.order_type not in ("trigger", "market"):
            raise ValueError(f"invalid order_type {self.order_type!r}")
        if self.trigger_mode not in ("trade", "close"):
            raise ValueError(f"invalid trigger_mode {self.trigger_mode!r}")
        if not (0.0 <= self.tp1_ratio <= 1.0):
            raise ValueError(f"tp1_ratio must be in [0, 1], got {self.tp1_ratio}")


@dataclass
class OpenPosition:
    order_id: str
    side: str
    entry_bar: int
    entry_ts: int
    entry_price: float
    initial_qty: float
    remaining_qty: float
    stop_loss: float
    initial_stop: float
    tp1_price: float | None
    tp2_price: float | None
    tp1_ratio: float
    move_to_breakeven_on_tp1: bool
    breakeven_price: float
    risk_amount_1r: float
    entry_commission: float
    entry_slippage_cost: float
    tp1_filled: bool = False
    breakeven_armed: bool = False
    realized_gross_pnl: float = 0.0
    exit_commission: float = 0.0
    exit_slippage_cost: float = 0.0
    funding_paid: float = 0.0
    partial_fills: list[dict[str, Any]] = field(default_factory=list)
    tag: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class IntradayTrade:
    trade_id: int
    order_id: str
    side: str
    entry_ts: int
    exit_ts: int
    entry_bar: int
    exit_bar: int
    entry_price: float
    exit_price: float
    qty: float
    initial_stop: float
    tp1_price: float | None
    tp2_price: float | None
    tp1_filled: bool
    exit_reason: str
    gross_pnl: float
    commission_paid: float
    slippage_paid: float
    net_pnl: float
    r_multiple: float
    bars_held: int
    tag: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    funding_paid: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "trade_id": self.trade_id,
            "order_id": self.order_id,
            "side": self.side,
            "entry_ts": self.entry_ts,
            "exit_ts": self.exit_ts,
            "entry_bar": self.entry_bar,
            "exit_bar": self.exit_bar,
            "entry_price": round(self.entry_price, 6),
            "exit_price": round(self.exit_price, 6),
            "qty": round(self.qty, 6),
            "initial_stop": round(self.initial_stop, 6),
            "tp1_price": round(self.tp1_price, 6) if self.tp1_price is not None else None,
            "tp2_price": round(self.tp2_price, 6) if self.tp2_price is not None else None,
            "tp1_filled": self.tp1_filled,
            "exit_reason": self.exit_reason,
            "gross_pnl": round(self.gross_pnl, 4),
            "commission_paid": round(self.commission_paid, 4),
            "slippage_paid": round(self.slippage_paid, 4),
            "funding_paid": round(self.funding_paid, 4),
            "net_pnl": round(self.net_pnl, 4),
            "r_multiple": round(self.r_multiple, 4),
            "bars_held": self.bars_held,
            "tag": self.tag,
            "metadata": dict(self.metadata),
        }


@dataclass
class EngineStepOrders:
    cancel_order_ids: list[str] = field(default_factory=list)
    submit_orders: list[PendingOrder] = field(default_factory=list)
    close_position_reason: str | None = None
    updated_stop_loss: float | None = None


@dataclass(frozen=True)
class DailyRiskState:
    utc_day: int
    realized_pnl: float
    trades_opened: int
    halted_reason: str | None


@dataclass(frozen=True)
class StrategyContext:
    bar_index: int
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    session: str
    in_opening_blackout: bool
    daily: DailyRiskState
    equity: float
    open_position: OpenPosition | None
    pending_orders: tuple[PendingOrder, ...]
    instrument: InstrumentSpec
    series: OHLCVSeries


class IntradayStrategy(ABC):
    """Generic causal bar-by-bar intraday strategy contract."""

    strategy_id: str = "custom"

    def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:  # pragma: no cover - optional hook
        """Precompute causal multi-timeframe series/indicators before stepping through bars."""

    @abstractmethod
    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        """Inspect bar ``ctx.bar_index`` and return orders/cancellations active from bar ``i + 1``."""


@dataclass(frozen=True)
class BacktestReport:
    strategy_id: str
    symbol: str
    timeframe_minutes: int
    bars: int
    start_ts: int | None
    end_ts: int | None
    summary: dict[str, Any]
    trades: tuple[IntradayTrade, ...]
    daily_pnl: tuple[dict[str, Any], ...]
    equity_curve: tuple[dict[str, Any], ...]
    diagnostics: dict[str, Any]


def round_to_tick(price: float, tick_size: float) -> float:
    return round(round(price / tick_size) * tick_size, 10)


def _quantize_qty(raw_qty: float, *, qty_step: float, min_qty: float, max_qty: float) -> float:
    capped = min(raw_qty, max_qty)
    if capped <= 0:
        return 0.0
    if qty_step > 0:
        capped = math.floor((capped + 1e-12) / qty_step) * qty_step
    if capped < min_qty:
        return 0.0
    return round(capped, 8)


def _round_trip_fee_per_unit(price: float, instrument: InstrumentSpec) -> float:
    return 2.0 * instrument.commission_per_unit + 2.0 * abs(price) * (instrument.commission_bps / 10_000.0)


def _one_side_fee(price: float, qty: float, instrument: InstrumentSpec) -> float:
    return qty * instrument.commission_per_unit + qty * abs(price) * (instrument.commission_bps / 10_000.0)


def _one_side_slippage_price(price: float, instrument: InstrumentSpec) -> float:
    return instrument.slippage_ticks * instrument.tick_size + abs(price) * (instrument.slippage_bps / 10_000.0)


def compute_risk_position_size(
    *,
    entry_price: float,
    stop_loss: float,
    equity: float,
    instrument: InstrumentSpec,
    risk_config: AccountRiskConfig,
    size_multiplier: float = 1.0,
    fixed_qty: float | None = None,
) -> float:
    """Risk-based position sizing per §11:
    ``risk_budget / (stop_distance * point_value + commission + est_slippage) * size_multiplier``.
    """
    effective_max_qty = risk_config.max_total_position
    if risk_config.max_leverage is not None and entry_price > 0:
        lev_cap = (equity * risk_config.max_leverage) / (abs(entry_price) * instrument.point_value)
        effective_max_qty = min(effective_max_qty, lev_cap)
    if fixed_qty is not None:
        return _quantize_qty(
            float(fixed_qty),
            qty_step=instrument.qty_step,
            min_qty=instrument.min_qty,
            max_qty=effective_max_qty,
        )
    stop_dist = abs(float(entry_price) - float(stop_loss))
    if stop_dist <= 0 or size_multiplier <= 0:
        return 0.0
    budget = equity * risk_config.risk_per_trade if risk_config.risk_is_fraction else risk_config.risk_per_trade
    est_slippage = 2.0 * _one_side_slippage_price(entry_price, instrument) * instrument.point_value
    est_comm = _round_trip_fee_per_unit(entry_price, instrument)
    denom = stop_dist * instrument.point_value + est_comm + est_slippage
    if denom <= 0:
        return 0.0
    raw = (budget * float(size_multiplier)) / denom
    return _quantize_qty(
        raw,
        qty_step=instrument.qty_step,
        min_qty=instrument.min_qty,
        max_qty=effective_max_qty,
    )


def breakeven_price_with_costs(
    *,
    side: str,
    entry_price: float,
    instrument: InstrumentSpec,
) -> float:
    """Compute breakeven stop price adjusted for round-trip fees and entry/exit slippage."""
    rt_cost_per_unit = (
        _round_trip_fee_per_unit(entry_price, instrument)
        + 2.0 * _one_side_slippage_price(entry_price, instrument) * instrument.point_value
    )
    offset = rt_cost_per_unit / instrument.point_value
    if side == "long":
        return entry_price + offset
    return entry_price - offset


def minute_klines_db_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "research" / "studies" / MINUTE_STORE


def minute_klines_symbols(data_dir: Path | str) -> dict[str, dict[str, Any]]:
    """Inspect symbols and timestamp bounds currently available in ``minute_klines.db``.

    Uses an index skip-scan over ``PRIMARY KEY (symbol, ts)`` plus per-symbol B-tree edge lookups
    instead of a full-table ``GROUP BY`` scan so metadata lookups stay sub-10ms at 50M+ rows.
    """
    db_path = minute_klines_db_path(data_dir)
    if not db_path.exists():
        return {}
    out: dict[str, dict[str, Any]] = {}
    with closing(sqlite3.connect(db_path, timeout=5.0)) as con, con:
        try:
            con.execute("PRAGMA query_only = ON")
        except sqlite3.OperationalError:
            pass
        sym_rows = con.execute(
            """
            WITH RECURSIVE syms(s) AS (
                SELECT MIN(symbol) FROM klines_1m
                UNION ALL
                SELECT (SELECT MIN(symbol) FROM klines_1m WHERE symbol > s)
                FROM syms WHERE s IS NOT NULL
            )
            SELECT s FROM syms WHERE s IS NOT NULL ORDER BY s
            """
        ).fetchall()
        file_counts: dict[str, int] = {}
        try:
            for fsym, fcnt in con.execute(
                "SELECT symbol, SUM(stored) FROM files GROUP BY symbol"
            ).fetchall():
                if fcnt:
                    file_counts[str(fsym)] = int(fcnt)
        except sqlite3.OperationalError:
            pass
        cols = {str(r[1]) for r in con.execute("PRAGMA table_info(klines_1m)").fetchall()}
        has_tbv_col = "taker_buy_volume" in cols
        for (sym,) in sym_rows:
            min_row = con.execute(
                "SELECT ts FROM klines_1m WHERE symbol = ? ORDER BY ts ASC LIMIT 1", (sym,)
            ).fetchone()
            max_row = con.execute(
                "SELECT ts FROM klines_1m WHERE symbol = ? ORDER BY ts DESC LIMIT 1", (sym,)
            ).fetchone()
            if not min_row or not max_row or min_row[0] is None or max_row[0] is None:
                continue
            min_ts, max_ts = int(min_row[0]), int(max_row[0])
            cnt = file_counts.get(str(sym))
            if cnt is None:
                cnt = int(con.execute("SELECT COUNT(*) FROM klines_1m WHERE symbol = ?", (sym,)).fetchone()[0])
            has_tbv = False
            if has_tbv_col:
                head_ok = con.execute(
                    "SELECT taker_buy_volume IS NOT NULL FROM klines_1m WHERE symbol = ? ORDER BY ts ASC LIMIT 1",
                    (sym,),
                ).fetchone()
                tail_ok = con.execute(
                    "SELECT taker_buy_volume IS NOT NULL FROM klines_1m WHERE symbol = ? ORDER BY ts DESC LIMIT 1",
                    (sym,),
                ).fetchone()
                has_tbv = bool(head_ok and head_ok[0] and tail_ok and tail_ok[0])
            out[str(sym)] = {
                "symbol": str(sym),
                "bars": cnt,
                "start_ts": min_ts,
                "end_ts": max_ts,
                "start": datetime.fromtimestamp(min_ts / 1000, tz=timezone.utc).date().isoformat(),
                "end": datetime.fromtimestamp(max_ts / 1000, tz=timezone.utc).date().isoformat(),
                "has_taker_buy_volume": has_tbv,
            }
    return out


def load_minute_klines_db(
    data_dir: Path | str,
    symbol: str,
    *,
    start_ts: int | None = None,
    end_ts: int | None = None,
) -> OHLCVSeries:
    """Load 1-minute bars from ``<data_dir>/research/studies/minute_klines.db``."""
    db_path = minute_klines_db_path(data_dir)
    if not db_path.exists():
        raise FileNotFoundError(f"minute_klines.db not found at {db_path}")
    clauses = ["symbol = ?"]
    params: list[Any] = [symbol]
    if start_ts is not None:
        clauses.append("ts >= ?")
        params.append(int(start_ts))
    if end_ts is not None:
        clauses.append("ts <= ?")
        params.append(int(end_ts))
    with closing(sqlite3.connect(db_path)) as con, con:
        cols = {str(r[1]) for r in con.execute("PRAGMA table_info(klines_1m)").fetchall()}
        has_tbv_col = "taker_buy_volume" in cols
        sel_cols = (
            "ts, open, high, low, close, volume, quote_volume, taker_buy_volume"
            if has_tbv_col
            else "ts, open, high, low, close, volume, quote_volume"
        )
        sql = f"SELECT {sel_cols} FROM klines_1m WHERE {' AND '.join(clauses)} ORDER BY ts ASC"
        rows = con.execute(sql, params).fetchall()
    if not rows:
        raise ValueError(f"no 1m bars found for symbol={symbol!r} in {db_path}")
    arr = np.asarray(rows, dtype=np.float64)
    tbv = None
    if has_tbv_col and any(r[7] is not None for r in rows):
        tbv = arr[:, 7]
    return OHLCVSeries(
        ts=arr[:, 0].astype(np.int64),
        open=arr[:, 1],
        high=arr[:, 2],
        low=arr[:, 3],
        close=arr[:, 4],
        volume=arr[:, 5],
        timeframe_minutes=1,
        quote_volume=arr[:, 6],
        taker_buy_volume=tbv,
    )


def _parse_timestamp_ms(raw: str) -> int:
    text = raw.strip()
    if text.lstrip("-").isdigit():
        val = int(text)
        if val >= 10**14:
            return val // 1000
        if val < 10**11:
            return val * 1000
        return val
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def load_ohlcv_csv(path: Path | str, *, timeframe_minutes: int = 1) -> OHLCVSeries:
    """Load generic OHLCV CSV file (Unix ms/s or ISO timestamps, plus optional session/spread)."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"OHLCV CSV not found: {file_path}")
    rows: list[dict[str, Any]] = []
    with file_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"empty CSV file: {file_path}")
        lowered = {name.lower().strip(): name for name in reader.fieldnames}
        ts_col = next((lowered[k] for k in ("ts", "timestamp", "time", "datetime", "date") if k in lowered), None)
        if ts_col is None:
            raise ValueError("CSV must contain a timestamp column (ts/timestamp/time/datetime/date)")
        for col in ("open", "high", "low", "close"):
            if col not in lowered:
                raise ValueError(f"CSV missing required column {col!r}")
        vol_col = lowered.get("volume")
        qv_col = lowered.get("quote_volume")
        tbv_col = lowered.get("taker_buy_volume")
        sess_col = lowered.get("session")
        spr_col = lowered.get("spread")
        for rec in reader:
            row: dict[str, Any] = {
                "ts": _parse_timestamp_ms(rec[ts_col]),
                "open": float(rec[lowered["open"]]),
                "high": float(rec[lowered["high"]]),
                "low": float(rec[lowered["low"]]),
                "close": float(rec[lowered["close"]]),
                "volume": float(rec[vol_col]) if vol_col and rec.get(vol_col) not in (None, "") else 0.0,
            }
            if qv_col and rec.get(qv_col) not in (None, ""):
                row["quote_volume"] = float(rec[qv_col])
            if tbv_col and rec.get(tbv_col) not in (None, ""):
                row["taker_buy_volume"] = float(rec[tbv_col])
            if sess_col and rec.get(sess_col) not in (None, ""):
                row["session"] = str(rec[sess_col]).strip()
            if spr_col and rec.get(spr_col) not in (None, ""):
                row["spread"] = float(rec[spr_col])
            rows.append(row)
    return OHLCVSeries.from_rows(rows, timeframe_minutes=timeframe_minutes)


def _apply_slippage(price: float, direction: str, is_entry: bool, instrument: InstrumentSpec) -> float:
    slip = _one_side_slippage_price(price, instrument)
    if (direction == "long" and is_entry) or (direction == "short" and not is_entry):
        return price + slip
    return price - slip


def _close_slice_pnl(side: str, entry_price: float, exit_price: float, qty: float, point_value: float) -> float:
    if side == "long":
        return (exit_price - entry_price) * qty * point_value
    return (entry_price - exit_price) * qty * point_value


def _summarize_backtest(
    *,
    trades: Sequence[IntradayTrade],
    equity_points: Sequence[dict[str, Any]],
    daily_rows: Sequence[dict[str, Any]],
    initial_equity: float,
    ending_equity: float,
    blocked_counts: Mapping[str, int],
    annualization_days: float = 365.0,
) -> dict[str, Any]:
    n_trades = len(trades)
    if equity_points:
        eq_arr = np.array([p["equity"] for p in equity_points], dtype=np.float64)
        peaks = np.maximum.accumulate(np.r_[initial_equity, eq_arr])
        drawdowns = (peaks[1:] - eq_arr) / np.where(peaks[1:] > 0, peaks[1:], 1.0)
        max_dd_pct = float(np.max(drawdowns)) * 100.0
        max_dd_abs = float(np.max(peaks[1:] - eq_arr))
    else:
        max_dd_pct = 0.0
        max_dd_abs = 0.0

    net_pnls = np.array([t.net_pnl for t in trades], dtype=np.float64) if n_trades else np.array([], dtype=np.float64)
    r_mults = np.array([t.r_multiple for t in trades], dtype=np.float64) if n_trades else np.array([], dtype=np.float64)
    wins = net_pnls[net_pnls > 0]
    losses = net_pnls[net_pnls < 0]
    gross_profit = float(np.sum(wins)) if len(wins) else 0.0
    gross_loss = float(np.abs(np.sum(losses))) if len(losses) else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (None if gross_profit == 0 else float("inf"))

    daily_rets: list[float] = []
    running_eq = float(initial_equity)
    for d in daily_rows:
        pnl = float(d["net_pnl"])
        if running_eq > 0:
            daily_rets.append(pnl / running_eq)
        running_eq += pnl
    daily_ret = np.array(daily_rets, dtype=np.float64)
    sharpe = None
    if len(daily_ret) >= 2:
        sd = float(np.std(daily_ret, ddof=1))
        if sd > 0:
            sharpe = round(float(np.mean(daily_ret)) / sd * math.sqrt(annualization_days), 4)
    daily_sortino = _sortino(daily_rets, periods_per_year=annualization_days)
    cagr_val = _cagr(daily_rets, periods_per_year=annualization_days)
    metrics_semantics = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="trading_days_252" if annualization_days == 252.0 else "calendar_365",
        periods_per_year=float(annualization_days),
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="equity_curve",
        notes=(
            "daily returns use start-of-day running equity; "
            "365d for 24/7 crypto, 252d when session_open_utc_minutes is set"
        ),
    )

    exit_breakdown: dict[str, int] = {}
    for t in trades:
        exit_breakdown[t.exit_reason] = exit_breakdown.get(t.exit_reason, 0) + 1

    return {
        "stat_kind": STAT_KIND_EXPLORATORY,
        "initial_equity": round(initial_equity, 2),
        "ending_equity": round(ending_equity, 2),
        "total_net_pnl": round(ending_equity - initial_equity, 4),
        "total_return_pct": round((ending_equity - initial_equity) / initial_equity * 100.0, 4),
        "trades": n_trades,
        "winning_trades": int(np.sum(net_pnls > 0)) if n_trades else 0,
        "losing_trades": int(np.sum(net_pnls < 0)) if n_trades else 0,
        "win_rate": round(float(np.mean(net_pnls > 0)), 4) if n_trades else 0.0,
        "profit_factor": round(profit_factor, 4) if profit_factor is not None and math.isfinite(profit_factor) else None,
        "mean_r": round(float(np.mean(r_mults)), 4) if n_trades else 0.0,
        "expectancy_pnl": round(float(np.mean(net_pnls)), 4) if n_trades else 0.0,
        "avg_bars_held": round(float(np.mean([t.bars_held for t in trades])), 2) if n_trades else 0.0,
        "max_drawdown_pct": round(max_dd_pct, 4),
        "max_drawdown_abs": round(max_dd_abs, 4),
        "daily_sharpe": sharpe,
        "daily_sortino": round(daily_sortino, 4) if daily_sortino is not None else None,
        "cagr": round(cagr_val, 6) if cagr_val is not None else None,
        "annualization_days": float(annualization_days),
        "metrics_semantics": metrics_semantics.to_dict(),
        "trading_days": len(daily_rows),
        "total_commission": round(float(sum(t.commission_paid for t in trades)), 4),
        "total_slippage": round(float(sum(t.slippage_paid for t in trades)), 4),
        "total_funding": round(float(sum(t.funding_paid for t in trades)), 4),
        "exit_reasons": exit_breakdown,
        "blocked_counts": dict(blocked_counts),
    }


def _check_daily_halt(
    *,
    daily_pnl: float,
    daily_trades: int,
    risk_config: AccountRiskConfig,
) -> str | None:
    if daily_pnl <= -abs(risk_config.max_daily_loss):
        return "max_daily_loss"
    if risk_config.daily_profit_target is not None and daily_pnl >= abs(risk_config.daily_profit_target):
        return "daily_profit_target"
    if daily_trades >= risk_config.max_trades_per_day:
        return "max_trades_per_day"
    return None


def _try_trigger_fill(
    order: PendingOrder,
    *,
    bar_open: float,
    bar_high: float,
    bar_low: float,
    bar_close: float,
    instrument: InstrumentSpec,
) -> float | None:
    """Return raw fill price (pre-slippage) if ``order`` triggers on this bar, else ``None``."""
    if order.order_type == "market":
        return bar_open
    if order.side == "short":
        if order.trigger_mode == "close":
            return bar_close if bar_close <= order.trigger_price else None
        if bar_open <= order.trigger_price:
            return bar_open
        if bar_low <= order.trigger_price:
            return order.trigger_price
        return None
    if order.trigger_mode == "close":
        return bar_close if bar_close >= order.trigger_price else None
    if bar_open >= order.trigger_price:
        return bar_open
    if bar_high >= order.trigger_price:
        return order.trigger_price
    return None


def _manage_position_on_bar(
    pos: OpenPosition,
    *,
    bar_idx: int,
    ts: int,
    bar_open: float,
    bar_high: float,
    bar_low: float,
    instrument: InstrumentSpec,
    trade_counter: int,
) -> tuple[OpenPosition | None, IntradayTrade | None]:
    """Check gap-open, stop loss, TP1 partial exit, and TP2 exit conservatively."""
    pv = instrument.point_value

    def finalize_trade(raw_exit: float, reason: str, qty_close: float, tp1_was_hit: bool) -> IntradayTrade:
        exit_px = _apply_slippage(raw_exit, pos.side, is_entry=False, instrument=instrument)
        slip_exit = abs(exit_px - raw_exit) * qty_close * pv
        comm_exit = _one_side_fee(exit_px, qty_close, instrument)
        gross_tail = _close_slice_pnl(pos.side, pos.entry_price, exit_px, qty_close, pv)
        total_gross = pos.realized_gross_pnl + gross_tail
        total_comm = pos.entry_commission + pos.exit_commission + comm_exit
        total_slip = pos.entry_slippage_cost + pos.exit_slippage_cost + slip_exit
        net = total_gross - total_comm - pos.funding_paid
        r_mult = (net / pos.risk_amount_1r) if pos.risk_amount_1r > 0 else 0.0
        final_leg = {
            "kind": "FINAL_EXIT",
            "reason": reason,
            "bar_index": bar_idx,
            "ts": ts,
            "accounting_utc_day": ts // DAY_MS,
            "qty": qty_close,
            "remaining_qty": 0.0,
            "raw_price": raw_exit,
            "price": exit_px,
            "commission": comm_exit,
            "slippage": slip_exit,
            "gross_pnl": gross_tail,
            "net_pnl": gross_tail - comm_exit,
        }
        return IntradayTrade(
            trade_id=trade_counter,
            order_id=pos.order_id,
            side=pos.side,
            entry_ts=pos.entry_ts,
            exit_ts=ts,
            entry_bar=pos.entry_bar,
            exit_bar=bar_idx,
            entry_price=pos.entry_price,
            exit_price=exit_px,
            qty=pos.initial_qty,
            initial_stop=pos.initial_stop,
            tp1_price=pos.tp1_price,
            tp2_price=pos.tp2_price,
            tp1_filled=tp1_was_hit,
            exit_reason=reason,
            gross_pnl=total_gross,
            commission_paid=total_comm,
            slippage_paid=total_slip,
            net_pnl=net,
            r_multiple=r_mult,
            bars_held=max(1, bar_idx - pos.entry_bar),
            tag=pos.tag,
            metadata=_position_accounting_metadata(
                pos,
                final_leg=final_leg,
                timing={
                    "fill_bar": bar_idx,
                    "fill_ts": ts,
                    "accounting_utc_day": ts // DAY_MS,
                    "trigger_time_status": "NOT_RECONSTRUCTED_FROM_OHLC",
                },
            ),
            funding_paid=pos.funding_paid,
        )

    # 1. Conservative stop-loss check first (gap through stop or intrabar stop hit).
    if pos.side == "short":
        stop_hit = bar_open >= pos.stop_loss or bar_high >= pos.stop_loss
        stop_fill_raw = bar_open if bar_open >= pos.stop_loss else pos.stop_loss
    else:
        stop_hit = bar_open <= pos.stop_loss or bar_low <= pos.stop_loss
        stop_fill_raw = bar_open if bar_open <= pos.stop_loss else pos.stop_loss

    if stop_hit:
        reason = "breakeven_stop" if pos.breakeven_armed else "stop_loss"
        return None, finalize_trade(stop_fill_raw, reason, pos.remaining_qty, pos.tp1_filled)

    # 2. Check TP1 partial exit (only if not yet filled and tp1_ratio > 0).
    if not pos.tp1_filled and pos.tp1_price is not None and pos.tp1_ratio > 0:
        tp1_hit = (bar_low <= pos.tp1_price) if pos.side == "short" else (bar_high >= pos.tp1_price)
        if tp1_hit:
            tp1_raw = (
                min(bar_open, pos.tp1_price)
                if pos.side == "short" and bar_open <= pos.tp1_price
                else max(bar_open, pos.tp1_price)
                if pos.side == "long" and bar_open >= pos.tp1_price
                else pos.tp1_price
            )
            close_qty = _quantize_qty(
                pos.initial_qty * pos.tp1_ratio,
                qty_step=instrument.qty_step,
                min_qty=0.0,
                max_qty=pos.remaining_qty,
            )
            if close_qty <= 0 or close_qty >= pos.remaining_qty - 1e-9 or pos.tp2_price is None:
                # Full close at TP1 if ratio >= 1 or residual too small or no TP2 set.
                return None, finalize_trade(tp1_raw, "tp1", pos.remaining_qty, True)

            tp1_fill_px = _apply_slippage(tp1_raw, pos.side, is_entry=False, instrument=instrument)
            gross_slice = _close_slice_pnl(pos.side, pos.entry_price, tp1_fill_px, close_qty, pv)
            comm_slice = _one_side_fee(tp1_fill_px, close_qty, instrument)
            slip_slice = abs(tp1_fill_px - tp1_raw) * close_qty * pv
            pos.realized_gross_pnl += gross_slice
            pos.exit_commission += comm_slice
            pos.exit_slippage_cost += slip_slice
            pos.remaining_qty = round(pos.remaining_qty - close_qty, 8)
            pos.tp1_filled = True
            pos.partial_fills.append(
                {
                    "kind": "PARTIAL_CLOSE",
                    "reason": "tp1",
                    "bar_index": bar_idx,
                    "ts": ts,
                    "accounting_utc_day": ts // DAY_MS,
                    "time_basis": "BAR_OPEN_TIME_PROXY",
                    "trigger_time_status": "NOT_RECONSTRUCTED_FROM_OHLC",
                    "qty": close_qty,
                    "raw_price": tp1_raw,
                    "price": tp1_fill_px,
                    "gross_pnl": gross_slice,
                    "exit_commission": comm_slice,
                    "exit_slippage": slip_slice,
                    "net_pnl": gross_slice - comm_slice,
                    "remaining_qty": pos.remaining_qty,
                    "economic_status": "REALIZED_ON_OPEN_POSITION",
                }
            )
            if pos.move_to_breakeven_on_tp1:
                pos.stop_loss = pos.breakeven_price
                pos.breakeven_armed = True

    # 3. Check TP2 final target.
    if pos.tp2_price is not None and pos.remaining_qty > 0:
        tp2_hit = (bar_low <= pos.tp2_price) if pos.side == "short" else (bar_high >= pos.tp2_price)
        if tp2_hit:
            tp2_raw = (
                min(bar_open, pos.tp2_price)
                if pos.side == "short" and bar_open <= pos.tp2_price
                else max(bar_open, pos.tp2_price)
                if pos.side == "long" and bar_open >= pos.tp2_price
                else pos.tp2_price
            )
            return None, finalize_trade(tp2_raw, "tp2", pos.remaining_qty, pos.tp1_filled)

    return pos, None


def _position_accounting_metadata(
    pos: OpenPosition,
    *,
    final_leg: dict[str, Any] | None = None,
    timing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = dict(pos.metadata)
    meta["entry_commission"] = pos.entry_commission
    meta["entry_slippage_cost"] = pos.entry_slippage_cost
    partials = [dict(row) for row in pos.partial_fills]
    meta["partial_fills"] = partials
    if final_leg is not None:
        entry_leg = {
            "kind": "ENTRY",
            "reason": "entry",
            "bar_index": pos.entry_bar,
            "ts": pos.entry_ts,
            "accounting_utc_day": pos.entry_ts // DAY_MS,
            "qty": pos.initial_qty,
            "remaining_qty": pos.initial_qty,
            "price": pos.entry_price,
            "commission": pos.entry_commission,
            "slippage": pos.entry_slippage_cost,
            "gross_pnl": 0.0,
            "net_pnl": -pos.entry_commission,
        }
        meta["fill_legs"] = [entry_leg, *partials, dict(final_leg)]
    if timing is not None:
        meta["execution_timing"] = dict(timing)
    return meta


def _stamp_phase2_trade(trade: IntradayTrade, *, protective: bool) -> None:
    trade.metadata["time_basis"] = "BAR_OPEN_TIME_PROXY"
    trade.metadata["holding_start_ts"] = trade.entry_ts
    trade.metadata["holding_end_ts"] = trade.exit_ts
    if protective:
        trade.metadata["trigger_time_status"] = "NOT_RECONSTRUCTED_FROM_OHLC"
        trade.metadata["stop_tp_priority"] = "SIMULATION_CONVENTION"
    else:
        trade.metadata["trigger_time_status"] = "NOT_APPLICABLE"


def _phase2_exit_trade(
    pos: OpenPosition,
    *,
    bar_idx: int,
    ts: int,
    raw_exit: float,
    reason: str,
    instrument: InstrumentSpec,
    trade_id: int,
) -> IntradayTrade:
    exit_px = _apply_slippage(raw_exit, pos.side, is_entry=False, instrument=instrument)
    qty = pos.remaining_qty
    pv = instrument.point_value
    slip_exit = abs(exit_px - raw_exit) * qty * pv
    comm_exit = _one_side_fee(exit_px, qty, instrument)
    gross = pos.realized_gross_pnl + _close_slice_pnl(pos.side, pos.entry_price, exit_px, qty, pv)
    total_comm = pos.entry_commission + pos.exit_commission + comm_exit
    total_slip = pos.entry_slippage_cost + pos.exit_slippage_cost + slip_exit
    net = gross - total_comm - pos.funding_paid
    trade = IntradayTrade(
        trade_id=trade_id,
        order_id=pos.order_id,
        side=pos.side,
        entry_ts=pos.entry_ts,
        exit_ts=ts,
        entry_bar=pos.entry_bar,
        exit_bar=bar_idx,
        entry_price=pos.entry_price,
        exit_price=exit_px,
        qty=pos.initial_qty,
        initial_stop=pos.initial_stop,
        tp1_price=pos.tp1_price,
        tp2_price=pos.tp2_price,
        tp1_filled=pos.tp1_filled,
        exit_reason=reason,
        gross_pnl=gross,
        commission_paid=total_comm,
        slippage_paid=total_slip,
        net_pnl=net,
        r_multiple=(net / pos.risk_amount_1r) if pos.risk_amount_1r > 0 else 0.0,
        bars_held=max(1, bar_idx - pos.entry_bar),
        tag=pos.tag,
        metadata=_position_accounting_metadata(pos),
        funding_paid=pos.funding_paid,
    )
    _stamp_phase2_trade(trade, protective=False)
    return trade


def _run_phase2_single_contract(
    series: OHLCVSeries,
    strategy: IntradayStrategy,
    *,
    instrument: InstrumentSpec | None,
    risk_config: AccountRiskConfig | None,
    equity_sample_stride: int,
    research_clock: str,
) -> BacktestReport:
    """Open fills, then stop/take-profit, then the bar-close decision.

    A market fill at this bar's open is an effective position for this bar's
    stop and take-profit check. Stop-before-target remains a simulation rule.
    Bar-open timestamps are ``BAR_OPEN_TIME_PROXY``, not exchange match times.
    """
    if research_clock != "phase2_single_contract":
        raise ValueError(f"unknown research_clock {research_clock!r}")
    from sigforge.layer7_evolution.research.generic_intraday_strategy import GenericDeclarativeStrategy

    if type(strategy) is not GenericDeclarativeStrategy:
        raise ValueError("phase2_single_contract admits GenericDeclarativeStrategy only")
    if str(strategy.params.sequence_model_id or "").strip() or strategy._external_signals.get("ml_signal"):
        raise ValueError("phase2_single_contract rejects sequence_model_id and ml_signal")
    if strategy.params.entry_order_mode != "market":
        raise ValueError("phase2_single_contract accepts market signal orders only")
    inst = instrument or InstrumentSpec()
    if inst.funding_bps_per_8h > 0:
        raise ValueError("phase2 funding_bps_per_8h > 0 is NOT_MODELED")
    risk = risk_config or AccountRiskConfig()
    n = len(series)
    if n == 0:
        raise ValueError("OHLCVSeries must not be empty")
    for column in ("open", "high", "low", "close", "volume"):
        if not np.all(np.isfinite(getattr(series, column))):
            raise ValueError("NON_FINITE OHLCV value")
    had_clock = hasattr(strategy, "research_clock")
    previous_clock = getattr(strategy, "research_clock", None)
    try:
        strategy.research_clock = "phase2_single_contract"  # type: ignore[attr-defined]
    except Exception:
        had_clock = True
        previous_clock = getattr(strategy, "research_clock", None)

    def restore_clock() -> None:
        if had_clock:
            strategy.research_clock = previous_clock  # type: ignore[attr-defined]
        elif hasattr(strategy, "research_clock"):
            delattr(strategy, "research_clock")

    try:
        strategy.prepare(series, inst)
    except Exception:
        restore_clock()
        raise

    open_pos: OpenPosition | None = None
    pending: dict[str, PendingOrder] = {}
    pending_exit: dict[str, Any] | None = None
    trades: list[IntradayTrade] = []
    equity_points: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []
    events: list[str] = []
    blocked_counts: dict[str, int] = {
        "opening_blackout": 0,
        "spread_or_slippage_limit": 0,
        "daily_halt": 0,
        "position_open_conflict": 0,
        "size_zero": 0,
    }
    realized_total_net = 0.0
    curr_day = int(series.ts[0] // DAY_MS)
    daily_realized = 0.0
    daily_trades = 0
    trade_seq = 0
    pv = inst.point_value
    trace: list[dict[str, Any]] = []

    def flush_day(day_id: int) -> None:
        dt_str = datetime.fromtimestamp((day_id * DAY_MS) / 1000, tz=timezone.utc).date().isoformat()
        daily_rows.append({"date": dt_str, "utc_day": day_id, "net_pnl": round(daily_realized, 4), "trades": daily_trades})

    def book(trade: IntradayTrade) -> None:
        nonlocal trade_seq, realized_total_net, daily_realized, open_pos
        trade_seq += 1
        trades.append(trade)
        realized_total_net += trade.net_pnl
        daily_realized += trade.net_pnl
        open_pos = None

    for i in range(n):
        ts = int(series.ts[i])
        day_id = ts // DAY_MS
        if day_id != curr_day:
            flush_day(curr_day)
            curr_day = day_id
            daily_realized = 0.0
            daily_trades = 0
        o = float(series.open[i])
        h = float(series.high[i])
        lo = float(series.low[i])
        c = float(series.close[i])
        v = float(series.volume[i])
        sess = str(series.session[i]) if series.session is not None else "regular"
        in_blackout = is_in_opening_blackout(
            ts,
            session_open_utc_minutes=inst.session_open_utc_minutes,
            avoidance_minutes=inst.opening_avoidance_minutes,
        )
        halt_reason = _check_daily_halt(daily_pnl=daily_realized, daily_trades=daily_trades, risk_config=risk)
        spread_ok = True
        if series.spread is not None and np.isfinite(series.spread[i]):
            limit_ticks = risk.slippage_limit_ticks
            if limit_ticks is not None and (float(series.spread[i]) / inst.tick_size) > limit_ticks:
                spread_ok = False
        if inst.slippage_ticks > (risk.slippage_limit_ticks or float("inf")):
            spread_ok = False

        if pending_exit is not None and int(pending_exit["submitted_bar"]) < i:
            if open_pos is not None:
                events.append(f"bar:{i}:open_fill:exit")
                book(
                    _phase2_exit_trade(
                        open_pos,
                        bar_idx=i,
                        ts=ts,
                        raw_exit=o,
                        reason=str(pending_exit["reason"]),
                        instrument=inst,
                        trade_id=trade_seq + 1,
                    )
                )
            pending_exit = None

        expired_ids = [oid for oid, ord_ in pending.items() if ord_.expires_at_bar is not None and i > ord_.expires_at_bar]
        for oid in expired_ids:
            pending.pop(oid, None)
        if open_pos is None and pending:
            if halt_reason is not None:
                blocked_counts["daily_halt"] += 1
                pending.clear()
            elif in_blackout:
                blocked_counts["opening_blackout"] += 1
            elif not spread_ok:
                blocked_counts["spread_or_slippage_limit"] += 1
            else:
                for oid in list(pending.keys()):
                    ord_ = pending[oid]
                    if ord_.submitted_bar >= i:
                        continue
                    if ord_.order_type != "market":
                        restore_clock()
                        raise ValueError("phase2_single_contract accepts market signal orders only")
                    raw_fill = _try_trigger_fill(ord_, bar_open=o, bar_high=h, bar_low=lo, bar_close=c, instrument=inst)
                    if raw_fill is None:
                        continue
                    entry_px = _apply_slippage(raw_fill, ord_.side, is_entry=True, instrument=inst)
                    qty = compute_risk_position_size(
                        entry_price=entry_px,
                        stop_loss=ord_.stop_loss,
                        equity=risk.initial_equity + realized_total_net,
                        instrument=inst,
                        risk_config=risk,
                        size_multiplier=ord_.size_multiplier,
                        fixed_qty=ord_.fixed_qty,
                    )
                    pending.pop(oid, None)
                    if qty <= 0:
                        blocked_counts["size_zero"] += 1
                        continue
                    pending.clear()
                    entry_comm = _one_side_fee(entry_px, qty, inst)
                    entry_slip = abs(entry_px - raw_fill) * qty * pv
                    tp1_eff, tp2_eff = ord_.tp1_price, ord_.tp2_price
                    if ord_.side == "long":
                        if tp1_eff is not None and tp1_eff <= entry_px:
                            tp1_eff = None
                        if tp2_eff is not None and tp2_eff <= entry_px:
                            tp2_eff = None
                    else:
                        if tp1_eff is not None and tp1_eff >= entry_px:
                            tp1_eff = None
                        if tp2_eff is not None and tp2_eff >= entry_px:
                            tp2_eff = None
                    open_pos = OpenPosition(
                        order_id=ord_.order_id,
                        side=ord_.side,
                        entry_bar=i,
                        entry_ts=ts,
                        entry_price=entry_px,
                        initial_qty=qty,
                        remaining_qty=qty,
                        stop_loss=ord_.stop_loss,
                        initial_stop=ord_.stop_loss,
                        tp1_price=tp1_eff,
                        tp2_price=tp2_eff,
                        tp1_ratio=ord_.tp1_ratio,
                        move_to_breakeven_on_tp1=ord_.move_to_breakeven_on_tp1,
                        breakeven_price=breakeven_price_with_costs(side=ord_.side, entry_price=entry_px, instrument=inst),
                        risk_amount_1r=max(1e-6, abs(entry_px - ord_.stop_loss) * qty * pv),
                        entry_commission=entry_comm,
                        entry_slippage_cost=entry_slip,
                        tag=ord_.tag,
                        metadata=dict(ord_.metadata),
                    )
                    daily_trades += 1
                    events.append(f"bar:{i}:open_fill:entry")
                    break

        if open_pos is not None:
            partials_before = len(open_pos.partial_fills)
            open_pos, closed = _manage_position_on_bar(
                open_pos,
                bar_idx=i,
                ts=ts,
                bar_open=o,
                bar_high=h,
                bar_low=lo,
                instrument=inst,
                trade_counter=trade_seq + 1,
            )
            partials_now = (
                closed.metadata.get("partial_fills", [])
                if closed is not None
                else open_pos.partial_fills
            )
            if len(partials_now) > partials_before:
                events.append(f"bar:{i}:partial_close:tp1")
            if closed is not None:
                _stamp_phase2_trade(closed, protective=True)
                events.append(f"bar:{i}:intrabar:{closed.exit_reason}")
                book(closed)

        unrealized = 0.0
        if open_pos is not None:
            unrealized = _close_slice_pnl(open_pos.side, open_pos.entry_price, c, open_pos.remaining_qty, pv)
        equity_now = risk.initial_equity + realized_total_net + unrealized
        halt_reason = _check_daily_halt(daily_pnl=daily_realized, daily_trades=daily_trades, risk_config=risk)
        actions = strategy.on_bar(
            StrategyContext(
                bar_index=i,
                ts=ts,
                open=o,
                high=h,
                low=lo,
                close=c,
                volume=v,
                session=sess,
                in_opening_blackout=in_blackout,
                daily=DailyRiskState(
                    utc_day=day_id,
                    realized_pnl=daily_realized,
                    trades_opened=daily_trades,
                    halted_reason=halt_reason,
                ),
                equity=equity_now,
                open_position=open_pos,
                pending_orders=tuple(pending.values()),
                instrument=inst,
                series=series,
            )
        )
        if actions is not None:
            for oid in actions.cancel_order_ids:
                pending.pop(oid, None)
            if open_pos is not None and actions.updated_stop_loss is not None:
                if open_pos.side == "long" and actions.updated_stop_loss > open_pos.stop_loss:
                    open_pos.stop_loss = float(actions.updated_stop_loss)
                elif open_pos.side == "short" and actions.updated_stop_loss < open_pos.stop_loss:
                    open_pos.stop_loss = float(actions.updated_stop_loss)
            if open_pos is not None and actions.close_position_reason:
                if pending_exit is None:
                    pending_exit = {
                        "reason": actions.close_position_reason,
                        "submitted_bar": i,
                        "order_id": f"exit-{open_pos.order_id}-{i}",
                    }
            for new_ord in actions.submit_orders:
                if new_ord.order_type != "market":
                    restore_clock()
                    raise ValueError("phase2_single_contract accepts market signal orders only")
                if open_pos is not None or pending_exit is not None:
                    blocked_counts["position_open_conflict"] += 1
                    continue
                new_ord.submitted_bar = i
                pending[new_ord.order_id] = new_ord
        if i % max(1, equity_sample_stride) == 0 or i == n - 1:
            equity_points.append({"ts": ts, "bar": i, "equity": round(risk.initial_equity + realized_total_net, 4)})
        trace.append(
            {
                "open_ts": ts,
                "close_ts": ts + series.timeframe_minutes * MINUTE_MS,
                "position_side": None if open_pos is None else open_pos.side,
                "realized_net": realized_total_net,
                "halted_reason": halt_reason,
                "closed_trade_count": len(trades),
                "pending_entry_ids": [oid for oid in pending],
                "pending_exit_reason": None if pending_exit is None else pending_exit["reason"],
            }
        )

    flush_day(curr_day)
    unfilled: list[dict[str, Any]] = [
        {
            "order_id": ord_.order_id,
            "submitted_bar": ord_.submitted_bar,
            "kind": "entry",
            "reason": "SAMPLE_END_NO_NEXT_BAR",
        }
        for ord_ in pending.values()
    ]
    if pending_exit is not None:
        unfilled.append(
            {
                "order_id": pending_exit["order_id"],
                "submitted_bar": pending_exit["submitted_bar"],
                "kind": "exit",
                "reason": "SAMPLE_END_NO_NEXT_BAR",
            }
        )
    unrealized_end = 0.0
    if open_pos is None:
        sample_position: dict[str, Any] = {"status": "FLAT", "unrealized_pnl": 0.0}
    else:
        last_close = float(series.close[-1])
        unrealized_end = _close_slice_pnl(open_pos.side, open_pos.entry_price, last_close, open_pos.remaining_qty, pv)
        partial_net = open_pos.realized_gross_pnl - open_pos.exit_commission - open_pos.funding_paid
        sample_position = {
            "status": "OPEN_AT_SAMPLE_END",
            "time_basis": "BAR_OPEN_TIME_PROXY",
            "holding_start_ts": open_pos.entry_ts,
            "holding_end_ts": None,
            "side": open_pos.side,
            "initial_qty": open_pos.initial_qty,
            "qty": open_pos.remaining_qty,
            "entry_price": open_pos.entry_price,
            "partial_fills": [dict(row) for row in open_pos.partial_fills],
            "partial_realized_gross": round(open_pos.realized_gross_pnl, 4),
            "partial_exit_commission": round(open_pos.exit_commission, 4),
            "partial_exit_slippage": round(open_pos.exit_slippage_cost, 4),
            "entry_commission_paid": round(open_pos.entry_commission, 4),
            "entry_slippage_cost": round(open_pos.entry_slippage_cost, 4),
            "partial_realized_net": round(partial_net, 4),
            "partial_realized_net_excludes_entry_commission": True,
            "mtm_price_source": "LAST_BAR_CLOSE",
            "mtm_status": "MARK_TO_LAST_CLOSE_UNREALIZED",
            "unrealized_pnl": unrealized_end,
            "total_net_pnl_scope": "CLOSED_TRADES_ONLY",
        }
    ending_equity = risk.initial_equity + realized_total_net
    summary = _summarize_backtest(
        trades=trades,
        equity_points=equity_points,
        daily_rows=daily_rows,
        initial_equity=risk.initial_equity,
        ending_equity=ending_equity,
        blocked_counts=blocked_counts,
        annualization_days=252.0 if inst.session_open_utc_minutes is not None else 365.0,
    )
    summary["unrealized_pnl"] = round(unrealized_end, 4)
    summary["position_status"] = sample_position["status"]
    partial_fills = [dict(row) for trade in trades for row in trade.metadata.get("partial_fills", ())]
    if open_pos is not None:
        partial_fills.extend(dict(row) for row in open_pos.partial_fills)
    restore_clock()
    return BacktestReport(
        strategy_id=strategy.strategy_id,
        symbol=inst.symbol,
        timeframe_minutes=series.timeframe_minutes,
        bars=n,
        start_ts=int(series.ts[0]),
        end_ts=int(series.ts[-1]),
        summary=summary,
        trades=tuple(trades),
        daily_pnl=tuple(daily_rows),
        equity_curve=tuple(equity_points),
        diagnostics={
            "blocked_counts": blocked_counts,
            "events": events,
            "unfilled_orders": unfilled,
            "sample_end_position": sample_position,
            "partial_fills": partial_fills,
            "research_trace": trace,
            "research_clock": "phase2_single_contract",
        },
    )


def run_backtest(
    series: OHLCVSeries,
    strategy: IntradayStrategy,
    *,
    instrument: InstrumentSpec | None = None,
    risk_config: AccountRiskConfig | None = None,
    equity_sample_stride: int = 60,
    research_clock: str | None = None,
    signal_exit_timing: str = "same_bar_close_legacy",
) -> BacktestReport:
    """Execute a causal bar-by-bar intraday simulation over ``series``.

    Preserves complete partial-fill leg metadata and daily cashflow attribution
    across every exit path (R02). Pass ``signal_exit_timing="next_bar_open"`` to
    enforce next-bar-open execution for signal-triggered exits (R03) without
    breaking legacy Phase 2 contract callers. ``phase2_single_contract`` is opt-in
    and preserves its closed Phase 2 contract.
    """
    if research_clock is not None:
        return _run_phase2_single_contract(
            series,
            strategy,
            instrument=instrument,
            risk_config=risk_config,
            equity_sample_stride=equity_sample_stride,
            research_clock=research_clock,
        )
    if signal_exit_timing not in ("next_bar_open", "same_bar_close_legacy"):
        raise ValueError("signal_exit_timing must be 'next_bar_open' or 'same_bar_close_legacy'")
    inst = instrument or InstrumentSpec()
    risk = risk_config or AccountRiskConfig()
    n = len(series)
    if n == 0:
        raise ValueError("OHLCVSeries must not be empty")

    # Infer session tags when caller did not provide explicit tags.
    if series.session is None and inst.session_open_utc_minutes is not None and inst.session_close_utc_minutes is not None:
        tags = infer_session_tags(
            series.ts,
            session_open_utc_minutes=inst.session_open_utc_minutes,
            session_close_utc_minutes=inst.session_close_utc_minutes,
        )
        series = OHLCVSeries(
            ts=series.ts,
            open=series.open,
            high=series.high,
            low=series.low,
            close=series.close,
            volume=series.volume,
            timeframe_minutes=series.timeframe_minutes,
            quote_volume=series.quote_volume,
            taker_buy_volume=series.taker_buy_volume,
            session=tags,
            spread=series.spread,
        )

    strategy.prepare(series, inst)

    open_pos: OpenPosition | None = None
    pending: dict[str, PendingOrder] = {}
    pending_exit: dict[str, Any] | None = None
    trades: list[IntradayTrade] = []
    equity_points: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []
    daily_cashflow: dict[int, dict[str, float | int]] = {}
    blocked_counts: dict[str, int] = {
        "opening_blackout": 0,
        "spread_or_slippage_limit": 0,
        "daily_halt": 0,
        "position_open_conflict": 0,
        "size_zero": 0,
    }

    def record_leg_cashflow(leg_ts: int, *, net_delta: float, gross_delta: float, fee_delta: float, slip_delta: float) -> None:
        d_id = int(leg_ts) // DAY_MS
        bucket = daily_cashflow.setdefault(
            d_id,
            {"gross_pnl": 0.0, "commission_paid": 0.0, "slippage_paid": 0.0, "net_pnl": 0.0, "legs": 0},
        )
        bucket["gross_pnl"] = float(bucket["gross_pnl"]) + gross_delta
        bucket["commission_paid"] = float(bucket["commission_paid"]) + fee_delta
        bucket["slippage_paid"] = float(bucket["slippage_paid"]) + slip_delta
        bucket["net_pnl"] = float(bucket["net_pnl"]) + net_delta
        bucket["legs"] = int(bucket["legs"]) + 1

    realized_total_net = 0.0
    curr_day = int(series.ts[0] // DAY_MS)
    daily_realized = 0.0
    daily_trades = 0
    trade_seq = 0
    pv = inst.point_value
    prev_ts: int | None = None
    funding_interval_ms = 8 * 3_600_000

    def flush_day(day_id: int) -> None:
        dt_str = datetime.fromtimestamp((day_id * DAY_MS) / 1000, tz=timezone.utc).date().isoformat()
        daily_rows.append(
            {
                "date": dt_str,
                "utc_day": day_id,
                "net_pnl": round(daily_realized, 4),
                "trades": daily_trades,
            }
        )

    for i in range(n):
        ts = int(series.ts[i])
        day_id = ts // DAY_MS
        if day_id != curr_day:
            flush_day(curr_day)
            curr_day = day_id
            daily_realized = 0.0
            daily_trades = 0

        o = float(series.open[i])
        h = float(series.high[i])
        lo = float(series.low[i])
        c = float(series.close[i])
        v = float(series.volume[i])
        sess = str(series.session[i]) if series.session is not None else "regular"
        in_blackout = is_in_opening_blackout(
            ts,
            session_open_utc_minutes=inst.session_open_utc_minutes,
            avoidance_minutes=inst.opening_avoidance_minutes,
        )
        halt_reason = _check_daily_halt(daily_pnl=daily_realized, daily_trades=daily_trades, risk_config=risk)

        # Spread / liquidity gate on current bar (price spread converted to ticks).
        spread_ok = True
        if series.spread is not None and np.isfinite(series.spread[i]):
            limit_ticks = risk.slippage_limit_ticks
            if limit_ticks is not None and (float(series.spread[i]) / inst.tick_size) > limit_ticks:
                spread_ok = False
        if inst.slippage_ticks > (risk.slippage_limit_ticks or float("inf")):
            spread_ok = False

        # Step 1: Accrue 8h perpetual funding if applicable, then process queued signal exit or manage open position.
        if open_pos is not None:
            if inst.funding_bps_per_8h > 0 and prev_ts is not None:
                settlements = (ts // funding_interval_ms) - (prev_ts // funding_interval_ms)
                if settlements > 0:
                    open_pos.funding_paid += (
                        settlements
                        * open_pos.remaining_qty
                        * abs(o)
                        * pv
                        * (inst.funding_bps_per_8h / 10_000.0)
                    )
            if pending_exit is not None and i > pending_exit["signal_bar"]:
                trade_seq += 1
                raw_exit = o
                exit_px = _apply_slippage(raw_exit, open_pos.side, is_entry=False, instrument=inst)
                qty_tail = open_pos.remaining_qty
                slip_exit = abs(exit_px - raw_exit) * qty_tail * pv
                comm_exit = _one_side_fee(exit_px, qty_tail, inst)
                gross_tail = _close_slice_pnl(open_pos.side, open_pos.entry_price, exit_px, qty_tail, pv)
                gross = open_pos.realized_gross_pnl + gross_tail
                tot_comm = open_pos.entry_commission + open_pos.exit_commission + comm_exit
                tot_slip = open_pos.entry_slippage_cost + open_pos.exit_slippage_cost + slip_exit
                net = gross - tot_comm - open_pos.funding_paid
                final_leg = {
                    "kind": "FINAL_EXIT",
                    "reason": pending_exit["reason"],
                    "bar_index": i,
                    "ts": ts,
                    "accounting_utc_day": ts // DAY_MS,
                    "qty": qty_tail,
                    "remaining_qty": 0.0,
                    "raw_price": raw_exit,
                    "price": exit_px,
                    "commission": comm_exit,
                    "slippage": slip_exit,
                    "gross_pnl": gross_tail,
                    "net_pnl": gross_tail - comm_exit - open_pos.funding_paid,
                }
                timing_info = {
                    "signal_bar": pending_exit["signal_bar"],
                    "signal_ts": pending_exit["signal_ts"],
                    "visible_ts": pending_exit["visible_ts"],
                    "fill_bar": i,
                    "fill_ts": ts,
                    "accounting_utc_day": ts // DAY_MS,
                    "timing_mode": "next_bar_open",
                }
                closed_sig = IntradayTrade(
                    trade_id=trade_seq,
                    order_id=open_pos.order_id,
                    side=open_pos.side,
                    entry_ts=open_pos.entry_ts,
                    exit_ts=ts,
                    entry_bar=open_pos.entry_bar,
                    exit_bar=i,
                    entry_price=open_pos.entry_price,
                    exit_price=exit_px,
                    qty=open_pos.initial_qty,
                    initial_stop=open_pos.initial_stop,
                    tp1_price=open_pos.tp1_price,
                    tp2_price=open_pos.tp2_price,
                    tp1_filled=open_pos.tp1_filled,
                    exit_reason=pending_exit["reason"],
                    gross_pnl=gross,
                    commission_paid=tot_comm,
                    slippage_paid=tot_slip,
                    net_pnl=net,
                    r_multiple=(net / open_pos.risk_amount_1r) if open_pos.risk_amount_1r > 0 else 0.0,
                    bars_held=max(1, i - open_pos.entry_bar),
                    tag=open_pos.tag,
                    metadata=_position_accounting_metadata(open_pos, final_leg=final_leg, timing=timing_info),
                    funding_paid=open_pos.funding_paid,
                )
                trades.append(closed_sig)
                record_leg_cashflow(
                    ts,
                    net_delta=gross_tail - comm_exit - open_pos.funding_paid,
                    gross_delta=gross_tail,
                    fee_delta=comm_exit,
                    slip_delta=slip_exit,
                )
                realized_total_net += net
                daily_realized += net
                open_pos = None
                pending_exit = None
                halt_reason = _check_daily_halt(daily_pnl=daily_realized, daily_trades=daily_trades, risk_config=risk)
            else:
                partials_before = len(open_pos.partial_fills)
                trade_seq_next = trade_seq + 1
                open_pos, closed = _manage_position_on_bar(
                    open_pos,
                    bar_idx=i,
                    ts=ts,
                    bar_open=o,
                    bar_high=h,
                    bar_low=lo,
                    instrument=inst,
                    trade_counter=trade_seq_next,
                )
                current_partials = (
                    closed.metadata.get("partial_fills", [])
                    if closed is not None
                    else open_pos.partial_fills
                )
                for pfill in current_partials[partials_before:]:
                    record_leg_cashflow(
                        int(pfill["ts"]),
                        net_delta=float(pfill["gross_pnl"]) - float(pfill["exit_commission"]),
                        gross_delta=float(pfill["gross_pnl"]),
                        fee_delta=float(pfill["exit_commission"]),
                        slip_delta=float(pfill["exit_slippage"]),
                    )
                if closed is not None:
                    trade_seq = trade_seq_next
                    trades.append(closed)
                    tail_legs = closed.metadata.get("fill_legs") or []
                    if tail_legs and tail_legs[-1].get("kind") == "FINAL_EXIT":
                        fl = tail_legs[-1]
                        record_leg_cashflow(
                            int(fl["ts"]),
                            net_delta=float(fl["net_pnl"]) - closed.funding_paid,
                            gross_delta=float(fl["gross_pnl"]),
                            fee_delta=float(fl["commission"]),
                            slip_delta=float(fl["slippage"]),
                        )
                    realized_total_net += closed.net_pnl
                    daily_realized += closed.net_pnl
                    pending_exit = None
                    halt_reason = _check_daily_halt(daily_pnl=daily_realized, daily_trades=daily_trades, risk_config=risk)

        # Step 2: Process pending orders submitted strictly before bar i (causal execution).
        expired_ids = [oid for oid, ord_ in pending.items() if ord_.expires_at_bar is not None and i > ord_.expires_at_bar]
        for oid in expired_ids:
            pending.pop(oid, None)

        if open_pos is None and pending:
            if halt_reason is not None:
                blocked_counts["daily_halt"] += 1
                pending.clear()
            elif in_blackout:
                blocked_counts["opening_blackout"] += 1
            elif not spread_ok:
                blocked_counts["spread_or_slippage_limit"] += 1
            else:
                # Check eligible pending orders in FIFO submission order.
                for oid in list(pending.keys()):
                    ord_ = pending[oid]
                    if ord_.submitted_bar >= i:
                        continue
                    raw_fill = _try_trigger_fill(
                        ord_,
                        bar_open=o,
                        bar_high=h,
                        bar_low=lo,
                        bar_close=c,
                        instrument=inst,
                    )
                    if raw_fill is None:
                        continue
                    entry_px = _apply_slippage(raw_fill, ord_.side, is_entry=True, instrument=inst)
                    curr_equity = risk.initial_equity + realized_total_net
                    qty = compute_risk_position_size(
                        entry_price=entry_px,
                        stop_loss=ord_.stop_loss,
                        equity=curr_equity,
                        instrument=inst,
                        risk_config=risk,
                        size_multiplier=ord_.size_multiplier,
                        fixed_qty=ord_.fixed_qty,
                    )
                    pending.pop(oid, None)
                    if qty <= 0:
                        blocked_counts["size_zero"] += 1
                        continue
                    pending.clear()  # single active position per account
                    entry_comm = _one_side_fee(entry_px, qty, inst)
                    entry_slip = abs(entry_px - raw_fill) * qty * pv
                    be_px = breakeven_price_with_costs(side=ord_.side, entry_price=entry_px, instrument=inst)
                    one_r = max(1e-6, abs(entry_px - ord_.stop_loss) * qty * pv)
                    # Guard against gapped/close fills already past a trigger-relative take-profit target.
                    tp1_eff, tp2_eff = ord_.tp1_price, ord_.tp2_price
                    if ord_.side == "long":
                        if tp1_eff is not None and tp1_eff <= entry_px:
                            tp1_eff = None
                        if tp2_eff is not None and tp2_eff <= entry_px:
                            tp2_eff = None
                    else:
                        if tp1_eff is not None and tp1_eff >= entry_px:
                            tp1_eff = None
                        if tp2_eff is not None and tp2_eff >= entry_px:
                            tp2_eff = None
                    open_pos = OpenPosition(
                        order_id=ord_.order_id,
                        side=ord_.side,
                        entry_bar=i,
                        entry_ts=ts,
                        entry_price=entry_px,
                        initial_qty=qty,
                        remaining_qty=qty,
                        stop_loss=ord_.stop_loss,
                        initial_stop=ord_.stop_loss,
                        tp1_price=tp1_eff,
                        tp2_price=tp2_eff,
                        tp1_ratio=ord_.tp1_ratio,
                        move_to_breakeven_on_tp1=ord_.move_to_breakeven_on_tp1,
                        breakeven_price=be_px,
                        risk_amount_1r=one_r,
                        entry_commission=entry_comm,
                        entry_slippage_cost=entry_slip,
                        tag=ord_.tag,
                        metadata=dict(ord_.metadata),
                    )
                    record_leg_cashflow(
                        ts,
                        net_delta=-entry_comm,
                        gross_delta=0.0,
                        fee_delta=entry_comm,
                        slip_delta=entry_slip,
                    )
                    daily_trades += 1
                    # Conservative same-bar adverse stop check when triggered intrabar.
                    if ord_.trigger_mode == "trade":
                        sl_hit_same_bar = (h >= open_pos.stop_loss) if open_pos.side == "short" else (lo <= open_pos.stop_loss)
                        if sl_hit_same_bar:
                            trade_seq += 1
                            stop_px = _apply_slippage(open_pos.stop_loss, open_pos.side, is_entry=False, instrument=inst)
                            comm_exit = _one_side_fee(stop_px, qty, inst)
                            slip_exit = abs(stop_px - open_pos.stop_loss) * qty * pv
                            gross = _close_slice_pnl(open_pos.side, entry_px, stop_px, qty, pv)
                            tot_comm = entry_comm + comm_exit
                            tot_slip = entry_slip + slip_exit
                            net = gross - tot_comm
                            final_leg = {
                                "kind": "FINAL_EXIT",
                                "reason": "stop_loss",
                                "bar_index": i,
                                "ts": ts,
                                "accounting_utc_day": ts // DAY_MS,
                                "qty": qty,
                                "remaining_qty": 0.0,
                                "raw_price": open_pos.stop_loss,
                                "price": stop_px,
                                "commission": comm_exit,
                                "slippage": slip_exit,
                                "gross_pnl": gross,
                                "net_pnl": gross - comm_exit,
                            }
                            closed_sb = IntradayTrade(
                                trade_id=trade_seq,
                                order_id=open_pos.order_id,
                                side=open_pos.side,
                                entry_ts=ts,
                                exit_ts=ts,
                                entry_bar=i,
                                exit_bar=i,
                                entry_price=entry_px,
                                exit_price=stop_px,
                                qty=qty,
                                initial_stop=open_pos.initial_stop,
                                tp1_price=open_pos.tp1_price,
                                tp2_price=open_pos.tp2_price,
                                tp1_filled=False,
                                exit_reason="stop_loss",
                                gross_pnl=gross,
                                commission_paid=tot_comm,
                                slippage_paid=tot_slip,
                                net_pnl=net,
                                r_multiple=net / open_pos.risk_amount_1r,
                                bars_held=1,
                                tag=open_pos.tag,
                                metadata=_position_accounting_metadata(
                                    open_pos,
                                    final_leg=final_leg,
                                    timing={
                                        "fill_bar": i,
                                        "fill_ts": ts,
                                        "accounting_utc_day": ts // DAY_MS,
                                        "trigger_time_status": "NOT_RECONSTRUCTED_FROM_OHLC",
                                    },
                                ),
                            )
                            trades.append(closed_sb)
                            record_leg_cashflow(
                                ts,
                                net_delta=gross - comm_exit,
                                gross_delta=gross,
                                fee_delta=comm_exit,
                                slip_delta=slip_exit,
                            )
                            realized_total_net += net
                            daily_realized += net
                            open_pos = None
                    break

        # Mark-to-market equity before strategy evaluates bar i close.
        unrealized = 0.0
        if open_pos is not None:
            unrealized = _close_slice_pnl(open_pos.side, open_pos.entry_price, c, open_pos.remaining_qty, pv)
            unrealized += (
                open_pos.realized_gross_pnl
                - open_pos.entry_commission
                - open_pos.exit_commission
                - open_pos.funding_paid
            )
        equity_now = risk.initial_equity + realized_total_net + unrealized
        halt_reason = _check_daily_halt(daily_pnl=daily_realized, daily_trades=daily_trades, risk_config=risk)

        ctx = StrategyContext(
            bar_index=i,
            ts=ts,
            open=o,
            high=h,
            low=lo,
            close=c,
            volume=v,
            session=sess,
            in_opening_blackout=in_blackout,
            daily=DailyRiskState(
                utc_day=day_id,
                realized_pnl=daily_realized,
                trades_opened=daily_trades,
                halted_reason=halt_reason,
            ),
            equity=equity_now,
            open_position=open_pos,
            pending_orders=tuple(pending.values()),
            instrument=inst,
            series=series,
        )
        actions = strategy.on_bar(ctx)
        if actions is not None:
            for oid in actions.cancel_order_ids:
                pending.pop(oid, None)
            if open_pos is not None and actions.updated_stop_loss is not None:
                # Only allow tightening stop (never widening loss beyond initial stop).
                if open_pos.side == "long" and actions.updated_stop_loss > open_pos.stop_loss:
                    open_pos.stop_loss = float(actions.updated_stop_loss)
                elif open_pos.side == "short" and actions.updated_stop_loss < open_pos.stop_loss:
                    open_pos.stop_loss = float(actions.updated_stop_loss)
            if open_pos is not None and actions.close_position_reason:
                if signal_exit_timing == "next_bar_open":
                    if pending_exit is None:
                        pending_exit = {
                            "reason": actions.close_position_reason,
                            "signal_bar": i,
                            "signal_ts": ts,
                            "visible_ts": ts + series.timeframe_minutes * MINUTE_MS,
                        }
                else:
                    trade_seq += 1
                    exit_px = _apply_slippage(c, open_pos.side, is_entry=False, instrument=inst)
                    qty_tail = open_pos.remaining_qty
                    slip_exit = abs(exit_px - c) * qty_tail * pv
                    comm_exit = _one_side_fee(exit_px, qty_tail, inst)
                    gross_tail = _close_slice_pnl(open_pos.side, open_pos.entry_price, exit_px, qty_tail, pv)
                    gross = open_pos.realized_gross_pnl + gross_tail
                    tot_comm = open_pos.entry_commission + open_pos.exit_commission + comm_exit
                    tot_slip = open_pos.entry_slippage_cost + open_pos.exit_slippage_cost + slip_exit
                    net = gross - tot_comm - open_pos.funding_paid
                    final_leg = {
                        "kind": "FINAL_EXIT",
                        "reason": actions.close_position_reason,
                        "bar_index": i,
                        "ts": ts,
                        "accounting_utc_day": ts // DAY_MS,
                        "qty": qty_tail,
                        "remaining_qty": 0.0,
                        "raw_price": c,
                        "price": exit_px,
                        "commission": comm_exit,
                        "slippage": slip_exit,
                        "gross_pnl": gross_tail,
                        "net_pnl": gross_tail - comm_exit - open_pos.funding_paid,
                    }
                    closed_sig = IntradayTrade(
                        trade_id=trade_seq,
                        order_id=open_pos.order_id,
                        side=open_pos.side,
                        entry_ts=open_pos.entry_ts,
                        exit_ts=ts,
                        entry_bar=open_pos.entry_bar,
                        exit_bar=i,
                        entry_price=open_pos.entry_price,
                        exit_price=exit_px,
                        qty=open_pos.initial_qty,
                        initial_stop=open_pos.initial_stop,
                        tp1_price=open_pos.tp1_price,
                        tp2_price=open_pos.tp2_price,
                        tp1_filled=open_pos.tp1_filled,
                        exit_reason=actions.close_position_reason,
                        gross_pnl=gross,
                        commission_paid=tot_comm,
                        slippage_paid=tot_slip,
                        net_pnl=net,
                        r_multiple=(net / open_pos.risk_amount_1r) if open_pos.risk_amount_1r > 0 else 0.0,
                        bars_held=max(1, i - open_pos.entry_bar),
                        tag=open_pos.tag,
                        metadata=_position_accounting_metadata(
                            open_pos,
                            final_leg=final_leg,
                            timing={
                                "signal_bar": i,
                                "signal_ts": ts,
                                "visible_ts": ts + series.timeframe_minutes * MINUTE_MS,
                                "fill_bar": i,
                                "fill_ts": ts,
                                "accounting_utc_day": ts // DAY_MS,
                                "timing_mode": "same_bar_close_legacy",
                            },
                        ),
                        funding_paid=open_pos.funding_paid,
                    )
                    trades.append(closed_sig)
                    record_leg_cashflow(
                        ts,
                        net_delta=gross_tail - comm_exit - open_pos.funding_paid,
                        gross_delta=gross_tail,
                        fee_delta=comm_exit,
                        slip_delta=slip_exit,
                    )
                    realized_total_net += net
                    daily_realized += net
                    open_pos = None
                    # Recompute equity immediately after close.
                    equity_now = risk.initial_equity + realized_total_net
            for new_ord in actions.submit_orders:
                if open_pos is not None or pending_exit is not None:
                    blocked_counts["position_open_conflict"] += 1
                    continue
                new_ord.submitted_bar = i
                pending[new_ord.order_id] = new_ord

        if i % max(1, equity_sample_stride) == 0 or i == n - 1:
            equity_points.append({"ts": ts, "bar": i, "equity": round(equity_now, 4)})
        prev_ts = ts

    # Force-close any residual open position at final bar close for accurate accounting.
    if open_pos is not None:
        c_last = float(series.close[-1])
        ts_last = int(series.ts[-1])
        trade_seq += 1
        exit_px = _apply_slippage(c_last, open_pos.side, is_entry=False, instrument=inst)
        qty_tail = open_pos.remaining_qty
        slip_exit = abs(exit_px - c_last) * qty_tail * pv
        comm_exit = _one_side_fee(exit_px, qty_tail, inst)
        gross_tail = _close_slice_pnl(open_pos.side, open_pos.entry_price, exit_px, qty_tail, pv)
        gross = open_pos.realized_gross_pnl + gross_tail
        tot_comm = open_pos.entry_commission + open_pos.exit_commission + comm_exit
        tot_slip = open_pos.entry_slippage_cost + open_pos.exit_slippage_cost + slip_exit
        net = gross - tot_comm - open_pos.funding_paid
        final_leg = {
            "kind": "FINAL_EXIT",
            "reason": "end_of_sample",
            "bar_index": n - 1,
            "ts": ts_last,
            "accounting_utc_day": ts_last // DAY_MS,
            "qty": qty_tail,
            "remaining_qty": 0.0,
            "raw_price": c_last,
            "price": exit_px,
            "commission": comm_exit,
            "slippage": slip_exit,
            "gross_pnl": gross_tail,
            "net_pnl": gross_tail - comm_exit - open_pos.funding_paid,
        }
        eos_timing: dict[str, Any] = {
            "fill_bar": n - 1,
            "fill_ts": ts_last,
            "accounting_utc_day": ts_last // DAY_MS,
            "timing_mode": "end_of_sample_close",
        }
        if pending_exit is not None:
            eos_timing["queued_exit_reason"] = pending_exit["reason"]
            eos_timing["signal_bar"] = pending_exit["signal_bar"]
            eos_timing["signal_ts"] = pending_exit["signal_ts"]
        trades.append(
            IntradayTrade(
                trade_id=trade_seq,
                order_id=open_pos.order_id,
                side=open_pos.side,
                entry_ts=open_pos.entry_ts,
                exit_ts=ts_last,
                entry_bar=open_pos.entry_bar,
                exit_bar=n - 1,
                entry_price=open_pos.entry_price,
                exit_price=exit_px,
                qty=open_pos.initial_qty,
                initial_stop=open_pos.initial_stop,
                tp1_price=open_pos.tp1_price,
                tp2_price=open_pos.tp2_price,
                tp1_filled=open_pos.tp1_filled,
                exit_reason="end_of_sample",
                gross_pnl=gross,
                commission_paid=tot_comm,
                slippage_paid=tot_slip,
                net_pnl=net,
                r_multiple=(net / open_pos.risk_amount_1r) if open_pos.risk_amount_1r > 0 else 0.0,
                bars_held=max(1, (n - 1) - open_pos.entry_bar),
                tag=open_pos.tag,
                metadata=_position_accounting_metadata(open_pos, final_leg=final_leg, timing=eos_timing),
                funding_paid=open_pos.funding_paid,
            )
        )
        record_leg_cashflow(
            ts_last,
            net_delta=gross_tail - comm_exit - open_pos.funding_paid,
            gross_delta=gross_tail,
            fee_delta=comm_exit,
            slip_delta=slip_exit,
        )
        realized_total_net += net
        daily_realized += net
        if equity_points:
            equity_points[-1]["equity"] = round(risk.initial_equity + realized_total_net, 4)

    flush_day(curr_day)
    ending_equity = risk.initial_equity + realized_total_net
    summary = _summarize_backtest(
        trades=trades,
        equity_points=equity_points,
        daily_rows=daily_rows,
        initial_equity=risk.initial_equity,
        ending_equity=ending_equity,
        blocked_counts=blocked_counts,
        annualization_days=252.0 if inst.session_open_utc_minutes is not None else 365.0,
    )
    all_partial_fills = [dict(row) for tr in trades for row in tr.metadata.get("partial_fills", ())]
    daily_cashflow_rows = [
        {
            "date": datetime.fromtimestamp((d_id * DAY_MS) / 1000, tz=timezone.utc).date().isoformat(),
            "utc_day": d_id,
            "gross_pnl": round(float(vals["gross_pnl"]), 4),
            "commission_paid": round(float(vals["commission_paid"]), 4),
            "slippage_paid": round(float(vals["slippage_paid"]), 4),
            "net_pnl": round(float(vals["net_pnl"]), 4),
            "legs": int(vals["legs"]),
        }
        for d_id, vals in sorted(daily_cashflow.items())
    ]
    return BacktestReport(
        strategy_id=strategy.strategy_id,
        symbol=inst.symbol,
        timeframe_minutes=series.timeframe_minutes,
        bars=n,
        start_ts=int(series.ts[0]),
        end_ts=int(series.ts[-1]),
        summary=summary,
        trades=tuple(trades),
        daily_pnl=tuple(daily_rows),
        equity_curve=tuple(equity_points),
        diagnostics={
            "blocked_counts": blocked_counts,
            "signal_exit_timing": signal_exit_timing,
            "partial_fills": all_partial_fills,
            "daily_cashflow_attribution": daily_cashflow_rows,
        },
    )
