from __future__ import annotations

from sigforge.layer2_factor.ic import cross_sectional_ic_at_ts, pearson
from sigforge.layer2_factor.schema import (
    CorrelationPair,
    CorrelationResult,
    FactorDecayResult,
    FactorICSeriesPoint,
    FactorLeaderboard,
    FactorLeaderboardRow,
    FactorReport,
    ICHeatmapResult,
    QuintileSeriesPoint,
    QuintileSummary,
)
from sigforge.layer2_factor.store import FactorPanelStore


def assign_quintiles(values: dict[str, float]) -> dict[str, int]:
    """Map symbol -> quintile 1 (lowest) .. 5 (highest)."""
    if len(values) < 5:
        return {}
    ranked = sorted(values.items(), key=lambda item: item[1])
    n = len(ranked)
    out: dict[str, int] = {}
    for i, (sym, _val) in enumerate(ranked):
        # 0..n-1 -> 1..5
        q = min(5, int(i * 5 / n) + 1)
        out[sym] = q
    return out


def quintile_returns_at_ts(
    panel: dict[str, dict[str, float]],
    forward: dict[str, float],
    factor_id: str,
) -> dict[int, float]:
    factor_vals = {
        sym: float(fac[factor_id])
        for sym, fac in panel.items()
        if factor_id in fac and sym in forward
    }
    buckets = assign_quintiles(factor_vals)
    if not buckets:
        return {}
    sums: dict[int, list[float]] = {q: [] for q in range(1, 6)}
    for sym, q in buckets.items():
        sums[q].append(float(forward[sym]))
    return {q: sum(vals) / len(vals) for q, vals in sums.items() if vals}


def aggregate_quintile_summary(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
) -> QuintileSummary:
    timestamps = store.list_timestamps(exchange=exchange, limit=max(window_days, 10))
    per_q: dict[int, list[float]] = {q: [] for q in range(1, 6)}
    ts_count = 0
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        if len(forward) < 5:
            continue
        qrets = quintile_returns_at_ts(panel, forward, factor_id)
        if len(qrets) < 2:
            continue
        ts_count += 1
        for q, ret in qrets.items():
            per_q[q].append(ret)

    means = {q: (sum(vals) / len(vals) if vals else None) for q, vals in per_q.items()}
    q5 = means.get(5)
    q1 = means.get(1)
    spread = (q5 - q1) if q5 is not None and q1 is not None else None
    return QuintileSummary(
        q1_mean=means.get(1),
        q2_mean=means.get(2),
        q3_mean=means.get(3),
        q4_mean=means.get(4),
        q5_mean=means.get(5),
        long_short_spread=spread,
        ts_count=ts_count,
    )


def _ic_series(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
) -> list[FactorICSeriesPoint]:
    timestamps = store.list_timestamps(exchange=exchange, limit=max(window_days, 10))
    series: list[FactorICSeriesPoint] = []
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        if len(forward) < 3:
            continue
        ic = cross_sectional_ic_at_ts(panel, forward, factor_id)
        if ic is not None:
            series.append(FactorICSeriesPoint(ts=ts, ic=ic))
    return series


def compute_ic_decay(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
    recent_days: int = 15,
    prior_days: int = 15,
) -> FactorDecayResult:
    series = _ic_series(
        store,
        exchange=exchange,
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
    )
    if len(series) < 4:
        return FactorDecayResult(
            factor_id=factor_id,
            horizon=horizon,
            recent_days=recent_days,
            prior_days=prior_days,
            message="insufficient IC samples for decay",
        )
    # _ic_series is newest first; slice a chronological copy so "recent" is the latest window.
    series = list(reversed(series))
    recent = series[-recent_days:]
    prior = series[-(recent_days + prior_days) : -recent_days] if len(series) > recent_days else []
    recent_mean = sum(p.ic for p in recent) / len(recent) if recent else None
    prior_mean = sum(p.ic for p in prior) / len(prior) if prior else None
    delta = (recent_mean - prior_mean) if recent_mean is not None and prior_mean is not None else None
    return FactorDecayResult(
        factor_id=factor_id,
        horizon=horizon,
        recent_days=recent_days,
        prior_days=prior_days,
        recent_ic_mean=recent_mean,
        prior_ic_mean=prior_mean,
        decay_delta=delta,
        recent_n=len(recent),
        prior_n=len(prior),
    )


def _avg_correlation_at_ts(
    panel: dict[str, dict[str, float]],
    factor_a: str,
    factor_b: str,
) -> float | None:
    xs: list[float] = []
    ys: list[float] = []
    for sym, fac in panel.items():
        if factor_a in fac and factor_b in fac:
            xs.append(float(fac[factor_a]))
            ys.append(float(fac[factor_b]))
    return pearson(xs, ys)


