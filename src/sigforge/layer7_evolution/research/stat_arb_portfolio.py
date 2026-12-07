"""Multi-pair cointegration screening & risk-budget portfolio engine (Phase 2 StatArb).

Pure exploratory research module (``ENGINE = "stat_arb_portfolio/1"``,
``stat_kind = "EXPLORATORY"``, ``authorizes_orders = False``). Never imports
``application`` or ``layer5_execution`` and never authorizes orders.
"""

from __future__ import annotations

import hashlib
import itertools
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr,
    calmar,
    max_drawdown,
    sharpe,
    sortino,
)
from sigforge.core.canonical_json import canonical_json
from sigforge.layer7_evolution.research.bootstrap import moving_block_bootstrap
from sigforge.layer7_evolution.research.cointegration import (
    engle_granger_test,
    estimate_ou_half_life,
    evaluate_rolling_stability,
    kpss_test,
)
from sigforge.layer7_evolution.research.stat_arb_backtest import (
    PairBacktestSpec,
    run_pair_backtest,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    evaluate_multi_config_pbo,
    single_run_validation_diagnostics,
)

ENGINE = "stat_arb_portfolio/1"
KIND = "stat_arb_portfolio"


@dataclass(frozen=True)
class PairCandidate:
    """One screened cointegrated pair candidate (diagnostic only)."""

    symbol_y: str
    symbol_x: str
    n_obs: int
    hedge_ratio: float
    intercept: float
    r_squared: float
    adf_statistic: float
    is_cointegrated_5pct: bool
    kpss_stationary_5pct: bool
    is_mean_reverting: bool
    half_life: float | None
    rolling_status: str | None
    cointegrated_fraction: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "pair_id": f"{self.symbol_y}/{self.symbol_x}",
            "symbol_y": self.symbol_y,
            "symbol_x": self.symbol_x,
            "n_obs": self.n_obs,
            "hedge_ratio": self.hedge_ratio,
            "intercept": self.intercept,
            "r_squared": self.r_squared,
            "adf_statistic": self.adf_statistic,
            "is_cointegrated_5pct": self.is_cointegrated_5pct,
            "kpss_stationary_5pct": self.kpss_stationary_5pct,
            "is_mean_reverting": self.is_mean_reverting,
            "half_life": self.half_life,
            "rolling_status": self.rolling_status,
            "cointegrated_fraction": self.cointegrated_fraction,
        }


