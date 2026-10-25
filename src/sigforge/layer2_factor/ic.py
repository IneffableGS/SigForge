from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Literal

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


def average_ranks(values: list[float]) -> list[float]:
    """1-based ranks with ties sharing their average rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys):
        return None
    return pearson(average_ranks(xs), average_ranks(ys))


def cross_sectional_rank_ic_at_ts(
    panel: dict[str, dict[str, float]],
    forward: dict[str, float],
    factor_id: str,
) -> float | None:
    xs: list[float] = []
    ys: list[float] = []
    for sym, ret in forward.items():
        fac = panel.get(sym, {})
        if factor_id in fac:
            xs.append(float(fac[factor_id]))
            ys.append(float(ret))
    return spearman(xs, ys)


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


def _window_span(timestamps: list[str]) -> dict[str, object]:
    """First / last sampled timestamp and the days between them (None if unparseable)."""
    if not timestamps:
        return {}
    start, end = min(timestamps), max(timestamps)
    try:
        span = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 86_400
    except ValueError:
        span = None
    return {"window_start_ts": start, "window_end_ts": end, "window_span_days": span}


# Evidence schema of FactorICResult: 1 = window_days counts panel timestamps (the
# historical meaning, kept); 2 = calendar-day window (HG-AUDIT-1025-06).
IC_SCHEMA_POINTS = 1
IC_SCHEMA_DAYS = 2


def _timestamps_in_last_days(store: FactorPanelStore, *, exchange: str, days: int) -> list[str]:
    """Panel timestamps in (latest - days, latest], newest first."""
    latest = store.list_timestamps(exchange=exchange, limit=1)
    if not latest:
        return []
    start = datetime.fromisoformat(latest[0]) - timedelta(days=days)
    out: list[str] = []
    for ts in store.list_timestamps(exchange=exchange, limit=1_000_000):
        if datetime.fromisoformat(ts) <= start:
            break
        out.append(ts)
    return out


def compute_ic_from_store(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
    window_unit: Literal["points", "days"] = "points",
) -> FactorICResult:
    """IC over a trailing window.

    ``window_unit="points"`` (default, schema 1): ``window_days`` is a count of panel
    timestamps (at least 10), whatever their spacing; results are saved to
    ``factor_ic``. ``window_unit="days"`` (schema 2): the window is ``window_days``
    calendar days back from the latest timestamp; such results are returned but not
    saved, because ``factor_ic.window_days`` (part of its key) means points.
    """
    if window_unit == "days":
        timestamps = _timestamps_in_last_days(store, exchange=exchange, days=window_days)
    elif window_unit == "points":
        timestamps = store.list_timestamps(exchange=exchange, limit=max(window_days, 10))
    else:
        raise ValueError(f"window_unit must be 'points' or 'days': {window_unit!r}")
    schema = {
        "window_unit": window_unit,
        "window_points": len(timestamps),
        "ic_schema_version": IC_SCHEMA_DAYS if window_unit == "days" else IC_SCHEMA_POINTS,
    }
    ics: list[float] = []
    rank_ics: list[float] = []
    sampled_ts: list[str] = []
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        if len(forward) < 3:
            continue
        ic = cross_sectional_ic_at_ts(panel, forward, factor_id)
        if ic is not None:
            ics.append(ic)
            sampled_ts.append(ts)
        rank_ic = cross_sectional_rank_ic_at_ts(panel, forward, factor_id)
        if rank_ic is not None:
            rank_ics.append(rank_ic)

    if not ics:
        return FactorICResult(
            **schema,
            factor_id=factor_id,
            horizon=horizon,
            window_days=window_days,
            sample_n=0,
        )

    mean_ic = sum(ics) / len(ics)
    ic_ir = information_ratio(ics)
    hit_rate = sum(1 for x in ics if x > 0) / len(ics)

    if window_unit == "points":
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
        **schema,
        **_window_span(sampled_ts),
        rank_ic_mean=sum(rank_ics) / len(rank_ics) if rank_ics else None,
        rank_ic_ir=information_ratio(rank_ics),
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
        ic_mean=mean_ic,
        ic_ir=ic_ir,
        hit_rate=hit_rate,
        sample_n=len(ics),
    )
