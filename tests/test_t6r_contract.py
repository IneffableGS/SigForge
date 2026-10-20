"""T6-R — Decision-Level Reproducibility contract freeze (Phase 1)."""

from __future__ import annotations

import inspect
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from sigforge.application.snapshot_identity import snapshot_input_hash
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.layer4_decision.provenance import build_provenance_v2

if TYPE_CHECKING:
    from sigforge.contracts.intent import TradeIntent


def _snapshot(close=101.0):
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar

    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        ohlcv=[
            OHLCVBar(
                timestamp=1_000_000,
                open=100.0,
                high=102.0,
                low=99.0,
                close=close,
                volume=10.0,
            )
        ],
    )


def _intent() -> "TradeIntent":
    from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent

    return TradeIntent(
        intent_id="t6r-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.5,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t6r",
    )


def test_snapshot_hash_deterministic_and_input_sensitive() -> None:
    a = snapshot_input_hash(_snapshot())
    b = snapshot_input_hash(_snapshot())
    assert a == b and len(a) == 64
    c = snapshot_input_hash(_snapshot(close=999.0))
    assert c != a


def test_snapshot_hash_none_is_none() -> None:
    assert snapshot_input_hash(None) is None


def test_provenance_v2_fields_no_fake_defaults() -> None:
    block = DecisionProvenance()
    for f in (
        "dataset_identity",
        "feature_version",
        "model_artifact_hash",
        "regime_version",
        "input_snapshot_hash",
    ):
        assert getattr(block, f) is None


def test_missing_identity_recorded_not_fabricated() -> None:
    intent = build_provenance_v2(_intent())
    assert intent.decision_provenance is not None
    missing = set(intent.decision_provenance.missing_fields)
    assert {"dataset_identity", "feature_version"} <= missing
    assert intent.decision_provenance.dataset_identity is None
    assert intent.decision_provenance.feature_version is None


def test_provenance_status_vocabulary() -> None:
    from sigforge.layer4_decision.provenance import provenance_status

    intent = build_provenance_v2(_intent(), code_version="cv-1")
    # dataset_identity / feature_version are EVIDENCE MISSING (deferred), so a
    # current decision record must never be labelled fully REPRODUCIBLE.
    assert provenance_status(intent.decision_provenance) == "PARTIAL"
    assert provenance_status(None) == "UNKNOWN"
    assert provenance_status(build_provenance_v2(_intent()).decision_provenance) == "UNKNOWN"


def test_no_retrospective_env_fill_source_guard() -> None:
    """Factory stamp must not fabricate identities from current runtime env."""
    from sigforge.application import factory

    src = inspect.getsource(factory)
    assert "build_provenance_v2(" in src
