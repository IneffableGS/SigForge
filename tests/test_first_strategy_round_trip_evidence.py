"""M5: FirstStrategyRoundTripEvidence bundle + machine validator.

Engineering closure only - never a substitute for real research evidence or
Alpha certification.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sigforge.application.first_strategy_round_trip import (
    build_round_trip_evidence,
    validate_first_strategy_round_trip,
)
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.application.trade_service import _record_analysis_decisions
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.first_strategy_round_trip_evidence import (
    FirstStrategyRoundTripEvidence,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger


def _intent(correlation_id: str) -> TradeIntent:
    return TradeIntent(
        intent_id="strategy-intent-m5",
        symbol="BTCUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.HUMAN,
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="synthetic strategy round trip",
        correlation_id=correlation_id,
        strategy_source={
            "candidate_id": "cand-m5",
            "evidence_id": "ev-m5",
        },
    )


def _order() -> OrderResult:
    return OrderResult(
        success=True,
        order_id="venue-order-m5",
        client_order_id="client-order-m5",
        internal_order_id="oms-fill-m5",
        exchange_order_id="exchange-order-m5",
        message="filled",
        fill_price=Decimal("100.0"),
        amount=Decimal("0.05"),
    )


def _chain(
    tmp_path,
) -> tuple[
    SimpleNamespace,
    DecisionLedger,
    str,
    str,
    TradeIntent,
    OrderResult,
]:
    ledger = DecisionLedger(tmp_path / "decision.db")
    app = SimpleNamespace(
        decision_ledger=ledger,
        data_dir=tmp_path,
    )
    cert_ref = "0" * 64 + ":" + "1" * 64
    intent = _record_analysis_decisions(
        ledger,
        correlation_id="trace-m5",
        forecast=None,
        intent=_intent("trace-m5"),
        certification_ref=cert_ref,
    )
    assert intent is not None
    order = _order()
    ledger.append(
        correlation_id="trace-m5",
        stage="OUTCOME",
        payload={"order_id": order.order_id, "trace_id": "trace-m5"},
        ref_id=order.order_id,
    )
    result = record_post_trade_closure(
        app,
        correlation_id="trace-m5",
        intent=intent,
        order=order,
    )
    assert result["status"] == "RECORDED"
    return app, ledger, cert_ref, "trace-m5", intent, order


def _evidence_refs(
    *,
    app,
    cert_ref: str,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
) -> dict:
    chain = app.decision_ledger.get_chain(trace_id)
    strategy_row = next(
        row for row in chain if row["stage"] == "STRATEGY_DECISION"
    )
    outcome_row = next(row for row in chain if row["stage"] == "OUTCOME")
    evaluation = EvaluationLedger(app.data_dir / "sigforge_evaluation.db")
    eval_row = next(
        row
        for row in evaluation.by_kind("strategy_outcome")
        if row["trace_id"] == trace_id
    )
    return {
        "trace_id": trace_id,
        "intent_id": intent.intent_id,
        "order_id": order.order_id or "",
        "fill_id": order.internal_order_id or "",
        "candidate_id": intent.strategy_source["candidate_id"],
        "strategy_id": intent.strategy_source["candidate_id"],
        "certification_decision_ref": cert_ref,
        "strategy_decision_ref": str(strategy_row["id"]),
        "outcome_id": str(outcome_row["id"]),
        "evaluation_entry_id": str(eval_row["id"]),
    }


def test_full_chain_passes(tmp_path) -> None:
    app, _, cert_ref, trace_id, intent, order = _chain(tmp_path)
    evidence = build_round_trip_evidence(
        **_evidence_refs(
            app=app,
            cert_ref=cert_ref,
            trace_id=trace_id,
            intent=intent,
            order=order,
        )
    )
    verdict = validate_first_strategy_round_trip(
        evidence,
        decision_ledger=app.decision_ledger,
        evaluation_ledger=EvaluationLedger(app.data_dir / "sigforge_evaluation.db"),
    )
    assert verdict.verdict == "PASS", verdict.reasons
    assert verdict.criteria_results["strategy_decision_traceable"] == "PASS"
    assert verdict.criteria_results["outcome_traceable"] == "PASS"
    assert verdict.criteria_results["reconciliation_traceable"] == "PASS"
    assert verdict.criteria_results["evaluation_traceable"] == "PASS"


def test_cross_reference_mismatch_fails(tmp_path) -> None:
    app, _, cert_ref, trace_id, intent, order = _chain(tmp_path)
    refs = _evidence_refs(
        app=app,
        cert_ref=cert_ref,
        trace_id=trace_id,
        intent=intent,
        order=order,
    )
    refs["candidate_id"] = "different-candidate"
    evidence = build_round_trip_evidence(**refs)
    verdict = validate_first_strategy_round_trip(
        evidence,
        decision_ledger=app.decision_ledger,
        evaluation_ledger=EvaluationLedger(app.data_dir / "sigforge_evaluation.db"),
    )
    assert verdict.verdict == "FAIL"
    assert verdict.criteria_results["strategy_decision_traceable"] == "FAIL"


def test_missing_ledgers_are_not_run(tmp_path) -> None:
    app, _, cert_ref, trace_id, intent, order = _chain(tmp_path)
    evidence = build_round_trip_evidence(
        **_evidence_refs(
            app=app,
            cert_ref=cert_ref,
            trace_id=trace_id,
            intent=intent,
            order=order,
        )
    )
    verdict = validate_first_strategy_round_trip(evidence)
    assert verdict.verdict == "NOT_RUN"
    assert verdict.criteria_results["strategy_decision_traceable"] == "NOT_RUN"


def test_incomplete_round_trip_is_not_run(tmp_path) -> None:
    app, _, cert_ref, trace_id, intent, order = _chain(tmp_path)
    refs = _evidence_refs(
        app=app,
        cert_ref=cert_ref,
        trace_id=trace_id,
        intent=intent,
        order=order,
    )
    refs["evaluation_entry_id"] = ""
    evidence = build_round_trip_evidence(**refs)
    verdict = validate_first_strategy_round_trip(
        evidence,
        decision_ledger=app.decision_ledger,
        evaluation_ledger=EvaluationLedger(app.data_dir / "sigforge_evaluation.db"),
    )
    assert verdict.verdict == "NOT_RUN"
    assert verdict.criteria_results["references_present"] == "NOT_RUN"


def test_malformed_certification_ref_is_invalid(tmp_path) -> None:
    app, _, _, trace_id, intent, order = _chain(tmp_path)
    refs = _evidence_refs(
        app=app,
        cert_ref="cert-legacy-not-accepted",
        trace_id=trace_id,
        intent=intent,
        order=order,
    )
    evidence = build_round_trip_evidence(**refs)
    verdict = validate_first_strategy_round_trip(
        evidence,
        decision_ledger=app.decision_ledger,
        evaluation_ledger=EvaluationLedger(app.data_dir / "sigforge_evaluation.db"),
    )
    assert verdict.verdict == "INVALID"
    assert verdict.criteria_results["certification_ref_well_formed"] == "INVALID"


def test_tampered_bundle_fingerprint_is_invalid(tmp_path) -> None:
    app, _, cert_ref, trace_id, intent, order = _chain(tmp_path)
    evidence = build_round_trip_evidence(
        **_evidence_refs(
            app=app,
            cert_ref=cert_ref,
            trace_id=trace_id,
            intent=intent,
            order=order,
        )
    )
    tampered = evidence.model_copy(update={"order_id": "different-order"})
    verdict = validate_first_strategy_round_trip(
        tampered,
        decision_ledger=app.decision_ledger,
        evaluation_ledger=EvaluationLedger(app.data_dir / "sigforge_evaluation.db"),
    )
    assert verdict.verdict == "INVALID"
    assert verdict.criteria_results["evidence_fingerprint_valid"] == "INVALID"


def test_bundle_shape_rejects_bad_model(tmp_path) -> None:
    app, _, cert_ref, trace_id, intent, order = _chain(tmp_path)
    evidence = build_round_trip_evidence(
        **_evidence_refs(
            app=app,
            cert_ref=cert_ref,
            trace_id=trace_id,
            intent=intent,
            order=order,
        )
    )
    verdict = validate_first_strategy_round_trip(
        {
            "trace_id": evidence.trace_id,
            "evidence_fingerprint": "bad",
        }
    )
    assert verdict.verdict == "INVALID"
    assert "bundle_shape" in verdict.criteria_results


def test_evidence_model_requires_hex64_fingerprint() -> None:
    try:
        FirstStrategyRoundTripEvidence(
            trace_id="t",
            intent_id="i",
            order_id="o",
            fill_id="f",
            candidate_id="c",
            strategy_id="s",
            certification_decision_ref="0" * 64 + ":" + "1" * 64,
            strategy_decision_ref="sd",
            outcome_id="out",
            evaluation_entry_id="e",
            evidence_fingerprint="not-hex",
        )
    except Exception as exc:  # noqa: BLE001
        assert "evidence_fingerprint" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected fingerprint validation failure")
