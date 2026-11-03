"""Production authorization/production eligibility — ProductionExecutionAuthorization, composite eligibility, T1/T2 gates.

Semantic source: ``docs/governance/2026-09-26-production-execution-authorization-decision.md``.
Every fixture below is an ISOLATED tmp_path artifact: no real authorization, no
production registry, no execution and no real-money action is created here.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.execution_handler import ExecutionIntentHandler
from sigforge.application.production_canonical_gate import (
    ProductionCanonicalGateError,
    ProductionCanonicalTradeIntentGate,
)
from sigforge.application.production_execution_attempt_ledger import (
    ProductionExecutionAttemptLedger,
    ProductionExecutionAttemptLedgerError,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
    ProductionExecutionAuthorizationStoreError,
)
from sigforge.application.production_execution_authorization_producer import (
    ProductionExecutionAuthorizationProducerError,
    revoke_production_execution_authorization,
)
from sigforge.application.production_execution_authorization_verifier import (
    AuthorizationExpectation,
    verify_authorization_for_intent,
    verify_production_execution_authorization,
)
from sigforge.application.production_execution_eligibility import (
    ExecutionEligibilityConditions,
    current_production_execution_eligibility,
    evaluate_production_execution_eligibility,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.production_execution_authorization import (
    STATE_EXPIRED,
    STATE_NOT_YET_EFFECTIVE,
    STATE_REVOKED,
    STATE_VALID,
    ProductionExecutionAuthorization,
    RiskScope,
    evaluate_authorization_state,
)
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType

FIXED_NOW = datetime(2026, 9, 26, 12, 0, tzinfo=timezone.utc)
DECISION_ID = "a" * 64
DEFINITION_FP = "b" * 64


def _risk_scope() -> RiskScope:
    return RiskScope(
        maximum_position=Decimal("1"),
        maximum_leverage=5,
        maximum_loss_usdt=Decimal("5"),
    )


def _record(**overrides) -> ProductionExecutionAuthorization:
    base = dict(
        approved_by="HUMAN_GOVERNANCE_DECISION",
        approved_at_utc=FIXED_NOW - timedelta(minutes=1),
        provenance="d7 isolated test fixture",
        strategy_identity="identity-1",
        strategy_version="v1",
        strategy_definition_fingerprint=DEFINITION_FP,
        strategy_decision_id=DECISION_ID,
        authority_id="authority-1",
        certification_decision_ref="cert-1",
        candidate_id="candidate-1",
        symbol="SOLUSDT",
        account_scope="FUT-ACCT-SCOPE-1",
        maximum_notional=Decimal("50"),
        maximum_capital=Decimal("50"),
        risk_scope=_risk_scope(),
        valid_from=FIXED_NOW - timedelta(minutes=5),
        valid_until=FIXED_NOW + timedelta(minutes=5),
    )
    base.update(overrides)
    return ProductionExecutionAuthorization(**base)


def _expectation(**overrides) -> AuthorizationExpectation:
    base = dict(
        strategy_decision_id=DECISION_ID,
        authority_id="authority-1",
        certification_decision_ref="cert-1",
        candidate_id="candidate-1",
        strategy_identity="identity-1",
        strategy_version="v1",
        strategy_definition_fingerprint=DEFINITION_FP,
        symbol="SOLUSDT",
        venue="BINANCE_FUTURES",
        account_scope="FUT-ACCT-SCOPE-1",
        requested_notional=Decimal("10"),
        requested_capital=Decimal("10"),
        requested_position=Decimal("1"),
        requested_leverage=2,
        requested_loss_usdt=Decimal("1"),
    )
    base.update(overrides)
    return AuthorizationExpectation(**base)


def _intent(*, authorization_id: str | None, symbol: str = "SOLUSDT") -> TradeIntent:
    intent = TradeIntent(
        intent_id="pending",
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.STRATEGY_DECISION,
        correlation_id="trace-d7",
        confidence=0.8,
        entry=EntrySpec(
            type="market", size_pct_equity=Decimal("0.02"), notional_usdt=Decimal("10")
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=FIXED_NOW + timedelta(minutes=5),
        agent_votes={},
        dissent=[],
        thesis_summary="d7 test intent",
        authorization_id=authorization_id,
        decision_provenance=DecisionProvenance(
            version="2",
            strategy_decision_id=DECISION_ID,
            strategy_decision_fingerprint="c" * 64,
            authority_id="authority-1",
            candidate_id="candidate-1",
            certification_decision_ref="cert-1",
            certification_decision_fingerprint="d" * 64,
            strategy_identity="identity-1",
            strategy_version="v1",
        ),
    )
    return intent.model_copy(update={"intent_id": intent.computed_intent_id})


# -- Authorization ---------------------------------------------------------


def test_valid_authorization_passes_and_binds_identity() -> None:
    record = _record()
    verdict = verify_production_execution_authorization(
        record, expected=_expectation(), now=FIXED_NOW
    )
    assert verdict.ok is True, verdict.reasons
    assert verdict.state == STATE_VALID
    assert record.authorization_id == record.compute_authorization_id()
    assert record.authorization_fingerprint == record.compute_authorization_fingerprint()
    window = record.execution_window
    assert window == (record.valid_from, record.valid_until)


def test_expired_authorization_is_rejected() -> None:
    record = _record(
        valid_from=FIXED_NOW - timedelta(hours=2),
        valid_until=FIXED_NOW - timedelta(hours=1),
        approved_at_utc=FIXED_NOW - timedelta(hours=3),
    )
    verdict = verify_production_execution_authorization(
        record, expected=_expectation(), now=FIXED_NOW
    )
    assert verdict.ok is False
    assert verdict.state == STATE_EXPIRED
    assert "AUTHORIZATION_EXPIRED" in verdict.reasons


def test_not_yet_effective_authorization_is_rejected() -> None:
    record = _record(
        approved_at_utc=FIXED_NOW,
        valid_from=FIXED_NOW + timedelta(minutes=1),
        valid_until=FIXED_NOW + timedelta(minutes=30),
    )
    verdict = verify_production_execution_authorization(
        record, expected=_expectation(), now=FIXED_NOW
    )
    assert verdict.ok is False
    assert verdict.state == STATE_NOT_YET_EFFECTIVE


def test_revoked_authorization_is_rejected(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    store.append(_record())
    revoked = revoke_production_execution_authorization(
        authorization_id=store.records()[0].authorization_id,
        revoked_by="HUMAN_GOVERNANCE_DECISION",
        reason="scope withdrawn",
        store=store,
        now=FIXED_NOW,
    )
    assert revoked.status == "REVOKED"
    assert revoked.authorization_id == store.records()[0].authorization_id
    assert len(store.records()) == 2  # append-only: the original row is untouched
    verdict = verify_production_execution_authorization(
        store.latest(revoked.authorization_id), expected=_expectation(), now=FIXED_NOW
    )
    assert verdict.ok is False
    assert verdict.state == STATE_REVOKED
    assert "AUTHORIZATION_REVOKED" in verdict.reasons


def test_tampered_fingerprint_is_rejected() -> None:
    record = _record().model_copy(update={"authorization_fingerprint": "f" * 64})
    verdict = verify_production_execution_authorization(
        record, expected=_expectation(), now=FIXED_NOW
    )
    assert verdict.ok is False
    assert "AUTHORIZATION_FINGERPRINT_INVALID" in verdict.reasons
    with pytest.raises(Exception):
        evaluate_authorization_state(record, FIXED_NOW)


@pytest.mark.parametrize(
    "field,wanted,reason_fragment",
    (
        ("strategy_identity", "identity-other", "strategy_identity"),
        ("strategy_version", "v2", "strategy_version"),
        ("strategy_decision_id", "9" * 64, "strategy_decision_id"),
        ("authority_id", "authority-other", "authority_id"),
        ("candidate_id", "candidate-other", "candidate_id"),
        ("symbol", "BTCUSDT", "symbol"),
        ("account_scope", "FUT-ACCT-SCOPE-OTHER", "account_scope"),
    ),
)
def test_exact_match_mismatches_are_rejected(field, wanted, reason_fragment) -> None:
    record = _record()
    expectation = _expectation(**{field: wanted})
    verdict = verify_production_execution_authorization(
        record, expected=expectation, now=FIXED_NOW
    )
    assert verdict.ok is False
    assert any(reason_fragment in reason for reason in verdict.reasons)


def test_venue_contract_is_binance_futures_only() -> None:
    with pytest.raises(Exception):
        _record(venue="BINANCE_SPOT")


@pytest.mark.parametrize(
    "overrides",
    (
        {"requested_notional": Decimal("50.000001")},
        {"requested_capital": Decimal("50.000001")},
        {"requested_position": Decimal("1.000001")},
        {"requested_leverage": 6},
        {"requested_loss_usdt": Decimal("5.000001")},
    ),
)
def test_capital_and_risk_overflow_are_rejected(overrides) -> None:
    verdict = verify_production_execution_authorization(
        _record(), expected=_expectation(**overrides), now=FIXED_NOW
    )
    assert verdict.ok is False
    assert any("AUTHORIZATION_SCOPE_MISMATCH" in reason for reason in verdict.reasons)


def test_unverifiable_notional_fails_closed() -> None:
    intent = _intent(authorization_id="e" * 64).model_copy(
        update={"entry": EntrySpec(type="market", size_pct_equity=Decimal("0.02"))}
    )
    store = ProductionExecutionAuthorizationStore()
    verdict = verify_authorization_for_intent(intent, authorization_store=store)
    assert verdict.ok is False
    assert "AUTHORIZATION_NOT_FOUND" in verdict.reasons[0]


def test_attempt_cap_exhaustion_is_rejected() -> None:
    verdict = verify_production_execution_authorization(
        _record(), expected=_expectation(), now=FIXED_NOW, attempts_consumed=1
    )
    assert verdict.ok is False
    assert "AUTHORIZATION_ATTEMPT_EXHAUSTED" in verdict.reasons


# -- Store -----------------------------------------------------------------


def test_store_is_append_only_and_scope_immutable(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    record = store.append(_record())
    assert store.append(record) is not None  # idempotent re-append
    assert len(store.records()) == 1
    assert (
        store.find_by_strategy_decision_id(DECISION_ID).authorization_id
        == record.authorization_id
    )
    # A different scope is a DIFFERENT authorization (its own identity), while the
    # same authorization id may only transition APPROVED -> REVOKED.
    other_scope = _record(symbol="BTCUSDT")
    assert other_scope.authorization_id != record.authorization_id
    try:
        store.append(_record(approved_by="some-other-approver"))
    except ProductionExecutionAuthorizationStoreError as exc:
        assert "AUTHORIZATION_TRANSITION_ILLEGAL" in str(exc)
    else:  # pragma: no cover - must never be accepted
        raise AssertionError("approval rewrite under the same id must be refused")
    assert len(store.records()) == 1


def test_store_rejects_revoked_first_write(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    revoked = _record(
        status="REVOKED",
        revoked_by="HUMAN_GOVERNANCE_DECISION",
        revoked_at_utc=FIXED_NOW,
        revocation_reason="never approved",
    )
    try:
        store.append(revoked)
    except ProductionExecutionAuthorizationStoreError as exc:
        assert "AUTHORIZATION_FIRST_WRITE_MUST_BE_APPROVED" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("revoked-first write must be refused")


# -- attempt ledger / replay ----------------------------------------------


def test_attempt_reservation_marks_consumption_and_blocks_replay(tmp_path) -> None:
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    first = ledger.reserve(
        authorization_id="auth-1", strategy_decision_id=DECISION_ID, attempt_cap=1
    )
    assert first.state == "RESERVED"
    assert ledger.consumed_count("auth-1") == 0  # reservation is not consumption
    ledger.mark(first.attempt_id, "SUBMITTED", exchange_order_id="venue-1")
    assert ledger.consumed_count("auth-1") == 1
    with pytest.raises(ProductionExecutionAttemptLedgerError) as exc:
        ledger.reserve(
            authorization_id="auth-1", strategy_decision_id=DECISION_ID, attempt_cap=1
        )
    assert "ATTEMPT_ALREADY_CONSUMED" in str(exc.value)
    assert ledger.attempt_available("auth-1", 1) is False


def test_second_attempt_under_consumed_authorization_is_denied(tmp_path) -> None:
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    attempt = ledger.reserve(
        authorization_id="auth-2", strategy_decision_id=DECISION_ID, attempt_cap=1
    )
    ledger.mark(attempt.attempt_id, "ABORTED", reason="venue refused")
    assert ledger.consumed_count("auth-2") == 1
    with pytest.raises(ProductionExecutionAttemptLedgerError):
        ledger.reserve(
            authorization_id="auth-2", strategy_decision_id=DECISION_ID, attempt_cap=1
        )


# -- production eligibility -------------------------------------------------------------------


def test_d8_all_required_conditions_true_is_eligible() -> None:
    verdict = evaluate_production_execution_eligibility(
        ExecutionEligibilityConditions(
            authorization_valid=True,
            runtime_readiness_valid=True,
            canonical_production_provenance_valid=True,
            trade_intent_valid=True,
            risk_valid=True,
            hitl_valid=True,
            cross_state_invariant_valid=True,
            venue_valid=True,
        )
    )
    assert verdict.eligible is True


@pytest.mark.parametrize(
    "missing",
    (
        "authorization_valid",
        "runtime_readiness_valid",
        "canonical_production_provenance_valid",
        "trade_intent_valid",
        "risk_valid",
        "hitl_valid",
        "cross_state_invariant_valid",
        "venue_valid",
    ),
)
def test_d8_any_missing_condition_is_not_eligible(missing) -> None:
    conditions = {
        "authorization_valid": True,
        "runtime_readiness_valid": True,
        "canonical_production_provenance_valid": True,
        "trade_intent_valid": True,
        "risk_valid": True,
        "hitl_valid": True,
        "cross_state_invariant_valid": True,
        "venue_valid": True,
    }
    conditions[missing] = False
    verdict = evaluate_production_execution_eligibility(
        ExecutionEligibilityConditions(**conditions)
    )
    assert verdict.eligible is False
    assert missing in verdict.blockers


def test_d8_missing_conditions_object_is_not_eligible() -> None:
    verdict = evaluate_production_execution_eligibility(None)
    assert verdict.eligible is False
    assert "authorization_valid" in verdict.blockers


def test_d8_runtime_recovery_alone_cannot_produce_true() -> None:
    verdict = current_production_execution_eligibility(
        authorization_valid=False,
        canonical_production_provenance_valid=True,
        trade_intent_valid=True,
        risk_valid=True,
        hitl_valid=True,
        venue_valid=True,
    )
    assert verdict.eligible is False
    assert "authorization_valid" in verdict.blockers


def test_d8_current_state_is_false_and_has_no_setter() -> None:
    import sigforge.application.production_execution_eligibility as module

    assert not hasattr(module, "set_real_trading_eligible")
    verdict = current_production_execution_eligibility()
    assert verdict.eligible is False
    assert "authorization_valid" in verdict.blockers
    assert "runtime_readiness_valid" in verdict.blockers


# -- intent gate / execution authority ------------------------------------------------------------


class _Resolver:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error

    def resolve(self, intent):  # noqa: ANN001
        if self.error is not None:
            raise self.error
        return SimpleNamespace(ok=True)


def test_c07_requires_authorization_binding() -> None:
    gate = ProductionCanonicalTradeIntentGate(_Resolver())
    with pytest.raises(ProductionCanonicalGateError, match="AUTHORIZATION_ID_MISSING"):
        gate.validate(_intent(authorization_id=None))
    gate.validate(_intent(authorization_id="e" * 64))


class _Pipeline:
    def __init__(self, *, mode: str = "live") -> None:
        self.mode = mode
        self.proposed: list[TradeIntent] = []

    def propose(self, intent, *, trace_id=None):  # noqa: ANN001
        self.proposed.append(intent)
        return SimpleNamespace(
            intent=intent, approval=None, risk_passed=True, risk_reasons=[], auto_result=None
        )


class _AcceptingGate:
    """Test double for the canonical intent gate canonical gate (admission is covered separately)."""

    def validate(self, intent) -> None:  # noqa: ANN001
        return None


@pytest.mark.asyncio
async def test_c08_expired_authorization_produces_no_order(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    expired = _record(
        approved_at_utc=FIXED_NOW - timedelta(hours=3),
        valid_from=FIXED_NOW - timedelta(hours=2),
        valid_until=FIXED_NOW - timedelta(hours=1),
    )
    store.append(expired)
    pipeline = _Pipeline()
    handler = ExecutionIntentHandler(
        pipeline,
        authorization_store=store,
        attempt_ledger=ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl"),
    )
    await handler.handle(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id="trace-expired",
            source="test",
            payload=_intent(authorization_id=expired.authorization_id).model_dump(mode="json"),
        )
    )
    assert pipeline.proposed == []
    assert handler.last_authorization_verdict is not None
    assert handler.last_authorization_verdict.ok is False
    assert "AUTHORIZATION_EXPIRED" in handler.last_authorization_verdict.reasons


@pytest.mark.asyncio
async def test_c08_consumed_attempt_produces_no_order(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    record = store.append(_record())
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    attempt = ledger.reserve(
        authorization_id=record.authorization_id,
        strategy_decision_id=DECISION_ID,
        attempt_cap=1,
    )
    ledger.mark(attempt.attempt_id, "ABORTED", reason="previous attempt consumed")
    pipeline = _Pipeline()
    handler = ExecutionIntentHandler(
        pipeline,
        production_canonical_gate=_AcceptingGate(),
        authorization_store=store,
        attempt_ledger=ledger,
    )
    await handler.handle(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id="trace-replay",
            source="test",
            payload=_intent(authorization_id=record.authorization_id).model_dump(mode="json"),
        )
    )
    assert pipeline.proposed == []
    assert handler.last_authorization_verdict.ok is False


@pytest.mark.asyncio
async def test_c08_valid_authorization_reaches_existing_execution_path(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    live_now = datetime.now(timezone.utc)
    record = store.append(
        _record(
            approved_at_utc=live_now - timedelta(minutes=1),
            valid_from=live_now - timedelta(minutes=5),
            valid_until=live_now + timedelta(minutes=30),
        )
    )
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    pipeline = _Pipeline()
    handler = ExecutionIntentHandler(
        pipeline,
        production_canonical_gate=_AcceptingGate(),
        authorization_store=store,
        attempt_ledger=ledger,
    )
    await handler.handle(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id="trace-ok",
            source="test",
            payload=_intent(authorization_id=record.authorization_id).model_dump(mode="json"),
        )
    )
    assert handler.last_authorization_verdict.ok is True
    assert len(pipeline.proposed) == 1  # existing execution path, no second pipeline
    assert ledger.consumed_count(record.authorization_id) == 0  # reserved, not consumed


def test_producer_requires_accountable_human_approval(tmp_path) -> None:
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    from sigforge.application.production_execution_authorization_producer import (
        produce_production_execution_authorization,
    )

    with pytest.raises(ProductionExecutionAuthorizationProducerError, match="APPROVED_BY"):
        produce_production_execution_authorization(
            strategy_decision_id=DECISION_ID,
            approved_by="",
            approval_provenance="provenance",
            symbol="SOLUSDT",
            account_scope="FUT-ACCT-SCOPE-1",
            maximum_notional=Decimal("50"),
            maximum_capital=Decimal("50"),
            risk_scope=_risk_scope(),
            valid_from=FIXED_NOW,
            valid_until=FIXED_NOW + timedelta(minutes=5),
            store=store,
            strategy_decision_store=SimpleNamespace(),
            canonical_adapter=None,
        )
    assert store.records() == ()
