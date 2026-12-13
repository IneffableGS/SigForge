"""Synthetic VS-01B chain. Reopen both D7 files between events, with no venue."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.application.production_execution_attempt_ledger import (
    STATE_ABORTED,
    STATE_COMPLETE,
    STATE_RESERVED,
    STATE_SUBMITTED,
    STATE_SUBMITTING,
    ProductionExecutionAttemptLedger,
    ProductionExecutionAttemptLedgerError,
)
from sigforge.application.production_execution_authorization_producer import (
    revoke_production_execution_authorization,
)
from sigforge.application.production_execution_authorization_store import ProductionExecutionAuthorizationStore
from sigforge.application.production_execution_authorization_verifier import verify_authorization_for_intent
from tests.test_authorized_decision_to_intent import _authorize, _chain

NOW = datetime(2026, 12, 13, 8, tzinfo=timezone.utc)


def _read_back(chain, intent, **override):
    checks = dict(
        account_scope="FUT-ACCT-VS01B",
        requested_capital=Decimal("100"),
        requested_loss_usdt=Decimal("5"),
        now=NOW,
    )
    checks.update(override)
    return verify_authorization_for_intent(
        intent,
        authorization_store=ProductionExecutionAuthorizationStore(chain.auth_store.path),
        attempt_ledger=ProductionExecutionAttemptLedger(chain.ledger.path),
        **checks,
    )


def _reservation(chain, result):
    return ProductionExecutionAttemptLedger(chain.ledger.path).reserve(
        authorization_id=result.authorization.authorization_id,
        strategy_decision_id=chain.decision.strategy_decision_id,
        trade_intent_id=result.intent.intent_id,
        attempt_cap=result.authorization.attempt_cap,
        now=NOW,
    )


@pytest.mark.parametrize("terminal", [STATE_COMPLETE, STATE_ABORTED])
def test_submission_uncertainty_consumes_once_across_reopen(tmp_path, terminal):
    chain = _chain(tmp_path, now=NOW)
    result = _authorize(chain)
    assert _read_back(chain, result.intent).ok
    attempt = _reservation(chain, result)
    assert attempt.state == STATE_RESERVED
    assert _reservation(chain, result) == attempt
    assert len(chain.ledger.records()) == 1
    assert _read_back(chain, result.intent).ok

    # The process may die before it knows if submission reached a venue.
    path = chain.ledger.path
    stages = [STATE_SUBMITTING, STATE_SUBMITTED, terminal] if terminal == STATE_COMPLETE else [STATE_SUBMITTING, terminal]
    for step, state in enumerate(stages, start=1):
        ledger = ProductionExecutionAttemptLedger(path)
        ledger.mark(attempt.attempt_id, state, now=NOW + timedelta(seconds=step))
        assert chain.ledger.consumed_count(result.authorization.authorization_id) == 1
        verdict = _read_back(chain, result.intent, now=NOW + timedelta(seconds=step))
        assert not verdict.ok and "AUTHORIZATION_ATTEMPT_EXHAUSTED" in verdict.reasons
        with pytest.raises(ProductionExecutionAttemptLedgerError, match="ATTEMPT_ALREADY_CONSUMED"):
            _reservation(chain, result)

    before = path.read_bytes()
    reopened = ProductionExecutionAttemptLedger(path)
    assert reopened.mark(attempt.attempt_id, terminal, now=NOW + timedelta(seconds=5)).state == terminal
    with pytest.raises(ProductionExecutionAttemptLedgerError, match="ATTEMPT_TRANSITION_ILLEGAL"):
        reopened.mark(attempt.attempt_id, STATE_SUBMITTED, now=NOW + timedelta(seconds=6))
    assert path.read_bytes() == before


def test_reserved_intent_requires_fresh_scope_expiry_and_revocation_checks(tmp_path):
    chain = _chain(tmp_path, now=NOW)
    result = _authorize(chain)
    _reservation(chain, result)
    before = chain.ledger.path.read_bytes()
    assert _read_back(chain, result.intent).ok
    for override, suffix in [
        ({"requested_capital": Decimal("100.01")}, "maximum_capital"),
        ({"requested_loss_usdt": Decimal("5.01")}, "maximum_loss_usdt"),
        ({"account_scope": "OTHER-TEST-ACCOUNT"}, "account_scope"),
        ({"venue": "OTHER-TEST-VENUE"}, "venue"),
    ]:
        verdict = _read_back(chain, result.intent, **override)
        assert not verdict.ok and f"AUTHORIZATION_SCOPE_MISMATCH:{suffix}" in verdict.reasons
    expired = _read_back(chain, result.intent, now=NOW + timedelta(minutes=6))
    assert not expired.ok and "AUTHORIZATION_EXPIRED" in expired.reasons
    revoke_production_execution_authorization(
        authorization_id=result.authorization.authorization_id,
        revoked_by="HUMAN_GOVERNANCE_DECISION",
        reason="synthetic revocation before submission",
        store=chain.auth_store,
        now=NOW + timedelta(seconds=1),
    )
    revoked = _read_back(chain, result.intent, now=NOW + timedelta(seconds=2))
    assert not revoked.ok and "AUTHORIZATION_REVOKED" in revoked.reasons
    assert chain.ledger.path.read_bytes() == before


def test_incomplete_append_is_not_an_unused_attempt(tmp_path):
    chain = _chain(tmp_path, now=NOW)
    result = _authorize(chain)
    attempt = _reservation(chain, result)
    chain.ledger.mark(attempt.attempt_id, STATE_SUBMITTING, now=NOW)
    with chain.ledger.path.open("ab") as stream:
        stream.write(b'{"kind":')
    before = chain.ledger.path.read_bytes()
    verdict = _read_back(chain, result.intent)
    assert not verdict.ok and "AUTHORIZATION_ATTEMPT_STATE_UNKNOWN" in verdict.reasons
    with pytest.raises(ProductionExecutionAttemptLedgerError, match="ATTEMPT_LEDGER_CORRUPT"):
        _reservation(chain, result)
    assert chain.ledger.path.read_bytes() == before
