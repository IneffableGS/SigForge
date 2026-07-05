from __future__ import annotations


def defi_systemic_score(defi: dict) -> float:
    """Phase 3 lite: aggregate DeFi chain TVL stress into a systemic score in [-1, 1]."""
    chains = defi.get("chains")
    if not isinstance(chains, dict) or not chains:
        return 0.0

    changes: list[float] = []
    for payload in chains.values():
        if not isinstance(payload, dict):
            continue
        chg = payload.get("tvl_change_7d_pct")
        if chg is None:
            continue
        try:
            changes.append(float(chg))
        except (TypeError, ValueError):
            continue

    if not changes:
        stable = defi.get("stablecoin_change_7d_pct")
        if stable is not None:
            try:
                return max(min(-float(stable) / 10.0, 1.0), -1.0)
            except (TypeError, ValueError):
                return 0.0
        return 0.0

    avg = sum(changes) / len(changes)
    dispersion = max(abs(c - avg) for c in changes)
    stress = -(avg / 10.0) + (dispersion / 20.0)
    return max(min(stress, 1.0), -1.0)
