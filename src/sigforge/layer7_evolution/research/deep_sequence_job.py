"""Run-once PyTorch deep sequence modeling workbench for single-asset intraday OHLCV series.

Strictly separates exploratory sequence modeling from cross-sectional weekly factor panels
and live order execution:
- Uses only causal historical features (returns, candle geometry, ``sigforge.indicators``,
  cyclical time encoding) normalized inside each training fold.
- Enforces chronological expanding walk-forward folds with purge gap ``horizon + 2`` bars
  so future target bars never leak into training scalers or gradients.
- Supports CPU PyTorch GRU, LSTM, and Causal Dilated TCN architectures, exporting OOS scores
  (``signals.json``) that declarative intraday strategies can reference via ``ml_signal``.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr as _cagr,
    max_drawdown as _max_drawdown,
    sortino as _sortino,
)
from sigforge.indicators import OHLCVSeries, atr, dmi, ema, resample_ohlcv, rsi
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
    trial_count_from_ledger,
)
from sigforge.layer7_evolution.research.weekly_discovery import quarter_of

PROTOCOL = "intraday_sequence_wf/1"
ENGINE = "deep_sequence_torch/1"
ARCHITECTURES = ("gru", "lstm", "tcn")
ALLOWED_TIMEFRAMES = (5, 15, 60, 240)
SEQ_LENGTHS = (16, 24, 32, 48, 64)
HORIZONS = (1, 3, 6, 12)
HIDDEN_DIMS = (32, 64)
NUM_LAYERS_CHOICES = (1, 2)
FOLDS_CHOICES = (3, 4, 5)
EPOCHS_CHOICES = (8, 15, 25)
DROPOUTS = (0.1, 0.2, 0.3)
LEARNING_RATES = (0.001, 0.0005)
MAX_SEED = 999
COST_BPS_PER_SIDE = 4.0
FEATURE_NAMES = (
    "ret_1",
    "ret_3",
    "ret_12",
    "hl_range",
    "close_pos",
    "vol_rel_24",
    "ema_spread",
    "rsi_norm",
    "atr_pct",
    "adx_norm",
    "tod_sin",
    "tod_cos",
)


class SpecError(ValueError):
    """Deterministic validation error on a deep sequence model specification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise SpecError("WINDOW", f"{what} must be YYYY-MM-DD") from exc


def check_spec(
    payload: Mapping[str, Any],
    *,
    symbols_meta: Mapping[str, Mapping[str, Any]],
    today: date,
) -> dict[str, Any]:
    """Validate and canonicalize a deep sequence experiment spec without reading future returns."""
    symbol = str(payload.get("symbol") or "").strip().upper()
    if not symbol or symbol not in symbols_meta:
        avail = ", ".join(sorted(symbols_meta)) or "(none)"
        raise SpecError("SYMBOL", f"symbol {symbol!r} has no local klines (1m or 15m/1h/4h); available: {avail}")

    tf = int(payload.get("timeframe_minutes") or 15)
    if tf not in ALLOWED_TIMEFRAMES:
        raise SpecError("TIMEFRAME", f"timeframe_minutes must be one of {ALLOWED_TIMEFRAMES}")

    start, end = _day(payload.get("start"), "start"), _day(payload.get("end"), "end")
    if (end - start).days < 14:
        raise SpecError("WINDOW", "window must span at least 15 days for sequence walk-forward folds")

    bar_source, _ = ibj._pick_source_for_window(symbols_meta[symbol], tf, start, end, today)

    arch = str(payload.get("architecture") or "gru").strip().lower()
    if arch not in ARCHITECTURES:
        raise SpecError("MODEL", f"architecture must be one of {ARCHITECTURES}")

    seq_len = int(payload.get("seq_len") or 32)
    horizon = int(payload.get("horizon_bars") or 3)
    hidden_dim = int(payload.get("hidden_dim") or 32)
    num_layers = int(payload.get("num_layers") or 1)
    n_folds = int(payload.get("n_folds") or 4)
    epochs = int(payload.get("epochs") or 15)
    dropout = float(payload.get("dropout") if payload.get("dropout") is not None else 0.1)
    lr = float(payload.get("lr") if payload.get("lr") is not None else 0.001)
    seed = int(payload.get("seed") or 0)

    checks = [
        (seq_len in SEQ_LENGTHS, "PARAMS", f"seq_len must be one of {SEQ_LENGTHS}"),
        (horizon in HORIZONS, "PARAMS", f"horizon_bars must be one of {HORIZONS}"),
        (hidden_dim in HIDDEN_DIMS, "MODEL", f"hidden_dim must be one of {HIDDEN_DIMS}"),
        (num_layers in NUM_LAYERS_CHOICES, "MODEL", f"num_layers must be one of {NUM_LAYERS_CHOICES}"),
        (n_folds in FOLDS_CHOICES, "WALK_FORWARD", f"n_folds must be one of {FOLDS_CHOICES}"),
        (epochs in EPOCHS_CHOICES, "PARAMS", f"epochs must be one of {EPOCHS_CHOICES}"),
        (any(abs(dropout - d) < 1e-6 for d in DROPOUTS), "MODEL", f"dropout must be one of {DROPOUTS}"),
        (any(abs(lr - x) < 1e-9 for x in LEARNING_RATES), "PARAMS", f"lr must be one of {LEARNING_RATES}"),
        (0 <= seed <= MAX_SEED, "SEED", f"seed must be in [0, {MAX_SEED}]"),
    ]
    for ok, code, msg in checks:
        if not ok:
            raise SpecError(code, msg)

    return {
        "engine": ENGINE,
        "protocol": PROTOCOL,
        "symbol": symbol,
        "timeframe_minutes": tf,
        "bar_source": bar_source,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "architecture": arch,
        "seq_len": seq_len,
        "horizon_bars": horizon,
        "hidden_dim": hidden_dim,
        "num_layers": num_layers,
        "n_folds": n_folds,
        "epochs": epochs,
        "dropout": dropout,
        "lr": lr,
        "seed": seed,
        "cost_bps_per_side": COST_BPS_PER_SIDE,
    }


