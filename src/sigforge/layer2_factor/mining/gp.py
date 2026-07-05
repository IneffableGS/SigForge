from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer2_factor.ic import cross_sectional_ic_at_ts
from sigforge.layer2_factor.store import FactorPanelStore


@dataclass
class MinedFactorResult:
    expression: str
    factor_id: str
    ic_mean: float | None
    sample_n: int
    passed_gate: bool
    message: str = ""


def _eval_expression(expr: str, features: dict[str, float]) -> float | None:
    allowed = {k: float(v) for k, v in features.items()}
    try:
        value = eval(expr, {"__builtins__": {}}, allowed)  # noqa: S307
        if value is None or not isinstance(value, (int, float)):
            return None
        result = float(value)
        if result != result:  # NaN
            return None
        return result
    except Exception:
        return None


def mine_gp_factors(
    store: FactorPanelStore,
    *,
    exchange: str,
    base_factor_ids: list[str],
    horizon: str,
    window_days: int,
    min_ic: float = 0.02,
    population_size: int = 300,
    generations: int = 8,
    max_candidates: int = 5,
) -> list[MinedFactorResult]:
    """Discover symbolic combinations of existing panel factors with IC gate."""
    try:
        from gplearn.genetic import SymbolicTransformer
    except ImportError as exc:
        raise ImportError("pip install gplearn (or sigforge[factor-mining])") from exc

    timestamps = store.list_timestamps(exchange=exchange, limit=max(window_days, 10))
    if len(timestamps) < 5:
        return [
            MinedFactorResult(
                expression="",
                factor_id="",
                ic_mean=None,
                sample_n=0,
                passed_gate=False,
                message="insufficient panel timestamps",
            )
        ]

    x_rows: list[list[float]] = []
    y_rows: list[float] = []
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        if len(forward) < 5:
            continue
        for sym, fac in panel.items():
            if sym not in forward:
                continue
            vec = [fac.get(fid) for fid in base_factor_ids]
            if any(v is None for v in vec):
                continue
            x_rows.append([float(v) for v in vec])
            y_rows.append(float(forward[sym]))

    if len(x_rows) < 30:
        return [
            MinedFactorResult(
                expression="",
                factor_id="",
                ic_mean=None,
                sample_n=len(x_rows),
                passed_gate=False,
                message="insufficient aligned samples for GP",
            )
        ]

    import numpy as np

    x_arr = np.array(x_rows, dtype=float)
    y_arr = np.array(y_rows, dtype=float)
    est = SymbolicTransformer(
        generations=generations,
        population_size=population_size,
        hall_of_fame=max_candidates,
        n_components=max_candidates,
        parsimony_coefficient=0.001,
        random_state=42,
        function_set=("add", "sub", "mul", "div"),
        feature_names=base_factor_ids,
    )
    est.fit(x_arr, y_arr)

    results: list[MinedFactorResult] = []
    for idx, program in enumerate(est._best_programs[:max_candidates]):  # noqa: SLF001
        expr = str(program)
        factor_id = f"gp_mined_{idx}"
        ic_vals: list[float] = []
        for ts in timestamps:
            panel = store.load_panel(ts=ts, exchange=exchange)
            forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
            derived: dict[str, float] = {}
            for sym, fac in panel.items():
                if sym not in forward:
                    continue
                val = _eval_expression(expr, {fid: fac[fid] for fid in base_factor_ids if fid in fac})
                if val is not None:
                    derived[sym] = val
            ic = cross_sectional_ic_at_ts(
                {sym: {factor_id: v} for sym, v in derived.items()},
                forward,
                factor_id,
            )
            if ic is not None:
                ic_vals.append(ic)

        ic_mean = sum(ic_vals) / len(ic_vals) if ic_vals else None
        passed = ic_mean is not None and abs(ic_mean) >= min_ic
        results.append(
            MinedFactorResult(
                expression=expr,
                factor_id=factor_id,
                ic_mean=ic_mean,
                sample_n=len(ic_vals),
                passed_gate=passed,
                message="" if passed else f"|IC| below {min_ic}",
            )
        )
    results.sort(key=lambda r: abs(r.ic_mean or 0.0), reverse=True)
    return results
