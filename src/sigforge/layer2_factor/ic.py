from __future__ import annotations

import math

from sigforge.layer2_factor.registry import zscore_cross_section
from sigforge.layer2_factor.schema import FactorICResult
from sigforge.layer2_factor.store import FactorPanelStore


def information_ratio(ics: list[float]) -> float | None:
    """IC information ratio = mean(IC) / sample_std(IC). None if <2 samples or zero std."""
    n = len(ics)
    if n < 2:
        return None
    mean_ic = sum(ics) / n
    var = sum((x - mean_ic) ** 2 for x in ics) / (n - 1)
    if var <= 0:
        return None
    std = math.sqrt(var)
    if std <= max(abs(mean_ic), 1.0) * 1e-12:
        return None
    return mean_ic / std


def pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def cross_sectional_ic_at_ts(
    panel: dict[str, dict[str, float]],
    forward: dict[str, float],
    factor_id: str,
) -> float | None:
    xs: list[float] = []
    ys: list[float] = []
    for sym, ret in forward.items():
        fac = panel.get(sym, {})
        if factor_id not in fac:
            continue
        xs.append(float(fac[factor_id]))
        ys.append(float(ret))
    return pearson(xs, ys)


def compute_ic_from_store(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
) -> FactorICResult:
    timestamps = store.list_timestamps(exchange=exchange, limit=max(window_days, 10))
    ics: list[float] = []
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        if len(forward) < 3:
            continue
        ic = cross_sectional_ic_at_ts(panel, forward, factor_id)
        if ic is not None:
            ics.append(ic)

    if not ics:
        return FactorICResult(
            factor_id=factor_id,
            horizon=horizon,
            window_days=window_days,
            sample_n=0,
        )

    mean_ic = sum(ics) / len(ics)
    ic_ir = information_ratio(ics)
    hit_rate = sum(1 for x in ics if x > 0) / len(ics)

    store.save_ic(
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
        ic_mean=mean_ic,
        ic_ir=ic_ir,
        hit_rate=hit_rate,
        sample_n=len(ics),
    )
    return FactorICResult(
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
        ic_mean=mean_ic,
        ic_ir=ic_ir,
        hit_rate=hit_rate,
        sample_n=len(ics),
    )


def compute_ic_from_panel_history(
    panel_history: list[dict[str, dict[str, float]]],
    forward_history: list[dict[str, float]],
    *,
    factor_id: str,
    horizon: str,
    window_days: int,
) -> FactorICResult:
    ics: list[float] = []
    for panel, forward in zip(panel_history, forward_history):
        ic = cross_sectional_ic_at_ts(panel, forward, factor_id)
        if ic is not None:
            ics.append(ic)
    if not ics:
        return FactorICResult(factor_id=factor_id, horizon=horizon, window_days=window_days, sample_n=0)
    mean_ic = sum(ics) / len(ics)
    ic_ir = information_ratio(ics)
    hit_rate = sum(1 for x in ics if x > 0) / len(ics)
    return FactorICResult(
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
        ic_mean=mean_ic,
        ic_ir=ic_ir,
        hit_rate=hit_rate,
        sample_n=len(ics),
    )
