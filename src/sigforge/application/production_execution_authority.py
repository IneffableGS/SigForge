"""C08 application-layer production execution authority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sigforge.application.production_canonical_gate import (
    ProductionCanonicalGateError,
    ProductionCanonicalTradeIntentGate,
)
from sigforge.contracts.intent import IntentType, TradeIntent

_PRODUCTION_MODES = frozenset({"live", "testnet"})
_MANDATORY_HITL_TYPES = frozenset(
    {
        IntentType.OPEN_LONG,
        IntentType.OPEN_SHORT,
        IntentType.ADD,
        IntentType.REVERSE,
    }
)


class ProductionExecutionAuthorityError(RuntimeError):
    """A normal production execution ingress failed closed."""


def _resolve_pending_intent(pipeline: Any, approval_id: str) -> TradeIntent | None:
    manager = getattr(pipeline, "approval_manager", None)
    store = getattr(manager, "store", None)
    if store is None:
        return None
    # Repository truth wins over the in-memory cache.  The cache can briefly
    # contain a rejected replacement while the immutable repository row still
    # contains the validated approval.
    repo = getattr(store, "repo", None)
    if repo is not None and hasattr(repo, "get_pending"):
        approval = repo.get_pending(approval_id)
    else:
        approval = store.get_pending(approval_id)
    intent = getattr(approval, "intent", None)
    return intent if isinstance(intent, TradeIntent) else None


def _bind_authoritative_pending_reader(pipeline: Any) -> None:
    """Make the existing approval manager read durable pending truth.

    Layer 5 remains untouched.  Its store normally prefers an in-memory cache;
    production confirmation must not observe a stale replacement between the
    authority check and ``ApprovalManager.confirm``.
    """

    manager = getattr(pipeline, "approval_manager", None)
    store = getattr(manager, "store", None)
    repo = getattr(store, "repo", None)
    if store is None or repo is None or not hasattr(repo, "get_pending"):
        return
    if getattr(store, "_c08_authoritative_pending_reader", False):
        return

    def get_pending_from_repository(approval_id: str):
        return repo.get_pending(approval_id)

    store.get_pending = get_pending_from_repository
    store._c08_authoritative_pending_reader = True


def production_auto_confirm_forbidden(
    *, mode: str, intent_type: IntentType | None
) -> bool:
    """Return whether generic application auto-confirm is forbidden."""

    return (
        (mode or "").strip().lower() in _PRODUCTION_MODES
        and intent_type in _MANDATORY_HITL_TYPES
    )


@dataclass(frozen=True)
class ProductionExecutionAuthority:
    """Single normal production ingress delegating to the existing Pipeline."""

    pipeline: Any
    mode: str
    canonical_gate: Any | None = None

    def _runtime_mode(self) -> str:
        return str(
            getattr(self.pipeline, "mode", None) or self.mode or "paper"
        ).strip().lower()

    @property
    def is_production(self) -> bool:
        return self._runtime_mode() in _PRODUCTION_MODES

    def _validate_production_intent(self, intent: TradeIntent | None) -> None:
        if not self.is_production:
            return
        if intent is None:
            raise ProductionExecutionAuthorityError(
                "C08_PENDING_INTENT_UNRESOLVABLE"
            )
        gate = self.canonical_gate
        if gate is None:
            gate = ProductionCanonicalTradeIntentGate(None)
        try:
            gate.validate(intent)
        except ProductionCanonicalGateError as exc:
            raise ProductionExecutionAuthorityError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - admission is fail-closed
            raise ProductionExecutionAuthorityError(
                "C08_CANONICAL_ADMISSION_FAILED"
            ) from exc

    def propose(self, intent: TradeIntent, *, trace_id: str | None = None):
        self._validate_production_intent(intent)
        return self.pipeline.propose(intent, trace_id=trace_id)

    def confirm_and_execute(
        self, approval_id: str, *, trace_id: str | None = None
    ):
        intent = _resolve_pending_intent(self.pipeline, approval_id)
        self._validate_production_intent(intent)
        # Re-read the authoritative pending row immediately before handing
        # control to the pipeline.  A replacement/missing row is fail-closed;
        # the repository rejects identity-changing replacements atomically.
        current = _resolve_pending_intent(self.pipeline, approval_id)
        if (
            intent is None
            or current is None
            or current.intent_id != intent.intent_id
        ):
            raise ProductionExecutionAuthorityError(
                "C08_PENDING_INTENT_IDENTITY_CHANGED"
            )
        manager = getattr(self.pipeline, "approval_manager", None)
        store = getattr(manager, "store", None)
        cache = getattr(store, "pending_approvals", None)
        if isinstance(cache, dict):
            cache.pop(approval_id, None)
        _bind_authoritative_pending_reader(self.pipeline)
        return self.pipeline.confirm_and_execute(approval_id, trace_id=trace_id)


def build_production_execution_authority(
    pipeline: Any,
    *,
    mode: str | None = None,
    canonical_gate: Any | None = None,
) -> ProductionExecutionAuthority:
    """Build the application ingress without changing Layer 5."""

    return ProductionExecutionAuthority(
        pipeline=pipeline,
        mode=mode or getattr(pipeline, "mode", "paper"),
        canonical_gate=canonical_gate,
    )


def authority_for_app(app: Any) -> ProductionExecutionAuthority:
    """Resolve the normal application authority without changing Layer 5."""

    pipeline = getattr(app, "pipeline", None)
    if pipeline is None:
        raise ProductionExecutionAuthorityError(
            "C08_EXECUTION_PIPELINE_NOT_CONFIGURED"
        )
    return build_production_execution_authority(
        pipeline,
        mode=getattr(app, "mode", None),
        canonical_gate=getattr(app, "production_canonical_gate", None),
    )
