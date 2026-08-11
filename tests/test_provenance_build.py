"""P0-E Step B: build_provenance (TDD)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.provenance import DecisionProvenance, UniverseRef
from sigforge.layer2_factor.opportunity import CandidateOpportunity, UniverseProvenance
from sigforge.layer4_decision.provenance import build_provenance
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)

_FIXED_VALID_UNTIL = datetime(2026, 8, 11, 12, 0, tzinfo=timezone.utc)


def _intent(*, strategy_source: dict | None = None, alpha_ref: str | None = None) -> TradeIntent:
    return TradeIntent(
        intent_id="it-b",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        correlation_id="trace-b",
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=_FIXED_VALID_UNTIL,
        agent_votes={},
        dissent=[],
        thesis_summary="test",
        strategy_source=strategy_source,
        alpha_ref=alpha_ref,
    )


def _authority(*, edge: float | None = 12.5) -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        alpha_ref="ar1",
        mode="enhance",
        edge_bps=edge,
    )


def _opportunity() -> CandidateOpportunity:
    return CandidateOpportunity(
        symbol="BTC/USDT",
        candidate_rank=1,
        composite_score=2.0,
        factors={"ret_24h": 0.01},
        factor_coverage=1.0,
        selection_reason="rank_top_k",
    )


def _universe() -> UniverseProvenance:
    return UniverseProvenance(
        universe_version="binance_spot_v1",
        fingerprint="fp1",
        exchange="binance",
        market_type="spot",
        fresh=True,
    )


def test_council_only_keeps_legacy_and_marks_absent() -> None:
    legacy = {"hypothesis_id": "h1", "agent_id": "a1"}
    intent = _intent(strategy_source=legacy)
    built = build_provenance(intent, regime="trending")
    block = built.decision_provenance
    assert block is not None
    assert block.hypothesis_id == "h1"          # read from legacy
    assert block.agent_id == "a1"
    assert block.decision_id is None            # never fabricated
    assert block.alpha_ref is None
    assert block.candidate_rank is None
    assert block.regime == "trending"
    assert block.version == "1"
    assert built.strategy_source == legacy       # legacy unchanged, no new writer


def test_alpha_fields_filled_from_authority_and_intent() -> None:
    intent = _intent(alpha_ref="ar1")
    built = build_provenance(intent, alpha=_authority())
    block = built.decision_provenance
    assert block.alpha_ref == "ar1"
    assert block.expected_edge_bps == 12.5


def test_opportunity_and_universe_mapped() -> None:
    intent = _intent()
    built = build_provenance(
        intent,
        opportunity=_opportunity(),
        universe_provenance=_universe(),
        model_version="v1",
    )
    block = built.decision_provenance
    assert block.candidate_rank == 1
    assert block.selection_reason == "rank_top_k"
    assert block.universe_provenance == UniverseRef(
        universe_version="binance_spot_v1",
        fingerprint="fp1",
        exchange="binance",
        market_type="spot",
        fresh=True,
    )
    assert block.data_provenance["universe"]["fingerprint"] == "fp1"
    assert block.model_version == "v1"


def test_explicit_beats_legacy_decision_id() -> None:
    legacy = {"decision_id": "legacy-d", "strategy_id": "legacy-s"}
    intent = _intent(strategy_source=legacy)
    built = build_provenance(intent, decision_id="explicit-d", strategy_id="explicit-s")
    block = built.decision_provenance
    assert block.decision_id == "explicit-d"
    assert block.strategy_id == "explicit-s"


def test_missing_sources_stay_none() -> None:
    intent = _intent(strategy_source=None)
    built = build_provenance(intent)
    block = built.decision_provenance
    assert block.alpha_ref is None
    assert block.decision_id is None
    assert block.hypothesis_id is None
    assert block.universe_provenance is None
    assert block.data_provenance == {}


def test_build_is_deterministic() -> None:
    intent = _intent(alpha_ref="ar1")
    a = build_provenance(intent, alpha=_authority(), opportunity=_opportunity(),
                         universe_provenance=_universe(), regime="trending")
    b = build_provenance(_intent(alpha_ref="ar1"), alpha=_authority(),
                         opportunity=_opportunity(), universe_provenance=_universe(),
                         regime="trending")
    assert a.model_dump(mode="json") == b.model_dump(mode="json")