def factor_correlation_matrix(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_ids: list[str],
    window_days: int,
    threshold: float = 0.7,
) -> CorrelationResult:
    timestamps = store.list_timestamps(exchange=exchange, limit=max(window_days, 10))
    if len(factor_ids) < 2:
        return CorrelationResult(
            factor_ids=factor_ids,
            window_days=window_days,
            matrix={},
            redundant_pairs=[],
            sample_ts=0,
        )

    accum: dict[tuple[str, str], list[float]] = {}
    sample_ts = 0
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        if len(panel) < 5:
            continue
        sample_ts += 1
        for i, fa in enumerate(factor_ids):
            for fb in factor_ids[i + 1 :]:
                r = _avg_correlation_at_ts(panel, fa, fb)
                if r is not None:
                    accum.setdefault((fa, fb), []).append(r)

    matrix: dict[str, dict[str, float | None]] = {
        fid: {other: (1.0 if fid == other else None) for other in factor_ids} for fid in factor_ids
    }
    redundant: list[CorrelationPair] = []
    for (fa, fb), vals in accum.items():
        mean_r = sum(vals) / len(vals)
        matrix[fa][fb] = mean_r
        matrix[fb][fa] = mean_r
        if abs(mean_r) >= threshold:
            redundant.append(CorrelationPair(factor_a=fa, factor_b=fb, correlation=mean_r))

    redundant.sort(key=lambda p: abs(p.correlation), reverse=True)
    return CorrelationResult(
        factor_ids=factor_ids,
        window_days=window_days,
        matrix=matrix,
        redundant_pairs=redundant,
        sample_ts=sample_ts,
    )


def factor_rank_autocorrelation(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    window_days: int,
) -> float | None:
    """Mean Spearman correlation of the factor across symbols between consecutive ts."""
    from sigforge.layer2_factor.ic import spearman

    stamps = store.list_recent_timestamps(exchange=exchange, limit=max(window_days, 10))
    values = []
    for ts in stamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        values.append({s: f[factor_id] for s, f in panel.items() if factor_id in f})
    corrs = []
    for prev, cur in zip(values, values[1:]):
        common = sorted(set(prev) & set(cur))
        if len(common) >= 3:
            rho = spearman([prev[s] for s in common], [cur[s] for s in common])
            if rho is not None:
                corrs.append(rho)
    return sum(corrs) / len(corrs) if corrs else None


def build_factor_report(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
    include_ic_series: bool = False,
    decay_horizons: list[str] | None = None,
    include_value_distribution: bool = False,
) -> FactorReport:
    """Factor IC / quintile / decay report.

    ``include_value_distribution`` adds the factor value percentiles, which cost
    an extra panel-load pass: only the single-factor report (``/factor/report``,
    ``sf factor report``) asks for them; leaderboard and hypothesis callers do not.
    """
    from sigforge.layer2_factor.ic import compute_ic_from_store
    from sigforge.layer2_factor.ic_profile import horizon_half_life, value_percentiles

    ic = compute_ic_from_store(
        store,
        exchange=exchange,
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
    )
    quintiles = aggregate_quintile_summary(
        store,
        exchange=exchange,
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
    )
    decay = compute_ic_decay(
        store,
        exchange=exchange,
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
    )
    series = _ic_series(
        store,
        exchange=exchange,
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
    ) if include_ic_series else []

    horizon_decay = None
    if decay_horizons:
        ic_by_horizon: dict[str, float] = {}
        for h in dict.fromkeys(decay_horizons):
            pts = _ic_series(
                store,
                exchange=exchange,
                factor_id=factor_id,
                horizon=h,
                window_days=window_days,
            )
            if pts:
                ic_by_horizon[h] = sum(p.ic for p in pts) / len(pts)
        horizon_decay = horizon_half_life(ic_by_horizon)

    percentiles: dict[str, float] | None = None
    if include_value_distribution:
        panel_values: list[float] = []
        for ts in store.list_timestamps(exchange=exchange, limit=max(window_days, 10)):
            for fac in store.load_panel(ts=ts, exchange=exchange).values():
                if factor_id in fac:
                    panel_values.append(float(fac[factor_id]))
        percentiles = value_percentiles(panel_values)

    message = ""
    if ic.sample_n == 0:
        message = "no IC samples; run factor compute to populate panel"
    elif quintiles.ts_count == 0:
        message = "insufficient data for quintile buckets"

    return FactorReport(
        factor_id=factor_id,
        horizon=horizon,
        window_days=window_days,
        ic=ic,
        quintiles=quintiles,
        decay=decay,
        ic_series=series,
        horizon_decay=horizon_decay,
        value_percentiles=percentiles,
        rank_autocorrelation=factor_rank_autocorrelation(
            store, exchange=exchange, factor_id=factor_id, window_days=window_days
        ),
        message=message,
    )