def coverage_check(data_dir: Path | str, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    """Estimate execution bars available for the sequence spec without reading returns."""
    symbols_meta = ibj.available_symbol_coverages(data_dir)
    sym = spec.get("symbol")
    if sym not in symbols_meta:
        return None
    raw_series, bar_source, src_tf = ibj.load_ohlcv_for_spec(
        data_dir,
        {
            "symbol": spec["symbol"],
            "exec_timeframe_minutes": int(spec["timeframe_minutes"]),
            "bar_source": spec.get("bar_source"),
            "start": spec["start"],
            "end": spec["end"],
        },
    )
    tf = int(spec["timeframe_minutes"])
    ratio = max(1, tf // max(1, src_tf))
    est_bars = len(raw_series) // ratio
    return {
        "bars_raw": len(raw_series),
        "bar_source": bar_source,
        "exec_bars_est": est_bars,
        "min_required_bars": int(spec["seq_len"]) + int(spec["horizon_bars"]) + 180,
    }


def build_causal_features(series: OHLCVSeries) -> tuple[np.ndarray, list[str]]:
    """Construct strictly causal 12-channel OHLCV + indicator matrix of shape ``[T, 12]``."""
    c = np.maximum(series.close.astype(np.float64), 1e-12)
    h = series.high.astype(np.float64)
    lo = series.low.astype(np.float64)
    v = np.maximum(series.volume.astype(np.float64), 0.0)
    n = len(c)

    def lag_log_ret(k: int) -> np.ndarray:
        out = np.zeros(n, dtype=np.float64)
        if n > k:
            out[k:] = np.log(c[k:] / c[:-k]) / math.sqrt(k)
        return out

    hl_range = (h - lo) / c
    span = np.maximum(h - lo, 1e-12)
    close_pos = (c - lo) / span - 0.5

    # Causal 24-bar trailing mean volume
    csum = np.cumsum(v)
    roll_v = np.empty(n, dtype=np.float64)
    for i in range(n):
        j = i - 24
        roll_v[i] = (csum[i] - (csum[j] if j >= 0 else 0.0)) / min(i + 1, 24)
    vol_rel_24 = np.log1p(v) - np.log1p(roll_v)

    ema12 = ema(c, 12)
    ema26 = ema(c, 26)
    ema_spread = np.where(np.isfinite(ema12) & np.isfinite(ema26), (ema12 - ema26) / c, 0.0)

    rsi14 = rsi(c, 14)
    rsi_norm = np.where(np.isfinite(rsi14), (rsi14 - 50.0) / 50.0, 0.0)

    atr14 = atr(h, lo, c, 14)
    atr_pct = np.where(np.isfinite(atr14), atr14 / c, 0.0)

    dmi_res = dmi(h, lo, c, 14, 14)
    adx_norm = np.where(np.isfinite(dmi_res.adx), dmi_res.adx / 100.0, 0.0)

    mins_of_day = ((series.ts // 60_000) % 1440).astype(np.float64)
    angle = 2.0 * math.pi * (mins_of_day / 1440.0)
    tod_sin = np.sin(angle)
    tod_cos = np.cos(angle)

    mat = np.column_stack(
        [
            lag_log_ret(1),
            lag_log_ret(3),
            lag_log_ret(12),
            hl_range,
            close_pos,
            vol_rel_24,
            ema_spread,
            rsi_norm,
            atr_pct,
            adx_norm,
            tod_sin,
            tod_cos,
        ]
    ).astype(np.float32)
    mat = np.nan_to_num(mat, nan=0.0, posinf=0.0, neginf=0.0)
    return mat, list(FEATURE_NAMES)


def _build_forecaster(
    arch: str,
    in_features: int,
    hidden_dim: int,
    num_layers: int,
    dropout: float,
) -> Any:
    """Construct lazy-imported PyTorch GRU / LSTM / Causal Dilated TCN model."""
    import torch
    import torch.nn as nn

    class _CausalConvBlock(nn.Module):
        def __init__(self, in_ch: int, out_ch: int, kernel: int, dilation: int) -> None:
            super().__init__()
            self.pad = (kernel - 1) * dilation
            self.conv = nn.Conv1d(in_ch, out_ch, kernel, padding=self.pad, dilation=dilation)
            self.act = nn.GELU()
            self.drop = nn.Dropout(dropout)
            self.res = nn.Conv1d(in_ch, out_ch, 1) if in_ch != out_ch else nn.Identity()

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out = self.conv(x)
            if self.pad > 0:
                out = out[:, :, :-self.pad]
            return self.drop(self.act(out)) + self.res(x)

    class _SequenceForecaster(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            eff_drop = dropout if num_layers > 1 else 0.0
            if arch == "gru":
                self.rnn: nn.Module = nn.GRU(
                    in_features, hidden_dim, num_layers=num_layers, batch_first=True, dropout=eff_drop
                )
            elif arch == "lstm":
                self.rnn = nn.LSTM(
                    in_features, hidden_dim, num_layers=num_layers, batch_first=True, dropout=eff_drop
                )
            else:
                layers: list[nn.Module] = []
                cur_in = in_features
                for idx in range(max(2, num_layers + 1)):
                    layers.append(_CausalConvBlock(cur_in, hidden_dim, kernel=3, dilation=2**idx))
                    cur_in = hidden_dim
                self.rnn = nn.Sequential(*layers)
            self.norm = nn.LayerNorm(hidden_dim)
            self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(hidden_dim, 1))

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            if arch == "tcn":
                feat = self.rnn(x.transpose(1, 2))[:, :, -1]
            else:
                out, _ = self.rnn(x)
                feat = out[:, -1, :]
            return self.head(self.norm(feat)).squeeze(-1)

    return _SequenceForecaster()


def _rank_corr(a: np.ndarray, b: np.ndarray) -> float | None:
    if len(a) < 10:
        return None
    ra = np.argsort(np.argsort(a)).astype(np.float64)
    rb = np.argsort(np.argsort(b)).astype(np.float64)
    if np.std(ra) < 1e-12 or np.std(rb) < 1e-12:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


def _train_and_predict_fold(
    x_tr: np.ndarray,
    y_tr: np.ndarray,
    x_te: np.ndarray,
    *,
    arch: str,
    hidden_dim: int,
    num_layers: int,
    dropout: float,
    epochs: int,
    lr: float,
    seed: int,
) -> tuple[np.ndarray, list[float]]:
    """Train one fold strictly on ``(x_tr, y_tr)`` and output raw scores on ``x_te``."""
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    torch.manual_seed(seed)
    np.random.seed(seed)

    flat_tr = x_tr.reshape(-1, x_tr.shape[-1])
    mean = flat_tr.mean(axis=0, keepdims=True)
    std = np.maximum(flat_tr.std(axis=0, keepdims=True), 1e-5)

    x_tr_n = np.clip((x_tr - mean) / std, -6.0, 6.0).astype(np.float32)
    x_te_n = np.clip((x_te - mean) / std, -6.0, 6.0).astype(np.float32)

    y_std = max(float(np.std(y_tr)), 1e-5)
    y_tr_n = np.clip(y_tr / y_std, -6.0, 6.0).astype(np.float32)

    model = _build_forecaster(arch, x_tr.shape[-1], hidden_dim, num_layers, dropout)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.SmoothL1Loss()

    batch_size = min(128, max(16, len(x_tr_n) // 16))
    ds = TensorDataset(torch.from_numpy(x_tr_n), torch.from_numpy(y_tr_n))
    gen = torch.Generator().manual_seed(seed)
    loader = DataLoader(ds, batch_size=batch_size, shuffle=True, generator=gen)

    losses: list[float] = []
    model.train()
    for _ in range(epochs):
        total_loss = 0.0
        batches = 0
        for bx, by in loader:
            opt.zero_grad(set_to_none=True)
            pred = model(bx)
            loss = loss_fn(pred, by)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total_loss += float(loss.item())
            batches += 1
        losses.append(round(total_loss / max(1, batches), 5))

    model.eval()
    with torch.no_grad():
        preds = model(torch.from_numpy(x_te_n)).cpu().numpy().astype(np.float64)
    return preds, losses


def _series_slice_sha256(series: OHLCVSeries, *, symbol: str, timeframe_minutes: int) -> str:
    h = hashlib.sha256()
    h.update(f"{symbol.strip().upper()}|{int(timeframe_minutes)}|{len(series)}|".encode())
    h.update(np.ascontiguousarray(series.ts, dtype=np.int64).tobytes())
    h.update(np.ascontiguousarray(series.open, dtype=np.float64).tobytes())
    h.update(np.ascontiguousarray(series.high, dtype=np.float64).tobytes())
    h.update(np.ascontiguousarray(series.low, dtype=np.float64).tobytes())
    h.update(np.ascontiguousarray(series.close, dtype=np.float64).tobytes())
    h.update(np.ascontiguousarray(series.volume, dtype=np.float64).tobytes())
    return h.hexdigest()


def _summarize_baseline_returns(
    pos: np.ndarray, step_y: np.ndarray, *, cost_1x: float, periods_per_year: float
) -> dict[str, float]:
    if len(step_y) == 0:
        return {"sharpe_annualized": 0.0, "total_return_pct": 0.0, "max_drawdown_pct": 0.0}
    prev_p = np.concatenate([[0.0], pos[:-1]])
    turn = np.abs(pos - prev_p)
    rets = pos * step_y - turn * cost_1x
    std = float(np.std(rets, ddof=1)) if len(rets) > 1 else 0.0
    sr = (float(np.mean(rets)) / std * math.sqrt(periods_per_year)) if std > 1e-12 else 0.0
    eq = np.cumprod(1.0 + rets)
    tot_pct = float((eq[-1] - 1.0) * 100.0) if len(eq) else 0.0
    mdd_pct = _max_drawdown(rets.tolist()) * 100.0 if len(rets) else 0.0
    return {
        "sharpe_annualized": round(sr, 3),
        "total_return_pct": round(tot_pct, 3),
        "max_drawdown_pct": round(mdd_pct, 3),
    }


def _evaluate_causal_baselines(
    step_y: np.ndarray, *, cost_1x: float, periods_per_year: float, model_sharpe: float
) -> dict[str, Any]:
    always_long = _summarize_baseline_returns(
        np.ones_like(step_y, dtype=np.float64),
        step_y,
        cost_1x=cost_1x,
        periods_per_year=periods_per_year,
    )
    trailing_pos = np.zeros_like(step_y, dtype=np.float64)
    if len(step_y) > 1:
        trailing_pos[1:] = np.sign(step_y[:-1])
    trailing_sign = _summarize_baseline_returns(
        trailing_pos,
        step_y,
        cost_1x=cost_1x,
        periods_per_year=periods_per_year,
    )
    zero_flat = {"sharpe_annualized": 0.0, "total_return_pct": 0.0, "max_drawdown_pct": 0.0}
    return {
        "always_long": always_long,
        "trailing_sign": trailing_sign,
        "zero_flat": zero_flat,
        "excess_sharpe_vs_always_long": round(model_sharpe - always_long["sharpe_annualized"], 3),
        "excess_sharpe_vs_trailing_sign": round(model_sharpe - trailing_sign["sharpe_annualized"], 3),
        "beats_always_long": bool(model_sharpe > always_long["sharpe_annualized"]),
        "beats_trailing_sign": bool(model_sharpe > trailing_sign["sharpe_annualized"]),
    }


def run_spec(
    data_dir: Path | str,
    record_id: str,
    name: str,
    spec: Mapping[str, Any],
    spec_sha256: str,
    *,
    now: datetime | None = None,
    series_override: OHLCVSeries | None = None,
) -> tuple[dict[str, Any], list[ExplorationRecord], dict[str, Any]]:
    """Execute purged walk-forward PyTorch training and return result, ledger record, and OOS signals."""
    now = now or datetime.now(timezone.utc)
    if spec.get("engine") != ENGINE:
        raise SpecError("ENGINE", f"spec engine {spec.get('engine')!r} is not {ENGINE}")

    tf = int(spec["timeframe_minutes"])
    if series_override is not None:
        raw_series = series_override
    else:
        raw_series, _, _ = ibj.load_ohlcv_for_spec(
            data_dir,
            {
                "symbol": spec["symbol"],
                "exec_timeframe_minutes": tf,
                "bar_source": spec.get("bar_source"),
                "start": spec["start"],
                "end": spec["end"],
            },
        )
    series = raw_series if raw_series.timeframe_minutes == tf else resample_ohlcv(raw_series, tf)

    seq_len = int(spec["seq_len"])
    horizon = int(spec["horizon_bars"])
    n_folds = int(spec["n_folds"])
    cost_1x = float(spec.get("cost_bps_per_side", COST_BPS_PER_SIDE)) / 10_000.0

    feat_mat, feat_names = build_causal_features(series)
    closes = np.maximum(series.close.astype(np.float64), 1e-12)
    n_total = len(series)

    # First index after indicator warmup (26 bars) & seq_len, leaving room for horizon label
    warmup = max(26, seq_len - 1)
    max_t = n_total - horizon - 1
    if max_t - warmup < 120:
        raise SpecError("WINDOW", f"only {max(0, max_t - warmup)} usable sequence samples after warmup; need >= 120")

    windows_x: list[np.ndarray] = []
    targets_y: list[float] = []
    sample_ts: list[int] = []
    for t in range(warmup, max_t + 1):
        windows_x.append(feat_mat[t - seq_len + 1 : t + 1])
        targets_y.append(math.log(closes[t + horizon] / closes[t]))
        sample_ts.append(int(series.ts[t]))

    x_all = np.asarray(windows_x, dtype=np.float32)
    y_all = np.asarray(targets_y, dtype=np.float64)
    ts_all = np.asarray(sample_ts, dtype=np.int64)
    n_samples = len(y_all)

    purge = horizon + 2
    chunk = n_samples // (n_folds + 1)
    if chunk < 30:
        raise SpecError("WALK_FORWARD", f"samples per fold ({chunk}) < 30; widen window or decrease n_folds")

    all_preds: list[np.ndarray] = []
    all_targets: list[np.ndarray] = []
    all_ts: list[int] = []
    fold_rows: list[dict[str, Any]] = []
    last_losses: list[float] = []

    for f_idx in range(1, n_folds + 1):
        tr_end = max(1, f_idx * chunk - purge)
        te_start = f_idx * chunk
        te_end = n_samples if f_idx == n_folds else (f_idx + 1) * chunk
        if tr_end < 40 or te_end - te_start < 15:
            continue

        preds, losses = _train_and_predict_fold(
            x_all[:tr_end],
            y_all[:tr_end],
            x_all[te_start:te_end],
            arch=str(spec["architecture"]),
            hidden_dim=int(spec["hidden_dim"]),
            num_layers=int(spec["num_layers"]),
            dropout=float(spec["dropout"]),
            epochs=int(spec["epochs"]),
            lr=float(spec["lr"]),
            seed=int(spec["seed"]) + f_idx,
        )
        y_te = y_all[te_start:te_end]
        te_ts = ts_all[te_start:te_end]

        rank_ic = _rank_corr(preds, y_te)
        dir_pred = np.sign(preds)
        nz = np.abs(y_te) > 1e-12
        hit = float(np.mean(dir_pred[nz] == np.sign(y_te[nz]))) if np.any(nz) else 0.0

        # Non-overlapping H-bar period steps for realistic turnover & Sharpe estimation
        step_idx = np.arange(0, len(y_te), horizon)
        pos = np.tanh(preds[step_idx])
        ret_gross = pos * y_te[step_idx]
        prev_pos = np.concatenate([[0.0], pos[:-1]])
        turnover = np.abs(pos - prev_pos)
        ret_1x = ret_gross - turnover * cost_1x
        ret_2x = ret_gross - turnover * (2.0 * cost_1x)

        fold_rows.append(
            {
                "fold": f_idx,
                "train_samples": int(tr_end),
                "test_samples": int(len(y_te)),
                "test_start": datetime.fromtimestamp(int(te_ts[0]) / 1000.0, tz=timezone.utc).isoformat(),
                "test_end": datetime.fromtimestamp(int(te_ts[-1]) / 1000.0, tz=timezone.utc).isoformat(),
                "rank_ic": round(rank_ic, 4) if rank_ic is not None else None,
                "hit_rate": round(hit, 4),
                "net_return_1x_pct": round(float(np.sum(ret_1x) * 100.0), 3),
                "net_return_2x_pct": round(float(np.sum(ret_2x) * 100.0), 3),
                "final_train_loss": losses[-1] if losses else None,
            }
        )
        all_preds.append(preds)
        all_targets.append(y_te)
        all_ts.extend(int(x) for x in te_ts)
        last_losses = losses

    if not all_preds:
        raise SpecError("WALK_FORWARD", "no valid walk-forward fold produced predictions")

    cat_pred = np.concatenate(all_preds)
    cat_y = np.concatenate(all_targets)
    overall_ic = _rank_corr(cat_pred, cat_y)
    nz_all = np.abs(cat_y) > 1e-12
    overall_hit = float(np.mean(np.sign(cat_pred[nz_all]) == np.sign(cat_y[nz_all]))) if np.any(nz_all) else 0.0

    # Aggregate stepped OOS performance across entire OOS span
    steps = np.arange(0, len(cat_y), horizon)
    pos_all = np.tanh(cat_pred[steps])
    prev_p = np.concatenate([[0.0], pos_all[:-1]])
    turn = np.abs(pos_all - prev_p)
    step_1x = pos_all * cat_y[steps] - turn * cost_1x
    step_2x = pos_all * cat_y[steps] - turn * (2.0 * cost_1x)

    periods_per_year = (365.0 * 1440.0) / max(1, tf * horizon)
    std_1x = float(np.std(step_1x, ddof=1)) if len(step_1x) > 1 else 0.0
    sharpe = (float(np.mean(step_1x)) / std_1x * math.sqrt(periods_per_year)) if std_1x > 1e-12 else 0.0
    sortino_val = _sortino(step_1x.tolist(), periods_per_year=periods_per_year)
    cagr_val = _cagr(step_1x.tolist(), periods_per_year=periods_per_year)

    eq_1x = np.cumprod(1.0 + step_1x) if len(step_1x) else np.array([], dtype=np.float64)
    eq_2x = np.cumprod(1.0 + step_2x) if len(step_2x) else np.array([], dtype=np.float64)
    cum_1x = (eq_1x - 1.0) * 100.0
    cum_2x = (eq_2x - 1.0) * 100.0
    max_dd = _max_drawdown(step_1x.tolist()) * 100.0 if len(step_1x) else 0.0
    additive_1x_pct = float(np.sum(step_1x) * 100.0) if len(step_1x) else 0.0

    stride = max(1, len(steps) // 160)
    equity_curve = [
        {
            "ts": int(all_ts[steps[i]]),
            "cum_1x_pct": round(float(cum_1x[i]), 3),
            "cum_2x_pct": round(float(cum_2x[i]), 3),
        }
        for i in range(0, len(steps), stride)
    ]

    metrics_semantics = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="crypto_24x7_bars",
        periods_per_year=periods_per_year,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="compounded_period_returns",
        notes="non-overlapping H-bar tanh(pred) stepped returns",
    )

    summary = {
        "architecture": spec["architecture"],
        "symbol": spec["symbol"],
        "timeframe_minutes": tf,
        "oos_bars": int(len(cat_y)),
        "oos_steps": int(len(steps)),
        "n_folds": len(fold_rows),
        "rank_ic": round(overall_ic, 4) if overall_ic is not None else None,
        "hit_rate": round(overall_hit, 4),
        "sharpe_annualized": round(sharpe, 3),
        "sortino_annualized": round(sortino_val, 3) if sortino_val is not None else None,
        "cagr": round(cagr_val, 6) if cagr_val is not None else None,
        "total_return_pct": round(float(cum_1x[-1]) if len(cum_1x) else 0.0, 3),
        "total_return_2x_pct": round(float(cum_2x[-1]) if len(cum_2x) else 0.0, 3),
        "additive_return_pct": round(additive_1x_pct, 3),
        "max_drawdown_pct": round(max_dd, 3),
        "final_train_loss": last_losses[-1] if last_losses else None,
        "metrics_semantics": metrics_semantics.to_dict(),
    }

    input_lineage = {
        "logical_dataset_hash": _series_slice_sha256(
            series, symbol=str(spec["symbol"]), timeframe_minutes=tf
        ),
        "bars": int(len(series)),
        "first_ts_ms": int(series.ts[0]) if len(series) else None,
        "last_ts_ms": int(series.ts[-1]) if len(series) else None,
        "bar_source": str(spec.get("bar_source") or ""),
        "timeframe_minutes": tf,
    }
    baseline_comparison = _evaluate_causal_baselines(
        cat_y[steps],
        cost_1x=cost_1x,
        periods_per_year=periods_per_year,
        model_sharpe=round(sharpe, 3),
    )

    result = {
        "record_id": record_id,
        "kind": "deep_sequence",
        "name": name,
        "research_only": True,
        "authorizes_orders": False,
        "stat_kind": "EXPLORATORY",
        "spec": dict(spec),
        "spec_sha256": spec_sha256,
        "evaluated_at": now.isoformat(),
        "features": feat_names,
        "summary": summary,
        "per_fold": fold_rows,
        "loss_curve": [{"epoch": i + 1, "loss": val} for i, val in enumerate(last_losses)],
        "equity_curve": equity_curve,
        "input_lineage": input_lineage,
        "baseline_comparison": baseline_comparison,
        "validation_diagnostics": single_run_validation_diagnostics(
            step_1x.tolist(),
            number_of_trials=trial_count_from_ledger(data_dir, kind="deep_sequence", record_id=record_id),
            trial_count_source="LEDGER_KIND_PLUS_CURRENT:deep_sequence",
            purge_gap=horizon + 2,
            post_test_embargo="NOT_APPLICABLE",
        ),
    }

    record = ExplorationRecord(
        exploration_id=f"{record_id}:{spec_sha256[:12]}",
        unit_id=record_id,
        utc_day=now.date().isoformat(),
        description=f"deep sequence walk-forward ({spec['architecture']} {spec['symbol']} {tf}m): {name}",
        outcome="RECORDED",
        parameters={
            "kind": "deep_sequence",
            "record_id": record_id,
            "spec_sha256": spec_sha256,
            "quarter": quarter_of(now.date()),
            "symbol": spec["symbol"],
            "architecture": spec["architecture"],
            "timeframe_minutes": tf,
            "seq_len": seq_len,
            "horizon_bars": horizon,
            "seed": spec["seed"],
        },
        exploratory_stat={"stat_kind": "EXPLORATORY", **summary},
    )

    signals_payload = {
        "record_id": record_id,
        "spec_sha256": spec_sha256,
        "symbol": spec["symbol"],
        "timeframe_minutes": tf,
        "architecture": spec["architecture"],
        "signals": {str(all_ts[i]): round(float(cat_pred[i]), 6) for i in range(len(cat_pred))},
    }
    return result, [record], signals_payload
