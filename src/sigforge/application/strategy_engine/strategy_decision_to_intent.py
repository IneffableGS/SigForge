"""Canonical StrategyDecision -> TradeIntent adapter."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable

from sigforge.application.foundation_provenance import FoundationProvenanceResolver
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
)
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_definition_registry import (
    StrategyDefinitionRegistry,
)
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.contracts.canonical_serialization import fingerprint, is_hex64
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance


class CanonicalTradeIntentError(RuntimeError):
    """Decision→intent adapter rejected an unproven or non-canonical intent."""


class StrategyDecisionToTradeIntentAdapter:
    """The sole canonical owner of the decision→intent adapter conversion boundary."""

    def __init__(
        self,
        *,
        strategy_decision_store: StrategyDecisionStore,
        foundation_provenance_resolver: FoundationProvenanceResolver,
        strategy_definition_registry: StrategyDefinitionRegistry,
        authorization_store: Any | None = None,
        attempt_ledger: Any | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.strategy_decision_store = strategy_decision_store
        self.foundation_provenance_resolver = foundation_provenance_resolver
        self.strategy_definition_registry = strategy_definition_registry
        self.authorization_store = authorization_store
        self.attempt_ledger = attempt_ledger
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def adapt(
        self,
        strategy_decision_id: str,
        *,
        symbol: str,
        correlation_id: str | None = None,
    ) -> TradeIntent:
        if not isinstance(symbol, str) or not symbol.strip():
            raise CanonicalTradeIntentError("TRADE_INTENT_SYMBOL_MISSING")
        decision = self._load_decision(strategy_decision_id)
        self._validate_decision(decision, now=self.clock())
        foundation = self._resolve_foundation(decision)
        definition = self._resolve_definition(decision)
        try:
            self._validate_foundation(decision, foundation, definition)
        except CanonicalTradeIntentError:
            raise
        except Exception as exc:  # noqa: BLE001 - malformed graph fails closed
            raise CanonicalTradeIntentError(
                "FOUNDATION_PROVENANCE_MALFORMED"
            ) from exc
        canonical_symbol = self._resolve_symbol(foundation, definition)
        if symbol != canonical_symbol:
            raise CanonicalTradeIntentError("TRADE_INTENT_SYMBOL_MISMATCH")
        authorization = self._resolve_authorization(decision, symbol=canonical_symbol)
        return self._build_intent(
            decision,
            foundation=foundation,
            symbol=symbol,
            correlation_id=correlation_id,
            authorization_id=authorization.authorization_id,
        )

    def _resolve_authorization(self, decision: StrategyDecision, *, symbol: str) -> Any:
        """T1: a canonical intent may only exist under a valid production authorization."""

        if self.authorization_store is None:
            raise CanonicalTradeIntentError("AUTHORIZATION_STORE_MISSING")
        try:
            record = self.authorization_store.find_by_strategy_decision_id(
                decision.strategy_decision_id
            )
        except Exception as exc:  # noqa: BLE001 - missing/ambiguous authorization
            raise CanonicalTradeIntentError("AUTHORIZATION_NOT_FOUND") from exc
        from sigforge.application.production_execution_authorization_verifier import (
            AuthorizationExpectation,
            verify_production_execution_authorization,
        )

        consumed = 0
        if self.attempt_ledger is not None:
            try:
                consumed = int(self.attempt_ledger.consumed_count(record.authorization_id))
            except Exception as exc:  # noqa: BLE001 - unknown consumption fails closed
                raise CanonicalTradeIntentError("AUTHORIZATION_ATTEMPT_STATE_UNKNOWN") from exc
        expectation = AuthorizationExpectation(
            strategy_decision_id=decision.strategy_decision_id,
            authority_id=decision.authority_id,
            certification_decision_ref=decision.certification_decision_ref,
            candidate_id=decision.candidate_id,
            strategy_identity=decision.strategy_identity,
            strategy_version=decision.strategy_version,
            symbol=symbol,
        )
        verdict = verify_production_execution_authorization(
            record,
            expected=expectation,
            attempts_consumed=consumed,
            now=self.clock(),
        )
        if not verdict.ok:
            raise CanonicalTradeIntentError(
                "AUTHORIZATION_INVALID:" + ",".join(verdict.reasons)
            )
        return record

    def _load_decision(self, strategy_decision_id: str) -> StrategyDecision:
        if not isinstance(strategy_decision_id, str) or not strategy_decision_id:
            raise CanonicalTradeIntentError("STRATEGY_DECISION_ID_MISSING")
        try:
            decision = self.strategy_decision_store.find_by_id(strategy_decision_id)
        except Exception as exc:  # noqa: BLE001 - decision→intent adapter is fail-closed
            raise CanonicalTradeIntentError("STRATEGY_DECISION_NOT_FOUND") from exc
        if not isinstance(decision, StrategyDecision):
            raise CanonicalTradeIntentError("STRATEGY_DECISION_NON_CANONICAL")
        if decision.strategy_decision_id != strategy_decision_id:
            raise CanonicalTradeIntentError("STRATEGY_DECISION_ID_LOOKUP_MISMATCH")
        return decision

    @staticmethod
    def _validate_decision(
        decision: StrategyDecision,
        *,
        now: datetime,
    ) -> None:
        try:
            computed_id = fingerprint(decision.canonical_payload())
        except Exception as exc:  # noqa: BLE001
            raise CanonicalTradeIntentError("STRATEGY_DECISION_CANONICAL_INVALID") from exc
        if computed_id != decision.strategy_decision_id:
            raise CanonicalTradeIntentError("STRATEGY_DECISION_ID_TAMPERED")
        if decision.strategy_decision_fingerprint != computed_id:
            raise CanonicalTradeIntentError("STRATEGY_DECISION_FINGERPRINT_TAMPERED")
        required = (
            "authority_id",
            "candidate_id",
            "certification_decision_ref",
            "certification_decision_fingerprint",
            "strategy_identity",
            "strategy_version",
            "expiry",
            "confidence",
            "position_size",
            "risk_budget_pct",
            "stop_distance_pct",
            "take_profit_pct",
        )
        if any(not getattr(decision, field_name) for field_name in required):
            raise CanonicalTradeIntentError("STRATEGY_DECISION_PROVENANCE_INCOMPLETE")
        if not is_hex64(decision.certification_decision_fingerprint):
            raise CanonicalTradeIntentError(
                "STRATEGY_DECISION_CERTIFICATION_FINGERPRINT_INVALID"
            )
        if (
            decision.expiry.tzinfo is None
            or decision.expiry <= now.astimezone(timezone.utc)
        ):
            raise CanonicalTradeIntentError("STRATEGY_DECISION_EXPIRED")
        if decision.action not in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT):
            raise CanonicalTradeIntentError("STRATEGY_DECISION_NOT_OPEN")
        expected_direction = (
            "long" if decision.action is StrategyAction.OPEN_LONG else "short"
        )
        if decision.direction != expected_direction:
            raise CanonicalTradeIntentError("STRATEGY_DECISION_DIRECTION_MISMATCH")

    def _resolve_foundation(self, decision: StrategyDecision) -> Any:
        try:
            foundation = self.foundation_provenance_resolver.resolve(decision)
        except Exception as exc:  # noqa: BLE001 - all graph failures reject
            raise CanonicalTradeIntentError("FOUNDATION_PROVENANCE_UNRESOLVABLE") from exc
        if foundation is None or getattr(foundation, "ok", True) is False:
            raise CanonicalTradeIntentError("FOUNDATION_PROVENANCE_INVALID")
        return foundation

    def _resolve_definition(self, decision: StrategyDecision) -> Any:
        try:
            definition = self.strategy_definition_registry.resolve_identity_version(
                decision.strategy_identity,
                decision.strategy_version,
            )
            # Resolve the derived immutable reference as well; this enforces
            # the registry's exact-one ref semantics instead of accepting a
            # merely matching identity/version projection.
            return self.strategy_definition_registry.resolve(
                definition.strategy_version_ref
            )
        except Exception as exc:  # noqa: BLE001 - exact-one resolution required
            raise CanonicalTradeIntentError(
                "STRATEGY_DEFINITION_UNRESOLVABLE"
            ) from exc

    @staticmethod
    def _resolve_symbol(foundation: Any, definition: Any) -> str:
        candidate = getattr(foundation, "candidate", None)
        candidate_symbol = str(getattr(candidate, "symbol", "") or "")
        parameters = getattr(definition, "parameters", {}) or {}
        definition_symbol = str(parameters.get("symbol") or "")
        if candidate_symbol and definition_symbol and candidate_symbol != definition_symbol:
            raise CanonicalTradeIntentError("STRATEGY_SYMBOL_SCOPE_MISMATCH")
        symbol = candidate_symbol or definition_symbol
        if not symbol:
            raise CanonicalTradeIntentError("STRATEGY_SYMBOL_SCOPE_MISSING")
        return symbol

    @staticmethod
    def _validate_foundation(
        decision: StrategyDecision,
        foundation: Any,
        definition: Any,
    ) -> None:
        authority = getattr(foundation, "authority", None)
        candidate = getattr(foundation, "candidate", None)
        certification = getattr(foundation, "certification_decision", None)
        binding = getattr(foundation, "binding", None)
        qualification = getattr(foundation, "qualification_result", None)
        evidence = getattr(foundation, "evidence_identity", None)
        research_run = getattr(foundation, "research_run", None)
        sequence = getattr(foundation, "sequence", None)
        foundation_decision = getattr(foundation, "strategy_decision", None)
        candidate_lifecycle = getattr(foundation, "candidate_lifecycle", None)
        if any(
            value is None
            for value in (
                authority,
                candidate,
                certification,
                binding,
                qualification,
                evidence,
                research_run,
                sequence,
                foundation_decision,
                candidate_lifecycle,
            )
        ):
            raise CanonicalTradeIntentError("FOUNDATION_PROVENANCE_INCOMPLETE")
        if (
            foundation_decision.strategy_decision_id != decision.strategy_decision_id
            or foundation_decision.strategy_decision_fingerprint
            != decision.strategy_decision_fingerprint
        ):
            raise CanonicalTradeIntentError("FOUNDATION_DECISION_MISMATCH")
        if getattr(authority, "status", None) != "ACTIVE":
            raise CanonicalTradeIntentError("AUTHORITY_NOT_ACTIVE")
        if getattr(candidate_lifecycle, "status", None) != "FORMED":
            raise CanonicalTradeIntentError("CANDIDATE_NOT_FORMED")
        checks = (
            (
                getattr(authority, "authority_id", None),
                decision.authority_id,
                "AUTHORITY_MISMATCH",
            ),
            (
                getattr(authority, "candidate_id", None),
                decision.candidate_id,
                "CANDIDATE_MISMATCH",
            ),
            (
                getattr(authority, "certification_decision_ref", None),
                decision.certification_decision_ref,
                "AUTHORITY_CERTIFICATION_MISMATCH",
            ),
            (
                getattr(authority, "certification_decision_fingerprint", None),
                decision.certification_decision_fingerprint,
                "AUTHORITY_CERTIFICATION_FINGERPRINT_MISMATCH",
            ),
            (
                getattr(candidate, "candidate_id", None),
                decision.candidate_id,
                "CANDIDATE_MISMATCH",
            ),
            (
                getattr(candidate, "strategy_identity", None),
                definition.strategy_identity,
                "CANDIDATE_STRATEGY_IDENTITY_MISMATCH",
            ),
            (
                getattr(candidate, "strategy_version", None),
                definition.strategy_version,
                "CANDIDATE_STRATEGY_VERSION_MISMATCH",
            ),
            (
                getattr(candidate_lifecycle, "candidate_id", None),
                decision.candidate_id,
                "CANDIDATE_LIFECYCLE_MISMATCH",
            ),
            (
                getattr(binding, "candidate_id", None),
                decision.candidate_id,
                "BINDING_CANDIDATE_MISMATCH",
            ),
            (
                getattr(definition, "strategy_identity", None),
                decision.strategy_identity,
                "STRATEGY_IDENTITY_MISMATCH",
            ),
            (
                getattr(definition, "strategy_version", None),
                decision.strategy_version,
                "STRATEGY_VERSION_MISMATCH",
            ),
            (
                getattr(authority, "strategy_identity", None),
                definition.strategy_identity,
                "AUTHORITY_STRATEGY_IDENTITY_MISMATCH",
            ),
            (
                getattr(authority, "strategy_version", None),
                definition.strategy_version,
                "AUTHORITY_STRATEGY_VERSION_MISMATCH",
            ),
            (
                getattr(certification, "decision_id", None),
                decision.certification_decision_ref,
                "CERTIFICATION_REF_MISMATCH",
            ),
            (
                getattr(certification, "decision_fingerprint", None),
                decision.certification_decision_fingerprint,
                "CERTIFICATION_FINGERPRINT_MISMATCH",
            ),
            (
                getattr(binding, "certification_decision_ref", None),
                decision.certification_decision_ref,
                "BINDING_CERTIFICATION_REF_MISMATCH",
            ),
            (
                getattr(binding, "certification_decision_fingerprint", None),
                decision.certification_decision_fingerprint,
                "BINDING_CERTIFICATION_FINGERPRINT_MISMATCH",
            ),
            (
                getattr(binding, "qualification_result_ref", None),
                getattr(qualification, "result_id", None),
                "BINDING_QUALIFICATION_MISMATCH",
            ),
            (
                getattr(binding, "evidence_identity_ref", None),
                getattr(evidence, "identity_id", None),
                "BINDING_EVIDENCE_MISMATCH",
            ),
            (
                getattr(binding, "strategy_identity", None),
                definition.strategy_identity,
                "BINDING_STRATEGY_IDENTITY_MISMATCH",
            ),
            (
                getattr(binding, "strategy_version", None),
                definition.strategy_version,
                "BINDING_STRATEGY_VERSION_MISMATCH",
            ),
            (
                getattr(candidate, "evidence_identity_ref", None),
                getattr(evidence, "identity_id", None),
                "CANDIDATE_EVIDENCE_MISMATCH",
            ),
            (
                getattr(candidate, "evidence_identity_fingerprint", None),
                getattr(evidence, "evidence_identity_fingerprint", None),
                "CANDIDATE_EVIDENCE_FINGERPRINT_MISMATCH",
            ),
            (
                getattr(research_run, "research_run_id", None),
                getattr(evidence, "research_run_id", None),
                "RESEARCH_RUN_MISMATCH",
            ),
            (
                getattr(sequence, "research_run_id", None),
                getattr(evidence, "research_run_id", None),
                "SEQUENCE_RESEARCH_RUN_MISMATCH",
            ),
            (
                getattr(sequence, "sequence_id", None),
                getattr(evidence, "sequence_id", None),
                "SEQUENCE_ID_MISMATCH",
            ),
            (
                getattr(sequence, "sequence_fingerprint", None),
                getattr(evidence, "sequence_fingerprint", None),
                "SEQUENCE_FINGERPRINT_MISMATCH",
            ),
            (
                getattr(
                    getattr(research_run, "sequence_ref", None),
                    "sequence_id",
                    None,
                ),
                getattr(evidence, "sequence_id", None),
                "RESEARCH_RUN_SEQUENCE_MISMATCH",
            ),
            (
                getattr(
                    getattr(research_run, "sequence_ref", None),
                    "sequence_fingerprint",
                    None,
                ),
                getattr(evidence, "sequence_fingerprint", None),
                "RESEARCH_RUN_SEQUENCE_FINGERPRINT_MISMATCH",
            ),
        )
        for actual, expected, reason in checks:
            if actual != expected:
                raise CanonicalTradeIntentError(reason)
        if getattr(certification, "decision", None) != "CERTIFIED":
            raise CanonicalTradeIntentError("CERTIFICATION_NOT_CERTIFIED")
        if getattr(certification, "candidate_id", None) != decision.candidate_id:
            raise CanonicalTradeIntentError("CERTIFICATION_CANDIDATE_MISMATCH")
        if not getattr(qualification, "result_id", None):
            raise CanonicalTradeIntentError("QUALIFICATION_MISSING")
        if getattr(qualification, "qualification_status", None) != "QUALIFIED":
            raise CanonicalTradeIntentError("QUALIFICATION_NOT_QUALIFIED")
        try:
            qualification_verdict = verify_qualification_result(qualification)
        except Exception as exc:  # noqa: BLE001 - malformed graph fails closed
            raise CanonicalTradeIntentError(
                "QUALIFICATION_INTRINSIC_UNRESOLVABLE"
            ) from exc
        if not qualification_verdict.ok:
            raise CanonicalTradeIntentError(
                "QUALIFICATION_INTRINSIC_INVALID:"
                + ",".join(qualification_verdict.reasons)
            )
        if not getattr(evidence, "identity_id", None):
            raise CanonicalTradeIntentError("EVIDENCE_IDENTITY_MISSING")
        if not getattr(research_run, "research_run_id", None):
            raise CanonicalTradeIntentError("RESEARCH_PROVENANCE_MISSING")
        if getattr(sequence, "is_canonical", False) is not True:
            raise CanonicalTradeIntentError("SEQUENCE_NOT_CANONICAL")

    @staticmethod
    def _build_intent(
        decision: StrategyDecision,
        *,
        foundation: Any,
        symbol: str,
        correlation_id: str | None,
        authorization_id: str | None = None,
    ) -> TradeIntent:
        intent_type = (
            IntentType.OPEN_LONG
            if decision.action == StrategyAction.OPEN_LONG
            else IntentType.OPEN_SHORT
        )
        provenance = DecisionProvenance(
            version="2",
            strategy_decision_id=decision.strategy_decision_id,
            strategy_decision_fingerprint=decision.strategy_decision_fingerprint,
            authority_id=decision.authority_id,
            candidate_id=decision.candidate_id,
            certification_decision_ref=decision.certification_decision_ref,
            certification_decision_fingerprint=decision.certification_decision_fingerprint,
            strategy_identity=decision.strategy_identity,
            strategy_version=decision.strategy_version,
        )
        try:
            intent = TradeIntent(
                intent_id="pending-c06-identity",
                symbol=symbol,
                intent_type=intent_type,
                intent_source=IntentSource.STRATEGY_DECISION,
                correlation_id=correlation_id,
                signal_ref=decision.candidate_id,
                alpha_ref=getattr(foundation.evidence_identity, "identity_id", None),
                confidence=float(decision.confidence),
                entry=EntrySpec(
                    type="market",
                    price=None,
                    size_pct_equity=Decimal(str(decision.position_size)),
                    notional_usdt=decision.notional_usdt,
                    risk_budget_pct=decision.risk_budget_pct,
                ),
                exit=ExitSpec(
                    stop_loss_pct=decision.stop_distance_pct,
                    take_profit_pct=decision.take_profit_pct,
                ),
                valid_until=decision.expiry,
                agent_votes={},
                dissent=[],
                thesis_summary=decision.decision_reason or "strategy decision",
                leverage=decision.leverage,
                strategy_source=None,
                decision_provenance=provenance,
                authorization_id=authorization_id,
            )
        except Exception as exc:  # noqa: BLE001 - contract validation rejects
            raise CanonicalTradeIntentError("TRADE_INTENT_CONTRACT_INVALID") from exc
        return intent.model_copy(update={"intent_id": intent.computed_intent_id})


class TradeIntentProvenanceResolver:
    """Resolve a canonical TradeIntent back through the foundation graph."""

    def __init__(
        self,
        *,
        strategy_decision_store: StrategyDecisionStore,
        foundation_provenance_resolver: FoundationProvenanceResolver,
        strategy_definition_registry: StrategyDefinitionRegistry,
        authorization_store: Any | None = None,
        attempt_ledger: Any | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.strategy_decision_store = strategy_decision_store
        self.foundation_provenance_resolver = foundation_provenance_resolver
        self.strategy_definition_registry = strategy_definition_registry
        self.authorization_store = authorization_store
        self.attempt_ledger = attempt_ledger
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def resolve(self, intent: TradeIntent) -> Any:
        if not isinstance(intent, TradeIntent):
            raise CanonicalTradeIntentError("TRADE_INTENT_NON_CANONICAL")
        if intent.intent_source is not IntentSource.STRATEGY_DECISION:
            raise CanonicalTradeIntentError("TRADE_INTENT_SOURCE_NON_CANONICAL")
        provenance = intent.decision_provenance
        if provenance is None or not provenance.is_canonical_strategy_decision:
            raise CanonicalTradeIntentError("TRADE_INTENT_PROVENANCE_INCOMPLETE")
        if intent.intent_id != intent.computed_intent_id:
            raise CanonicalTradeIntentError("TRADE_INTENT_ID_TAMPERED")
        try:
            decision = self.strategy_decision_store.find_by_id(
                provenance.strategy_decision_id
            )
        except Exception as exc:  # noqa: BLE001
            raise CanonicalTradeIntentError("STRATEGY_DECISION_NOT_FOUND") from exc
        if decision.strategy_decision_id != provenance.strategy_decision_id:
            raise CanonicalTradeIntentError("STRATEGY_DECISION_ID_LOOKUP_MISMATCH")
        try:
            computed_id = fingerprint(decision.canonical_payload())
        except Exception as exc:  # noqa: BLE001
            raise CanonicalTradeIntentError("STRATEGY_DECISION_CANONICAL_INVALID") from exc
        if (
            computed_id != decision.strategy_decision_id
            or decision.strategy_decision_fingerprint != computed_id
            or provenance.strategy_decision_id != decision.strategy_decision_id
            or provenance.strategy_decision_fingerprint != computed_id
        ):
            raise CanonicalTradeIntentError("STRATEGY_DECISION_FINGERPRINT_MISMATCH")
        decision_pairs = (
            (provenance.authority_id, decision.authority_id, "AUTHORITY_MISMATCH"),
            (provenance.candidate_id, decision.candidate_id, "CANDIDATE_MISMATCH"),
            (
                provenance.certification_decision_ref,
                decision.certification_decision_ref,
                "CERTIFICATION_REF_MISMATCH",
            ),
            (
                provenance.certification_decision_fingerprint,
                decision.certification_decision_fingerprint,
                "CERTIFICATION_FINGERPRINT_MISMATCH",
            ),
            (
                provenance.strategy_identity,
                decision.strategy_identity,
                "STRATEGY_IDENTITY_MISMATCH",
            ),
            (
                provenance.strategy_version,
                decision.strategy_version,
                "STRATEGY_VERSION_MISMATCH",
            ),
        )
        for actual, expected, reason in decision_pairs:
            if actual != expected:
                raise CanonicalTradeIntentError(reason)
        try:
            foundation = self.foundation_provenance_resolver.resolve(decision)
        except Exception as exc:  # noqa: BLE001
            raise CanonicalTradeIntentError("FOUNDATION_PROVENANCE_UNRESOLVABLE") from exc
        if foundation is None or getattr(foundation, "ok", True) is False:
            raise CanonicalTradeIntentError("FOUNDATION_PROVENANCE_INVALID")
        adapter = StrategyDecisionToTradeIntentAdapter(
            strategy_decision_store=self.strategy_decision_store,
            foundation_provenance_resolver=self.foundation_provenance_resolver,
            strategy_definition_registry=self.strategy_definition_registry,
            clock=self.clock,
        )
        adapter._validate_decision(decision, now=self.clock())
        definition = adapter._resolve_definition(decision)
        try:
            adapter._validate_foundation(decision, foundation, definition)
        except CanonicalTradeIntentError:
            raise
        except Exception as exc:  # noqa: BLE001 - malformed graph fails closed
            raise CanonicalTradeIntentError(
                "FOUNDATION_PROVENANCE_MALFORMED"
            ) from exc
        canonical_symbol = adapter._resolve_symbol(foundation, definition)
        authority = getattr(foundation, "authority", None)
        candidate = getattr(foundation, "candidate", None)
        certification = getattr(foundation, "certification_decision", None)
        binding = getattr(foundation, "binding", None)
        chain_pairs = (
            (getattr(authority, "authority_id", None), provenance.authority_id),
            (getattr(authority, "candidate_id", None), provenance.candidate_id),
            (
                getattr(authority, "certification_decision_ref", None),
                provenance.certification_decision_ref,
            ),
            (
                getattr(authority, "certification_decision_fingerprint", None),
                provenance.certification_decision_fingerprint,
            ),
            (getattr(candidate, "candidate_id", None), provenance.candidate_id),
            (getattr(binding, "candidate_id", None), provenance.candidate_id),
            (
                getattr(certification, "decision_id", None),
                provenance.certification_decision_ref,
            ),
            (
                getattr(certification, "decision_fingerprint", None),
                provenance.certification_decision_fingerprint,
            ),
        )
        if any(actual != expected for actual, expected in chain_pairs):
            raise CanonicalTradeIntentError("TRADE_INTENT_PROVENANCE_MISMATCH")
        expected_intent = adapter._build_intent(
            decision,
            foundation=foundation,
            symbol=canonical_symbol,
            correlation_id=intent.correlation_id,
            authorization_id=intent.authorization_id,
        )
        if (
            expected_intent.intent_id != intent.intent_id
            or expected_intent.canonical_payload() != intent.canonical_payload()
        ):
            raise CanonicalTradeIntentError("TRADE_INTENT_CANONICAL_MISMATCH")
        self._validate_authorization_binding(intent, definition=definition)
        return foundation

    def _validate_authorization_binding(self, intent: TradeIntent, *, definition: Any) -> None:
        """T2-side binding check: the intent's authorization must be valid now."""

        authorization_id = str(getattr(intent, "authorization_id", "") or "")
        if not authorization_id:
            raise CanonicalTradeIntentError("AUTHORIZATION_ID_MISSING")
        if self.authorization_store is None:
            raise CanonicalTradeIntentError("AUTHORIZATION_STORE_MISSING")
        from sigforge.application.production_execution_authorization_verifier import (
            verify_authorization_for_intent,
        )

        verdict = verify_authorization_for_intent(
            intent,
            authorization_store=self.authorization_store,
            attempt_ledger=self.attempt_ledger,
            strategy_definition_fingerprint=getattr(definition, "record_fingerprint", None),
            now=self.clock(),
        )
        if not verdict.ok:
            raise CanonicalTradeIntentError(
                "AUTHORIZATION_INVALID:" + ",".join(verdict.reasons)
            )
