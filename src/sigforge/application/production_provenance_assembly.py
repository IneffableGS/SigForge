"""Cold-start assembly of the production canonical provenance graph."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from sigforge.application.candidate_provenance import CandidateProvenanceBindingStore
from sigforge.application.candidate_registry import (
    CandidateLifecycleStore,
    CandidateRegistry,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.application.evidence_identity_store import EvidenceIdentityStore
from sigforge.application.foundation_provenance import FoundationProvenanceResolver
from sigforge.application.production_canonical_gate import (
    ProductionCanonicalTradeIntentGate,
)
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRegistry,
)
from sigforge.application.production_execution_attempt_ledger import (
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_definition_registry import (
    StrategyDefinitionRegistry,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    StrategyDecisionToTradeIntentAdapter,
    TradeIntentProvenanceResolver,
)


@dataclass(frozen=True)
class ProductionProvenanceAssembly:
    """All read-only stores and resolvers needed by the canonical intent gate."""

    gate: ProductionCanonicalTradeIntentGate
    strategy_decision_adapter: StrategyDecisionToTradeIntentAdapter
    trade_intent_resolver: TradeIntentProvenanceResolver
    foundation_resolver: FoundationProvenanceResolver
    evidence_identity_store: EvidenceIdentityStore
    authority_registry: ProductionStrategyRegistry
    strategy_definition_registry: StrategyDefinitionRegistry
    strategy_decision_store: StrategyDecisionStore
    authorization_store: ProductionExecutionAuthorizationStore
    attempt_ledger: ProductionExecutionAttemptLedger


def build_production_provenance_assembly(
    *,
    config_dir: Path | str = "config",
    data_dir: Path | str = "data",
    canonical_root: Path | str | None = None,
    clock: Callable | None = None,
) -> ProductionProvenanceAssembly:
    """Compose canonical readers without creating or writing any artifact."""

    config_root = Path(config_dir)
    root = Path(canonical_root) if canonical_root is not None else Path(data_dir) / "canonical"
    authority_registry = ProductionStrategyRegistry(
        config_root / "production" / "strategy_registry.json"
    )
    strategy_definition_registry = StrategyDefinitionRegistry(
        config_root / "production" / "strategy_definitions.jsonl"
    )
    evidence_identity_store = EvidenceIdentityStore(
        root / "evidence_identities.jsonl"
    )
    foundation_resolver = FoundationProvenanceResolver(
        authority_registry=authority_registry,
        decision_store=DecisionStore.from_root(root / "certification_decisions"),
        candidate_registry=CandidateRegistry(root / "candidates.jsonl"),
        binding_store=CandidateProvenanceBindingStore(root / "bindings.jsonl"),
        qualification_store=QualificationResultStore.from_root(root / "qualification"),
        evidence_identities=evidence_identity_store,
        research_run_store=ResearchRunStore.from_root(root / "research_runs"),
        strategy_definition_registry=strategy_definition_registry,
        candidate_lifecycle_store=CandidateLifecycleStore(
            root / "candidate_lifecycle.jsonl"
        ),
    )
    strategy_decision_store = StrategyDecisionStore(
        root / "strategy_decisions.jsonl"
    )
    authorization_root = root / "production_execution_authorization"
    authorization_store = ProductionExecutionAuthorizationStore(
        authorization_root / "authorizations.jsonl"
    )
    attempt_ledger = ProductionExecutionAttemptLedger(
        authorization_root / "attempts.jsonl"
    )
    trade_intent_resolver = TradeIntentProvenanceResolver(
        strategy_decision_store=strategy_decision_store,
        foundation_provenance_resolver=foundation_resolver,
        strategy_definition_registry=strategy_definition_registry,
        authorization_store=authorization_store,
        attempt_ledger=attempt_ledger,
        clock=clock,
    )
    strategy_decision_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_decision_store,
        foundation_provenance_resolver=foundation_resolver,
        strategy_definition_registry=strategy_definition_registry,
        authorization_store=authorization_store,
        attempt_ledger=attempt_ledger,
        clock=clock,
    )
    return ProductionProvenanceAssembly(
        gate=ProductionCanonicalTradeIntentGate(trade_intent_resolver),
        strategy_decision_adapter=strategy_decision_adapter,
        trade_intent_resolver=trade_intent_resolver,
        foundation_resolver=foundation_resolver,
        evidence_identity_store=evidence_identity_store,
        authority_registry=authority_registry,
        strategy_definition_registry=strategy_definition_registry,
        strategy_decision_store=strategy_decision_store,
        authorization_store=authorization_store,
        attempt_ledger=attempt_ledger,
    )


def build_production_canonical_gate(
    *,
    config_dir: Path | str = "config",
    data_dir: Path | str = "data",
    canonical_root: Path | str | None = None,
    clock: Callable | None = None,
) -> ProductionCanonicalTradeIntentGate:
    """Return the default canonical intent gate for a live/testnet composition root."""

    return build_production_provenance_assembly(
        config_dir=config_dir,
        data_dir=data_dir,
        canonical_root=canonical_root,
        clock=clock,
    ).gate
