"""Futures research-unit identity: separate line, materialized by Gate 1 only."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.futures_research_identity import (
    FINAL_IDENTITY_APPROVED,
    REASON_FORBIDDEN_IDENTITY_REUSE,
    REASON_GATE_APPROVAL_INCOMPLETE,
    REASON_IDENTITY_NOT_APPROVED,
    REASON_NOTIONAL_BELOW_VENUE_FLOOR,
    FuturesResearchIdentityError,
    approval_requirements,
    draft_futures_identity,
    materialize_futures_identity,
)

SPOT_UNIT_DIR = Path("docs/research/BM-EDGE-ROUNDTRIP-1")


def _draft(**overrides):
    values = {
        "research_unit_ref": "BM-EDGE-FUTURES-ROUNDTRIP-1",
        "hypothesis_family_id": "H-FUTURES-EDGE-1",
        "factor_family_ids": ("ret_1h", "vol_1h"),
        "strategy_logic_fingerprint": "f" * 64,
        "research_timeframe": "1h",
        "strategy_timeframe": "1h",
        "measurement_procedure_identity": "bm-economic-edge-roundtrip-v1",
        "notional_policy": {"BTCUSDT": "50", "ETHUSDT": "20"},
    }
    values.update(overrides)
    return draft_futures_identity(**values)


def test_draft_declares_the_futures_scope() -> None:
    draft = _draft()
    payload = draft.to_payload()
    assert payload["market_type"] == "USDT-M_FUTURES"
    assert payload["venue"] == "binance"
    assert payload["settlement_asset"] == "USDT"
    assert payload["symbols"] == ["BTCUSDT", "ETHUSDT"]
    assert payload["notional_policy"] == {"BTCUSDT": "50", "ETHUSDT": "20"}
    assert payload["materialized"] is False
    assert payload["final_identity_approved"] is True


def test_identity_fingerprints_are_deterministic_and_hex() -> None:
    first = _draft()
    second = _draft(factor_family_ids=("vol_1h", "ret_1h"))
    assert first.identity_sha256 == second.identity_sha256
    assert len(first.identity_sha256) == 64
    assert first.scope_fingerprint == second.scope_fingerprint
    assert len(first.scope_fingerprint) == 64


def test_changing_the_notional_policy_changes_the_scope_fingerprint() -> None:
    assert _draft().scope_fingerprint != _draft(
        notional_policy={"BTCUSDT": "60", "ETHUSDT": "20"}
    ).scope_fingerprint


def test_locked_spot_line_can_never_be_reused() -> None:
    with pytest.raises(FuturesResearchIdentityError, match=REASON_FORBIDDEN_IDENTITY_REUSE):
        _draft(research_unit_ref="BM-EDGE-ROUNDTRIP-1")


def test_locked_historical_line_can_never_be_reused() -> None:
    with pytest.raises(FuturesResearchIdentityError, match=REASON_FORBIDDEN_IDENTITY_REUSE):
        _draft(research_unit_ref="RG-05-SEQDIR-SOL-BTC-ETH")


def test_notional_below_the_venue_floor_is_refused() -> None:
    with pytest.raises(FuturesResearchIdentityError, match=REASON_NOTIONAL_BELOW_VENUE_FLOOR):
        _draft(notional_policy={"BTCUSDT": "25", "ETHUSDT": "20"})


def test_an_empty_factor_family_matches_the_locked_line_precedent() -> None:
    draft = _draft(factor_family_ids=())
    assert draft.identity_payload["factor_family_ids"] == []


def test_materialization_requires_the_human_approval_fields() -> None:
    draft = _draft()
    with pytest.raises(FuturesResearchIdentityError, match=REASON_GATE_APPROVAL_INCOMPLETE):
        materialize_futures_identity(draft)
    with pytest.raises(FuturesResearchIdentityError, match=REASON_GATE_APPROVAL_INCOMPLETE):
        materialize_futures_identity(draft, approved_by="human")


def test_a_closed_gate_still_refuses_materialization(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.application.futures_research_identity.FINAL_IDENTITY_APPROVED",
        False,
    )
    with pytest.raises(FuturesResearchIdentityError, match=REASON_IDENTITY_NOT_APPROVED):
        materialize_futures_identity(
            _draft(), approved_by="human", approved_at_utc="2026-09-23T00:00:00Z"
        )


def test_the_spot_artifacts_are_never_touched_by_the_builder() -> None:
    before = {
        path.name: path.read_bytes()
        for path in sorted(SPOT_UNIT_DIR.iterdir())
        if path.is_file()
    }
    draft = _draft()
    assert draft.identity_sha256 not in {
        bytes_value.hex() for bytes_value in before.values()
    }
    after = {
        path.name: path.read_bytes()
        for path in sorted(SPOT_UNIT_DIR.iterdir())
        if path.is_file()
    }
    assert before == after


def test_spot_lock_is_never_reused_as_a_futures_identity() -> None:
    import json

    lock = json.loads((SPOT_UNIT_DIR / "lock.json").read_text(encoding="utf-8"))
    draft = _draft()
    assert draft.identity_sha256 != lock["identity_sha256"]
    assert draft.scope_fingerprint != lock["lock_sha256"]
    assert draft.research_unit_ref != lock["research_unit_id"]


def test_approval_requirements_list_the_open_decisions() -> None:
    requirements = approval_requirements()
    assert len(requirements) == 6
    assert any("notional" in item for item in requirements)
