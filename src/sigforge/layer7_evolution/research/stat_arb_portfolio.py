"""Multi-pair cointegration screening, risk-budget & rolling walk-forward portfolio engine.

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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.contracts.funding_semantics import (
    FundingCoverageStatus,
    FundingStatus,
    summarize_funding_window,
)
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
    adf_test,
    engle_granger_test,
    estimate_ols_hedge_ratio,
    estimate_ou_half_life,
    evaluate_rolling_stability,
    kpss_test,
)
from sigforge.layer7_evolution.research.data_hygiene import (
    KNOWN_SYMBOL_REUSE_EXCLUSIONS,
    build_tradable_mask,
)
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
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


@dataclass(frozen=True)
class RollingWalkForwardSpec:
    """Immutable configuration for causal rolling walk-forward StatArb portfolios."""

    train_window: int = 180
    test_window: int = 60
    max_pairs: int = 5
    max_half_life: float = 30.0
    zscore_window: int = 20
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 3.5
    breakdown_adf_window: int = 60
    breakdown_check_every: int = 5
    breakdown_significance: str = "10%"
    cooldown_bars: int = 10
    use_log_prices: bool = True
    require_kpss_stationary: bool = False
    require_rolling_stable: bool = False
    allocation_method: str = "inverse_vol"
    max_weight_per_pair: float = 0.5
    cost_bps_per_side: float = 8.5
    bar_hours: float = 24.0
    block_size: int = 5
    n_boot: int = 300
    seed: int = 0

    def __post_init__(self) -> None:
        if self.train_window < 30:
            raise ValueError("train_window must be >= 30")
        if self.test_window < 5:
            raise ValueError("test_window must be >= 5")
        if self.max_pairs < 1:
            raise ValueError("max_pairs must be >= 1")
        if self.max_half_life <= 0.0:
            raise ValueError("max_half_life must be > 0")
        if self.zscore_window < 5:
            raise ValueError("zscore_window must be >= 5")
        if self.entry_z <= 0.0:
            raise ValueError("entry_z must be > 0")
        if self.exit_z < 0.0 or self.exit_z >= self.entry_z:
            raise ValueError("exit_z must satisfy 0 <= exit_z < entry_z")
        if self.stop_z <= self.entry_z:
            raise ValueError("stop_z must be > entry_z")
        if self.breakdown_adf_window < 20:
            raise ValueError("breakdown_adf_window must be >= 20")
        if self.breakdown_check_every < 0:
            raise ValueError("breakdown_check_every must be >= 0")
        if self.breakdown_significance not in ("5%", "10%"):
            raise ValueError("breakdown_significance must be '5%' or '10%'")
        if self.cooldown_bars < 0:
            raise ValueError("cooldown_bars must be >= 0")
        if self.allocation_method not in ("inverse_vol", "equal_weight"):
            raise ValueError(f"unsupported allocation_method: {self.allocation_method!r}")
        if not (0.0 < self.max_weight_per_pair <= 1.0):
            raise ValueError("max_weight_per_pair must be in (0, 1]")
        if self.cost_bps_per_side < 0.0:
            raise ValueError("cost_bps_per_side must be >= 0")
        if self.bar_hours <= 0.0:
            raise ValueError("bar_hours must be > 0")
        if self.block_size < 1 or self.n_boot < 1:
            raise ValueError("block_size and n_boot must be >= 1")

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": ENGINE,
            "mode": "rolling_walk_forward",
            "train_window": int(self.train_window),
            "test_window": int(self.test_window),
            "max_pairs": int(self.max_pairs),
            "max_half_life": float(self.max_half_life),
            "zscore_window": int(self.zscore_window),
            "entry_z": float(self.entry_z),
            "exit_z": float(self.exit_z),
            "stop_z": float(self.stop_z),
            "breakdown_adf_window": int(self.breakdown_adf_window),
            "breakdown_check_every": int(self.breakdown_check_every),
            "breakdown_significance": str(self.breakdown_significance),
            "cooldown_bars": int(self.cooldown_bars),
            "use_log_prices": bool(self.use_log_prices),
            "require_kpss_stationary": bool(self.require_kpss_stationary),
            "require_rolling_stable": bool(self.require_rolling_stable),
            "allocation_method": str(self.allocation_method),
            "max_weight_per_pair": float(self.max_weight_per_pair),
            "cost_bps_per_side": float(self.cost_bps_per_side),
            "bar_hours": float(self.bar_hours),
            "block_size": int(self.block_size),
            "n_boot": int(self.n_boot),
            "seed": int(self.seed),
        }


def screen_cointegrated_pairs_with_accounting(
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
) -> tuple[list[PairCandidate], int]:
    """Screen aligned price series and return ``(selected_candidates, total_pairs_tested)``."""
    if max_pairs < 1:
        raise ValueError("max_pairs must be >= 1")
    if min_obs < 20:
        raise ValueError("min_obs must be >= 20")
    if max_half_life <= 0.0:
        raise ValueError("max_half_life must be > 0")

    normalized: dict[str, Sequence[float]] = {
        str(k).strip().upper(): v for k, v in prices_by_symbol.items() if str(k).strip()
    }
    arrays: dict[str, np.ndarray] = {}
    for sym in sorted(normalized):
        arr = np.asarray(normalized[sym], dtype=np.float64)
        if arr.ndim == 1 and arr.size >= min_obs and np.all(np.isfinite(arr)) and np.all(arr > 0.0):
            arrays[sym] = arr

    candidates: list[PairCandidate] = []
    valid_syms = sorted(arrays)
    total_pairs_tested = 0
    for sym_y, sym_x in itertools.combinations(valid_syms, 2):
        py_all, px_all = arrays[sym_y], arrays[sym_x]
        n = min(py_all.size, px_all.size)
        if n < min_obs:
            continue
        total_pairs_tested += 1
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
    return candidates[:max_pairs], total_pairs_tested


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
    selected, _ = screen_cointegrated_pairs_with_accounting(
        prices_by_symbol,
        max_pairs=max_pairs,
        use_log_prices=use_log_prices,
        min_obs=min_obs,
        max_half_life=max_half_life,
        require_kpss_stationary=require_kpss_stationary,
        require_rolling_stable=require_rolling_stable,
        rolling_window=rolling_window,
        rolling_step=rolling_step,
    )
    return selected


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


def _build_exploration_record(
    *,
    record_id: str | None,
    spec_sha256: str,
    mode: str,
    tests_conducted: int,
    parameters: dict[str, Any],
    exploratory_stat: dict[str, Any],
    ts_end_ms: int,
    ledger_path: Path | str | None = None,
) -> dict[str, Any]:
    utc_day = datetime.fromtimestamp(ts_end_ms / 1000.0, tz=timezone.utc).date().isoformat()
    unit_id = record_id or f"STATARB-{spec_sha256[:12]}"
    exploration_id = f"EXP-{unit_id}-{mode}"
    rec = ExplorationRecord(
        exploration_id=exploration_id,
        unit_id=unit_id,
        utc_day=utc_day,
        description=f"stat_arb_portfolio ({mode}): {tests_conducted} candidate pair trial(s) screened",
        outcome="RECORDED",
        tests_conducted=max(1, int(tests_conducted)),
        parameters=parameters,
        exploratory_stat={"stat_kind": "EXPLORATORY", **exploratory_stat},
        created_at_utc=f"{utc_day}T00:00:00+00:00",
    )
    if ledger_path is not None:
        append_exploration(rec, ledger_path)
    return rec.to_dict()


def _summarize_portfolio_funding(
    *,
    total_slots: int,
    observed_slots: int,
    zero_slots: int,
    missing_slots: int,
    unknown_interval_slots: int,
    mixed_interval_slots: int,
    intervals_hours: set[float],
    missing_symbols: set[str],
    funding_supplied: bool,
) -> dict[str, Any]:
    if not funding_supplied:
        return {
            "status": "NOT_MODELED",
            "total_weight_slots": total_slots,
            "observed_slots": 0,
            "zero_rate_slots": 0,
            "missing_slots": total_slots,
            "unknown_interval_slots": 0,
            "mixed_interval_slots": 0,
            "observed_intervals_hours": [],
            "funding_interval_source": "inferred",
            "coverage_ratio": None,
            "has_silent_zero_fallback": False,
            "missing_symbols_sample": [],
            "diagnostic_only": True,
            "schema_mutation": False,
        }
    if total_slots == 0:
        status = FundingCoverageStatus.NO_POSITIONS
        ratio: float | None = None
    elif missing_slots == 0:
        status = FundingCoverageStatus.COMPLETE
        ratio = 1.0
    elif missing_slots == total_slots:
        status = FundingCoverageStatus.NO_FUNDING_DATA
        ratio = 0.0
    else:
        status = FundingCoverageStatus.PARTIAL_MISSING
        ratio = round((observed_slots + zero_slots) / total_slots, 6)

    return {
        "status": str(status),
        "total_weight_slots": total_slots,
        "observed_slots": observed_slots,
        "zero_rate_slots": zero_slots,
        "missing_slots": missing_slots,
        "unknown_interval_slots": unknown_interval_slots,
        "mixed_interval_slots": mixed_interval_slots,
        "observed_intervals_hours": sorted(intervals_hours),
        "funding_interval_source": "inferred",
        "coverage_ratio": ratio,
        "has_silent_zero_fallback": missing_slots > 0,
        "missing_symbols_sample": sorted(missing_symbols)[:10],
        "diagnostic_only": True,
        "schema_mutation": False,
    }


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
    volumes_by_symbol: Mapping[str, Sequence[float]] | None = None,
    contract_types: Mapping[str, Any] | None = None,
    number_of_trials: int = 1,
    record_id: str | None = None,
    ledger_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run causal multi-pair stat-arb portfolio with warmup-only screening & risk budget."""
    ts = np.asarray(timestamps_ms, dtype=np.int64)
    if ts.ndim != 1 or ts.size < 65:
        raise ValueError("timestamps_ms must be 1D with at least 65 bars")

    spec_defaults = dict(base_spec_kwargs or {})
    est_win = int(spec_defaults.get("estimation_window", 60))
    use_log = bool(spec_defaults.get("use_log_prices", False))
    price_lookup = {str(sym).strip().upper(): np.asarray(vals, dtype=np.float64) for sym, vals in prices_by_symbol.items() if str(sym).strip()}
    funding_lookup = {
        str(sym).strip().upper(): vals
        for sym, vals in (funding_by_symbol or {}).items()
        if str(sym).strip()
    }

    tradable_masks, hygiene = build_tradable_mask(
        price_lookup,
        volumes_by_symbol=volumes_by_symbol,
        contract_types=contract_types,
        reuse_exclusions=KNOWN_SYMBOL_REUSE_EXCLUSIONS,
    )
    fully_tradable_lookup = {
        sym: arr
        for sym, arr in price_lookup.items()
        if arr.size >= ts.size and bool(np.all(tradable_masks[sym][: ts.size]))
    }

    total_candidate_pairs_tested = 0
    if pairs is None:
        # Strictly warmup-only screening over hygiene-clean symbols to prevent lookahead selection bias
        warmup_prices = {
            sym: arr[:est_win]
            for sym, arr in fully_tradable_lookup.items()
        }
        screened, total_candidate_pairs_tested = screen_cointegrated_pairs_with_accounting(
            warmup_prices,
            max_pairs=max_pairs,
            use_log_prices=use_log,
            min_obs=min(est_win, 40),
        )
        selected_pairs = [(c.symbol_y, c.symbol_x) for c in screened]
        screen_rows = [c.to_dict() for c in screened]
    else:
        raw_pairs = [(str(y).strip().upper(), str(x).strip().upper()) for y, x in pairs]
        selected_pairs = [
            (y, x)
            for y, x in raw_pairs
            if y in fully_tradable_lookup and x in fully_tradable_lookup
        ]
        total_candidate_pairs_tested = len(raw_pairs)
        screen_rows = []

    effective_trials = max(int(number_of_trials), total_candidate_pairs_tested, 1)

    spec_payload = {
        "engine": ENGINE,
        "mode": "static_warmup",
        "selected_pairs": [f"{y}/{x}" for y, x in selected_pairs],
        "allocation_method": allocation_method,
        "max_weight_per_pair": float(max_weight_per_pair),
        "base_spec_kwargs": spec_defaults,
        "funding_modeled": bool(funding_lookup),
    }
    spec_sha256 = hashlib.sha256(canonical_json(spec_payload).encode("utf-8")).hexdigest()

    if not selected_pairs:
        exp_acct = _build_exploration_record(
            record_id=record_id,
            spec_sha256=spec_sha256,
            mode="static_warmup",
            tests_conducted=effective_trials,
            parameters={
                "mode": "static_warmup",
                "total_candidate_pairs_screened": total_candidate_pairs_tested,
                "selected_pair_count": 0,
            },
            exploratory_stat={"periods": 0, "pairs_active": 0},
            ts_end_ms=int(ts[-1]),
            ledger_path=ledger_path,
        )
        return {
            "record_id": record_id,
            "kind": KIND,
            "mode": "static_warmup",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "spec": spec_payload,
            "spec_sha256": spec_sha256,
            "start_ts_ms": int(ts[0]),
            "end_ts_ms": int(ts[-1]),
            "selected_pairs": [],
            "screened_candidates": screen_rows,
            "total_candidate_pairs_screened": total_candidate_pairs_tested,
            "pair_weights": {},
            "data_hygiene": hygiene.to_dict(),
            "exploration_accounting": exp_acct,
            "summary": {"periods": 0, "pairs_active": 0},
            "per_pair_summaries": {},
            "validation_diagnostics": single_run_validation_diagnostics(
                [], number_of_trials=effective_trials
            ),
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
            fully_tradable_lookup[sym_y][: ts.size],
            fully_tradable_lookup[sym_x][: ts.size],
            pair_spec,
            funding_y=funding_lookup.get(sym_y),
            funding_x=funding_lookup.get(sym_x),
            number_of_trials=effective_trials,
        )
        pair_results[pid] = res
        pair_net_map[pid] = [float(p["net"]) for p in res["periods"]]
        pair_net2x_map[pid] = [float(p["net_2x_cost"]) for p in res["periods"]]
        # Causal warmup spread-return proxy for inverse-vol weighting (no OOS leakage)
        py_w = fully_tradable_lookup[sym_y][:est_win]
        px_w = fully_tradable_lookup[sym_x][:est_win]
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

    exp_acct = _build_exploration_record(
        record_id=record_id,
        spec_sha256=spec_sha256,
        mode="static_warmup",
        tests_conducted=effective_trials,
        parameters={
            "mode": "static_warmup",
            "total_candidate_pairs_screened": total_candidate_pairs_tested,
            "selected_pair_count": len(pair_results),
            "allocation_method": allocation_method,
        },
        exploratory_stat={
            "periods": n_periods,
            "sharpe_annualized": sharpe_val,
            "total_return": eq_1x - 1.0,
            "total_return_2x_cost": eq_2x - 1.0,
        },
        ts_end_ms=int(ts[-1]),
        ledger_path=ledger_path,
    )

    return {
        "record_id": record_id,
        "kind": KIND,
        "mode": "static_warmup",
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "spec": spec_payload,
        "spec_sha256": spec_sha256,
        "start_ts_ms": int(ts[0]),
        "end_ts_ms": int(ts[-1]),
        "selected_pairs": list(pair_results.keys()),
        "screened_candidates": screen_rows,
        "total_candidate_pairs_screened": total_candidate_pairs_tested,
        "pair_weights": pair_weights,
        "data_hygiene": hygiene.to_dict(),
        "exploration_accounting": exp_acct,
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
            "total_candidate_pairs_screened": total_candidate_pairs_tested,
            "effective_number_of_trials": effective_trials,
            "metrics_semantics": metrics_sem.to_dict(),
        },
        "per_pair_summaries": {pid: res["summary"] for pid, res in pair_results.items()},
        "validation_diagnostics": single_run_validation_diagnostics(
            port_nets,
            number_of_trials=effective_trials,
            purge_gap=None,
            post_test_embargo="NOT_APPLICABLE",
        ),
        "pbo_diagnostics": evaluate_multi_config_pbo(pair_net_map, n_blocks=8),
    }


