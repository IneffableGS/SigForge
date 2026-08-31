"""P0-F Phase 1: DEMO Real-Decision E2E infrastructure tests (TDD, no network)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.p0_demo_e2e import (
    DemoEvidence,
    build_demo_settings,
    check_provenance_completeness,
    force_open_rejected,
    run_demo_e2e,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.core.config.settings import (
    AnalysisProfileSettings,
    ExecutionSettings,
    SigForgeSettings,
)
from sigforge.layer2_factor.store import FactorPanelStore


def _intent(*, thesis: str = "demo decision") -> TradeIntent:
    return TradeIntent(
        intent_id="it-demo",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.AI,
        correlation_id="trace-demo",
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary=thesis,
        decision_provenance=DecisionProvenance(
            direction_reason="forecast:long:0.2(w=1.0)",
            sizing_rationale={"method": "risk_budget_v0", "size_pct_equity": 0.02},
            candidate_rank=1,
            selection_reason="rank_top_k",
            universe_provenance={
                "universe_version": "binance_spot_v1",
                "fingerprint": "fp",
                "exchange": "binance",
                "market_type": "spot",
                "fresh": True,
            },
            alpha_ref=None,
        ),
    )


def test_demo_settings_enables_both_flags_not_alpha() -> None:
    settings = build_demo_settings(
        SigForgeSettings(
            execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True)
        )
    )
    profile = settings.analysis.profiles["p0_demo"]
    assert profile.decision_fusion_v0 is True
    assert profile.universe_to_candidate_v0 is True
    assert profile.alpha_runtime_enabled is False  # P0-B NOT activated
    assert settings.analysis.default_profile == "p0_demo"


def test_force_open_rejected() -> None:
    with pytest.raises(ValueError):
        force_open_rejected(True)
    force_open_rejected(False)  # no-op


def test_provenance_completeness_ok() -> None:
    ok, reasons = check_provenance_completeness(_intent())
    assert ok is True
    assert reasons == []


def test_provenance_completeness_missing_fields() -> None:
    intent = _intent()
    intent = intent.model_copy(
        update={
            "decision_provenance": DecisionProvenance(
                direction_reason=None,
                sizing_rationale=None,
                candidate_rank=None,
            )
        }
    )
    ok, reasons = check_provenance_completeness(intent)
    assert ok is False
    assert any("direction_reason" in r for r in reasons)
    assert any("sizing_rationale" in r for r in reasons)
    assert any("candidate_rank" in r for r in reasons)


def test_force_open_marker_rejected(tmp_path) -> None:
    from sigforge.application.p0_demo_e2e import _reject_force_open_evidence

    with pytest.raises(ValueError):
        _reject_force_open_evidence(_intent(thesis="wp08f-f5-force-open"))


def _seed_demo_env(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    (data_dir / "universe").mkdir(parents=True, exist_ok=True)
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    (data_dir / "universe" / "binance_spot_v1.json").write_text(
        json.dumps({"fingerprint": "fp", "symbols": symbols}), encoding="utf-8"
    )
    (data_dir / "universe" / "markets_cache.json").write_text(
        json.dumps(
            {
                "cached_at": datetime.now(timezone.utc).isoformat(),
                "symbols": symbols,
                "raw_count": len(symbols),
            }
        ),
        encoding="utf-8",
    )
    (data_dir / "universe" / "ticker_cache.json").write_text(
        json.dumps({"volumes": {s: 1e9 for s in symbols}}), encoding="utf-8"
    )
    store = FactorPanelStore(data_dir / "factor_panel_phase13.db")
    ts = "2026-08-11T04:00:00+00:00"
    for i, sym in enumerate(symbols):
        store.upsert_factors(
            ts=ts, exchange="binance", symbol=sym,
            factors={"ret_24h": float(len(symbols) - i)},
            tier="fast",
        )
    return data_dir


@pytest.mark.asyncio
async def test_run_demo_e2e_dry_run_no_orders(tmp_path) -> None:
    data_dir = _seed_demo_env(tmp_path)
    settings = build_demo_settings(
        SigForgeSettings(
            execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True)
        )
    )
    evidence = await run_demo_e2e(
        settings, data_dir, profile="p0_demo", static_data=True
    )
    assert isinstance(evidence, DemoEvidence)
    assert evidence.decision_source == "decision_chain"
    assert evidence.force_open is False
    assert evidence.dry_run is True
    assert evidence.trace_id
    # NO-CANDIDATE contract: an advisory intent may be emitted (non-deterministic
    # across environments), but no executable order may ever issue without a
    # certified candidate.
    assert "NO_CERTIFIED_CANDIDATE" in evidence.message
    # JSON-serializable layered evidence
    payload = evidence.to_dict()
    assert json.loads(json.dumps(payload)) == payload


@pytest.mark.asyncio
async def test_run_demo_e2e_has_no_force_open_parameter(tmp_path) -> None:
    import inspect

    from sigforge.application.p0_demo_e2e import run_demo_e2e

    data_dir = _seed_demo_env(tmp_path)
    settings = build_demo_settings(
        SigForgeSettings(
            execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True)
        )
    )
    assert "force_open" not in inspect.signature(run_demo_e2e).parameters
