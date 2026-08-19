"""Phase B - Production Alpha Signal Pipeline: runtime resolver assembly.

Builds the Wave I ``AlphaRuntimeResolver`` from a profile data dir and an
injected production signal provider. Advisory only: ``mode="shadow"`` by
default and NEVER relaxes to live. Fail-closed: missing registry, missing
evidence, unhealthy health, decay breach or symbol mismatch reject the signal
so it never reaches the decision shadow.

Read-only: consumes H1 registry + EvaluationLedger + DecisionLedger without
writing any state.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from sigforge.layer7_evolution.alpha.authority import evaluate_alpha_authority
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS


def _validation_by_hypothesis(eval_ledger: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    try:
        rows = eval_ledger.by_kind("alpha_validation")
    except Exception:  # noqa: BLE001 - fail-closed on ledger errors
        return out
    for row in rows:
        payload = row.get("payload") or {}
        if payload.get("measurement_source") != "measured":
            continue
        hypothesis_id = payload.get("hypothesis_id")
        if hypothesis_id:
            out[hypothesis_id] = payload
    return out


def _validation_for(
    registry: Any,
    validation_by_hyp: dict[str, dict[str, Any]],
    alpha_ref: str,
) -> dict[str, Any] | None:
    try:
        records = registry.history(alpha_ref)
    except Exception:  # noqa: BLE001
        return None
    if not records:
        return None
    payload = validation_by_hyp.get(records[-1].hypothesis_id)
    if not payload:
        return None
    return {
        key: payload[key]
        for key in (
            "ic_mean",
            "ic_ir",
            "stability",
            "walk_forward_passed",
            "decay",
            "sample_n",
            "timestamp",
        )
        if payload.get(key) is not None
    }


def _runtime_for(
    eval_ledger: Any,
    dec_ledger: Any,
    alpha_ref: str,
) -> dict[str, Any] | None:
    try:
        records: list[dict] = []
        for kind in ("live_alpha", "paper_alpha"):
            records.extend(eval_ledger.by_kind(kind))
        from sigforge.layer7_evolution.alpha.attribution import (
            build_alpha_attribution,
        )
        from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver

        resolver = AlphaTraceResolver(
            events_provider=lambda cid: dec_ledger.get_chain(cid)
        )
        report = build_alpha_attribution(
            records,
            alpha_refs=None,
            alpha_ref_resolver=resolver.resolve,
        )
        attr = report.per_alpha.get(alpha_ref)
        if attr is None:
            return None
        return {
            "win_rate": attr.win_rate,
            "avg_pnl": attr.avg_pnl_pct,
            "coverage_ratio": report.coverage_ratio,
        }
    except Exception:  # noqa: BLE001 - fail-closed on attribution errors
        return None


def _make_health_provider(registry: Any, eval_ledger: Any, dec_ledger: Any) -> Callable[[str], Any]:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
        build_alpha_health,
    )

    validation_by_hyp = _validation_by_hypothesis(eval_ledger)

    def health_provider(alpha_ref: str) -> Any:
        validation = _validation_for(registry, validation_by_hyp, alpha_ref)
        runtime = _runtime_for(eval_ledger, dec_ledger, alpha_ref)
        decay = validation.get("decay") if validation else None
        return build_alpha_health(
            alpha_ref=alpha_ref,
            validation=validation,
            runtime=runtime,
            decay=decay,
        )

    return health_provider


def _make_decay_provider(registry: Any, eval_ledger: Any) -> Callable[[str], Any]:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
        assess_alpha_decay,
    )

    validation_by_hyp = _validation_by_hypothesis(eval_ledger)

    def decay_provider(alpha_ref: str) -> Any:
        validation = _validation_for(registry, validation_by_hyp, alpha_ref)
        decay = validation.get("decay") if validation else None
        return assess_alpha_decay(alpha_ref=alpha_ref, decay=decay)

    return decay_provider


def _to_gate_input(signal: Any) -> Any | None:
    """Convert a ProductionAlphaSignal to an AlphaSignalInput (edge never invented)."""
    from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput

    try:
        return AlphaSignalInput(
            alpha_ref=signal.alpha_ref,
            symbol=signal.symbol,
            horizon=int(signal.horizon),
            expected_edge_bps=signal.expected_edge_bps,
            composite_factor_score=signal.composite_score,
            regime="",
            source=getattr(signal, "source", "orderbook"),
            evidence_fingerprints=dict(signal.evidence_fingerprints or {}),
            model_id=getattr(signal, "model_id", ""),
            hypothesis_id=getattr(signal, "hypothesis_id", ""),
        )
    except Exception:  # noqa: BLE001 - malformed signals never reach the gate
        return None


def match_alpha_ref(
    *,
    symbol: str,
    alpha_signals: list | None = None,
    resolved: Any | None = None,
) -> str | None:
    """Pick the alpha_ref for a symbol from explicit signals or a resolver result.

    Returns None when nothing matches (fail-closed; intent is left untouched).
    """
    if alpha_signals:
        for signal in alpha_signals:
            if (
                getattr(signal, "symbol", "") == symbol
                and getattr(signal, "alpha_ref", "")
            ):
                return signal.alpha_ref
    if resolved is not None:
        for entry in getattr(resolved, "eligible", ()) or ():
            if (
                entry.get("alpha_ref")
                and getattr(entry.get("signal"), "symbol", "") == symbol
            ):
                return entry["alpha_ref"]
    return None


def propagate_alpha_ref(
    intent: Any,
    *,
    symbol: str,
    alpha_signals: list | None = None,
    resolved: Any | None = None,
) -> Any:
    """Additively stamp ``alpha_ref`` on a TradeIntent (default unchanged)."""
    ref = match_alpha_ref(
        symbol=symbol,
        alpha_signals=alpha_signals,
        resolved=resolved,
    )
    if ref is None:
        return intent
    return intent.model_copy(update={"alpha_ref": ref})


def _sig_value(signal: Any, name: str, default: Any = None) -> Any:
    if isinstance(signal, dict):
        return signal.get(name, default)
    return getattr(signal, name, default)


def _registry_evidence_present(registry: Any, alpha_ref: str) -> bool:
    try:
        records = registry.history(alpha_ref)
    except Exception:  # noqa: BLE001 - fail-closed
        return False
    return bool(records and records[-1].evidence_fingerprints)


def evaluate_authority_from_resolved(
    app: Any,
    resolved: Any,
    *,
    symbol: str,
    regime: str,
    integration_mode: str = "audit_only",
    human_approved: bool | None = None,
) -> Any:
    """Evaluate Alpha Authority from an already-resolved resolver output.

    Read-only: consumes the same H1 registry / H2 health / H3 decay /
    validation evidence as the runtime resolver and produces an
    ``AlphaAuthorityDecision``. ``resolved`` may be a ``ResolvedAlphaSignals``
    object or the ``state["alpha_resolved"]`` dict produced by
    ``attach_resolved_alpha``.

    ``human_approved`` is tri-state: ``True`` / ``False`` are explicit
    overrides (tests / ops); ``None`` (default) consults the persisted
    approval recorded on the H1 lifecycle registry (P0-B governance path).
    A missing / unparsable registry record fails closed to "not approved".
    """

    eligible: list[Any]
    if isinstance(resolved, dict):
        eligible = list(resolved.get("eligible") or [])
    else:
        eligible = list(getattr(resolved, "eligible", ()) or ())
    if not eligible:
        return evaluate_alpha_authority(
            integration_mode=integration_mode,
            eligible_signals=None,
        )

    entry = eligible[0]
    if isinstance(entry, dict):
        alpha_ref = entry.get("alpha_ref")
        signal = entry.get("signal")
    else:
        alpha_ref = getattr(entry, "alpha_ref", None)
        signal = getattr(entry, "signal", None)
    if signal is None:
        return evaluate_alpha_authority(
            integration_mode=integration_mode,
            eligible_signals=None,
            alpha_ref=alpha_ref,
        )

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(getattr(app, "data_dir", "data"))
    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    if not registry_db.exists():
        return evaluate_alpha_authority(
            integration_mode=integration_mode,
            eligible_signals=[signal],
            alpha_ref=alpha_ref,
            expected_edge_bps=_sig_value(signal, "expected_edge_bps"),
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
        )

    try:
        registry = AlphaLifecycleRegistry(registry_db)
        persisted_approved = _persisted_human_approval(registry, alpha_ref)
        eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
        dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
        health = _make_health_provider(registry, eval_ledger, dec_ledger)(
            alpha_ref
        )
        decay = _make_decay_provider(registry, eval_ledger)(alpha_ref)
        validation = _validation_for(
            registry,
            _validation_by_hypothesis(eval_ledger),
            alpha_ref,
        )
        decision = evaluate_alpha_authority(
            integration_mode=integration_mode,
            eligible_signals=[signal],
            alpha_ref=alpha_ref,
            expected_edge_bps=_sig_value(signal, "expected_edge_bps"),
            registry_state=registry.effective_state(alpha_ref),
            health_ok=(
                health is not None
                and getattr(health, "state", "") == "healthy"
            ),
            decay_ok=(
                decay is not None and not getattr(decay, "breach", False)
            ),
            evidence_ok=_registry_evidence_present(registry, alpha_ref),
            symbol_ok=_sig_value(signal, "symbol", "") == symbol,
            regime_ok=_sig_value(signal, "regime", "") in ("", regime),
            sample_count=validation.get("sample_n") if validation else None,
            human_approved=(
                persisted_approved
                if human_approved is None
                else human_approved
            ),
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
        )
    except Exception:  # noqa: BLE001 - corrupt/unreadable registry or ledger
        # fails closed to advisory SHADOW; approval never consulted.
        return evaluate_alpha_authority(
            integration_mode=integration_mode,
            eligible_signals=[signal],
            alpha_ref=alpha_ref,
            expected_edge_bps=_sig_value(signal, "expected_edge_bps"),
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
        )

    from dataclasses import replace

    if human_approved is not None:
        return replace(decision, approval_source="explicit_override")
    return replace(decision, approval_source="persisted_registry")


def _persisted_human_approval(registry: Any, alpha_ref: str) -> bool:
    """Read the latest persisted human-approval flag for an alpha (fail-closed)."""
    try:
        events = registry.history_events(alpha_ref)
    except Exception:
        return False
    if not events:
        return False
    return bool(events[-1].human_approved)


def build_alpha_runtime_resolver(
    app: Any,
    provider: Callable[[str, int, str], list[Any]],
    *,
    symbol: str,
    horizon: int,
    mode: str = "shadow",
) -> Callable[[str, str], Any]:
    """Return ``resolver(symbol, regime) -> ResolvedAlphaSignals``.

    The provider signature is ``provider(symbol, horizon, regime)`` and returns
    production ``ProductionAlphaSignal`` objects. The resolver runs the Wave I
    gate over registry state / health / decay / evidence / symbol. ``mode`` is
    hard-bound (default ``shadow``; never ``live`` from this factory).
    """
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
        AlphaRuntimeResolver,
        ResolvedAlphaSignals,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(getattr(app, "data_dir", "data"))
    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")

    def resolver(symbol_arg: str, regime: str) -> Any:
        if not registry_db.exists():
            return ResolvedAlphaSignals(
                symbol=symbol_arg,
                regime=regime,
                mode=mode,
                eligible=(),
                rejected=(
                    {
                        "alpha_ref": "",
                        "reasons": ["no alpha registry for profile (fail-closed)"],
                    },
                ),
            )
        signals = provider(symbol_arg, horizon, regime) or []
        signal_map: dict[str, Any] = {}
        for signal in signals:
            ref = getattr(signal, "alpha_ref", "")
            if ref:
                signal_map[ref] = signal
        if not signal_map:
            return ResolvedAlphaSignals(
                symbol=symbol_arg,
                regime=regime,
                mode=mode,
                eligible=(),
                rejected=(),
            )
        registry = AlphaLifecycleRegistry(registry_db)

        def signal_provider(alpha_ref: str) -> Any | None:
            signal = signal_map.get(alpha_ref)
            if signal is None:
                return None
            return _to_gate_input(signal)

        resolver_impl = AlphaRuntimeResolver(
            registry=registry,
            health_provider=_make_health_provider(registry, eval_ledger, dec_ledger),
            decay_provider=_make_decay_provider(registry, eval_ledger),
            signal_provider=signal_provider,
        )
        return resolver_impl.resolve(
            list(signal_map),
            symbol=symbol_arg,
            regime=regime,
            mode=mode,
        )

    return resolver
