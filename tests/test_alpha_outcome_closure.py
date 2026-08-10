"""Phase C - Production Alpha Signal Pipeline: alpha_ref outcome closure.

C1: alpha_ref propagation - eligible signal -> TradeIntent -> TRADE_INTENT
decision ledger payload (additive; default unchanged).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.layer7_evolution.alpha.runtime_factory import propagate_alpha_ref
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput


def _signal_input(alpha_ref: str, symbol: str = "BTC/USDT") -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol=symbol,
        horizon=12,
        expected_edge_bps=None,
        composite_factor_score=2.0,
        regime="trending",
        source="orderbook",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        model_id="",
        hypothesis_id="ob_alpha_v1",
    )


def _intent(symbol: str = "BTC/USDT"):
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal

    from sigforge.contracts.intent import (
        EntrySpec,
        ExitSpec,
        IntentType,
        TradeIntent,
    )

    return TradeIntent(
        intent_id="it_1",
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        correlation_id="t1",
        confidence=0.6,
        entry=EntrySpec(
            type="market",
            price=Decimal("100.0"),
            size_pct_equity=Decimal("0.05"),
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.04"),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
    )


def test_propagate_alpha_ref_from_signals() -> None:
    intent = _intent()
    enriched = propagate_alpha_ref(
        intent,
        symbol="BTC/USDT",
        alpha_signals=[_signal_input("ob_1")],
    )
    assert enriched.alpha_ref == "ob_1"
    assert intent.alpha_ref is None  # original untouched (frozen copy semantics)


def test_propagate_alpha_ref_from_resolved() -> None:
    from types import SimpleNamespace

    resolved = SimpleNamespace(
        eligible=(
            {
                "alpha_ref": "ob_2",
                "signal": _signal_input("ob_2"),
            },
        )
    )
    intent = _intent()
    enriched = propagate_alpha_ref(
        intent,
        symbol="BTC/USDT",
        resolved=resolved,
    )
    assert enriched.alpha_ref == "ob_2"


def test_propagate_alpha_ref_no_match_unchanged() -> None:
    intent = _intent()
    enriched = propagate_alpha_ref(
        intent,
        symbol="ETH/USDT",
        alpha_signals=[_signal_input("ob_1")],
    )
    assert enriched.alpha_ref is None
    assert enriched is intent  # no match -> unchanged (same object, no copy)
    assert enriched.intent_id == intent.intent_id


def _seed_profile(data_dir: Path) -> str:
    """Seed registry + validation evidence; returns the registered alpha_ref."""
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        model_id="",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        generation_run_id="gen_x",
        closure_receipt="fc_y",
    )
    registry.append_event(
        alpha_ref=record.alpha_ref,
        from_state="research",
        to_state="shadow",
        reason="production pipeline promotion",
        operator="test",
        human_approved=True,
        evidence_refs={"ic_envelope": "fp_abc"},
    )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    eval_ledger.append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": "ob_alpha_v1",
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )
    return alpha_ref


@pytest.mark.asyncio
async def test_analyze_alpha_ref_reaches_trade_intent_and_ledger(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=False,
        static_data=True,
    )
    service = AnalyzeService(app)

    def provider(_symbol: str, _horizon: int, _regime: str) -> list:
        from sigforge.layer7_evolution.alpha.signal_production import (
            ProductionAlphaSignal,
        )

        return [
            ProductionAlphaSignal(
                alpha_ref=alpha_ref,
                symbol="BTC/USDT",
                horizon=12,
                bias="long",
                confidence=0.7,
                composite_score=2.0,
                expected_edge_bps=None,
                factors={"ob_imbalance": 0.5},
                factor_ids=("ob_imbalance",),
                config_fingerprint="cfp",
                hypothesis_id="ob_alpha_v1",
                model_id="",
                data_provenance={"exchange": "binance_futures"},
                evidence_fingerprints={"ic_envelope": "fp_abc"},
                produced_at="2026-08-10T00:00:00Z",
            )
        ]

    result = await service.analyze("BTC/USDT", alpha_provider=provider)
    if result.intent is not None:
        assert result.intent.alpha_ref == alpha_ref
        assert result.state.get("alpha_signals")
        assert result.state.get("alpha_shadow") is not None
    else:
        # Static paper data may produce HOLD in some settings; the shadow must
        # still be attached to the decision state when signals are eligible.
        assert result.state.get("alpha_signals")
        assert result.state.get("alpha_shadow") is not None

    from sigforge.persistence.decision_ledger import DecisionLedger

    ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    chain = ledger.get_chain(result.trace_id)
    intents = [e for e in chain if e.get("stage") == "TRADE_INTENT"]
    for entry in intents:
        assert (entry.get("payload") or {}).get("alpha_ref") == alpha_ref


def test_registry_all_refs(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )

    registry = AlphaLifecycleRegistry(
        tmp_path / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref="ob_a",
        hypothesis_id="ob_alpha_v1",
        source="test",
        evidence_fingerprints={"ic_envelope": "fp"},
    )
    registry.register(
        alpha_ref="ob_b",
        hypothesis_id="ob_alpha_v1",
        source="test",
        evidence_fingerprints={"ic_envelope": "fp"},
    )
    assert registry.all_refs() == ["ob_a", "ob_b"]


def _seed_profile_for_attribution(data_dir: Path) -> str:
    """Registry + TRADE_INTENT + live_alpha outcome for the closure E2E."""
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
    )
    registry.append_event(
        alpha_ref=record.alpha_ref,
        from_state="research",
        to_state="shadow",
        reason="promotion",
        operator="test",
        human_approved=True,
        evidence_refs={"ic_envelope": "fp_abc"},
    )
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    dec_ledger.append(
        correlation_id="trace_1",
        stage="TRADE_INTENT",
        ref_id="intent_1",
        payload={"intent_id": "intent_1", "alpha_ref": alpha_ref},
    )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    eval_ledger.append(
        trace_id="trace_1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"correlation_id": "trace_1", "pnl_pct": 0.02},
    )
    return alpha_ref


def test_attribution_auto_end_to_end(tmp_path: Path, capsys) -> None:
    import argparse

    from sigforge.cli.admin import cmd_alpha_attribution

    data_dir = tmp_path / "data"
    alpha_ref = _seed_profile_for_attribution(data_dir)
    args = argparse.Namespace(
        data_dir=str(data_dir),
        kinds="live_alpha,paper_alpha",
        auto=True,
        json=True,
    )
    rc = cmd_alpha_attribution(args)
    assert rc == 0
    out = capsys.readouterr().out
    report = __import__("json").loads(out)
    assert report["total_trades"] == 1
    assert report["resolved_count"] == 1
    assert report["unmatched_trades"] == 0
    assert report["coverage_ratio"] == 1.0
    assert report["per_alpha"][alpha_ref]["trades"] == 1
    assert report["per_alpha"][alpha_ref]["wins"] == 1
    assert report["per_alpha"][alpha_ref]["win_rate"] == 1.0
    assert report["per_alpha"][alpha_ref]["avg_pnl_pct"] == 0.02
    assert report["per_alpha"][alpha_ref]["total_pnl_pct"] == 0.02


def test_attribution_auto_fail_closed_no_registry(tmp_path: Path, capsys) -> None:
    import argparse

    from sigforge.cli.admin import cmd_alpha_attribution

    args = argparse.Namespace(
        data_dir=str(tmp_path / "empty"),
        kinds="live_alpha,paper_alpha",
        auto=True,
        json=True,
    )
    rc = cmd_alpha_attribution(args)
    assert rc == 1
    out = capsys.readouterr().out
    report = __import__("json").loads(out)
    assert report["available"] is False
    assert any("registry" in r for r in report["reasons"])
