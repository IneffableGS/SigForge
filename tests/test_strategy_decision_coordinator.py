"""Coordinator tests — approved A direction (DEV-10 orchestration seam).

Scope: coordinator logic only (REJECT short-circuit, delegation with
unchanged binding kwargs, post-write read-back).  The full producer path is
covered by test_canonical_strategy_decision_producer.py / economics-consistency tests; the
REJECT/provenance cases run against the real vs01 chain store.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from sigforge.application.production_strategy_decision import (
    ProductionStrategyDecisionError,
)
from sigforge.application.strategy_decision_coordinator import (
    StrategyDecisionCoordinatorError,
    orchestrate_canonical_strategy_decision,
)
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from tests.test_canonical_strategy_decision_producer import (
    SYMBOL,
    _chain,
    _engine_content,
    _store_row_count,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _reject(content: StrategyDecision) -> StrategyDecision:
    return StrategyDecision(
        **{**content.__dict__, "action": StrategyAction.REJECT, "direction": None}
    )


def _provenance_bearing(content: StrategyDecision, chain) -> StrategyDecision:
    return StrategyDecision(
        **{
            **content.__dict__,
            "authority_id": chain.authority_record.authority_id,
            "candidate_id": chain.candidate.candidate_id,
            "certification_decision_ref": chain.certification.decision_id,
            "strategy_identity": chain.definition.strategy_identity,
            "strategy_version": chain.definition.strategy_version,
        }
    )


def test_reject_short_circuits_before_persistence(tmp_path) -> None:
    now = _now()
    chain = _chain(tmp_path, now=now)
    reject = _reject(_engine_content(now=now))
    result = orchestrate_canonical_strategy_decision(
        engine_decision=reject,
        evidence=None,
        candidate=None,
        certification_decision=None,
        strategy_definition=None,
        strategy_decision_store=chain.strategy_store,
        foundation_resolver=chain.resolver,
        canonical_adapter=chain.adapter,
        symbol=SYMBOL,
        authority=chain.authority_record,
        clock=lambda: now,
    )
    assert result is reject
    assert result.action == StrategyAction.REJECT
    assert _store_row_count(tmp_path) == 0


def test_provenance_bearing_input_delegated_fail_closed(tmp_path) -> None:
    now = _now()
    chain = _chain(tmp_path, now=now)
    content = _provenance_bearing(_engine_content(now=now), chain)
    with pytest.raises(ProductionStrategyDecisionError):
        orchestrate_canonical_strategy_decision(
            engine_decision=content,
            evidence=None,
            candidate=chain.candidate,
            certification_decision=chain.certification,
            strategy_definition=chain.definition,
            strategy_decision_store=chain.strategy_store,
            foundation_resolver=chain.resolver,
            canonical_adapter=chain.adapter,
            symbol=SYMBOL,
            authority=chain.authority_record,
            clock=lambda: now,
        )
    assert _store_row_count(tmp_path) == 0


def test_delegation_forwards_binding_and_verifies_readback(monkeypatch) -> None:
    persisted = SimpleNamespace(strategy_decision_id="d" * 64)
    captured: dict = {}
    read_ids: list = []

    def fake_produce(content, **kwargs):
        captured["content"] = content
        captured["kwargs"] = kwargs
        return persisted

    def find_by_id(decision_id):
        read_ids.append(decision_id)
        return persisted

    monkeypatch.setattr(
        "sigforge.application.strategy_decision_coordinator."
        "produce_canonical_strategy_decision_from_evidence",
        fake_produce,
    )
    now = _now()
    content = _engine_content(now=now)
    store = SimpleNamespace(find_by_id=find_by_id)
    evidence = object()
    result = orchestrate_canonical_strategy_decision(
        engine_decision=content,
        evidence=evidence,
        candidate="cand",
        certification_decision="cert",
        strategy_definition="defn",
        strategy_decision_store=store,
        foundation_resolver="resolver",
        canonical_adapter="adapter",
        symbol=SYMBOL,
        evidence_identity="eid",
        bound_evidence_package="pkg",
        research_run="run",
        canonical_sequence="seq",
        evidence_ledger="ledger",
        authority_registry="registry",
        authority="authority",
        clock=lambda: now,
    )
    assert result is persisted
    assert captured["content"] is content
    kwargs = captured["kwargs"]
    assert kwargs["evidence"] is evidence
    assert kwargs["candidate"] == "cand"
    assert kwargs["evidence_identity"] == "eid"
    assert kwargs["bound_evidence_package"] == "pkg"
    assert kwargs["research_run"] == "run"
    assert kwargs["canonical_sequence"] == "seq"
    assert kwargs["evidence_ledger"] == "ledger"
    assert kwargs["authority_registry"] == "registry"
    assert kwargs["authority"] == "authority"
    assert read_ids == ["d" * 64]


def test_readback_mismatch_fails_closed(monkeypatch) -> None:
    persisted = SimpleNamespace(strategy_decision_id="d" * 64)
    store = SimpleNamespace(
        find_by_id=lambda _did: SimpleNamespace(strategy_decision_id="e" * 64)
    )
    monkeypatch.setattr(
        "sigforge.application.strategy_decision_coordinator."
        "produce_canonical_strategy_decision_from_evidence",
        lambda _content, **_kw: persisted,
    )
    with pytest.raises(
        StrategyDecisionCoordinatorError, match="READBACK_MISMATCH"
    ):
        orchestrate_canonical_strategy_decision(
            engine_decision=_engine_content(now=_now()),
            evidence=None,
            candidate=None,
            certification_decision=None,
            strategy_definition=None,
            strategy_decision_store=store,
            foundation_resolver=None,
            canonical_adapter=None,
            symbol="SOL/USDT",
        )


def test_readback_failure_fails_closed(monkeypatch) -> None:
    persisted = SimpleNamespace(strategy_decision_id="d" * 64)

    def boom(_did):
        raise RuntimeError("store gone")

    store = SimpleNamespace(find_by_id=boom)
    monkeypatch.setattr(
        "sigforge.application.strategy_decision_coordinator."
        "produce_canonical_strategy_decision_from_evidence",
        lambda _content, **_kw: persisted,
    )
    with pytest.raises(
        StrategyDecisionCoordinatorError, match="READBACK_FAILED"
    ):
        orchestrate_canonical_strategy_decision(
            engine_decision=_engine_content(now=_now()),
            evidence=None,
            candidate=None,
            certification_decision=None,
            strategy_definition=None,
            strategy_decision_store=store,
            foundation_resolver=None,
            canonical_adapter=None,
            symbol="SOL/USDT",
        )
