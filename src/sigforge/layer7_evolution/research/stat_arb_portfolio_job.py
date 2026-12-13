"""Run-once exploratory job for multi-pair Statistical Arbitrage portfolios.

Follows the owner-approved one-shot authoring lifecycle (``research_authoring`` ->
``research_runs`` -> ``scripts/research/research_run.py``):
- ``check_spec`` & ``coverage_check`` read metadata/bar counts only (never returns).
- ``run_spec`` executes strictly offline, opens SQLite stores ``mode=ro``, applies
  ``data_hygiene.load_tradable_daily_bars``, records full candidate-pair trial counts
  into ``ExplorationRecord``, and enforces ``stat_kind="EXPLORATORY"`` and
  ``authorizes_orders=False``.
"""

from __future__ import annotations

import math
import sqlite3
import statistics
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.research import data_hygiene as dh
from sigforge.layer7_evolution.research import stat_arb_portfolio as sap
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord

ENGINE = sap.ENGINE
KIND = sap.KIND
MODES = ("rolling_walk_forward", "static_warmup")
ALLOWED_ALLOCATIONS = ("inverse_vol", "equal_weight")
MIN_SYMBOLS = 2
MAX_SYMBOLS = 25


class SpecError(ValueError):
    """Validation error with a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _iso_date(raw: Any, field: str) -> date:
    if not isinstance(raw, str) or not raw.strip():
        raise SpecError(field.upper(), f"{field} must be an ISO date YYYY-MM-DD")
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError as exc:
        raise SpecError(field.upper(), f"invalid ISO date for {field}: {raw!r}") from exc


def check_spec(
    payload: Mapping[str, Any],
    *,
    available_symbols: Sequence[str] = (),
    today: date | None = None,
) -> dict[str, Any]:
    """Validate and canonicalize a ``stat_arb_portfolio`` specification without reading returns."""
    mode = str(payload.get("mode") or "rolling_walk_forward").strip().lower()
    if mode not in MODES:
        raise SpecError("MODE", f"mode must be one of {MODES}, got {mode!r}")

    start_d = _iso_date(payload.get("start"), "start")
    end_d = _iso_date(payload.get("end"), "end")
    if end_d <= start_d:
        raise SpecError("WINDOW", "end date must be strictly after start date")
    if today is not None and end_d > today:
        raise SpecError("WINDOW", f"end date {end_d.isoformat()} cannot be in the future")

    raw_symbols = payload.get("symbols")
    avail_set = {str(s).strip().upper() for s in available_symbols if str(s).strip()}
    if raw_symbols is not None:
        if not isinstance(raw_symbols, Sequence) or isinstance(raw_symbols, (str, bytes)):
            raise SpecError("SYMBOLS", "symbols must be a list of ticker strings")
        norm_syms = sorted({str(s).strip().upper() for s in raw_symbols if str(s).strip()})
        if not (MIN_SYMBOLS <= len(norm_syms) <= MAX_SYMBOLS):
            raise SpecError("SYMBOLS", f"symbols must contain between {MIN_SYMBOLS} and {MAX_SYMBOLS} unique tickers")
        if avail_set:
            missing = [s for s in norm_syms if s not in avail_set]
            if missing:
                raise SpecError("SYMBOLS", f"unknown symbol(s) not present in local store: {missing[:10]}")
        universe_top_n = len(norm_syms)
    else:
        norm_syms = None
        universe_top_n = int(payload.get("universe_top_n", 15))
        if not (MIN_SYMBOLS <= universe_top_n <= MAX_SYMBOLS):
            raise SpecError("UNIVERSE_TOP_N", f"universe_top_n must be between {MIN_SYMBOLS} and {MAX_SYMBOLS}")

    train_window = int(payload.get("train_window", 180 if mode == "rolling_walk_forward" else 90))
    test_window = int(payload.get("test_window", 60))
    max_pairs = int(payload.get("max_pairs", 5))
    max_half_life = float(payload.get("max_half_life", 30.0))
    zscore_window = int(payload.get("zscore_window", 20))
    entry_z = float(payload.get("entry_z", 2.0))
    exit_z = float(payload.get("exit_z", 0.5))
    stop_z = float(payload.get("stop_z", 3.5))
    breakdown_adf_window = int(payload.get("breakdown_adf_window", 60))
    breakdown_check_every = int(payload.get("breakdown_check_every", 5))
    breakdown_significance = str(payload.get("breakdown_significance", "10%")).strip()
    cooldown_bars = int(payload.get("cooldown_bars", 10))
    use_log_prices = bool(payload.get("use_log_prices", True))
    allocation_method = str(payload.get("allocation_method", "inverse_vol")).strip().lower()
    max_weight_per_pair = float(payload.get("max_weight_per_pair", 0.5))
    cost_bps_per_side = float(payload.get("cost_bps_per_side", 8.5))
    seed = int(payload.get("seed", 0))

    span_days = (end_d - start_d).days + 1
    if span_days < train_window + 5:
        raise SpecError("WINDOW", f"date span ({span_days}d) must exceed train_window ({train_window}d) + 5")

    try:
        # Validate parameter bounds via canonical RollingWalkForwardSpec
        sap.RollingWalkForwardSpec(
            train_window=train_window,
            test_window=test_window,
            max_pairs=max_pairs,
            max_half_life=max_half_life,
            zscore_window=zscore_window,
            entry_z=entry_z,
            exit_z=exit_z,
            stop_z=stop_z,
            breakdown_adf_window=breakdown_adf_window,
            breakdown_check_every=breakdown_check_every,
            breakdown_significance=breakdown_significance,
            cooldown_bars=cooldown_bars,
            use_log_prices=use_log_prices,
            allocation_method=allocation_method,
            max_weight_per_pair=max_weight_per_pair,
            cost_bps_per_side=cost_bps_per_side,
            seed=seed,
        )
    except ValueError as exc:
        raise SpecError("PARAMS", str(exc)) from exc

    return {
        "engine": ENGINE,
        "mode": mode,
        "start": start_d.isoformat(),
        "end": end_d.isoformat(),
        "symbols": norm_syms,
        "universe_top_n": universe_top_n,
        "train_window": train_window,
        "test_window": test_window,
        "max_pairs": max_pairs,
        "max_half_life": max_half_life,
        "zscore_window": zscore_window,
        "entry_z": entry_z,
        "exit_z": exit_z,
        "stop_z": stop_z,
        "breakdown_adf_window": breakdown_adf_window,
        "breakdown_check_every": breakdown_check_every,
        "breakdown_significance": breakdown_significance,
        "cooldown_bars": cooldown_bars,
        "use_log_prices": use_log_prices,
        "allocation_method": allocation_method,
        "max_weight_per_pair": max_weight_per_pair,
        "cost_bps_per_side": cost_bps_per_side,
        "seed": seed,
    }


def estimated_trials(spec: Mapping[str, Any]) -> int:
    """Upper-bound candidate pair screening trials shown before owner approval."""
    syms = spec.get("symbols")
    n_syms = len(syms) if isinstance(syms, Sequence) and not isinstance(syms, (str, bytes)) else int(spec.get("universe_top_n", 15))
    pairs_per_screen = math.comb(max(2, n_syms), 2)
    if str(spec.get("mode") or "") == "static_warmup":
        return max(1, pairs_per_screen)
    try:
        span_days = (date.fromisoformat(str(spec["end"])) - date.fromisoformat(str(spec["start"]))).days + 1
    except (KeyError, ValueError):
        return max(1, pairs_per_screen)
    train_w = max(30, int(spec.get("train_window", 180)))
    test_w = max(5, int(spec.get("test_window", 60)))
    n_windows = max(1, math.ceil(max(1, span_days - train_w) / test_w))
    return max(1, pairs_per_screen * n_windows)


def coverage_check(data_dir: Path | str, spec: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only bar coverage & hygiene check (never inspects returns)."""
    root = Path(data_dir)
    perp_db = root / dh.STORE_RELPATH
    if not perp_db.is_file():
        return {"available": False, "reason": "NO_LOCAL_DATA", "eligible_symbols": 0}
    try:
        bars = dh.load_tradable_daily_bars(root)
    except (sqlite3.Error, OSError) as exc:
        return {"available": False, "reason": f"STORE_UNREADABLE: {exc}", "eligible_symbols": 0}

    start_iso = str(spec["start"])
    end_iso = str(spec["end"])
    min_bars = int(spec["train_window"]) + 5
    selected = _select_causal_symbols(
        bars, start_iso=start_iso, end_iso=end_iso, train_window=int(spec["train_window"]),
        explicit_symbols=spec.get("symbols"), top_n=int(spec["universe_top_n"]),
    )
    eligible = _covered_symbols(bars, selected, start_iso, end_iso)
    return {
        "available": (len(eligible) == len(selected) >= MIN_SYMBOLS
                      and (date.fromisoformat(end_iso) - date.fromisoformat(start_iso)).days + 1 >= min_bars),
        "eligible_symbols": len(eligible),
        "required_min_bars": min_bars,
        "data_hygiene": bars.hygiene.to_dict(),
    }


