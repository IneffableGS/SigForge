"""P1 E2E: certified (synthetic) candidate -> StrategyEngine intent producer.

The legacy decision layer/PM intent is advisory only; the executable intent must come from
strategy_decision_to_intent. No real order is placed (dry-run path).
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
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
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
async def test_certified_candidate_uses_strategy_engine_intent(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=SigForgeSettings(),
    )
    service = TradeService(app)
    # DEC-CERTAUTH-2026-09-16: the certified candidate provenance must be
    # verifier-checkable against a real canonical decision artifact.
    from sigforge.application.decision_store import DecisionStore
    from tests.certauth_helpers import hex64, seed_decision, verified_candidate

    decision, decision_store = seed_decision(
        tmp_path, candidate_id="cand-x", evidence_fingerprint=hex64("ev-1")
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

    async def _fake_analyze(self, symbol: str, **kwargs) -> AnalyzeResult:
        return AnalyzeResult(
            trace_id="t1",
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
            evidence_fingerprint="ev-1",
            hypothesis_id="h1",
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
        dry_run=True,
        evidence_provider=_evidence,
        exit_plan=plan,
        operational_checks={},
    )
    assert result.intent is not None
    assert result.intent.intent_id.startswith("strategy-")
    assert result.intent.strategy_source is not None
    assert result.intent.strategy_source["candidate_id"] == "cand-x"
    assert result.intent.strategy_source["certification_id"] == decision.decision_id
    assert result.intent.strategy_source["evidence_id"] == "ev-1"
    assert result.intent.intent_id != "l4-intent"
    assert result.order is None  # dry-run: no real order