def build_leaderboard(
    store: FactorPanelStore,
    *,
    exchange: str,
    profile: str,
    factor_ids: list[str],
    horizon: str,
    window_days: int,
    top: int | None = None,
    sort: str = "ic_ir",
    correlate_threshold: float = 0.7,
    decay_halt_delta: float = -0.03,
) -> FactorLeaderboard:
    from datetime import datetime, timezone

    corr = factor_correlation_matrix(
        store,
        exchange=exchange,
        factor_ids=factor_ids,
        window_days=window_days,
        threshold=correlate_threshold,
    )
    redundant_map: dict[str, list[str]] = {}
    for pair in corr.redundant_pairs:
        redundant_map.setdefault(pair.factor_a, []).append(pair.factor_b)
        redundant_map.setdefault(pair.factor_b, []).append(pair.factor_a)

    rows: list[FactorLeaderboardRow] = []
    for fid in factor_ids:
        report = build_factor_report(
            store,
            exchange=exchange,
            factor_id=fid,
            horizon=horizon,
            window_days=window_days,
        )
        decay_flag = _decay_flag(report.decay.decay_delta, decay_halt_delta)
        rows.append(
            FactorLeaderboardRow(
                factor_id=fid,
                ic_mean=report.ic.ic_mean,
                ic_ir=report.ic.ic_ir,
                hit_rate=report.ic.hit_rate,
                sample_n=report.ic.sample_n,
                long_short_spread=report.quintiles.long_short_spread,
                decay_delta=report.decay.decay_delta,
                decay_flag=decay_flag,
                redundant_with=redundant_map.get(fid, []),
            )
        )

    def sort_key(row: FactorLeaderboardRow) -> float:
        if sort == "spread":
            return abs(row.long_short_spread or 0.0)
        return abs(row.ic_ir or 0.0)

    rows.sort(key=sort_key, reverse=True)
    rows = [r for r in rows if r.decay_flag != "halt"]
    if top is not None:
        rows = rows[:top]

    return FactorLeaderboard(
        computed_at=datetime.now(timezone.utc).isoformat(),
        profile=profile,
        horizon=horizon,
        window_days=window_days,
        sort=sort,
        rows=rows,
    )


def _decay_flag(decay_delta: float | None, halt_delta: float) -> str:
    if decay_delta is None:
        return "unknown"
    if decay_delta <= halt_delta:
        return "halt"
    if decay_delta <= halt_delta / 2:
        return "warning"
    return "healthy"


def build_quintile_series(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
) -> list[QuintileSeriesPoint]:
    from sigforge.layer2_factor.schema import QuintileSeriesPoint

    timestamps = store.list_recent_timestamps(exchange=exchange, limit=window_days)
    series: list[QuintileSeriesPoint] = []
    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        qrets = quintile_returns_at_ts(panel, forward, factor_id)
        if len(qrets) < 2:
            continue
        q5 = qrets.get(5)
        q1 = qrets.get(1)
        spread = (q5 - q1) if q5 is not None and q1 is not None else None
        series.append(
            QuintileSeriesPoint(
                ts=ts,
                q1_mean=qrets.get(1),
                q2_mean=qrets.get(2),
                q3_mean=qrets.get(3),
                q4_mean=qrets.get(4),
                q5_mean=qrets.get(5),
                long_short_spread=spread,
            )
        )
    return series


def build_ic_heatmap(
    store: FactorPanelStore,
    *,
    exchange: str,
    factor_ids: list[str],
    horizon: str,
    window_days: int,
    profile: str = "",
) -> ICHeatmapResult:
    from sigforge.layer2_factor.schema import ICHeatmapResult

    timestamps = store.list_recent_timestamps(exchange=exchange, limit=window_days)
    values: list[list[float | None]] = []
    for fid in factor_ids:
        row: list[float | None] = []
        for ts in timestamps:
            panel = store.load_panel(ts=ts, exchange=exchange)
            forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
            if len(forward) < 3:
                row.append(None)
                continue
            row.append(cross_sectional_ic_at_ts(panel, forward, fid))
        values.append(row)
    return ICHeatmapResult(
        profile=profile,
        horizon=horizon,
        window_days=window_days,
        timestamps=timestamps,
        factor_ids=factor_ids,
        values=values,
    )
