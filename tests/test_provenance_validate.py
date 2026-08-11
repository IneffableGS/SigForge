"""P0-E Step B: validate_provenance structural/full (TDD)."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance, UniverseRef
from sigforge.layer4_decision.provenance import validate_provenance


def _intent(**overrides) -> TradeIntent:
    values = {
        "intent_id": "it-v",
        "symbol": "BTC/USDT",
        "intent_type": IntentType.OPEN_LONG,
        "correlation_id": "trace-v",
        "intent_source": IntentSource.AI,
        "confidence": 0.6,
        "entry": EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        "exit": ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        "valid_until": datetime.now(timezone.utc) + timedelta(hours=1),
        "agent_votes": {},
        "dissent": [],
        "thesis_summary": "test",
    }
    values.update(overrides)
    return TradeIntent(**values)


def _full_block(**overrides) -> DecisionProvenance:
    base = {
        "decision_id": "d1",
        "strategy_id": "s1",
        "hypothesis_id": "h1",
        "alpha_ref": "ar1",
        "expected_edge_bps": 12.5,
        "regime": "trending",
        "candidate_rank": 1,
        "selection_reason": "rank_top_k",
        "universe_provenance": UniverseRef(
            universe_version="binance_spot_v1", fingerprint="fp",
            exchange="binance", market_type="spot",
        ),
        "direction_reason": "mom",
        "sizing_rationale": {"method": "v1"},
        "data_provenance": {"universe": {"version": "binance_spot_v1"}},
    }
    base.update(overrides)
    return DecisionProvenance(**base)


def test_structural_pass_without_block() -> None:
    verdict = validate_provenance(_intent())
    assert verdict.passed is True


def test_structural_pass_with_wellformed_block() -> None:
    intent = _intent(alpha_ref="ar1", decision_provenance=_full_block())
    verdict = validate_provenance(intent)
    assert verdict.passed is True


def test_structural_pass_intent_without_intent_source() -> None:
    """Paper/plumbing intents may omit intent_source (contract default None):
    structural validation must NOT require it (field completeness belongs to
    the full/P0-H gate)."""
    intent = _intent(intent_source=None, alpha_ref="ar1",
                     decision_provenance=_full_block())
    verdict = validate_provenance(intent)
    assert verdict.passed is True


def test_structural_fail_missing_correlation() -> None:
    verdict = validate_provenance(_intent(correlation_id=None))
    assert verdict.passed is False
    assert any("correlation_id" in r for r in verdict.reasons)


def test_structural_fail_empty_string_field() -> None:
    block = _full_block(regime="")
    verdict = validate_provenance(_intent(alpha_ref="ar1", decision_provenance=block))
    assert verdict.passed is False
    assert any("regime empty string" in r for r in verdict.reasons)


def test_structural_fail_nan_edge() -> None:
    block = _full_block(expected_edge_bps=math.nan)
    verdict = validate_provenance(_intent(alpha_ref="ar1", decision_provenance=block))
    assert verdict.passed is False
    assert any("expected_edge_bps" in r for r in verdict.reasons)


def test_structural_fail_alpha_ref_mismatch() -> None:
    block = _full_block(alpha_ref="ar1")
    intent = _intent(alpha_ref="ar-OTHER", decision_provenance=block)
    verdict = validate_provenance(intent)
    assert verdict.passed is False
    assert any("alpha_ref mismatch" in r for r in verdict.reasons)


def test_structural_fail_partial_candidate() -> None:
    block = _full_block(candidate_rank=1, selection_reason="rank_top_k",
                        universe_provenance=None)
    verdict = validate_provenance(_intent(alpha_ref="ar1", decision_provenance=block))
    assert verdict.passed is False
    assert any("candidate provenance partial" in r for r in verdict.reasons)


def test_structural_fail_edge_without_alpha() -> None:
    block = _full_block(alpha_ref=None, expected_edge_bps=8.0)
    verdict = validate_provenance(_intent(decision_provenance=block))
    assert verdict.passed is False
    assert any("expected_edge_bps without alpha_ref" in r for r in verdict.reasons)


def test_full_mode_requires_matrix() -> None:
    # minimal block -> full fails
    block = DecisionProvenance(regime="trending")
    verdict = validate_provenance(
        _intent(decision_provenance=block), mode="full"
    )
    assert verdict.passed is False
    assert any("alpha_ref missing" in r for r in verdict.reasons)
    # complete block -> full passes
    intent = _intent(alpha_ref="ar1", decision_provenance=_full_block())
    verdict2 = validate_provenance(intent, mode="full")
    assert verdict2.passed is True


def test_full_mode_requires_intent_source() -> None:
    block = _full_block()
    intent = _intent(intent_source=None, alpha_ref="ar1", decision_provenance=block)
    verdict = validate_provenance(intent, mode="full")
    assert verdict.passed is False
    assert any("intent_source missing" in r for r in verdict.reasons)


def test_structural_does_not_require_p0d_fields() -> None:
    block = _full_block(direction_reason=None, sizing_rationale=None)
    intent = _intent(alpha_ref="ar1", decision_provenance=block)
    assert validate_provenance(intent).passed is True
