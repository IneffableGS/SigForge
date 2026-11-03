"""P3 (ARCH-RESET Option A) wiring test: the Strategy TradeIntent is the ONLY
executable intent in the trade mainline, submitted through the sanctioned
gate+publish path into the sole execution seam.

No real order is placed: paper mode keeps the OPEN approval pending.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.application.schema import AnalyzeResult
from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.application.trade_service import TradeService
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import SigForgeSettings


def _l4_intent() -> TradeIntent:
    return TradeIntent(
        intent_id="l4-intent",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="legacy L4 advisory",
    )


@pytest.mark.asyncio
async def test_strategy_trade_intent_reaches_execution_spine(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=SigForgeSettings(),
    )
    service = TradeService(app)

    from sigforge.application.decision_store import DecisionStore
    from tests.certauth_helpers import hex64, seed_decision, verified_candidate

    decision, decision_store = seed_decision(
        tmp_path, candidate_id="cand-wire", evidence_fingerprint=hex64("ev-wire")
    )
    app.certification_decision_store = decision_store
    from tests.certauth_helpers import seed_registry

    app.production_strategy_registry = seed_registry(
        decision, path=tmp_path / "strategy_registry.json"
    )
    cand = verified_candidate(
        decision,
        symbol="BTC/USDT",
        model_id="m1",
        gross_edge_bps=40.0,
        tca_bps=15.0,
        net_edge_bps=25.0,
        ci_low_bps=25.0,
        ci_high_bps=40.0,
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.run_candidate_selection",
        lambda *a, **k: SimpleNamespace(candidates=[SimpleNamespace(symbol="BTC/USDT")]),
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.bind_trade_candidate_for_symbol",
        lambda *a, **k: cand,
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.bind_trade_candidates",
        lambda *a, **k: [cand],
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.recommend_first_order_candidate",
        lambda *a, **k: cand,
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.evaluate_authorization_with_candidate",
        lambda *a, **k: SimpleNamespace(verdict="READY", reasons=()),
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.first_order_preflight_from_candidate",
        lambda *a, **k: SimpleNamespace(passed=True, reason=""),
    )

    captured_kwargs: dict = {}

    async def _fake_analyze(self, symbol: str, **kwargs) -> AnalyzeResult:
        captured_kwargs.update(kwargs)
        return AnalyzeResult(
            trace_id="wire-1",
            symbol=symbol,
            snapshot=None,  # type: ignore[arg-type]
            forecast=None,  # type: ignore[arg-type]
            research=None,  # type: ignore[arg-type]
            intent=_l4_intent(),
            regime="trending",
        )

    monkeypatch.setattr(AnalyzeService, "analyze", _fake_analyze)

    async def _equity(self) -> Decimal:
        return Decimal("200")

    monkeypatch.setattr(TradeService, "_account_equity", _equity)

    def _evidence(_symbol: str):
        return SimpleNamespace(
            evidence_fingerprint="ev-wire",
            hypothesis_id="h-wire",
            model_version="m1",
            feature_version="f1",
            sample_count=60,
            confidence=Decimal("0.7"),
        )

    plan = ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    result = await service.trade(
        "BTC/USDT",
        evidence_provider=_evidence,
        exit_plan=plan,
        operational_checks={},
    )

    # The decision layer publish is suppressed in the trade mainline.
    assert captured_kwargs.get("publish_trade_intent") is False

    # The resolved intent is the Strategy TradeIntent and it reached the spine.
    assert result.intent is not None
    assert result.intent.intent_id.startswith("strategy-")
    handler = app.intent_handler
    assert handler.last_intent is not None
    assert handler.last_intent.intent_id == result.intent.intent_id
    assert handler.last_intent.intent_id != "l4-intent"
    assert handler.last_intent.strategy_source["certification_id"] == decision.decision_id

    # The proposal on the spine belongs to THIS intent (identity guard passed).
    assert "candidate_mainline_block" not in result.state
    assert "PROPOSAL_INTENT_MISMATCH" not in str(result.state)

    # Paper mode keeps the OPEN approval pending: no order, HITL preserved.
    assert result.order is None


@pytest.mark.asyncio
async def test_strategy_trade_intent_mismatch_fails_closed(tmp_path, monkeypatch) -> None:
    """A stale/mismatched last_proposal must never be consumed as the
    Strategy TradeIntent proposal."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=SigForgeSettings(),
    )
    service = TradeService(app)

    from sigforge.application.decision_store import DecisionStore
    from tests.certauth_helpers import hex64, seed_decision, verified_candidate

    decision, decision_store = seed_decision(
        tmp_path, candidate_id="cand-mm", evidence_fingerprint=hex64("ev-mm")
    )
    app.certification_decision_store = decision_store
    from tests.certauth_helpers import seed_registry

    app.production_strategy_registry = seed_registry(
        decision, path=tmp_path / "strategy_registry.json"
    )
    cand = verified_candidate(
        decision,
        symbol="BTC/USDT",
        gross_edge_bps=40.0,
        tca_bps=15.0,
        net_edge_bps=25.0,
        ci_low_bps=25.0,
        ci_high_bps=40.0,
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.run_candidate_selection",
        lambda *a, **k: SimpleNamespace(candidates=[SimpleNamespace(symbol="BTC/USDT")]),
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.bind_trade_candidate_for_symbol",
        lambda *a, **k: cand,
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.bind_trade_candidates",
        lambda *a, **k: [cand],
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.recommend_first_order_candidate",
        lambda *a, **k: cand,
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.evaluate_authorization_with_candidate",
        lambda *a, **k: SimpleNamespace(verdict="READY", reasons=()),
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.first_order_preflight_from_candidate",
        lambda *a, **k: SimpleNamespace(passed=True, reason=""),
    )

    async def _fake_analyze(self, symbol: str, **kwargs) -> AnalyzeResult:
        return AnalyzeResult(
            trace_id="wire-mm",
            symbol=symbol,
            snapshot=None,  # type: ignore[arg-type]
            forecast=None,  # type: ignore[arg-type]
            research=None,  # type: ignore[arg-type]
            intent=_l4_intent(),
            regime="trending",
        )

    monkeypatch.setattr(AnalyzeService, "analyze", _fake_analyze)

    async def _equity(self) -> Decimal:
        return Decimal("200")

    monkeypatch.setattr(TradeService, "_account_equity", _equity)

    def _evidence(_symbol: str):
        return SimpleNamespace(
            evidence_fingerprint="ev-mm",
            hypothesis_id="h-mm",
            model_version="m1",
            feature_version="f1",
            sample_count=60,
            confidence=Decimal("0.7"),
        )

    plan = ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    # Simulate a publish that succeeds WITHOUT updating the handler (i.e. the
    # handler state stays stale from a different intent).
    async def _silent_publish(self, trace_id, intent, *, data_gate=None):
        return "", None

    monkeypatch.setattr(AnalyzeService, "_publish_trade_intent", _silent_publish)
    # Pre-seed a stale proposal from a DIFFERENT intent (the legacy decision layer one).
    stale = app.pipeline.propose(_l4_intent(), trace_id="stale")
    app.intent_handler.last_proposal = stale
    app.intent_handler.last_intent = _l4_intent()

    result = await service.trade(
        "BTC/USDT",
        evidence_provider=_evidence,
        exit_plan=plan,
        operational_checks={},
    )

    assert "PROPOSAL_INTENT_MISMATCH" in str(result.message)
    assert result.order is None
