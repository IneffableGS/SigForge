"""PHASE 10C Wave 2A: regime-conditioned mean reversion research harness.

Pre-registered 9-cell matrix (regime x direction) x h6/h12/h24 on two real
datasets: SOL/USDT 1h (long history, full funding) and the 19-symbol 4h panel
(multi-symbol, recent). Parameters are fixed before OOS. Funding is real
per-symbol data (fetched once from Binance FAPI public endpoint and cached);
missing funding fails closed (no trade).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.acquisition import fetch_binance_funding
from sigforge.layer7_evolution.research.evaluator import (
    EvaluationResult,
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.features import (
    build_causal_frame,
    regime_columns,
    signal_columns,
)
from sigforge.layer7_evolution.research.strategy_hypothesis import StrategyHypothesis
from sigforge.layer7_evolution.research.validation import (
    base_round_trip_cost_bps,
    funding_bps_per_bar,
)


WAVE2A_REGIMES = ("ranging", "trending", "high_volatility")
WAVE2A_DIRECTIONS = ("both", "long", "short")
WAVE2A_HORIZONS = (6, 12, 24)

_REGIME_TAG = {"ranging": "RANG", "trending": "TREND", "high_volatility": "HVOL"}

PANEL_DB = Path("data/ohlcv_history_phase13.db")
FUNDING_CACHE_DIR = Path("data/phase10c/funding")
PANEL_START_MS = int(datetime(2026, 4, 1, tzinfo=timezone.utc).timestamp() * 1000)
PANEL_END_MS = int(datetime(2026, 8, 21, tzinfo=timezone.utc).timestamp() * 1000)
PANEL_SYMBOLS = (
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
)


@dataclass(frozen=True)
class PanelTrade:
    symbol: str
    timestamp: int
    direction: int
    regime: str
    gross_bps: float
    net_bps: float
    mae_bps: float | None


@dataclass(frozen=True)
class CellResult:
    hypothesis_id: str
    symbol_set: str
    horizon: int
    regime: str
    direction: str
    oos: dict[str, Any]
    in_sample: dict[str, Any]
    per_symbol_oos: dict[str, float]
    certified: bool
    certification_reasons: list[str]
    governance: dict[str, Any] = field(default_factory=dict)


def wave2a_hypothesis(
    *,
    regime: str,
    direction: str,
    horizon: int,
    symbols: tuple[str, ...],
    timeframe: str,
    research_window: str,
) -> StrategyHypothesis:
    tag = _REGIME_TAG[regime]
    suffix = "" if direction == "both" else f"-{direction[0].upper()}"
    return StrategyHypothesis(
        hypothesis_id=f"W2A-MR-{tag}{suffix}",
        market="crypto_perp",
        symbol_scope=symbols,
        direction_scope=direction,
        feature_set="ohlcv",
        label_definition="close-to-close forward return; entry at next-bar open",
        prediction_horizon=horizon,
        intended_holding_period=horizon,
        entry_rule=(
            f"RSI(14) extreme (<30 long / >70 short) AND causal regime=={regime} "
            f"AND direction scope={direction}"
        ),
        exit_rule="fixed horizon close",
        expected_edge_definition="mean net bps per round-trip trade (canonical cost)",
        cost_model_version="canonical-v1",
        regime_scope=(regime,),
        evidence_version="",
        model_version="rule-v1",
        feature_version="ohlcv-v1",
        research_window=research_window,
        validation_protocol="purged non-overlapping OOS + bootstrap CI + time-clustered CI",
        economic_rationale=(
            "Mean reversion is theoretically state-dependent: RSI extremes should "
            f"revert in {regime} markets. This hypothesis restricts the base MR signal "
            f"to the {regime} regime and {direction} scope, tested on {timeframe} bars."
        ),
    )


def build_wave2a_hypotheses(
    *,
    horizon: int,
    symbols: tuple[str, ...],
    timeframe: str,
    research_window: str,
) -> list[StrategyHypothesis]:
    return [
        wave2a_hypothesis(
            regime=regime,
            direction=direction,
            horizon=horizon,
            symbols=symbols,
            timeframe=timeframe,
            research_window=research_window,
        )
        for regime in WAVE2A_REGIMES
        for direction in WAVE2A_DIRECTIONS
    ]


def load_panel_bars(
    symbol: str,
    db_path: str | Path = PANEL_DB,
) -> list[OHLCVBar]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT ts, open, high, low, close, volume
        FROM ohlcv_history
        WHERE symbol = ? AND timeframe = '4h'
        ORDER BY ts ASC
        """,
        (symbol,),
    ).fetchall()
    conn.close()
    bars: list[OHLCVBar] = []
    for r in rows:
        ts_ms = int(pd.Timestamp(r["ts"], tz="UTC").timestamp() * 1000)
        bars.append(
            OHLCVBar(
                timestamp=ts_ms,
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r["volume"]),
            )
        )
    return bars