def screen_cointegrated_pairs(
    prices_by_symbol: Mapping[str, Sequence[float]],
    *,
    max_pairs: int = 5,
    use_log_prices: bool = False,
    min_obs: int = 80,
    max_half_life: float = 30.0,
    require_kpss_stationary: bool = False,
    require_rolling_stable: bool = False,
    rolling_window: int = 60,
    rolling_step: int = 20,
) -> list[PairCandidate]:
    """Screen aligned symbol price series for cointegrated mean-reverting pairs."""
    if max_pairs < 1:
        raise ValueError("max_pairs must be >= 1")
    if min_obs < 20:
        raise ValueError("min_obs must be >= 20")
    if max_half_life <= 0.0:
        raise ValueError("max_half_life must be > 0")

    symbols = sorted(str(s).strip().upper() for s in prices_by_symbol if str(s).strip())
    arrays: dict[str, np.ndarray] = {}
    for sym in symbols:
        raw = prices_by_symbol[sym] if sym in prices_by_symbol else prices_by_symbol[sym.lower()]
        arr = np.asarray(raw, dtype=np.float64)
        if arr.ndim == 1 and arr.size >= min_obs and np.all(np.isfinite(arr)) and np.all(arr > 0.0):
            arrays[sym] = arr

    candidates: list[PairCandidate] = []
    valid_syms = sorted(arrays)
    for sym_y, sym_x in itertools.combinations(valid_syms, 2):
        py_all, px_all = arrays[sym_y], arrays[sym_x]
        n = min(py_all.size, px_all.size)
        if n < min_obs:
            continue
        py, px = py_all[-n:], px_all[-n:]
        try:
            eg = engle_granger_test(py, px, use_log_prices=use_log_prices)
            kpss = kpss_test(eg.residuals)
            ou = estimate_ou_half_life(eg.residuals)
        except ValueError:
            continue

        if not eg.is_cointegrated_5pct:
            continue
        if not ou.is_mean_reverting or ou.half_life is None or ou.half_life > max_half_life:
            continue
        if require_kpss_stationary and not kpss.is_stationary_5pct:
            continue

        roll_status: str | None = None
        coint_frac: float | None = None
        if n >= max(rolling_window + rolling_step, 60):
            try:
                roll = evaluate_rolling_stability(
                    py,
                    px,
                    window=min(rolling_window, n // 2),
                    step=max(10, min(rolling_step, n // 6)),
                    use_log_prices=use_log_prices,
                )
                roll_status = roll.status
                coint_frac = roll.cointegrated_fraction
            except ValueError:
                roll_status = None

        if require_rolling_stable and roll_status != "STABLE":
            continue

        candidates.append(
            PairCandidate(
                symbol_y=sym_y,
                symbol_x=sym_x,
                n_obs=n,
                hedge_ratio=eg.hedge_ratio,
                intercept=eg.intercept,
                r_squared=eg.r_squared,
                adf_statistic=eg.adf_statistic,
                is_cointegrated_5pct=eg.is_cointegrated_5pct,
                kpss_stationary_5pct=kpss.is_stationary_5pct,
                is_mean_reverting=ou.is_mean_reverting,
                half_life=ou.half_life,
                rolling_status=roll_status,
                cointegrated_fraction=coint_frac,
            )
        )

    candidates.sort(
        key=lambda c: (
            c.adf_statistic,
            c.half_life if c.half_life is not None else 1e9,
            c.symbol_y,
            c.symbol_x,
        )
    )
    return candidates[:max_pairs]


def allocate_pair_risk_budget(
    pair_returns_by_id: Mapping[str, Sequence[float]],
    *,
    method: str = "inverse_vol",
    max_weight_per_pair: float = 0.5,
    min_obs: int = 10,
) -> dict[str, float]:
    """Compute normalized risk-budget weights across pairs with per-pair cap."""
    if method not in ("inverse_vol", "equal_weight"):
        raise ValueError(f"unsupported allocation method: {method!r}")
    if not (0.0 < max_weight_per_pair <= 1.0):
        raise ValueError("max_weight_per_pair must be in (0, 1]")

    raw_scores: dict[str, float] = {}
    for pair_id in sorted(pair_returns_by_id):
        rets = [float(r) for r in pair_returns_by_id[pair_id]]
        if len(rets) < min_obs:
            continue
        if method == "equal_weight":
            raw_scores[pair_id] = 1.0
        else:
            vol = statistics.stdev(rets) if len(rets) >= 2 else 0.0
            if vol > 1e-12:
                raw_scores[pair_id] = 1.0 / vol

    if not raw_scores:
        return {pid: 0.0 for pid in sorted(pair_returns_by_id)}

    total = sum(raw_scores.values())
    weights = {pid: score / total for pid, score in raw_scores.items()}

    # Iterative cap redistribution when feasible (len * cap >= 1.0)
    effective_cap = max(max_weight_per_pair, 1.0 / len(weights))
    for _ in range(len(weights) + 2):
        over = {pid: w for pid, w in weights.items() if w > effective_cap + 1e-12}
        if not over:
            break
        excess = sum(w - effective_cap for w in over.values())
        for pid in over:
            weights[pid] = effective_cap
        under = [pid for pid, w in weights.items() if w < effective_cap - 1e-12]
        if not under:
            break
        under_sum = sum(weights[pid] for pid in under)
        if under_sum <= 1e-15:
            add = excess / len(under)
            for pid in under:
                weights[pid] += add
        else:
            for pid in under:
                weights[pid] += excess * (weights[pid] / under_sum)

    norm = sum(weights.values())
    out = {pid: 0.0 for pid in sorted(pair_returns_by_id)}
    for pid, w in weights.items():
        out[pid] = round(w / norm, 8) if norm > 0 else 0.0
    return out


def run_multi_pair_portfolio(
    timestamps_ms: Sequence[int],
    prices_by_symbol: Mapping[str, Sequence[float]],
    *,
    pairs: Sequence[tuple[str, str]] | None = None,
    max_pairs: int = 5,
    base_spec_kwargs: Mapping[str, Any] | None = None,
    allocation_method: str = "inverse_vol",
    max_weight_per_pair: float = 0.5,
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]] | None = None,
    number_of_trials: int = 1,
    record_id: str | None = None,
) -> dict[str, Any]:
    """Run causal multi-pair stat-arb portfolio with warmup-only screening & risk budget."""
    ts = np.asarray(timestamps_ms, dtype=np.int64)
    if ts.ndim != 1 or ts.size < 65:
        raise ValueError("timestamps_ms must be 1D with at least 65 bars")

    spec_defaults = dict(base_spec_kwargs or {})
    est_win = int(spec_defaults.get("estimation_window", 60))
    use_log = bool(spec_defaults.get("use_log_prices", False))
    price_lookup = {str(sym).strip().upper(): vals for sym, vals in prices_by_symbol.items() if str(sym).strip()}
    funding_lookup = {
        str(sym).strip().upper(): vals
        for sym, vals in (funding_by_symbol or {}).items()
        if str(sym).strip()
    }

    if pairs is None:
        # Strictly warmup-only screening to prevent lookahead selection bias
        warmup_prices = {
            sym: np.asarray(vals, dtype=np.float64)[:est_win]
            for sym, vals in price_lookup.items()
            if len(vals) >= ts.size
        }
        screened = screen_cointegrated_pairs(
            warmup_prices,
            max_pairs=max_pairs,
            use_log_prices=use_log,
            min_obs=min(est_win, 40),
        )
        selected_pairs = [(c.symbol_y, c.symbol_x) for c in screened]
        screen_rows = [c.to_dict() for c in screened]
    else:
        selected_pairs = [(str(y).strip().upper(), str(x).strip().upper()) for y, x in pairs]
        screen_rows = []

    spec_payload = {
        "engine": ENGINE,
        "selected_pairs": [f"{y}/{x}" for y, x in selected_pairs],
        "allocation_method": allocation_method,
        "max_weight_per_pair": float(max_weight_per_pair),
        "base_spec_kwargs": spec_defaults,
    }
    spec_sha256 = hashlib.sha256(canonical_json(spec_payload).encode("utf-8")).hexdigest()

    if not selected_pairs:
        return {
            "record_id": record_id,
            "kind": KIND,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "spec": spec_payload,
            "spec_sha256": spec_sha256,
            "selected_pairs": [],
            "screened_candidates": screen_rows,
            "pair_weights": {},
            "summary": {"periods": 0, "pairs_active": 0},
            "per_pair_summaries": {},
            "validation_diagnostics": single_run_validation_diagnostics([], number_of_trials=number_of_trials),
            "pbo_diagnostics": evaluate_multi_config_pbo({}),
        }

    pair_results: dict[str, dict[str, Any]] = {}
    pair_net_map: dict[str, list[float]] = {}
    pair_net2x_map: dict[str, list[float]] = {}
    warmup_vol_proxy: dict[str, list[float]] = {}

    for sym_y, sym_x in selected_pairs:
        pid = f"{sym_y}/{sym_x}"
        pair_spec = PairBacktestSpec(symbol_y=sym_y, symbol_x=sym_x, **spec_defaults)
        res = run_pair_backtest(
            ts,
            price_lookup[sym_y],
            price_lookup[sym_x],
            pair_spec,
            funding_y=funding_lookup.get(sym_y),
            funding_x=funding_lookup.get(sym_x),
            number_of_trials=number_of_trials,
        )
        pair_results[pid] = res
        pair_net_map[pid] = [float(p["net"]) for p in res["periods"]]
        pair_net2x_map[pid] = [float(p["net_2x_cost"]) for p in res["periods"]]
        # Causal warmup spread-return proxy for inverse-vol weighting (no OOS leakage)
        py_w = np.asarray(price_lookup[sym_y], dtype=np.float64)[:est_win]
        px_w = np.asarray(price_lookup[sym_x], dtype=np.float64)[:est_win]
        spread_proxy_rets = 0.5 * (np.diff(py_w) / py_w[:-1] - np.diff(px_w) / px_w[:-1])
        warmup_vol_proxy[pid] = spread_proxy_rets.tolist()

    pair_weights = allocate_pair_risk_budget(
        warmup_vol_proxy,
        method=allocation_method,
        max_weight_per_pair=max_weight_per_pair,
        min_obs=min(10, max(2, est_win - 2)),
    )

    n_periods = min(len(v) for v in pair_net_map.values())
    port_nets = [
        sum(pair_weights[pid] * pair_net_map[pid][i] for pid in pair_results)
        for i in range(n_periods)
    ]
    port_nets_2x = [
        sum(pair_weights[pid] * pair_net2x_map[pid][i] for pid in pair_results)
        for i in range(n_periods)
    ]

    bar_hours = float(spec_defaults.get("bar_hours", 24.0))
    ppy = (365.0 * 24.0) / bar_hours
    mdd = max_drawdown(port_nets) if port_nets else 0.0
    cagr_val = cagr(port_nets, periods_per_year=ppy) if port_nets else None
    sharpe_val = sharpe(port_nets, periods_per_year=ppy) if len(port_nets) >= 2 else None
    sortino_val = sortino(port_nets, periods_per_year=ppy) if len(port_nets) >= 2 else None
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd) if cagr_val is not None else None
    eq_1x = 1.0
    eq_2x = 1.0
    for r1, r2 in zip(port_nets, port_nets_2x, strict=True):
        eq_1x *= 1.0 + r1
        eq_2x *= 1.0 + r2

    block_size = int(spec_defaults.get("block_size", 4))
    n_boot = int(spec_defaults.get("n_boot", 300))
    seed = int(spec_defaults.get("seed", 0))
    boot_1x = moving_block_bootstrap(port_nets, block_size=block_size, n_boot=n_boot, seed=seed)
    boot_2x = moving_block_bootstrap(port_nets_2x, block_size=block_size, n_boot=n_boot, seed=seed)
    metrics_sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="crypto_24x7_bars",
        periods_per_year=ppy,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="compounded_period_returns",
        notes="multi-pair risk-budget stat-arb portfolio (causal warmup selection and weighting)",
    )

    return {
        "record_id": record_id,
        "kind": KIND,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "spec": spec_payload,
        "spec_sha256": spec_sha256,
        "selected_pairs": list(pair_results.keys()),
        "screened_candidates": screen_rows,
        "pair_weights": pair_weights,
        "summary": {
            "periods": n_periods,
            "pairs_active": sum(1 for w in pair_weights.values() if w > 0.0),
            "total_return": eq_1x - 1.0,
            "total_return_2x_cost": eq_2x - 1.0,
            "cagr": cagr_val,
            "sharpe_annualized": sharpe_val,
            "sortino_annualized": sortino_val,
            "calmar": calmar_val,
            "max_drawdown": mdd,
            "p_positive": boot_1x.p_positive,
            "p_positive_2x_cost": boot_2x.p_positive,
            "metrics_semantics": metrics_sem.to_dict(),
        },
        "per_pair_summaries": {pid: res["summary"] for pid, res in pair_results.items()},
        "validation_diagnostics": single_run_validation_diagnostics(
            port_nets,
            number_of_trials=max(number_of_trials, len(pair_results)),
            purge_gap=None,
            post_test_embargo="NOT_APPLICABLE",
        ),
        "pbo_diagnostics": evaluate_multi_config_pbo(pair_net_map, n_blocks=8),
    }


__all__ = [
    "ENGINE",
    "KIND",
    "PairCandidate",
    "allocate_pair_risk_budget",
    "run_multi_pair_portfolio",
    "screen_cointegrated_pairs",
]