def run_rolling_walk_forward_portfolio(
    timestamps_ms: Sequence[int],
    prices_by_symbol: Mapping[str, Sequence[float]],
    *,
    spec: RollingWalkForwardSpec | Mapping[str, Any] | None = None,
    volumes_by_symbol: Mapping[str, Sequence[float]] | None = None,
    contract_types: Mapping[str, Any] | None = None,
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]] | None = None,
    number_of_trials: int = 1,
    record_id: str | None = None,
    name: str | None = None,
    ledger_path: Path | str | None = None,
) -> dict[str, Any]:
    """Causal rolling walk-forward StatArb portfolio with re-screening, breakdown exits & full trial accounting."""
    if spec is None:
        cfg = RollingWalkForwardSpec()
    elif isinstance(spec, RollingWalkForwardSpec):
        cfg = spec
    else:
        cfg = RollingWalkForwardSpec(
            **{k: v for k, v in dict(spec).items() if k not in ("engine", "mode", "funding_modeled")}
        )

    ts = np.asarray(timestamps_ms, dtype=np.int64)
    n = int(ts.size)
    if ts.ndim != 1 or n < cfg.train_window + 2:
        raise ValueError(f"timestamps_ms must be 1D with at least {cfg.train_window + 2} bars")
    if np.any(ts[1:] <= ts[:-1]):
        raise ValueError("timestamps_ms must be strictly increasing")

    price_lookup = {
        str(sym).strip().upper(): np.asarray(vals, dtype=np.float64)
        for sym, vals in prices_by_symbol.items()
        if str(sym).strip()
    }
    for sym, arr in price_lookup.items():
        if arr.ndim != 1 or arr.size != n:
            raise ValueError(f"price series for {sym} must have length {n}, got {arr.size}")

    funding_supplied = funding_by_symbol is not None and len(funding_by_symbol) > 0
    funding_lookup = {
        str(sym).strip().upper(): sorted((int(t), float(r)) for t, r in vals)
        for sym, vals in (funding_by_symbol or {}).items()
        if str(sym).strip()
    }

    tradable_masks, hygiene = build_tradable_mask(
        price_lookup,
        volumes_by_symbol=volumes_by_symbol,
        contract_types=contract_types,
        reuse_exclusions=KNOWN_SYMBOL_REUSE_EXCLUSIONS,
    )
    series_lookup: dict[str, np.ndarray] = {}
    for sym, arr in price_lookup.items():
        if cfg.use_log_prices:
            safe = np.where((arr > 0.0) & np.isfinite(arr), arr, np.nan)
            series_lookup[sym] = np.log(safe)
        else:
            series_lookup[sym] = arr

    spec_dict = cfg.to_dict()
    spec_dict["funding_modeled"] = funding_supplied
    spec_sha256 = hashlib.sha256(canonical_json(spec_dict).encode("utf-8")).hexdigest()

    periods: list[dict[str, Any]] = []
    windows_summary: list[dict[str, Any]] = []
    exit_reason_counts: dict[str, int] = {
        "mean_revert": 0,
        "stop_z": 0,
        "cointegration_breakdown": 0,
        "non_tradable_bar": 0,
        "window_end": 0,
    }
    cooldown_blocked_bars = 0
    total_candidate_pairs_screened = 0
    unique_candidate_pairs: set[tuple[str, str]] = set()
    unique_selected_pairs: set[str] = set()

    total_slots = 0
    observed_slots = 0
    zero_slots = 0
    missing_slots = 0
    unknown_interval_slots = 0
    mixed_interval_slots = 0
    intervals_hours: set[float] = set()
    missing_symbols: set[str] = set()

    prev_port_weights: dict[str, float] = {}
    pair_oos_contrib_by_pid: dict[str, list[float]] = {}

    w_idx = 0
    w_start = cfg.train_window
    while w_start < n - 1:
        w_end = min(w_start + cfg.test_window, n - 1)
        tr_lo = w_start - cfg.train_window
        tr_hi = w_start

        # Strictly past training window: only symbols 100% tradable in [tr_lo, tr_hi)
        train_prices = {
            sym: price_lookup[sym][tr_lo:tr_hi]
            for sym in sorted(price_lookup)
            if bool(np.all(tradable_masks[sym][tr_lo:tr_hi]))
        }
        eligible_syms = sorted(train_prices)
        for sy, sx in itertools.combinations(eligible_syms, 2):
            unique_candidate_pairs.add((sy, sx))

        selected_cands, tested_in_win = screen_cointegrated_pairs_with_accounting(
            train_prices,
            max_pairs=cfg.max_pairs,
            use_log_prices=cfg.use_log_prices,
            min_obs=min(cfg.train_window, 40),
            max_half_life=cfg.max_half_life,
            require_kpss_stationary=cfg.require_kpss_stationary,
            require_rolling_stable=cfg.require_rolling_stable,
        )
        total_candidate_pairs_screened += tested_in_win

        # Re-estimate OLS hedge ratio & causal inverse-vol risk budget strictly on training window
        active_specs: dict[str, dict[str, Any]] = {}
        train_vol_proxy: dict[str, list[float]] = {}
        for cand in selected_cands:
            pid = f"{cand.symbol_y}/{cand.symbol_x}"
            py_tr = train_prices[cand.symbol_y]
            px_tr = train_prices[cand.symbol_x]
            ols = estimate_ols_hedge_ratio(
                py_tr, px_tr, use_log_prices=cfg.use_log_prices, include_intercept=True
            )
            active_specs[pid] = {
                "symbol_y": cand.symbol_y,
                "symbol_x": cand.symbol_x,
                "alpha": ols.alpha,
                "beta": ols.beta,
                "state": 0,
                "cooldown": 0,
                "half_life": cand.half_life,
                "train_adf": cand.adf_statistic,
            }
            spread_proxy = 0.5 * (np.diff(py_tr) / py_tr[:-1] - np.diff(px_tr) / px_tr[:-1])
            train_vol_proxy[pid] = spread_proxy.tolist()
            unique_selected_pairs.add(pid)

        pair_weights = (
            allocate_pair_risk_budget(
                train_vol_proxy,
                method=cfg.allocation_method,
                max_weight_per_pair=cfg.max_weight_per_pair,
                min_obs=min(10, max(2, cfg.train_window - 2)),
            )
            if active_specs
            else {}
        )

        win_nets: list[float] = []
        win_breakdowns = 0
        win_stops = 0

        for t in range(w_start, w_end):
            port_weights: dict[str, float] = {}
            bar_pair_states: dict[str, int] = {}

            for pid, pinfo in active_specs.items():
                pw = float(pair_weights.get(pid, 0.0))
                if pw <= 0.0:
                    continue
                sy = pinfo["symbol_y"]
                sx = pinfo["symbol_x"]
                alpha = float(pinfo["alpha"])
                beta = float(pinfo["beta"])
                state = int(pinfo["state"])
                cooldown = int(pinfo["cooldown"])

                tradable_now = (
                    bool(tradable_masks[sy][t])
                    and bool(tradable_masks[sx][t])
                    and bool(tradable_masks[sy][t + 1])
                    and bool(tradable_masks[sx][t + 1])
                )
                if not tradable_now:
                    if state != 0:
                        exit_reason_counts["non_tradable_bar"] += 1
                    pinfo["state"] = 0
                    bar_pair_states[pid] = 0
                    continue

                z_lo = t - cfg.zscore_window + 1
                sy_z = series_lookup[sy][z_lo : t + 1]
                sx_z = series_lookup[sx][z_lo : t + 1]
                if z_lo < 0 or not (np.all(np.isfinite(sy_z)) and np.all(np.isfinite(sx_z))):
                    z_val: float | None = None
                else:
                    spread_z = sy_z - alpha - beta * sx_z
                    z_std = float(np.std(spread_z, ddof=1))
                    z_val = (float(spread_z[-1]) - float(np.mean(spread_z))) / z_std if z_std > 1e-12 else None

                # Monitor active position: hard stop_z -> cointegration breakdown -> mean_revert
                if state != 0:
                    exit_reason: str | None = None
                    if z_val is not None and abs(z_val) >= cfg.stop_z:
                        exit_reason = "stop_z"
                        win_stops += 1
                    elif (
                        cfg.breakdown_check_every > 0
                        and ((t - w_start) % cfg.breakdown_check_every == 0)
                    ):
                        b_lo = max(0, t - cfg.breakdown_adf_window + 1)
                        sy_b = series_lookup[sy][b_lo : t + 1]
                        sx_b = series_lookup[sx][b_lo : t + 1]
                        if (
                            sy_b.size >= 20
                            and np.all(np.isfinite(sy_b))
                            and np.all(np.isfinite(sx_b))
                        ):
                            resid_b = sy_b - alpha - beta * sx_b
                            try:
                                adf_b = adf_test(resid_b, include_constant=True)
                                stationary = (
                                    adf_b.is_stationary_5pct
                                    if cfg.breakdown_significance == "5%"
                                    else bool(adf_b.statistic < adf_b.critical_values["10%"])
                                )
                                if not stationary:
                                    exit_reason = "cointegration_breakdown"
                                    win_breakdowns += 1
                            except ValueError:
                                pass

                    if exit_reason is None and z_val is not None:
                        if (state == 1 and z_val >= -cfg.exit_z) or (state == -1 and z_val <= cfg.exit_z):
                            exit_reason = "mean_revert"

                    if exit_reason is not None:
                        exit_reason_counts[exit_reason] += 1
                        state = 0
                        if exit_reason in ("stop_z", "cointegration_breakdown"):
                            cooldown = cfg.cooldown_bars

                # Entry or cooldown tick
                if state == 0:
                    if cooldown > 0:
                        if z_val is not None and abs(z_val) >= cfg.entry_z:
                            cooldown_blocked_bars += 1
                        cooldown -= 1
                    elif z_val is not None:
                        if z_val <= -cfg.entry_z:
                            state = 1
                        elif z_val >= cfg.entry_z:
                            state = -1

                pinfo["state"] = state
                pinfo["cooldown"] = cooldown
                bar_pair_states[pid] = state

                if state != 0:
                    denom = 1.0 + abs(beta)
                    wy = pw * float(state / denom)
                    wx = pw * float(-state * beta / denom)
                    port_weights[sy] = port_weights.get(sy, 0.0) + wy
                    port_weights[sx] = port_weights.get(sx, 0.0) + wx

            # Portfolio bar return, turnover cost (1x & 2x), and funding settlement
            all_syms = set(port_weights) | set(prev_port_weights)
            turnover = sum(
                abs(port_weights.get(s, 0.0) - prev_port_weights.get(s, 0.0)) for s in all_syms
            )
            cost = turnover * cfg.cost_bps_per_side / 1e4

            gross = 0.0
            fund = 0.0
            lo_ms, hi_ms = int(ts[t]), int(ts[t + 1])
            for sym, wt in sorted(port_weights.items()):
                if abs(wt) <= 1e-12:
                    continue
                ret_sym = float(price_lookup[sym][t + 1] / price_lookup[sym][t] - 1.0)
                gross += wt * ret_sym
                total_slots += 1
                if not funding_supplied:
                    continue
                fs = summarize_funding_window(funding_lookup.get(sym, ()), lo_ms, hi_ms)
                if fs.status is FundingStatus.MISSING:
                    missing_slots += 1
                    missing_symbols.add(sym)
                elif fs.status is FundingStatus.ZERO_RATE:
                    zero_slots += 1
                    fund -= wt * (fs.total_rate or 0.0)
                else:
                    observed_slots += 1
                    fund -= wt * (fs.total_rate or 0.0)
                if fs.interval_status is FundingStatus.UNKNOWN_INTERVAL:
                    unknown_interval_slots += 1
                elif fs.interval_status is FundingStatus.MIXED_INTERVAL:
                    mixed_interval_slots += 1
                if fs.inferred_interval_hours is not None:
                    intervals_hours.add(fs.inferred_interval_hours)

            net = gross + fund - cost
            net_2x = gross + fund - 2.0 * cost
            win_nets.append(net)

            # Track per-window pair contribution series for diagnostics
            for pid, pinfo in active_specs.items():
                pw = float(pair_weights.get(pid, 0.0))
                st = bar_pair_states.get(pid, 0)
                if st != 0 and pw > 0.0:
                    beta = float(pinfo["beta"])
                    denom = 1.0 + abs(beta)
                    sy, sx = pinfo["symbol_y"], pinfo["symbol_x"]
                    ry = float(price_lookup[sy][t + 1] / price_lookup[sy][t] - 1.0)
                    rx = float(price_lookup[sx][t + 1] / price_lookup[sx][t] - 1.0)
                    contrib = pw * ((st / denom) * ry + (-st * beta / denom) * rx)
                else:
                    contrib = 0.0
                pair_oos_contrib_by_pid.setdefault(pid, []).append(contrib)

            periods.append(
                {
                    "ts_ms": lo_ms,
                    "next_ts_ms": hi_ms,
                    "window_index": w_idx,
                    "active_pairs": sum(1 for st in bar_pair_states.values() if st != 0),
                    "gross_exposure": sum(abs(w) for w in port_weights.values()),
                    "gross": gross,
                    "funding": fund,
                    "cost": cost,
                    "turnover": turnover,
                    "net": net,
                    "net_2x_cost": net_2x,
                }
            )
            prev_port_weights = port_weights

        # Count positions still open at rolling window boundary
        for pinfo in active_specs.values():
            if int(pinfo["state"]) != 0:
                exit_reason_counts["window_end"] += 1

        eq_win = 1.0
        for r in win_nets:
            eq_win *= 1.0 + r
        windows_summary.append(
            {
                "window_index": w_idx,
                "train_start_ts_ms": int(ts[tr_lo]),
                "train_end_ts_ms": int(ts[tr_hi - 1]),
                "test_start_ts_ms": int(ts[w_start]),
                "test_end_ts_ms": int(ts[w_end - 1]),
                "eligible_symbols": len(eligible_syms),
                "candidate_pairs_tested": tested_in_win,
                "selected_pairs": [f"{c.symbol_y}/{c.symbol_x}" for c in selected_cands],
                "pair_weights": pair_weights,
                "test_bars": len(win_nets),
                "window_net_return": round(eq_win - 1.0, 6),
                "breakdown_exits": win_breakdowns,
                "stop_z_exits": win_stops,
            }
        )
        w_idx += 1
        w_start = w_end

    port_nets = [float(p["net"]) for p in periods]
    port_nets_2x = [float(p["net_2x_cost"]) for p in periods]
    ppy = (365.0 * 24.0) / cfg.bar_hours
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

    boot_1x = moving_block_bootstrap(port_nets, block_size=cfg.block_size, n_boot=cfg.n_boot, seed=cfg.seed)
    boot_2x = moving_block_bootstrap(port_nets_2x, block_size=cfg.block_size, n_boot=cfg.n_boot, seed=cfg.seed)

    effective_trials = max(int(number_of_trials), total_candidate_pairs_screened, 1)
    funding_diag = _summarize_portfolio_funding(
        total_slots=total_slots,
        observed_slots=observed_slots,
        zero_slots=zero_slots,
        missing_slots=missing_slots,
        unknown_interval_slots=unknown_interval_slots,
        mixed_interval_slots=mixed_interval_slots,
        intervals_hours=intervals_hours,
        missing_symbols=missing_symbols,
        funding_supplied=funding_supplied,
    )
    metrics_sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="crypto_24x7_bars",
        periods_per_year=ppy,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="compounded_period_returns",
        notes="causal rolling walk-forward StatArb portfolio with periodic re-screening, breakdown exit & cooldown",
    )
    exp_acct = _build_exploration_record(
        record_id=record_id,
        spec_sha256=spec_sha256,
        mode="rolling_walk_forward",
        tests_conducted=effective_trials,
        parameters={
            "mode": "rolling_walk_forward",
            "train_window": cfg.train_window,
            "test_window": cfg.test_window,
            "screening_windows": len(windows_summary),
            "total_candidate_pairs_screened": total_candidate_pairs_screened,
            "unique_candidate_pairs_screened": len(unique_candidate_pairs),
            "unique_selected_pairs": len(unique_selected_pairs),
            "allocation_method": cfg.allocation_method,
        },
        exploratory_stat={
            "periods": len(port_nets),
            "sharpe_annualized": sharpe_val,
            "total_return": eq_1x - 1.0,
            "total_return_2x_cost": eq_2x - 1.0,
            "breakdown_exits": exit_reason_counts["cointegration_breakdown"],
            "stop_z_exits": exit_reason_counts["stop_z"],
        },
        ts_end_ms=int(ts[-1]),
        ledger_path=ledger_path,
    )

    return {
        "record_id": record_id,
        "kind": KIND,
        "mode": "rolling_walk_forward",
        "name": name or f"Rolling StatArb ({cfg.train_window}/{cfg.test_window})",
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "spec": spec_dict,
        "spec_sha256": spec_sha256,
        "start_ts_ms": int(ts[cfg.train_window]),
        "end_ts_ms": int(ts[-1]),
        "selected_pairs": sorted(unique_selected_pairs),
        "total_candidate_pairs_screened": total_candidate_pairs_screened,
        "unique_candidate_pairs_screened": len(unique_candidate_pairs),
        "data_hygiene": hygiene.to_dict(),
        "funding_diagnostics": funding_diag,
        "exploration_accounting": exp_acct,
        "summary": {
            "periods": len(port_nets),
            "active_bars": sum(1 for p in periods if p["active_pairs"] > 0),
            "screening_windows": len(windows_summary),
            "unique_pairs_traded": len(unique_selected_pairs),
            "total_candidate_pairs_screened": total_candidate_pairs_screened,
            "unique_candidate_pairs_screened": len(unique_candidate_pairs),
            "effective_number_of_trials": effective_trials,
            "total_return": eq_1x - 1.0,
            "total_return_2x_cost": eq_2x - 1.0,
            "cagr": cagr_val,
            "sharpe_annualized": sharpe_val,
            "sortino_annualized": sortino_val,
            "calmar": calmar_val,
            "max_drawdown": mdd,
            "mean_period_return": float(np.mean(port_nets)) if port_nets else None,
            "period_std": float(np.std(port_nets, ddof=1)) if len(port_nets) >= 2 else None,
            "mean_turnover": float(np.mean([p["turnover"] for p in periods])) if periods else None,
            "total_cost": sum(float(p["cost"]) for p in periods),
            "total_funding": sum(float(p["funding"]) for p in periods),
            "p_positive": boot_1x.p_positive,
            "p_positive_2x_cost": boot_2x.p_positive,
            "exit_reason_counts": dict(exit_reason_counts),
            "cooldown_blocked_bars": cooldown_blocked_bars,
            "metrics_semantics": metrics_sem.to_dict(),
        },
        "windows": windows_summary,
        "periods": periods,
        "validation_diagnostics": single_run_validation_diagnostics(
            port_nets,
            number_of_trials=effective_trials,
            purge_gap=None,
            post_test_embargo="NOT_APPLICABLE",
        ),
        "pbo_diagnostics": (
            evaluate_multi_config_pbo(
                {pid: rets for pid, rets in pair_oos_contrib_by_pid.items() if len(rets) >= 8},
                n_blocks=8,
            )
            if len([r for r in pair_oos_contrib_by_pid.values() if len(r) >= 8]) >= 2
            else {"status": "NOT_APPLICABLE", "reason": "FEWER_THAN_TWO_LONG_SERIES", "pbo": None}
        ),
    }


__all__ = [
    "ENGINE",
    "KIND",
    "PairCandidate",
    "RollingWalkForwardSpec",
    "allocate_pair_risk_budget",
    "run_multi_pair_portfolio",
    "run_rolling_walk_forward_portfolio",
    "screen_cointegrated_pairs",
    "screen_cointegrated_pairs_with_accounting",
]
