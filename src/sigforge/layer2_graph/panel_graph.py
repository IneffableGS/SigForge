from __future__ import annotations

import math


def simple_returns(closes: list[float]) -> list[float]:
    if len(closes) < 2:
        return []
    out: list[float] = []
    for i in range(1, len(closes)):
        prev = closes[i - 1]
        if prev == 0:
            out.append(0.0)
        else:
            out.append(closes[i] / prev - 1.0)
    return out


def pearson(x: list[float], y: list[float]) -> float | None:
    n = min(len(x), len(y))
    if n < 3:
        return None
    xs = x[-n:]
    ys = y[-n:]
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys, strict=True))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in xs))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ys))
    if den_x < 1e-12 or den_y < 1e-12:
        return None
    return num / (den_x * den_y)


def correlation_matrix(
    symbol_closes: dict[str, list[float]],
    *,
    lookback: int = 24,
) -> dict[str, dict[str, float]]:
    rets: dict[str, list[float]] = {}
    for sym, closes in symbol_closes.items():
        series = simple_returns(closes)
        if len(series) >= 3:
            rets[sym] = series[-lookback:]
    symbols = list(rets.keys())
    matrix: dict[str, dict[str, float]] = {s: {} for s in symbols}
    for i, a in enumerate(symbols):
        for b in symbols[i:]:
            corr = pearson(rets[a], rets[b])
            if corr is None:
                continue
            matrix[a][b] = corr
            matrix[b][a] = corr
    return matrix


def lead_lag_score(anchor: list[float], target: list[float], *, max_lag: int = 3) -> float:
    """Best positive lag correlation where anchor leads target (Phase 1 lead-lag)."""
    a = simple_returns(anchor)
    t = simple_returns(target)
    if len(a) < max_lag + 5 or len(t) < max_lag + 5:
        return 0.0
    best = 0.0
    for lag in range(1, max_lag + 1):
        n = min(len(a), len(t)) - lag
        if n < 3:
            continue
        corr = pearson(a[-n - lag : -lag], t[-n:])
        if corr is not None and corr > best:
            best = corr
    return best
