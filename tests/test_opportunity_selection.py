"""P0-C Step B: candidate selection contract + selector (TDD)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor.opportunity import (
    REASON_EXCLUDED_COVERAGE,
    REASON_EXCLUDED_LIQUIDITY,
    REASON_EXCLUDED_RANK,
    REASON_EXCLUDED_REGIME,
    REASON_RANK_TOP_K,
    UniverseProvenance,
    select_candidates,
    universe_fresh,
)
from sigforge.layer2_factor.rank import rank_panel
from sigforge.layer2_factor.schema import FactorRow
from sigforge.layer2_factor.store import FactorPanelStore


def _panel(tmp_path, n_symbols: int = 5):
    store = FactorPanelStore(tmp_path / "panel.db")
    symbols = [f"S{i}/USDT" for i in range(n_symbols)]
    factors = {sym: {"mom": float(i), "vol": 1.0 / (i + 1)} for i, sym in enumerate(symbols)}
    ts = "2026-08-11T04:00:00+00:00"
    for sym in symbols:
        store.upsert_factors(ts=ts, exchange="binance", symbol=sym, factors=factors[sym])
    return store, factors, ts, symbols


def _ranked(factors: dict[str, dict[str, float]], ts: str) -> list[FactorRow]:
    return rank_panel(
        factors, weights={"mom": 1.0}, profile="universe_momentum", ts=ts, timeframe="4h"
    ).rows


def _provenance(**overrides) -> UniverseProvenance:
    base = {
        "universe_version": "binance_spot_v1",
        "fingerprint": "973815b94920",
        "exchange": "binance",
        "market_type": "spot",
        "quote": "USDT",
        "cached_at": datetime.now(timezone.utc).isoformat(),
        "symbols_scanned": 5,
        "filters_applied": ["min_volume_24h_usdt", "min_listing_days"],
        "fresh": True,
    }
    base.update(overrides)
    return UniverseProvenance(**base)


def test_top_k_candidates_with_rank_and_reason(tmp_path) -> None:
    store, factors, ts, symbols = _panel(tmp_path)
    ranked = _ranked(factors, ts)
    result = select_candidates(
        factors,
        ranked,
        universe_provenance=_provenance(),
        expected_factor_ids=["mom", "vol"],
        top_k=3,
    )
    assert [c.symbol for c in result.candidates] == ["S4/USDT", "S3/USDT", "S2/USDT"]
    assert [c.candidate_rank for c in result.candidates] == [1, 2, 3]
    assert all(c.selection_reason == REASON_RANK_TOP_K for c in result.candidates)
    assert [r["symbol"] for r in result.rejected] == ["S0/USDT", "S1/USDT"]
    assert all(r["reason"] == REASON_EXCLUDED_RANK for r in result.rejected)


def test_deterministic_tie_break_by_symbol(tmp_path) -> None:
    store, factors, ts, _ = _panel(tmp_path)
    # force a tie: all composite scores equal
    tied = {sym: {"mom": 1.0} for sym in factors}
    ranked = _ranked(tied, ts)
    result = select_candidates(
        tied,
        ranked,
        universe_provenance=_provenance(),
        expected_factor_ids=["mom"],
        top_k=5,
    )
    symbols = [c.symbol for c in result.candidates]
    assert symbols == sorted(symbols)  # deterministic tie-break (ascending)


def test_excluded_coverage(tmp_path) -> None:
    store, factors, ts, _ = _panel(tmp_path)
    ranked = _ranked(factors, ts)
    result = select_candidates(
        factors,
        ranked,
        universe_provenance=_provenance(),
        expected_factor_ids=["mom", "vol", "extra"],
        top_k=5,
        min_factor_coverage=0.5,
    )
    # coverage = 2/3 for all symbols (mom+vol present) -> kept; no exclusions
    assert len(result.candidates) == 5
    # symbol missing all expected factors -> excluded
    sparse = {"S0/USDT": {}}
    sparse_ranked = _ranked(sparse, ts)
    result2 = select_candidates(
        sparse,
        sparse_ranked,
        universe_provenance=_provenance(symbols_scanned=1),
        expected_factor_ids=["mom", "vol"],
        top_k=1,
    )
    assert result2.candidates == []
    assert result2.rejected[0]["reason"] == REASON_EXCLUDED_COVERAGE


def test_excluded_liquidity(tmp_path) -> None:
    store, factors, ts, symbols = _panel(tmp_path)
    ranked = _ranked(factors, ts)
    volumes = {sym: 1_000_000.0 for sym in symbols}
    volumes["S4/USDT"] = 100.0  # top-ranked but below floor
    result = select_candidates(
        factors,
        ranked,
        universe_provenance=_provenance(),
        expected_factor_ids=["mom"],
        top_k=5,
        liquidity_volumes=volumes,
        min_volume_usdt=1_000.0,
    )
    assert "S4/USDT" not in [c.symbol for c in result.candidates]
    assert any(r["symbol"] == "S4/USDT" and r["reason"] == REASON_EXCLUDED_LIQUIDITY
               for r in result.rejected)


def test_regime_seam_only_when_provider(tmp_path) -> None:
    store, factors, ts, _ = _panel(tmp_path)
    ranked = _ranked(factors, ts)
    # provider absent -> no regime exclusion
    result = select_candidates(
        factors,
        ranked,
        universe_provenance=_provenance(),
        expected_factor_ids=["mom"],
        top_k=5,
    )
    assert len(result.candidates) == 5
    # provider present + mismatch -> excluded_regime
    def provider(sym: str) -> str | None:
        return "ranging" if sym == "S4/USDT" else "trending"
    result2 = select_candidates(
        factors,
        ranked,
        universe_provenance=_provenance(),
        expected_factor_ids=["mom"],
        top_k=5,
        regime_label_provider=provider,
        regime="trending",
    )
    assert "S4/USDT" not in [c.symbol for c in result2.candidates]
    assert any(r["symbol"] == "S4/USDT" and r["reason"] == REASON_EXCLUDED_REGIME
               for r in result2.rejected)


def test_universe_fresh() -> None:
    now = datetime(2026, 8, 11, 12, 0, tzinfo=timezone.utc)
    fresh_ts = (now - timedelta(hours=2)).isoformat()
    stale_ts = (now - timedelta(hours=7)).isoformat()
    assert universe_fresh(fresh_ts, refresh_hours=6, now=now) is True
    assert universe_fresh(stale_ts, refresh_hours=6, now=now) is False
    assert universe_fresh(None, refresh_hours=6, now=now) is False
    assert universe_fresh("garbage", refresh_hours=6, now=now) is False
