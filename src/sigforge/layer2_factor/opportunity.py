"""P0-C: Universe -> Ranking -> Candidate Selection (pure contracts + selector).

Consumes the existing cross-sectional ``rank_panel`` output and a universe
provenance snapshot, applies quality / liquidity / regime seams, and emits a
deterministic ``CandidateSelection`` (candidate_rank / selection_reason /
universe_provenance / freshness). Pure computation: no IO, no writes, no
trading semantics. Venue-agnostic (exchange/market_type come from provenance).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Sequence

from pydantic import BaseModel, Field

REASON_RANK_TOP_K = "rank_top_k"
REASON_EXCLUDED_RANK = "excluded_rank"
REASON_EXCLUDED_COVERAGE = "excluded_coverage"
REASON_EXCLUDED_LIQUIDITY = "excluded_liquidity"
REASON_EXCLUDED_REGIME = "excluded_regime"
REASON_EXCLUDED_UNIVERSE = "excluded_universe"


class UniverseProvenance(BaseModel):
    """Auditable universe snapshot provenance (research or production venue)."""

    universe_version: str = ""
    fingerprint: str = ""
    exchange: str
    market_type: str
    quote: str = "USDT"
    cached_at: str | None = None
    symbols_scanned: int = 0
    filters_applied: list[str] = Field(default_factory=list)
    fresh: bool = False


class CandidateOpportunity(BaseModel):
    """One ranked candidate with full selection provenance (P0-E/P0-D input)."""

    symbol: str
    candidate_rank: int
    composite_score: float | None = None
    factors: dict[str, float] = Field(default_factory=dict)
    factor_coverage: float = 0.0
    volume_24h_usdt: float | None = None
    selection_reason: str


class CandidateSelection(BaseModel):
    """Stable P0-C output contract (serializes via model_dump(mode='json'))."""

    profile: str
    ts: str
    timeframe: str
    universe_provenance: UniverseProvenance
    candidates: list[CandidateOpportunity] = Field(default_factory=list)
    rejected: list[dict] = Field(default_factory=list)
    message: str = ""


def universe_fresh(
    cached_at: str | None,
    refresh_hours: float,
    now: datetime | None = None,
) -> bool:
    """True when the universe cache timestamp is within refresh_hours."""
    if not cached_at:
        return False
    try:
        ts = datetime.fromisoformat(cached_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - ts).total_seconds() <= refresh_hours * 3600.0


def select_candidates(
    panel: dict[str, dict[str, float]],
    ranked,
    *,
    universe_provenance: UniverseProvenance,
    expected_factor_ids: Sequence[str],
    top_k: int,
    min_factor_coverage: float = 0.5,
    liquidity_volumes: dict[str, float] | None = None,
    min_volume_usdt: float | None = None,
    regime_label_provider: Callable[[str], str | None] | None = None,
    regime: str | None = None,
) -> CandidateSelection:
    """Deterministic candidate selection over ranked rows.

    ``ranked`` is a ``FactorRankResult`` or a sequence of ``FactorRow``.
    Filtering order: regime seam -> factor coverage -> liquidity -> top-k.
    Reason codes are the controlled vocabulary in this module.
    """
    rows = list(getattr(ranked, "rows", ranked) or [])
    expected = list(expected_factor_ids)
    liquidity = liquidity_volumes or {}

    eligible: list[tuple[str, float | None, dict[str, float], float, float | None]] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        symbol = str(row.symbol)
        if symbol in seen:
            continue
        seen.add(symbol)
        factors = dict(getattr(row, "factors", None) or {})
        if expected:
            covered = sum(1 for fid in expected if fid in factors)
            coverage = covered / len(expected)
        else:
            coverage = 1.0 if factors else 0.0

        if regime_label_provider is not None and regime:
            label = regime_label_provider(symbol)
            if label is not None and label != regime:
                rejected.append(
                    {
                        "symbol": symbol,
                        "reason": REASON_EXCLUDED_REGIME,
                        "detail": f"regime_label={label!r} != {regime!r}",
                    }
                )
                continue
        if coverage < min_factor_coverage:
            rejected.append(
                {
                    "symbol": symbol,
                    "reason": REASON_EXCLUDED_COVERAGE,
                    "detail": f"factor_coverage={coverage:.4f} < {min_factor_coverage}",
                }
            )
            continue
        volume = liquidity.get(symbol)
        if min_volume_usdt is not None and volume is not None and volume < min_volume_usdt:
            rejected.append(
                {
                    "symbol": symbol,
                    "reason": REASON_EXCLUDED_LIQUIDITY,
                    "detail": f"volume_24h_usdt={volume} < {min_volume_usdt}",
                }
            )
            continue
        eligible.append(
            (symbol, getattr(row, "composite_score", None), factors, coverage, volume)
        )

    # Deterministic ordering: composite desc, symbol asc (tie-break).
    eligible.sort(
        key=lambda item: (
            -(float(item[1]) if item[1] is not None else float("-inf")),
            item[0],
        )
    )

    candidates: list[CandidateOpportunity] = []
    for index, (symbol, score, factors, coverage, volume) in enumerate(eligible, start=1):
        if index <= top_k:
            candidates.append(
                CandidateOpportunity(
                    symbol=symbol,
                    candidate_rank=index,
                    composite_score=score,
                    factors=factors,
                    factor_coverage=round(coverage, 4),
                    volume_24h_usdt=volume,
                    selection_reason=REASON_RANK_TOP_K,
                )
            )
        else:
            rejected.append(
                {
                    "symbol": symbol,
                    "reason": REASON_EXCLUDED_RANK,
                    "detail": f"rank={index} > top_k={top_k}",
                }
            )

    rejected.sort(key=lambda item: item["symbol"])
    return CandidateSelection(
        profile=str(getattr(ranked, "profile", "") or ""),
        ts=str(getattr(ranked, "ts", "") or ""),
        timeframe=str(getattr(ranked, "timeframe", "") or ""),
        universe_provenance=universe_provenance,
        candidates=candidates,
        rejected=rejected,
        message=f"selected={len(candidates)} rejected={len(rejected)}",
    )
