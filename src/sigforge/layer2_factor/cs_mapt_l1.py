"""L1 cross-sectional factor statistics research engine (FACTOR_STATISTICS_ONLY).

Strictly causal, read-only statistical evaluation of cross-sectional factors on
real closed bars. Does not simulate fills, margin, or economic PnL and never
authorizes orders, certification, or promotion to L3.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np
from scipy.stats import false_discovery_control

from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer2_factor.ic import spearman
from sigforge.layer2_factor.multiscale import (
    EPSILON,
    HOUR,
    WINDOWS_HOURS,
    DailyClose,
    FactorFrame,
    SectorMembership,
    compute_factor_frame,
    mean_rank_score,
    standardize,
)
from sigforge.layer2_factor.multiscale_research import (
    GROUPS,
    HORIZONS_H,
    MIN_ASSETS,
    HorizonLabel,
    SectionStatistics,
    evaluate_cross_section,
    factor_dependence,
)

VERSION = "cs_mapt_l1_factor_stats/1"
CORE_FACTORS = ("csmom_5d", "F1", "F2", "F3", "F5", "F6", "F7", "F8")
ALL_SUPPORTED_FACTORS = (
    "csmom_5d",
    "F1",
    "F2",
    "F3",
    "F4",
    "F5",
    "F6",
    "F7",
    "F8",
    "F8_signed",
    "A07_MINIMAL",
    "A07_ER",
    "A05_REF",
    "A06_EQ8",
)
_COMPOSITE_WEIGHTS: Mapping[str, Mapping[str, int]] = {
    "A07_MINIMAL": {"F1": 1, "F3": 1},
    "A07_ER": {"F1": 1, "F3": 1, "F7": 1},
    "A05_REF": dict(zip(WINDOWS_HOURS, (25, 20, 15, 10, 5, 10, 10, 5), strict=True)),
    "A06_EQ8": dict.fromkeys(WINDOWS_HOURS, 1),
}


@dataclass(frozen=True)
class FoldSpec:
    name: str
    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        if (not self.name.strip() or type(self.start_ms) is not int or type(self.end_ms) is not int
                or self.start_ms % DAY_MS or self.end_ms % DAY_MS or self.start_ms >= self.end_ms):
            raise ValueError("INVALID_L1_FOLD_SPEC")


def resample_minutes_to_hourly(
    ts: np.ndarray,
    open_: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    volume: np.ndarray,
    quote_volume: np.ndarray,
    taker_buy_volume: np.ndarray | None = None,
) -> OHLCVSeries:
    """Aggregate strictly complete 60-minute UTC buckets into hourly bars.

    Incomplete hours, non-contiguous timestamps, or non-finite/non-positive OHLC
    bars are dropped rather than gap-filled. Zero-volume minutes remain intact
    for honest downstream exclusion by ``multiscale._window``.
    """
    ts = np.asarray(ts, dtype=np.int64)
    if ts.ndim != 1 or len(ts) < 60:
        raise ValueError("INSUFFICIENT_MINUTE_BARS")
    if np.any(np.diff(ts) <= 0) or np.any(ts % MINUTE_MS != 0):
        raise ValueError("NON_MONOTONIC_OR_UNALIGNED_MINUTE_TS")
    arrays = [
        np.asarray(open_, dtype=np.float64),
        np.asarray(high, dtype=np.float64),
        np.asarray(low, dtype=np.float64),
        np.asarray(close, dtype=np.float64),
        np.asarray(volume, dtype=np.float64),
        np.asarray(quote_volume, dtype=np.float64),
    ]
    tbv = None if taker_buy_volume is None else np.asarray(taker_buy_volume, dtype=np.float64)
    if any(a.shape != ts.shape for a in arrays) or (tbv is not None and tbv.shape != ts.shape):
        raise ValueError("MISMATCHED_MINUTE_ARRAY_SHAPES")
    o, h, l, c, v, qv = arrays
    hour_keys = (ts // HOUR) * HOUR
    uniq_hours, start_idx, counts = np.unique(hour_keys, return_index=True, return_counts=True)
    h_ts, h_o, h_h, h_l, h_c, h_v, h_qv = [], [], [], [], [], [], []
    h_tbv = [] if tbv is not None else None
    for hour_start, idx, cnt in zip(uniq_hours, start_idx, counts, strict=True):
        if cnt != 60:
            continue
        sl = slice(int(idx), int(idx) + 60)
        if int(ts[sl.start]) != int(hour_start) or int(ts[sl.stop - 1]) != int(hour_start) + 59 * MINUTE_MS:
            continue
        so, sh, sl_, sc, sv, sqv = o[sl], h[sl], l[sl], c[sl], v[sl], qv[sl]
        if not (np.isfinite(so).all() and np.isfinite(sh).all() and np.isfinite(sl_).all()
                and np.isfinite(sc).all() and np.isfinite(sv).all() and np.isfinite(sqv).all()):
            continue
        if np.any(sl_ <= 0) or np.any(sv < 0) or np.any(sqv < 0):
            continue
        if tbv is not None:
            st = tbv[sl]
            if not np.isfinite(st).all() or np.any(st < 0) or np.any(st > sv + 1e-12):
                continue
            h_tbv.append(float(np.minimum(st, sv).sum()))
        h_ts.append(int(hour_start))
        h_o.append(float(so[0]))
        h_h.append(float(sh.max()))
        h_l.append(float(sl_.min()))
        h_c.append(float(sc[-1]))
        h_v.append(float(sv.sum()))
        h_qv.append(float(sqv.sum()))
    if not h_ts:
        raise ValueError("NO_COMPLETE_HOURLY_BUCKETS")
    return OHLCVSeries(
        ts=np.asarray(h_ts, dtype=np.int64),
        open=np.asarray(h_o, dtype=np.float64),
        high=np.asarray(h_h, dtype=np.float64),
        low=np.asarray(h_l, dtype=np.float64),
        close=np.asarray(h_c, dtype=np.float64),
        volume=np.asarray(h_v, dtype=np.float64),
        timeframe_minutes=60,
        quote_volume=np.asarray(h_qv, dtype=np.float64),
        taker_buy_volume=None if h_tbv is None else np.asarray(h_tbv, dtype=np.float64),
    )


def extract_factor_column(frame: FactorFrame, factor_id: str) -> tuple[dict[str, float], str]:
    """Extract one causal factor cross-section from a ``FactorFrame``."""
    if factor_id not in ALL_SUPPORTED_FACTORS:
        raise ValueError(f"UNKNOWN_L1_FACTOR:{factor_id}")
    names = sorted(frame.values)
    if factor_id == "csmom_5d":
        col = {
            s: float(frame.details[s]["log_return_120h"])
            for s in names
            if "log_return_120h" in frame.details[s] and math.isfinite(frame.details[s]["log_return_120h"])
        }
        return col, "OK" if col else "WARMUP_OR_MISSING"
    if factor_id == "F8_signed":
        col = {
            s: float(frame.details[s]["signed_stability"])
            for s in names
            if "signed_stability" in frame.details[s] and math.isfinite(frame.details[s]["signed_stability"])
        }
        return col, "OK" if col else "WARMUP_OR_MISSING"
    if factor_id in WINDOWS_HOURS:
        col = {
            s: float(frame.values[s][factor_id])
            for s in names
            if (frame.status[s].get(factor_id) == "OK"
                and frame.values[s].get(factor_id) is not None
                and math.isfinite(float(frame.values[s][factor_id])))
        }
        if col:
            return col, "OK"
        reasons = sorted({frame.status[s].get(factor_id, "MISSING") for s in names})
        return {}, reasons[0] if len(reasons) == 1 else "UNAVAILABLE"
    weights = _COMPOSITE_WEIGHTS[factor_id]
    complete: dict[str, dict[str, float]] = {}
    for s in names:
        if "F3" in weights and s == frame.benchmark:
            continue
        row: dict[str, float] = {}
        for fid in weights:
            val = frame.details[s].get("signed_stability") if fid == "F8" else frame.values[s].get(fid)
            st = frame.status[s].get(fid, "MISSING")
            if st != "OK" or val is None or not math.isfinite(float(val)):
                break
            row[fid] = float(val)
        else:
            complete[s] = row
    if factor_id in ("A05_REF", "A06_EQ8") and (
        not complete or any(s not in complete and s != frame.benchmark for s in names)
    ):
        return {}, "BLOCKED_INCOMPLETE_FACTORS"
    if not complete:
        return {}, "INSUFFICIENT_DATA"
    std_cols: dict[str, dict[str, float]] = {}
    for fid in weights:
        c = standardize({s: r[fid] for s, r in complete.items()}, method=frame.standardization)
        if not c:
            return {}, "UNINFORMATIVE_FACTOR"
        std_cols[fid] = c
    total = sum(weights.values())
    out: dict[str, float] = {}
    for s in sorted(complete):
        if frame.standardization == "rank":
            out[s] = mean_rank_score([std_cols[f][s] for f in weights], len(complete), tuple(weights.values()))
        else:
            out[s] = math.fsum(std_cols[f][s] * weights[f] / total for f in weights)
    return out, "OK"


def build_causal_frames(
    hourly_by_symbol: Mapping[str, OHLCVSeries],
    decision_days_utc_ms: Sequence[int],
    *,
    rosters_by_day_ms: Mapping[int, Sequence[str]] | None = None,
    benchmark: str = "BTCUSDT",
    sectors: Sequence[SectorMembership] = (),
    standardization: str = "rank",
    daily_closes: Sequence[DailyClose] | None = None,
    snapshot_sha_by_day_ms: Mapping[int, str] | None = None,
) -> list[FactorFrame]:
    """Build strictly causal UTC daily ``FactorFrame`` objects at ``T + 60s``."""
    frames: list[FactorFrame] = []
    for day_ms in sorted(decision_days_utc_ms):
        if type(day_ms) is not int or day_ms % DAY_MS != 0:
            raise ValueError("INVALID_UTC_DAY_BOUNDARY")
        as_of_ms = day_ms + MINUTE_MS
        if rosters_by_day_ms is not None:
            members = sorted(set(rosters_by_day_ms[day_ms]))
            subset = {s: hourly_by_symbol[s] for s in members if s in hourly_by_symbol}
        else:
            subset = dict(hourly_by_symbol)
        snap_sha = None if snapshot_sha_by_day_ms is None else snapshot_sha_by_day_ms.get(day_ms)
        frames.append(
            compute_factor_frame(
                subset,
                as_of_ms,
                benchmark=benchmark,
                sectors=sectors,
                snapshot_sha256=snap_sha,
                standardization=standardization,
                daily_closes=daily_closes,
            )
        )
    return frames


def build_forward_labels(
    frames: Sequence[FactorFrame],
    minute_ts_by_symbol: Mapping[str, np.ndarray],
    minute_open_by_symbol: Mapping[str, np.ndarray],
    *,
    horizons_h: Sequence[int] = HORIZONS_H,
    entry_delay_minutes: int = 1,
    evaluated_at_ms: int,
    label_availability_lag_ms: int = 0,
) -> list[HorizonLabel]:
    """Build causal executable-open forward simple return labels from real 1m bars.

    Entry occurs strictly after decision ``T + 60s`` at ``T + (1 + delay) * 60s``.
    Labels whose exit or availability exceeds ``evaluated_at_ms`` are excluded.
    """
    if type(entry_delay_minutes) is not int or not 1 <= entry_delay_minutes <= 60:
        raise ValueError("INVALID_ENTRY_DELAY_MINUTES")
    if type(evaluated_at_ms) is not int or evaluated_at_ms < 0:
        raise ValueError("INVALID_EVALUATED_AT_MS")
    if type(label_availability_lag_ms) is not int or label_availability_lag_ms < 0:
        raise ValueError("INVALID_AVAILABILITY_LAG")
    delay_ms = entry_delay_minutes * MINUTE_MS
    labels: list[HorizonLabel] = []
    for frame in frames:
        decision_ms = frame.as_of_ms
        entry_ms = decision_ms + delay_ms
        for sym in sorted(frame.values):
            ts = minute_ts_by_symbol.get(sym)
            op = minute_open_by_symbol.get(sym)
            if ts is None or op is None or len(ts) == 0:
                continue
            i_entry = int(np.searchsorted(ts, entry_ms))
            if i_entry >= len(ts) or int(ts[i_entry]) != entry_ms:
                continue
            p_entry = float(op[i_entry])
            if not math.isfinite(p_entry) or p_entry <= 0:
                continue
            for h in horizons_h:
                exit_ms = entry_ms + int(h) * HOUR
                avail_ms = exit_ms + label_availability_lag_ms
                if avail_ms > evaluated_at_ms:
                    continue
                i_exit = int(np.searchsorted(ts, exit_ms))
                if i_exit >= len(ts) or int(ts[i_exit]) != exit_ms:
                    continue
                p_exit = float(op[i_exit])
                if not math.isfinite(p_exit) or p_exit <= 0:
                    continue
                labels.append(
                    HorizonLabel(
                        symbol=sym,
                        decision_ms=decision_ms,
                        entry_ms=entry_ms,
                        exit_ms=exit_ms,
                        available_at_ms=avail_ms,
                        entry_price=p_entry,
                        exit_price=p_exit,
                        frame_sha256=frame.data_sha256,
                    )
                )
    return labels


def _autocorr(values: np.ndarray, max_lag: int = 7) -> dict[str, float | None]:
    n = len(values)
    out: dict[str, float | None] = {}
    if n < 3:
        return {str(k): None for k in range(1, max_lag + 1)}
    centered = values - values.mean()
    denom = float(centered @ centered)
    for lag in range(1, max_lag + 1):
        if lag >= n - 1 or denom <= EPSILON:
            out[str(lag)] = None
        else:
            out[str(lag)] = float((centered[:-lag] @ centered[lag:]) / denom)
    return out


def _effective_sample_size(values: np.ndarray, max_lag: int = 7) -> float | None:
    n = len(values)
    if n < 3:
        return None
    acf = _autocorr(values, max_lag=min(max_lag, n - 2))
    weighted = 0.0
    for lag_str, rho in acf.items():
        if rho is None or not math.isfinite(rho):
            continue
        lag = int(lag_str)
        bartlett = 1.0 - lag / (max_lag + 1.0)
        weighted += 2.0 * bartlett * rho
    factor = max(1.0, 1.0 + weighted)
    return float(n / factor)


def _moving_block_indices(n: int, block_days: int, draws: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n_blocks = (n + block_days - 1) // block_days
    starts = rng.integers(0, n - block_days + 1, size=(draws, n_blocks))
    return (starts[:, :, None] + np.arange(block_days)).reshape(draws, -1)[:, :n]


def _bootstrap_mean_stats(
    daily_series: np.ndarray,
    valid_mask: np.ndarray,
    indices: np.ndarray | None,
) -> dict[str, Any]:
    vals = daily_series[valid_mask]
    n_valid = int(vals.size)
    if n_valid == 0:
        return {
            "valid_days": 0,
            "mean": None,
            "std": None,
            "icir": None,
            "icir_annualized_365": None,
            "acf": _autocorr(vals),
            "n_eff": None,
            "ci95": None,
            "p_value_two_sided": None,
            "p_value_one_sided_pos": None,
        }
    mean = float(vals.mean())
    std = float(vals.std(ddof=1)) if n_valid >= 2 else None
    icir = (mean / std) if (std is not None and std > EPSILON) else None
    icir_ann = (icir * math.sqrt(365.0)) if icir is not None else None
    ci95 = None
    p_two = None
    p_pos = None
    if indices is not None and n_valid >= 10:
        sampled_vals = daily_series[indices]
        sampled_mask = valid_mask[indices]
        counts = sampled_mask.sum(axis=1)
        if np.all(counts > 0):
            boot_means = np.where(sampled_mask, sampled_vals, 0.0).sum(axis=1) / counts
            lo, hi = np.quantile(boot_means, [0.025, 0.975])
            ci95 = [float(lo), float(hi)]
            centered = boot_means - mean
            draws = len(boot_means)
            p_pos = float((1 + np.count_nonzero(centered >= mean)) / (draws + 1))
            p_two = float((1 + np.count_nonzero(np.abs(centered) >= abs(mean))) / (draws + 1))
    return {
        "valid_days": n_valid,
        "mean": mean,
        "std": std,
        "icir": icir,
        "icir_annualized_365": icir_ann,
        "acf": _autocorr(vals),
        "n_eff": _effective_sample_size(vals),
        "ci95": ci95,
        "p_value_two_sided": p_two,
        "p_value_one_sided_pos": p_pos,
    }


def _evaluate_window(
    frames: Sequence[FactorFrame],
    observed_by_day_h: Mapping[tuple[int, int], Mapping[str, float]],
    factors: Sequence[str],
    horizons_h: Sequence[int],
    *,
    block_days: int,
    draws: int,
    seed: int,
    fdr_alpha: float,
    primary_horizon_h: int,
) -> dict[str, Any]:
    ordered_frames = sorted(frames, key=lambda f: f.bar_end_ms)
    n_days = len(ordered_frames)
    indices = (
        _moving_block_indices(n_days, block_days, draws, seed)
        if n_days >= 2 * block_days
        else None
    )
    by_factor: dict[str, dict[str, Any]] = {}
    p_family_rank: dict[str, float] = {}
    for fid in factors:
        horizon_reports: dict[str, Any] = {}
        decay_curve: list[dict[str, Any]] = []
        unavailable_reasons: dict[str, int] = {}
        for h in horizons_h:
            ic_arr = np.zeros(n_days, dtype=np.float64)
            ic_ok = np.zeros(n_days, dtype=bool)
            ric_arr = np.zeros(n_days, dtype=np.float64)
            ric_ok = np.zeros(n_days, dtype=bool)
            q_sums = [[] for _ in range(GROUPS)]
            monos: list[float] = []
            statuses: dict[str, int] = {}
            daily_records: list[dict[str, Any]] = []
            for idx, frame in enumerate(ordered_frames):
                col, col_status = extract_factor_column(frame, fid)
                if col_status != "OK":
                    unavailable_reasons[col_status] = unavailable_reasons.get(col_status, 0) + 1
                    statuses[col_status] = statuses.get(col_status, 0) + 1
                    continue
                obs = observed_by_day_h.get((frame.bar_end_ms, h), {})
                sec: SectionStatistics = evaluate_cross_section(col, obs)
                statuses[sec.status] = statuses.get(sec.status, 0) + 1
                if sec.ic is not None and math.isfinite(sec.ic):
                    ic_arr[idx] = sec.ic
                    ic_ok[idx] = True
                if sec.rank_ic is not None and math.isfinite(sec.rank_ic):
                    ric_arr[idx] = sec.rank_ic
                    ric_ok[idx] = True
                if sec.quartile_returns and len(sec.quartile_returns) == GROUPS:
                    for g_idx, q_ret in enumerate(sec.quartile_returns):
                        if q_ret is not None and math.isfinite(q_ret):
                            q_sums[g_idx].append(float(q_ret))
                if sec.monotonicity is not None and math.isfinite(sec.monotonicity):
                    monos.append(float(sec.monotonicity))
                daily_records.append({
                    "day_ms": frame.bar_end_ms,
                    "n": sec.n,
                    "eligible": sec.eligible,
                    "status": sec.status,
                    "ic": sec.ic,
                    "rank_ic": sec.rank_ic,
                })
            ic_stats = _bootstrap_mean_stats(ic_arr, ic_ok, indices)
            ric_stats = _bootstrap_mean_stats(ric_arr, ric_ok, indices)
            q_means = [float(math.fsum(g) / len(g)) if g else None for g in q_sums]
            q_spread = (
                float(q_means[-1] - q_means[0])
                if q_means[0] is not None and q_means[-1] is not None
                else None
            )
            overall_mono = (
                None if None in q_means else float(spearman(list(range(GROUPS)), [float(x) for x in q_means]))
            )
            if h == primary_horizon_h and ric_stats["p_value_two_sided"] is not None:
                p_family_rank[fid] = float(ric_stats["p_value_two_sided"])
            horizon_reports[f"{h}h"] = {
                "horizon_h": h,
                "total_days": n_days,
                "status_counts": statuses,
                "ic": ic_stats,
                "rank_ic": ric_stats,
                "quartile_mean_returns": q_means,
                "quartile_spread_q4_minus_q1": q_spread,
                "mean_daily_monotonicity": float(math.fsum(monos) / len(monos)) if monos else None,
                "overall_quartile_monotonicity": overall_mono,
                "daily_series": daily_records,
            }
            decay_curve.append({
                "horizon_h": h,
                "valid_days": ric_stats["valid_days"],
                "mean_ic": ic_stats["mean"],
                "mean_rank_ic": ric_stats["mean"],
                "icir": ic_stats["icir"],
                "rank_icir": ric_stats["icir"],
                "q4_minus_q1": q_spread,
            })
        by_factor[fid] = {
            "factor_id": fid,
            "horizons": horizon_reports,
            "decay": decay_curve,
            "unavailable_reasons": unavailable_reasons,
        }

    # BY-FDR across all evaluated factors with valid primary-horizon p-values
    fdr_adjusted: dict[str, float | None] = {fid: None for fid in factors}
    if p_family_rank:
        names = sorted(p_family_rank)
        adj = false_discovery_control([p_family_rank[k] for k in names], method="by")
        for k, v in zip(names, adj, strict=True):
            fdr_adjusted[k] = float(v)
    for fid in factors:
        by_factor[fid]["primary_horizon_h"] = primary_horizon_h
        by_factor[fid]["rank_ic_by_fdr_p"] = fdr_adjusted[fid]
        by_factor[fid]["fdr_alpha"] = fdr_alpha

    # Pairwise cross-sectional Spearman correlation matrix across all evaluated factors
    pair_rhos: dict[tuple[str, str], list[float]] = {pair: [] for pair in combinations(factors, 2)}
    vif_samples: dict[str, list[float]] = {}
    cond_samples: list[float] = []
    native_factors = [f for f in factors if f in WINDOWS_HOURS]
    for frame in ordered_frames:
        cols = {fid: extract_factor_column(frame, fid)[0] for fid in factors}
        for a, b in pair_rhos:
            sec = evaluate_cross_section(cols[a], cols[b])
            if sec.rank_ic is not None and math.isfinite(sec.rank_ic):
                pair_rhos[(a, b)].append(float(sec.rank_ic))
        if len(native_factors) >= 2:
            active_native = [f for f in native_factors if len(cols[f]) >= MIN_ASSETS]
            if len(active_native) >= 2:
                dep = factor_dependence(frame, active_native)
                if dep["status"] == "OK":
                    cond_samples.append(float(dep["condition"]))
                    for k, v in dep["vif"].items():
                        vif_samples.setdefault(k, []).append(float(v))

    corr_matrix: dict[str, dict[str, float | None]] = {
        a: {b: (1.0 if a == b else None) for b in factors} for a in factors
    }
    for (a, b), rhos in pair_rhos.items():
        val = float(math.fsum(rhos) / len(rhos)) if rhos else None
        corr_matrix[a][b] = val
        corr_matrix[b][a] = val

    return {
        "decision_days": n_days,
        "factors": by_factor,
        "correlation_matrix_spearman": corr_matrix,
        "collinearity": {
            "mean_vif": {k: float(math.fsum(v) / len(v)) for k, v in sorted(vif_samples.items())},
            "median_condition_number": float(np.median(cond_samples)) if cond_samples else None,
            "evaluated_days": len(cond_samples),
        },
    }


def evaluate_l1_study(
    frames: Sequence[FactorFrame],
    labels: Sequence[HorizonLabel],
    *,
    factors: Sequence[str] = CORE_FACTORS,
    horizons_h: Sequence[int] = HORIZONS_H,
    folds: Sequence[FoldSpec] = (),
    evaluated_at_ms: int,
    entry_delay_minutes: int = 1,
    primary_horizon_h: int = 168,
    block_days: int = 8,
    draws: int = 2000,
    seed: int = 20261218,
    fdr_alpha: float = 0.10,
    universe_disclosure: str = "FIXED_COHORT_20_SURVIVORSHIP_DISCLOSED",
    clock_disclosure: str = "BAR_CLOSE_PROXY_NOT_OBSERVED_RECEIPT",
) -> dict[str, Any]:
    """Run the full causal L1 factor statistics study with fold purging and FDR."""
    if not factors or len(set(factors)) != len(factors):
        raise ValueError("INVALID_L1_FACTOR_LIST")
    for fid in factors:
        if fid not in ALL_SUPPORTED_FACTORS:
            raise ValueError(f"UNKNOWN_L1_FACTOR:{fid}")
    if not horizons_h or any(h not in HORIZONS_H for h in horizons_h):
        raise ValueError("INVALID_L1_HORIZONS")
    if primary_horizon_h not in horizons_h:
        raise ValueError("PRIMARY_HORIZON_NOT_IN_HORIZONS")
    if type(block_days) is not int or block_days < 1 or type(draws) is not int or draws < 2000:
        raise ValueError("INVALID_L1_BOOTSTRAP_CONFIG")
    if type(evaluated_at_ms) is not int or evaluated_at_ms < 0:
        raise ValueError("INVALID_EVALUATED_AT_MS")

    delay_ms = entry_delay_minutes * MINUTE_MS
    known_frames = [f for f in frames if f.as_of_ms <= evaluated_at_ms]
    if len({f.bar_end_ms for f in known_frames}) != len(known_frames):
        raise ValueError("DUPLICATE_DECISION_DAY")
    frame_by_decision = {f.as_of_ms: f for f in known_frames}

    # Index validated labels causally by (day_ms, horizon_h)
    valid_labels: list[HorizonLabel] = []
    observed_all: dict[tuple[int, int], dict[str, float]] = {}
    for lab in labels:
        if lab.available_at_ms > evaluated_at_ms or lab.decision_ms not in frame_by_decision:
            continue
        frame = frame_by_decision[lab.decision_ms]
        if lab.entry_ms != lab.decision_ms + delay_ms:
            raise ValueError("INCOMPARABLE_ENTRY_DELAY")
        if lab.frame_sha256 != frame.data_sha256 or lab.symbol not in frame.values:
            raise ValueError("LABEL_VINTAGE_MISMATCH")
        h = (lab.exit_ms - lab.entry_ms) // HOUR
        if h not in horizons_h:
            continue
        bucket = observed_all.setdefault((frame.bar_end_ms, h), {})
        if lab.symbol in bucket:
            raise ValueError("DUPLICATE_OBSERVED_LABEL")
        bucket[lab.symbol] = lab.simple_return
        valid_labels.append(lab)

    overall = _evaluate_window(
        known_frames,
        observed_all,
        factors,
        horizons_h,
        block_days=block_days,
        draws=draws,
        seed=seed,
        fdr_alpha=fdr_alpha,
        primary_horizon_h=primary_horizon_h,
    )

    fold_reports: dict[str, Any] = {}
    for fold in folds:
        f_frames = [f for f in known_frames if fold.start_ms <= f.bar_end_ms < fold.end_ms]
        # Strict purging: only labels whose exit and availability mature BEFORE fold.end_ms
        f_obs: dict[tuple[int, int], dict[str, float]] = {}
        purged = 0
        for lab in valid_labels:
            day_ms = lab.decision_ms - MINUTE_MS
            if not (fold.start_ms <= day_ms < fold.end_ms):
                continue
            if lab.exit_ms > fold.end_ms or lab.available_at_ms > fold.end_ms:
                purged += 1
                continue
            h = (lab.exit_ms - lab.entry_ms) // HOUR
            f_obs.setdefault((day_ms, h), {})[lab.symbol] = lab.simple_return
        fold_reports[fold.name] = {
            "start_ms": fold.start_ms,
            "end_ms": fold.end_ms,
            "purged_cross_boundary_labels": purged,
            **_evaluate_window(
                f_frames,
                f_obs,
                factors,
                horizons_h,
                block_days=block_days,
                draws=draws,
                seed=seed,
                fdr_alpha=fdr_alpha,
                primary_horizon_h=primary_horizon_h,
            ),
        }

    # Compact summary for workbench cards
    headline = {
        fid: {
            "primary_horizon_h": primary_horizon_h,
            "valid_days": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["rank_ic"]["valid_days"],
            "mean_ic": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["ic"]["mean"],
            "mean_rank_ic": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["rank_ic"]["mean"],
            "rank_icir": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["rank_ic"]["icir"],
            "rank_ic_ci95": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["rank_ic"]["ci95"],
            "rank_ic_by_fdr_p": overall["factors"][fid]["rank_ic_by_fdr_p"],
            "q4_minus_q1": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["quartile_spread_q4_minus_q1"],
            "monotonicity": overall["factors"][fid]["horizons"][f"{primary_horizon_h}h"]["overall_quartile_monotonicity"],
        }
        for fid in factors
    }
    return {
        "engine_version": VERSION,
        "mode": "L1",
        "result_status": "FACTOR_STATISTICS_ONLY",
        "qualification": "NOT_CERTIFIED",
        "authorizes_orders": False,
        "economic_claims_permitted": False,
        "universe_disclosure": universe_disclosure,
        "clock_disclosure": clock_disclosure,
        "min_ic_assets": MIN_ASSETS,
        "groups": GROUPS,
        "horizons_h": list(horizons_h),
        "primary_horizon_h": primary_horizon_h,
        "entry_delay_minutes": entry_delay_minutes,
        "bootstrap": {"block_days": block_days, "draws": draws, "seed": seed, "ci": 0.95},
        "fdr_alpha": fdr_alpha,
        "evaluated_at_ms": evaluated_at_ms,
        "overall": overall,
        "folds": fold_reports,
        "summary": {
            "mode": "L1",
            "result_status": "FACTOR_STATISTICS_ONLY",
            "qualification": "NOT_CERTIFIED",
            "factors": headline,
        },
    }