def load_funding_cache(symbol: str) -> pd.DataFrame | None:
    """Read cached funding CSV for a symbol (None when missing)."""
    path = FUNDING_CACHE_DIR / f"{symbol.replace('/', '')}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df["t"] = pd.to_datetime(df["timestamp_utc"], utc=True, format="ISO8601").astype("datetime64[ms, UTC]")
    return df.sort_values("t")


def ensure_funding_cache(
    symbol: str,
    *,
    start_ms: int = PANEL_START_MS,
    end_ms: int = PANEL_END_MS,
) -> pd.DataFrame:
    """Fetch funding once from Binance FAPI and cache with provenance."""
    cached = load_funding_cache(symbol)
    if cached is not None and len(cached) > 0:
        return cached
    exchange_symbol = symbol.replace("/", "")
    rows = fetch_binance_funding(exchange_symbol, start_ms=start_ms, end_ms=end_ms)
    if not rows:
        raise RuntimeError(f"no funding rows fetched for {symbol}")
    df = pd.DataFrame(rows)
    FUNDING_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(FUNDING_CACHE_DIR / f"{exchange_symbol}.csv", index=False)
    manifest_path = FUNDING_CACHE_DIR / "manifest.json"
    manifest = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest[exchange_symbol] = {
        "source": "binance_fapi_fundingRate",
        "first": df["timestamp_utc"].min(),
        "last": df["timestamp_utc"].max(),
        "rows": len(df),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return load_funding_cache(exchange_symbol)


def align_funding(bars: Sequence[OHLCVBar], funding: pd.DataFrame) -> list[float | None]:
    if len(bars) == 0:
        return []
    bar_times = pd.to_datetime([b.timestamp for b in bars], unit="ms", utc=True).astype("datetime64[ms, UTC]")
    left = pd.DataFrame({"t": bar_times}).sort_values("t").reset_index(drop=True)
    merged = pd.merge_asof(left, funding[["t", "funding_rate"]], on="t", direction="backward")
    return [float(v) if pd.notna(v) else None for v in merged["funding_rate"].tolist()]


def time_cluster_bootstrap_mean_ci(
    trades: Sequence[PanelTrade],
    *,
    seed: int = 0,
    n_boot: int = 2000,
) -> tuple[float | None, float | None, float | None]:
    """Percentile CI of the pooled mean net bps, clustering by decision timestamp.

    Contemporaneous trades across symbols are resampled together to avoid
    overstating significance from cross-sectional correlation.
    """
    if not trades:
        return (None, None, None)
    by_ts: dict[int, list[float]] = {}
    for t in trades:
        by_ts.setdefault(t.timestamp, []).append(t.net_bps)
    ts_keys = sorted(by_ts)
    mean = float(np.mean([v for values in by_ts.values() for v in values]))
    if len(ts_keys) < 2:
        return (mean, mean, mean)
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        chosen = rng.choice(ts_keys, size=len(ts_keys), replace=True)
        vals = [v for k in chosen for v in by_ts[k]]
        means[i] = float(np.mean(vals))
    return (
        float(np.percentile(means, 2.5)),
        mean,
        float(np.percentile(means, 97.5)),
    )


def _pool_metrics(trades: Sequence[PanelTrade]) -> dict[str, Any]:
    if not trades:
        return {
            "sample_count": 0,
            "gross_edge_bps": None,
            "net_edge_bps": None,
            "win_rate": None,
            "profit_factor": None,
            "max_drawdown_bps": None,
            "mean_mae_bps": None,
            "tail_loss_bps": None,
            "long_count": 0,
            "short_count": 0,
            "long_net_bps": None,
            "short_net_bps": None,
            "regime_split": {},
        }
    net = np.asarray([t.net_bps for t in trades], dtype=float)
    gross = np.asarray([t.gross_bps for t in trades], dtype=float)
    wins = net[net > 0]
    losses = net[net < 0]
    cum = np.cumsum(net)
    running_max = np.maximum.accumulate(cum)
    drawdown = running_max - cum
    longs = [t.net_bps for t in trades if t.direction == 1]
    shorts = [t.net_bps for t in trades if t.direction == -1]
    mae = [t.mae_bps for t in trades if t.mae_bps is not None]
    regime_split: dict[str, float] = {}
    for regime in sorted({t.regime for t in trades}):
        vals = [t.net_bps for t in trades if t.regime == regime]
        regime_split[regime] = float(np.mean(vals))
    return {
        "sample_count": int(len(trades)),
        "gross_edge_bps": float(np.mean(gross)),
        "net_edge_bps": float(np.mean(net)),
        "win_rate": float(len(wins) / len(net)),
        "profit_factor": float("inf") if len(losses) == 0 else float(np.sum(wins) / abs(np.sum(losses))),
        "max_drawdown_bps": float(np.max(drawdown)),
        "mean_mae_bps": float(np.mean(mae)) if mae else None,
        "tail_loss_bps": float(np.percentile(net, 5)),
        "long_count": int(len(longs)),
        "short_count": int(len(shorts)),
        "long_net_bps": float(np.mean(longs)) if longs else None,
        "short_net_bps": float(np.mean(shorts)) if shorts else None,
        "regime_split": regime_split,
    }


def _window_bounds(n: int, horizon: int, oos_frac: float = 0.6) -> tuple[int, int, int]:
    min_bars = 40
    oos_start_raw = int(n * oos_frac)
    purge = horizon
    embargo = max(horizon, int(n * 0.01))
    oos_start = oos_start_raw + purge + embargo
    return (min_bars, oos_start_raw - 1, oos_start)


def run_cell_collect(
    *,
    hypothesis: StrategyHypothesis,
    bars: Sequence[OHLCVBar],
    funding_aligned: Sequence[float | None],
    bar_hours: int,
    sampling_interval: int | None = None,
    base_cost_bps: float | None = None,
) -> tuple[list[PanelTrade], list[PanelTrade]]:
    """Collect IS and OOS PanelTrades for one symbol/window."""
    horizon = hypothesis.prediction_horizon
    interval = horizon if sampling_interval is None else sampling_interval
    frame = build_causal_frame(bars, funding_aligned)
    mr_signals = signal_columns(frame)["MR-1"]
    regimes = regime_columns(frame)
    regime_target = hypothesis.regime_scope[0]
    mask = [1 if r == regime_target else 0 for r in regimes]
    cost_bps = base_round_trip_cost_bps() if base_cost_bps is None else float(base_cost_bps)
    funding_bps = funding_bps_per_bar(funding_aligned, horizon, bar_hours=bar_hours)
    n = len(bars)
    min_bars, is_end, oos_start = _window_bounds(n, horizon)

    is_records: list[TradeRecord] = []
    evaluate_signal_array(
        bars=bars,
        signals=mr_signals,
        regimes=regimes,
        mask=mask,
        direction_scope=hypothesis.direction_scope,
        funding_bps=funding_bps,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=min_bars,
        sampling_interval=interval,
        end_idx=is_end,
        records=is_records,
    )
    oos_records: list[TradeRecord] = []
    evaluate_signal_array(
        bars=bars,
        signals=mr_signals,
        regimes=regimes,
        mask=mask,
        direction_scope=hypothesis.direction_scope,
        funding_bps=funding_bps,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=oos_start,
        sampling_interval=interval,
        end_idx=n - 1,
        records=oos_records,
    )
    symbol = hypothesis.symbol_scope[0]
    return (
        _to_panel_trades(is_records, bars, symbol),
        _to_panel_trades(oos_records, bars, symbol),
    )


def _to_panel_trades(records: list[TradeRecord], bars: Sequence[OHLCVBar], symbol: str) -> list[PanelTrade]:
    out: list[PanelTrade] = []
    for r in records:
        out.append(
            PanelTrade(
                symbol=symbol,
                timestamp=bars[r.index].timestamp,
                direction=r.direction,
                regime=r.regime,
                gross_bps=r.gross_bps,
                net_bps=r.net_bps,
                mae_bps=r.mae_bps,
            )
        )
    return out


def evaluate_cell(
    *,
    hypothesis: StrategyHypothesis,
    bars_by_symbol: dict[str, list[OHLCVBar]],
    funding_by_symbol: dict[str, list[float | None]],
    bar_hours: int,
    min_samples: int = 50,
    min_net_ci_low_bps: float = 22.0,
    symbol_set_label: str | None = None,
    snapshot_manifest_id: str | None = None,
) -> CellResult:
    is_trades: list[PanelTrade] = []
    oos_trades: list[PanelTrade] = []
    per_symbol: dict[str, float] = {}
    oos_bars_total = 0
    for symbol in hypothesis.symbol_scope:
        bars = bars_by_symbol.get(symbol)
        funding = funding_by_symbol.get(symbol)
        if bars is None or funding is None:
            continue
        # Per-symbol hypotheses are single-symbol; multi-symbol cells need the
        # symbol filled per trade.
        h = (
            hypothesis
            if len(hypothesis.symbol_scope) == 1
            else _with_symbol(hypothesis, symbol)
        )
        is_t, oos_t = run_cell_collect(
            hypothesis=h,
            bars=bars,
            funding_aligned=funding,
            bar_hours=bar_hours,
        )
        is_trades.extend(is_t)
        oos_trades.extend(oos_t)
        n = len(bars)
        _min_bars, _is_end, oos_start = _window_bounds(n, hypothesis.prediction_horizon)
        oos_bars_total += max(0, n - oos_start)
        if oos_t:
            per_symbol[symbol] = float(np.mean([t.net_bps for t in oos_t]))

    oos = _pool_metrics(oos_trades)
    in_sample = _pool_metrics(is_trades)
    ci_low, ci_mean, ci_high = time_cluster_bootstrap_mean_ci(oos_trades)
    oos["ci_low_bps"] = ci_low
    oos["ci_high_bps"] = ci_high
    oos["per_symbol_net_bps"] = per_symbol
    oos["turnover"] = oos["sample_count"] / oos_bars_total if oos_bars_total else 0.0
    certified, reasons = _verdict(
        ci_low=ci_low,
        net=oos.get("net_edge_bps"),
        sample_count=oos["sample_count"],
        min_ci=min_net_ci_low_bps,
        min_samples=min_samples,
    )
    from sigforge.layer7_evolution.research.validation import (
        _dataset_manifest,
        append_governance,
    )

    first_symbol = next(iter(bars_by_symbol), None)
    gov = {}
    if first_symbol is not None:
        manifest = _dataset_manifest(
            bars_by_symbol[first_symbol],
            funding_by_symbol.get(first_symbol),
            "sol-1h" if bar_hours == 1 else "panel-19x4h",
        )
        gov = append_governance(
            {},
            hypothesis_id=hypothesis.hypothesis_id,
            dataset="sol-1h" if bar_hours == 1 else "panel-19x4h",
            manifest=manifest,
            horizon=hypothesis.prediction_horizon,
            direction=hypothesis.direction_scope,
            model_version="rule-v1",
            feature_version="ohlcv-v1",
            cost_model_version="canonical-v1",
            tests_conducted=1,
            primary_hypothesis_id=None,
            cost_bps=None,
            reasons=reasons,
            snapshot_manifest_id=snapshot_manifest_id,
        )
    return CellResult(
        hypothesis_id=hypothesis.hypothesis_id,
        symbol_set=symbol_set_label or (
            hypothesis.symbol_scope[0]
            if len(hypothesis.symbol_scope) == 1
            else f"panel-{len(hypothesis.symbol_scope)}"
        ),
        horizon=hypothesis.prediction_horizon,
        regime=hypothesis.regime_scope[0],
        direction=hypothesis.direction_scope,
        oos=oos,
        in_sample=in_sample,
        per_symbol_oos=per_symbol,
        certified=certified,
        certification_reasons=reasons,
        governance=gov,
    )


def _with_symbol(hypothesis: StrategyHypothesis, symbol: str) -> StrategyHypothesis:
    from dataclasses import replace

    return replace(hypothesis, symbol_scope=(symbol,))


def _verdict(
    *,
    ci_low: float | None,
    net: float | None,
    sample_count: int,
    min_ci: float,
    min_samples: int,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if ci_low is None:
        reasons.append("CI_UNAVAILABLE")
    elif ci_low < min_ci:
        reasons.append(f"CI_BELOW_THRESHOLD:{ci_low:.2f}")
    if sample_count < min_samples:
        reasons.append(f"INSUFFICIENT_SAMPLE:{sample_count}")
    if net is None or net <= 0:
        reasons.append("NEGATIVE_NET_EDGE")
    return (not reasons, reasons)


def run_wave2a(
    *,
    sol_bars: Sequence[OHLCVBar],
    sol_funding: Sequence[float | None],
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]],
    horizons: tuple[int, ...] = WAVE2A_HORIZONS,
    snapshot_manifest_id: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {}

    # SOL 1h single-symbol.
    sol_hypotheses = []
    for h in horizons:
        sol_hypotheses.extend(
            build_wave2a_hypotheses(
                horizon=h,
                symbols=("SOL/USDT",),
                timeframe="1h",
                research_window="2020-09-14/2026-08-16",
            )
        )
    sol_cells = [
        evaluate_cell(
            hypothesis=hyp,
            bars_by_symbol={"SOL/USDT": list(sol_bars)},
            funding_by_symbol={"SOL/USDT": list(sol_funding)},
            bar_hours=1,
            snapshot_manifest_id=snapshot_manifest_id,
        )
        for hyp in sol_hypotheses
    ]
    out["sol_1h"] = [_cell_to_dict(c) for c in sol_cells]

    # 19-symbol 4h panel.
    panel_hypotheses = []
    for h in horizons:
        panel_hypotheses.extend(
            build_wave2a_hypotheses(
                horizon=h,
                symbols=tuple(sorted(panel.keys())),
                timeframe="4h",
                research_window="2026-04-10/2026-08-20",
            )
        )
    panel_cells = [
        evaluate_cell(
            hypothesis=hyp,
            bars_by_symbol={s: b for s, (b, _) in panel.items()},
            funding_by_symbol={s: f for s, (_, f) in panel.items()},
            bar_hours=4,
            symbol_set_label=f"panel-{len(panel)}x4h",
            snapshot_manifest_id=snapshot_manifest_id,
        )
        for hyp in panel_hypotheses
    ]
    out["panel_19x4h"] = [_cell_to_dict(c) for c in panel_cells]
    return out


def run_phase10c_evaluation(snapshot_dir=None, snapshot_manifest_id=None) -> dict[str, Any]:
    """Full PHASE 10C run: SOL 1h + 19-symbol 4h panel; writes results.json."""
    from sigforge.layer7_evolution.research.validation import (
        load_funding_aligned,
        load_sol_bars,
    )
    from sigforge.layer7_evolution.research.snapshot import resolve_research_paths

    klines_path, funding_path, panel_db = resolve_research_paths(snapshot_dir)
    sol_bars = load_sol_bars(path=klines_path)
    sol_funding = load_funding_aligned(sol_bars, path=funding_path)
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]] = {}
    warnings: list[str] = []
    for symbol in PANEL_SYMBOLS:
        try:
            bars = load_panel_bars(symbol, db_path=panel_db)
            funding_df = ensure_funding_cache(symbol)
            aligned = align_funding(bars, funding_df)
            panel[symbol] = (bars, aligned)
        except Exception as exc:  # noqa: BLE001 - fail closed per symbol
            warnings.append(f"{symbol}: funding unavailable -> excluded ({exc})")
    results = run_wave2a(
        sol_bars=sol_bars,
        sol_funding=sol_funding,
        panel=panel,
        snapshot_manifest_id=snapshot_manifest_id,
    )
    results["warnings"] = warnings
    target = Path("data/phase10c/results.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    return results


def _cell_to_dict(cell: CellResult) -> dict[str, Any]:
    return {
        "hypothesis_id": cell.hypothesis_id,
        "symbol_set": cell.symbol_set,
        "horizon": cell.horizon,
        "regime": cell.regime,
        "direction": cell.direction,
        "oos": cell.oos,
        "in_sample": cell.in_sample,
        "per_symbol_oos": cell.per_symbol_oos,
        "certified": cell.certified,
        "certification_reasons": cell.certification_reasons,
        "governance": cell.governance,
    }