def _covered_symbols(
    bars: dh.TradableDailyBars, selected: Sequence[str], start: str, end: str,
) -> list[str]:
    # After selection only. Never promote a substitute using future survival.
    required = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    return [s for s in selected if sum(start <= d <= end for d in bars.closes.get(s, {})) == required]


def _select_causal_symbols(
    bars: dh.TradableDailyBars,
    *,
    start_iso: str,
    end_iso: str,
    train_window: int,
    explicit_symbols: Sequence[str] | None,
    top_n: int,
) -> list[str]:
    if explicit_symbols:
        return [str(s).strip().upper() for s in explicit_symbols]

    start = date.fromisoformat(start_iso)
    init_days = [(start + timedelta(days=i)).isoformat() for i in range(train_window)]
    if init_days[-1] > end_iso:
        return []
    ranked: list[tuple[float, str]] = []
    for sym, day_map in bars.closes.items():
        if not all(d in day_map for d in init_days):
            continue
        qmap = bars.quote_volumes.get(sym) or {}
        volumes = [qmap.get(d) for d in init_days]
        if not all(v is not None and math.isfinite(v) and v > 0 for v in volumes):
            continue
        ranked.append((-statistics.median(volumes), sym))
    return [sym for _, sym in sorted(ranked)[:top_n]]


