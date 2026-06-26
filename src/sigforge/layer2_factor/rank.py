from __future__ import annotations

from sigforge.layer2_factor.registry import zscore_cross_section
from sigforge.layer2_factor.schema import FactorRankResult, FactorRow


def rank_panel(
    panel: dict[str, dict[str, float]],
    *,
    weights: dict[str, float],
    profile: str,
    ts: str,
    timeframe: str,
    top: int | None = None,
) -> FactorRankResult:
    active_weights = {k: v for k, v in weights.items() if v}
    factor_ids = list(active_weights.keys()) or _all_factor_ids(panel)

    z_by_factor: dict[str, dict[str, float]] = {}
    for fid in factor_ids:
        slice_vals = {sym: fac[fid] for sym, fac in panel.items() if fid in fac}
        if slice_vals:
            z_by_factor[fid] = zscore_cross_section(slice_vals)

    rows: list[FactorRow] = []
    for sym, factors in panel.items():
        score = 0.0
        used = 0
        for fid, weight in active_weights.items():
            zmap = z_by_factor.get(fid, {})
            if sym in zmap:
                score += weight * zmap[sym]
                used += 1
            elif fid in factors:
                score += weight * float(factors[fid])
                used += 1
        if used == 0 and not active_weights:
            score = sum(factors.values()) / max(len(factors), 1)
        rows.append(FactorRow(symbol=sym, factors=factors, composite_score=score))

    rows.sort(key=lambda r: r.composite_score or 0.0, reverse=True)
    if top is not None:
        rows = rows[:top]
    return FactorRankResult(profile=profile, ts=ts, timeframe=timeframe, rows=rows)


def _all_factor_ids(panel: dict[str, dict[str, float]]) -> list[str]:
    seen: set[str] = set()
    for fac in panel.values():
        seen.update(fac.keys())
    return sorted(seen)
