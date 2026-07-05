from __future__ import annotations


def neighbor_momentum(
    symbol: str,
    correlations: dict[str, float],
    momentum_by_symbol: dict[str, float],
    *,
    min_corr: float = 0.3,
) -> float | None:
    """One-hop graph message passing: corr-weighted neighbor momentum (Phase 2 lite)."""
    weights: list[tuple[float, float]] = []
    for other, corr in correlations.items():
        if other == symbol:
            continue
        if abs(corr) < min_corr:
            continue
        mom = momentum_by_symbol.get(other)
        if mom is None:
            continue
        weights.append((abs(corr), mom * corr))
    if not weights:
        return None
    denom = sum(w for w, _ in weights)
    if denom <= 0:
        return None
    return sum(w * v for w, v in weights) / denom