def rolling_spec(spec: Mapping[str, Any]) -> sap.RollingWalkForwardSpec:
    """Map author inputs to the actual parameters used by the rolling engine."""
    return sap.RollingWalkForwardSpec(
        train_window=int(spec["train_window"]),
        test_window=int(spec["test_window"]),
        max_pairs=int(spec["max_pairs"]),
        max_half_life=float(spec["max_half_life"]),
        zscore_window=int(spec["zscore_window"]),
        entry_z=float(spec["entry_z"]),
        exit_z=float(spec["exit_z"]),
        stop_z=float(spec["stop_z"]),
        breakdown_adf_window=int(spec["breakdown_adf_window"]),
        breakdown_check_every=int(spec["breakdown_check_every"]),
        breakdown_significance=str(spec["breakdown_significance"]),
        cooldown_bars=int(spec["cooldown_bars"]),
        use_log_prices=bool(spec["use_log_prices"]),
        allocation_method=str(spec["allocation_method"]),
        max_weight_per_pair=float(spec["max_weight_per_pair"]),
        cost_bps_per_side=float(spec["cost_bps_per_side"]),
        seed=int(spec["seed"]),
    )


def run_spec(
    data_dir: Path | str,
    record_id: str,
    name: str,
    spec: Mapping[str, Any],
    spec_sha256: str,
) -> tuple[dict[str, Any], list[ExplorationRecord]]:
    """Execute one approved exploratory StatArb portfolio run strictly offline (mode=ro)."""
    root = Path(data_dir)
    bars = dh.load_tradable_daily_bars(root)
    funding_db = root / wrd.STORE / "derivatives.db"
    funding = wrd.load_funding(root) if funding_db.is_file() else None

    start_iso = str(spec["start"])
    end_iso = str(spec["end"])
    train_window = int(spec["train_window"])
    symbols = _select_causal_symbols(
        bars,
        start_iso=start_iso,
        end_iso=end_iso,
        train_window=train_window,
        explicit_symbols=spec.get("symbols"),
        top_n=int(spec.get("universe_top_n", 15)),
    )
    if len(symbols) < MIN_SYMBOLS:
        raise RuntimeError(f"insufficient tradable symbols ({len(symbols)}) in [{start_iso}, {end_iso}]")

    if len(_covered_symbols(bars, symbols, start_iso, end_iso)) != len(symbols):
        raise RuntimeError("INCOMPLETE_SELECTED_CALENDAR")
    common_days = sorted(
        set.intersection(*(set(d for d in bars.closes[s] if start_iso <= d <= end_iso) for s in symbols))
    )
    if len(common_days) < train_window + 5:
        raise RuntimeError(
            f"insufficient common tradable days ({len(common_days)}) for train_window={train_window}"
        )

    ts_ms = [
        int(datetime.combine(date.fromisoformat(d), datetime.min.time(), tzinfo=timezone.utc).timestamp() * 1000)
        for d in common_days
    ]
    prices = {sym: [bars.closes[sym][d] for d in common_days] for sym in symbols}
    volumes = (
        {
            sym: [bars.quote_volumes.get(sym, {}).get(d, 0.0) for d in common_days]
            for sym in symbols
        }
        if bars.hygiene.volume_column_checked
        else None
    )

    mode = str(spec.get("mode") or "rolling_walk_forward")
    if mode == "rolling_walk_forward":
        rwf_spec = rolling_spec(spec)
        result = sap.run_rolling_walk_forward_portfolio(
            ts_ms,
            prices,
            spec=rwf_spec,
            volumes_by_symbol=volumes,
            funding_by_symbol=funding,
            record_id=record_id,
            name=name,
        )
    else:
        result = sap.run_multi_pair_portfolio(
            ts_ms,
            prices,
            pairs=None,
            max_pairs=int(spec["max_pairs"]),
            base_spec_kwargs={
                "estimation_window": train_window,
                "zscore_window": int(spec["zscore_window"]),
                "entry_z": float(spec["entry_z"]),
                "exit_z": float(spec["exit_z"]),
                "stop_z": float(spec["stop_z"]),
                "use_log_prices": bool(spec["use_log_prices"]),
                "cost_bps_per_side": float(spec["cost_bps_per_side"]),
                "seed": int(spec["seed"]),
            },
            allocation_method=str(spec["allocation_method"]),
            max_weight_per_pair=float(spec["max_weight_per_pair"]),
            funding_by_symbol=funding,
            volumes_by_symbol=volumes,
            record_id=record_id,
        )

    result["name"] = name
    result["spec_sha256"] = spec_sha256
    result["store_data_hygiene"] = bars.hygiene.to_dict()
    result["symbols_universe"] = symbols
    result["common_days_count"] = len(common_days)

    acct_raw = dict(result["exploration_accounting"])
    acct_raw.pop("kind", None)
    record = ExplorationRecord(**acct_raw)
    return result, [record]


__all__ = [
    "ALLOWED_ALLOCATIONS",
    "ENGINE",
    "KIND",
    "MAX_SYMBOLS",
    "MIN_SYMBOLS",
    "MODES",
    "SpecError",
    "check_spec",
    "coverage_check",
    "estimated_trials",
    "run_spec",
]
