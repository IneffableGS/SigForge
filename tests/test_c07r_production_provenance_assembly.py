from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.application.factory import build_testnet_app
from sigforge.application.evidence_identity_store import (
    EvidenceIdentityStore,
    EvidenceIdentityStoreError,
)
from sigforge.application.production_provenance_assembly import (
    build_production_provenance_assembly,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    StrategyDecisionToTradeIntentAdapter,
)
from sigforge.application.production_canonical_gate import ProductionCanonicalGateError
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance


def _evidence() -> EvidenceIdentityV1:
    return EvidenceIdentityV1(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_id="c" * 64,
        sequence_fingerprint="c" * 64,
        research_unit_ref="unit-1",
        lock_sha256="d" * 64,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="hyp-1",
        economic_unit_version="econ-v1",
        evidence_type="DIRECTIONAL_TRADE_EDGE",
        horizon=6,
        sample_n=50,
    )


def _write(path, evidence: EvidenceIdentityV1, *, identity_id: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "kind": "evidence_identity",
                "version": 1,
                "identity_id": identity_id or evidence.identity_id,
                "identity": evidence.model_dump(mode="json"),
            }
        )
        + "\n",
        encoding="utf-8",
    )


def _canonical_intent() -> TradeIntent:
    intent = TradeIntent(
        intent_id="pending",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.STRATEGY_DECISION,
        correlation_id="trace-c07r",
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
        valid_until=datetime(2026, 9, 22, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="canonical c07r test intent",
        decision_provenance=DecisionProvenance(
            version="2",
            strategy_decision_id="a" * 64,
            strategy_decision_fingerprint="b" * 64,
            authority_id="authority-1",
            candidate_id="candidate-1",
            certification_decision_ref="cert-1",
            certification_decision_fingerprint="c" * 64,
            strategy_identity="strategy.identity",
            strategy_version="v1",
        ),
    )
    return intent.model_copy(update={"intent_id": intent.computed_intent_id})


def test_evidence_identity_store_loads_one_canonical_identity(tmp_path) -> None:
    evidence = _evidence()
    path = tmp_path / "evidence_identities.jsonl"
    _write(path, evidence)

    assert EvidenceIdentityStore(path).find_by_id(evidence.identity_id) == evidence


def test_evidence_identity_store_fails_closed_for_missing_duplicate_tampered_and_malformed(
    tmp_path,
) -> None:
    evidence = _evidence()
    missing = EvidenceIdentityStore(tmp_path / "missing.jsonl")
    with pytest.raises(EvidenceIdentityStoreError, match="EVIDENCE_IDENTITY_NOT_FOUND"):
        missing.find_by_id(evidence.identity_id)

    duplicate_path = tmp_path / "duplicate.jsonl"
    _write(duplicate_path, evidence)
    with duplicate_path.open("a", encoding="utf-8") as handle:
        handle.write(duplicate_path.read_text(encoding="utf-8"))
    with pytest.raises(EvidenceIdentityStoreError, match="EVIDENCE_IDENTITY_AMBIGUOUS"):
        EvidenceIdentityStore(duplicate_path).find_by_id(evidence.identity_id)

    tampered_path = tmp_path / "tampered.jsonl"
    _write(tampered_path, evidence, identity_id="1" * 64)
    with pytest.raises(EvidenceIdentityStoreError, match="EVIDENCE_IDENTITY_TAMPERED"):
        EvidenceIdentityStore(tampered_path).find_by_id(evidence.identity_id)

    malformed_path = tmp_path / "malformed.jsonl"
    malformed_path.write_text('{"kind":"evidence_identity","identity":{}}\n', encoding="utf-8")
    with pytest.raises(EvidenceIdentityStoreError, match="EVIDENCE_IDENTITY_STORE_CORRUPT"):
        EvidenceIdentityStore(malformed_path).find_by_id(evidence.identity_id)


def test_production_assembly_is_cold_start_and_empty_authority_fails_closed(tmp_path) -> None:
    data_root = tmp_path / "data"
    assembly = build_production_provenance_assembly(
        config_dir=tmp_path / "config",
        data_dir=data_root,
    )

    assert assembly.authority_registry.records() == ()
    assert not data_root.exists()
    # Production authorization: production admission now fails closed on the authorization binding first
    # (an intent without a ProductionExecutionAuthorization is not admissible).
    with pytest.raises(ProductionCanonicalGateError, match="AUTHORIZATION_ID_MISSING"):
        assembly.gate.validate(_canonical_intent())


def test_production_assembly_uses_canonical_strategy_definition_registry(tmp_path) -> None:
    assembly = build_production_provenance_assembly(
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )

    assert assembly.strategy_definition_registry._path == (
        tmp_path / "config" / "production" / "strategy_definitions.jsonl"
    )


def test_testnet_factory_default_assembles_c07_gate(tmp_path) -> None:
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.core.config.settings import EnvSettings
    from sigforge.core.secrets.provider import BinanceCredential

    class Provider:
        def get_credentials(self, environment):
            return BinanceCredential(
                api_key="demo-key",
                api_secret="demo-secret",
                environment=environment,
                source="BINANCE_DEMO_API_KEY",
            )

    app = build_testnet_app(
        config_dir="config/soak_demo",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="ignored", api_secret="ignored", testnet=True),
        environment=BinanceEnvironment.DEMO,
        credential_provider=Provider(),
    )

    assert app.production_canonical_gate is not None
    assert isinstance(
        app.strategy_decision_adapter,
        StrategyDecisionToTradeIntentAdapter,
    )
    assert not (tmp_path / "data" / "canonical").exists()


def test_live_factory_default_assembles_c07_gate(tmp_path) -> None:
    from sigforge.application.factory import build_live_app
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.core.config.settings import EnvSettings
    from sigforge.core.secrets.provider import BinanceCredential

    class Provider:
        def get_credentials(self, environment):
            return BinanceCredential(
                api_key="live-key",
                api_secret="live-secret",
                environment=environment,
                source="BINANCE_API_KEY",
            )

    app = build_live_app(
        config_dir="config/soak_demo",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="ignored", api_secret="ignored", testnet=False),
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
        credential_provider=Provider(),
    )

    assert app.production_canonical_gate is not None
    assert isinstance(
        app.strategy_decision_adapter,
        StrategyDecisionToTradeIntentAdapter,
    )
    assert not (tmp_path / "data" / "canonical").exists()
