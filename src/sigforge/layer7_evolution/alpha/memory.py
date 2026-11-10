# src/sigforge/layer7_evolution/alpha/memory.py
"""Alpha Memory Projection — M2-b Evidence Memory View (A2 v0.1).

Read-side projection over existing stores (LifecycleLedger + EvaluationLedger),
aggregating per hypothesis: lifecycle transitions, validation evidence
(IC -> Gate -> Reason), gate snapshots / pruning verdicts, and decay.

Principles (ADR-EP1 AD-5; blueprint decision 4):
- No new parallel storage: validation-evidence rows live in the existing
  EvaluationLedger (kind="alpha_validation").
- The projection is read-only; the only write is a ledger append of one
  structured validation-evidence record.
- The death-cause ledger answers "why did this hypothesis die" by source /
  regime / reason, preserving BOTH raw and normalized IC evidence.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from sigforge.layer7_evolution.alpha.canonical import canonical_ic_value
from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis, HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import HypothesisTransitionEvent, LifecycleLedger
from sigforge.layer7_evolution.alpha.pruning import (
    GateSnapshot,
    PruningConfig,
    PruningVerdict,
    evaluate_pruning,
)
from sigforge.layer7_evolution.alpha.pruning_run import load_gate_snapshots
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.alpha.spec import ValidationSpec

if TYPE_CHECKING:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

VALIDATION_KIND = "alpha_validation"


@dataclass(frozen=True)
class ValidationEvidence:
    """One structured validation record: IC summary + gate verdict + reason.

    raw (ic_mean/ic_ir) is the original evidence; normalized is the canonical
    view the Gate judged on. Direction normalization never mutates raw.
    """

    hypothesis_id: str
    ic_mean: float | None
    ic_ir: float | None
    sample_n: int
    verdict_status: str
    judgment: str | None
    ic_method: str = ""
    factor_id: str | None = None
    signal_spec: str | None = None
    normalized_ic_mean: float | None = None
    normalized_ic_ir: float | None = None
    falsifiable_ic_range: tuple[float, float] | None = None
    failed_checks: list[str] = field(default_factory=list)
    ic_series: list[float] | None = None
    timestamp: str = ""
    window_returns_source: str = ""
    declared_regime: str = ""
    measured_regime: str = ""
    measurement_source: str = ""
    # The REAL aligned forward returns (ADR-0506) used by the gate.
    # Persisted so a measured edge can be recomputed/verified later from
    # ledger evidence alone; never populated from IC or forecast accuracy.
    window_returns: list[float] | None = None
    horizon: str = ""
    # HG-04 (Human Gate, APPROVED): declared economic-evidence type of this
    # record (e.g. "DIRECTIONAL_TRADE_EDGE"). It is a *type identity*, never a
    # measurement: it does not feed the edge arithmetic. Absent/unknown values
    # stay empty so the Certification Authority fails closed.
    evidence_type: str = ""
    # OI-28: annualized Sharpe / Calmar and their basis (non-overlapping samples,
    # horizon, spacing); informational, the gate reads the per-period values.
    annualization: dict | None = None

    @classmethod
    def from_validation(
        cls,
        *,
        hypothesis: AlphaHypothesis,
        card: AlphaScorecard,
        verdict: GateVerdict,
        spec: ValidationSpec,
        timestamp: str = "",
        window_returns_source: str = "",
        measured_regime: str = "",
        measurement_source: str = "",
        window_returns: list[float] | None = None,
        horizon: str = "",
        evidence_type: str = "",
    ) -> "ValidationEvidence":
        """Build the evidence record at the validation boundary (M3 wiring will call this).

        declared_regime comes from the hypothesis contract (researcher claim);
        measured_regime is the actually-sliced regime of this validation run
        (ADR-0509 HR-2). Both are preserved; neither overwrites the other.
        """
        direction = spec.expected_direction
        return cls(
            hypothesis_id=hypothesis.hypothesis_id,
            ic_mean=card.ic_mean,
            ic_ir=card.ic_ir,
            sample_n=card.sample_n,
            verdict_status=verdict.status,
            judgment=verdict.judgment,
            ic_method=spec.source_spec.ic_method.value,
            factor_id=spec.source_spec.factor_id,
            signal_spec=spec.source_spec.signal_spec,
            normalized_ic_mean=(
                canonical_ic_value(card.ic_mean, direction) if card.ic_mean is not None else None
            ),
            normalized_ic_ir=(
                canonical_ic_value(card.ic_ir, direction) if card.ic_ir is not None else None
            ),
            falsifiable_ic_range=tuple(spec.falsifiable_ic_range),
            failed_checks=list(verdict.failed_checks),
            ic_series=list(card.ic_series) if card.ic_series else None,
            timestamp=timestamp or datetime.now(timezone.utc).isoformat(),
            window_returns_source=window_returns_source,
            declared_regime=hypothesis.effective_regime,
            measured_regime=measured_regime,
            measurement_source=measurement_source,
            window_returns=list(window_returns) if window_returns else None,
            horizon=horizon,
            evidence_type=evidence_type,
            annualization=dict(card.annualization) if getattr(card, "annualization", None) else None,
        )

    def to_dict(self) -> dict:
        return {
            "hypothesis_id": self.hypothesis_id,
            "ic_mean": self.ic_mean,
            "ic_ir": self.ic_ir,
            "sample_n": self.sample_n,
            "verdict_status": self.verdict_status,
            "judgment": self.judgment,
            "ic_method": self.ic_method,
            "factor_id": self.factor_id,
            "signal_spec": self.signal_spec,
            "normalized_ic_mean": self.normalized_ic_mean,
            "normalized_ic_ir": self.normalized_ic_ir,
            "falsifiable_ic_range": (
                list(self.falsifiable_ic_range) if self.falsifiable_ic_range else None
            ),
            "failed_checks": list(self.failed_checks),
            "ic_series": list(self.ic_series) if self.ic_series else None,
            "timestamp": self.timestamp,
            "window_returns_source": self.window_returns_source,
            "declared_regime": self.declared_regime,
            "measured_regime": self.measured_regime,
            "measurement_source": self.measurement_source,
            "window_returns": list(self.window_returns) if self.window_returns else None,
            "horizon": self.horizon,
            "evidence_type": self.evidence_type,
            "annualization": self.annualization,
        }


def record_validation_evidence(
    ledger: "EvaluationLedger",
    evidence: ValidationEvidence,
    *,
    trace_id: str = "",
    regime: str = "",
) -> int:
    """Append one structured validation record to the EvaluationLedger.

    This is the ONLY write in the memory module (a ledger append, per AD-5).
    Returns the ledger row id.
    """
    return ledger.append(
        trace_id=trace_id or f"alpha_validation-{evidence.hypothesis_id}",
        symbol="",
        kind=VALIDATION_KIND,
        regime=regime,
        payload=evidence.to_dict(),
    )


_VALIDATION_ROWS_SQL = (
    "SELECT payload, created_at FROM evaluation_entries WHERE kind = ? ORDER BY id ASC"
)


def load_validation_evidence(ledger: "EvaluationLedger") -> dict[str, list[ValidationEvidence]]:
    """Read kind='alpha_validation' rows, grouped by hypothesis_id, oldest first."""
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(_VALIDATION_ROWS_SQL, (VALIDATION_KIND,)).fetchall()
    return _group_validation_rows(rows)


def read_validation_evidence(db_path: str | Path) -> dict[str, list[ValidationEvidence]]:
    """``load_validation_evidence`` over an EvaluationLedger file opened read-only (``?mode=ro``).

    For read views (the API bridge) that must never create or migrate the ledger:
    a missing file or a file without ``evaluation_entries`` reads as no evidence.
    """
    path = Path(db_path)
    if not path.is_file():
        return {}
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        rows = conn.execute(_VALIDATION_ROWS_SQL, (VALIDATION_KIND,)).fetchall()
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()
    return _group_validation_rows(rows)


def _group_validation_rows(rows: list[tuple[str, str]]) -> dict[str, list[ValidationEvidence]]:
    grouped: dict[str, list[ValidationEvidence]] = {}
    for payload_json, created_at in rows:
        payload = json.loads(payload_json)
        hypothesis_id = str(payload.get("hypothesis_id", ""))
        if not hypothesis_id:
            continue
        grouped.setdefault(hypothesis_id, []).append(
            _evidence_from_payload(payload, created_at)
        )
    return grouped


def _evidence_from_payload(payload: dict, created_at: str) -> ValidationEvidence:
    rng = payload.get("falsifiable_ic_range")
    return ValidationEvidence(
        hypothesis_id=str(payload.get("hypothesis_id", "")),
        ic_mean=payload.get("ic_mean"),
        ic_ir=payload.get("ic_ir"),
        sample_n=int(payload.get("sample_n", 0)),
        verdict_status=str(payload.get("verdict_status", "")),
        judgment=payload.get("judgment"),
        ic_method=str(payload.get("ic_method", "")),
        factor_id=payload.get("factor_id"),
        signal_spec=payload.get("signal_spec"),
        normalized_ic_mean=payload.get("normalized_ic_mean"),
        normalized_ic_ir=payload.get("normalized_ic_ir"),
        falsifiable_ic_range=tuple(rng) if isinstance(rng, list) and len(rng) == 2 else None,
        failed_checks=list(payload.get("failed_checks", [])),
        ic_series=list(payload["ic_series"]) if payload.get("ic_series") else None,
        timestamp=str(payload.get("timestamp") or created_at),
        window_returns_source=str(payload.get("window_returns_source", "")),
        declared_regime=str(payload.get("declared_regime", "")),
        measured_regime=str(payload.get("measured_regime", "")),
        measurement_source=str(payload.get("measurement_source", "")),
        window_returns=(
            list(payload["window_returns"])
            if isinstance(payload.get("window_returns"), list)
            else None
        ),
        horizon=str(payload.get("horizon", "")),
        evidence_type=str(payload.get("evidence_type", "")),
        annualization=(
            dict(payload["annualization"]) if isinstance(payload.get("annualization"), dict) else None
        ),
    )


@dataclass(frozen=True)
class DeathCause:
    """Why a hypothesis died: terminal transition + last known IC evidence."""

    hypothesis_id: str
    source: str
    effective_regime: str
    measured_regime: str
    reason_primary: str
    evidence: str
    killed_at: str
    ic_mean: float | None
    normalized_ic_mean: float | None

    def to_dict(self) -> dict:
        return {
            "hypothesis_id": self.hypothesis_id,
            "source": self.source,
            "effective_regime": self.effective_regime,
            "measured_regime": self.measured_regime,
            "reason_primary": self.reason_primary,
            "evidence": self.evidence,
            "killed_at": self.killed_at,
            "ic_mean": self.ic_mean,
            "normalized_ic_mean": self.normalized_ic_mean,
        }


@dataclass(frozen=True)
class HypothesisMemory:
    """Aggregated evidence chain for one hypothesis (read-only projection)."""

    hypothesis: AlphaHypothesis
    current_status: str
    lifecycle: tuple[HypothesisTransitionEvent, ...]
    validation: tuple[ValidationEvidence, ...]
    gate_snapshots: tuple[GateSnapshot, ...]
    pruning: PruningVerdict | None
    decay: dict | None
    death_cause: DeathCause | None

    @property
    def hypothesis_id(self) -> str:
        return self.hypothesis.hypothesis_id

    def to_dict(self) -> dict:
        hyp = self.hypothesis
        return {
            "hypothesis_id": hyp.hypothesis_id,
            "name": hyp.name,
            "source": hyp.source,
            "expected_direction": hyp.expected_direction,
            "effective_regime": hyp.effective_regime,
            "falsifiable_ic_range": list(hyp.falsifiable_ic_range),
            "invalidation_condition": hyp.invalidation_condition,
            "current_status": self.current_status,
            "lifecycle": [
                {
                    "from": e.from_status,
                    "to": e.to_status,
                    "reason_primary": e.reason.primary,
                    "evidence": e.reason.evidence,
                    "timestamp": e.timestamp,
                }
                for e in self.lifecycle
            ],
            "validation": [v.to_dict() for v in self.validation],
            "gate_snapshots": [
                {"status": s.status, "created_at": s.created_at} for s in self.gate_snapshots
            ],
            "pruning": (
                {
                    "kill_count": self.pruning.kill_count,
                    "sample_in_window": self.pruning.sample_in_window,
                    "should_downgrade": self.pruning.should_downgrade,
                    "reason": self.pruning.reason,
                }
                if self.pruning is not None
                else None
            ),
            "decay": self.decay,
            "death_cause": self.death_cause.to_dict() if self.death_cause is not None else None,
        }


def build_hypothesis_memory(
    hypothesis: AlphaHypothesis,
    *,
    lifecycle_events: list[HypothesisTransitionEvent],
    validation: list[ValidationEvidence],
    gate_snapshots: list[GateSnapshot],
    pruning: PruningVerdict | None,
    decay: dict | None,
) -> HypothesisMemory:
    """Assemble one hypothesis evidence chain from its evidence segments."""
    death_cause: DeathCause | None = None
    if hypothesis.status == "killed" and lifecycle_events:
        terminal = lifecycle_events[-1]
        last_validation = validation[-1] if validation else None
        death_cause = DeathCause(
            hypothesis_id=hypothesis.hypothesis_id,
            source=hypothesis.source,
            effective_regime=hypothesis.effective_regime,
            measured_regime=last_validation.measured_regime if last_validation else "",
            reason_primary=terminal.reason.primary,
            evidence=terminal.reason.evidence,
            killed_at=terminal.timestamp,
            ic_mean=last_validation.ic_mean if last_validation else None,
            normalized_ic_mean=last_validation.normalized_ic_mean if last_validation else None,
        )
    return HypothesisMemory(
        hypothesis=hypothesis,
        current_status=hypothesis.status,
        lifecycle=tuple(lifecycle_events),
        validation=tuple(validation),
        gate_snapshots=tuple(gate_snapshots),
        pruning=pruning,
        decay=decay,
        death_cause=death_cause,
    )


def build_memory_view(
    registry: HypothesisRegistry,
    *,
    lifecycle_ledger: LifecycleLedger | None = None,
    evaluation_ledger: "EvaluationLedger | None" = None,
    pruning_config: PruningConfig | None = None,
    decay_provider: Callable[[AlphaHypothesis], dict | None] | None = None,
) -> list[HypothesisMemory]:
    """Assemble the evidence memory view for every registered hypothesis.

    - lifecycle events: LifecycleLedger (registry-backed by default)
    - validation evidence + gate snapshots: EvaluationLedger (optional)
    - pruning verdicts: computed from gate snapshots (pure)
    - decay: optional provider (e.g. AlphaDecayMonitor.snapshot)
    """
    ledger = lifecycle_ledger or registry.ledger
    events_by_hypothesis: dict[str, list[HypothesisTransitionEvent]] = {}
    for hypothesis in registry.all():
        events_by_hypothesis[hypothesis.hypothesis_id] = ledger.events(
            hypothesis.hypothesis_id
        )

    validation_by_hypothesis: dict[str, list[ValidationEvidence]] = {}
    snapshots_by_hypothesis: dict[str, list[GateSnapshot]] = {}
    if evaluation_ledger is not None:
        validation_by_hypothesis = load_validation_evidence(evaluation_ledger)
        snapshots_by_hypothesis = load_gate_snapshots(evaluation_ledger)

    pruning_config = pruning_config or PruningConfig()
    verdicts = evaluate_pruning(snapshots_by_hypothesis, pruning_config)
    verdicts_by_hypothesis = {v.hypothesis_id: v for v in verdicts}

    memories: list[HypothesisMemory] = []
    for hypothesis in registry.all():
        memories.append(
            build_hypothesis_memory(
                hypothesis,
                lifecycle_events=events_by_hypothesis.get(hypothesis.hypothesis_id, []),
                validation=validation_by_hypothesis.get(hypothesis.hypothesis_id, []),
                gate_snapshots=snapshots_by_hypothesis.get(hypothesis.hypothesis_id, []),
                pruning=verdicts_by_hypothesis.get(hypothesis.hypothesis_id),
                decay=decay_provider(hypothesis) if decay_provider else None,
            )
        )
    return memories


def death_ledger(memories: list[HypothesisMemory]) -> list[DeathCause]:
    """All death causes across the memory view (killed hypotheses only)."""
    return [m.death_cause for m in memories if m.death_cause is not None]


def death_ledger_by_source(memories: list[HypothesisMemory]) -> dict[str, list[DeathCause]]:
    """Group death causes by hypothesis source (e.g. funding_zscore, ob_imbalance)."""
    grouped: dict[str, list[DeathCause]] = {}
    for cause in death_ledger(memories):
        grouped.setdefault(cause.source, []).append(cause)
    return grouped


def death_ledger_by_regime(memories: list[HypothesisMemory]) -> dict[str, list[DeathCause]]:
    """Group death causes by hypothesis effective_regime."""
    grouped: dict[str, list[DeathCause]] = {}
    for cause in death_ledger(memories):
        grouped.setdefault(cause.effective_regime, []).append(cause)
    return grouped


def death_ledger_by_reason(memories: list[HypothesisMemory]) -> dict[str, list[DeathCause]]:
    """Group death causes by reason.primary (controlled vocabulary)."""
    grouped: dict[str, list[DeathCause]] = {}
    for cause in death_ledger(memories):
        grouped.setdefault(cause.reason_primary, []).append(cause)
    return grouped


def known_sources(memories: list[HypothesisMemory]) -> set[str]:
    """All sources ever registered (passed / active / killed) - the FULL set.

    NEW_SOURCE lineage validation needs the whole known pool, not just the
    killed subset (death_ledger_by_source). Pure projection, no storage.
    """
    return {m.hypothesis.source for m in memories}


def known_contexts(memories: list[HypothesisMemory]) -> set[str]:
    """Context dimensions already seen (regime values + explicit contexts).

    B1 uses single-dim contexts (effective_regime); the explicit-context read
    future-proofs V1.1 without adding contract fields today.
    """
    contexts: set[str] = set()
    for m in memories:
        contexts.add(m.hypothesis.effective_regime)
        explicit = getattr(m.hypothesis, "context", None)
        if explicit:
            contexts.add(str(explicit))
    return contexts


def cycle_start_from_memories(memories: list[HypothesisMemory]) -> str | None:
    """Derive the current cycle boundary (B3 BE-4 / B4 S1).

    The latest terminal (passed / killed) lifecycle event timestamp across all
    memories. None when there are no terminal events -> M5 single-cycle
    degradation (everything counts as the current cycle). Derived from the
    Ledger projection only; never reads run memory. Public since B4 (S1):
    shared by experiment.py (digest derivation), the B3 exit gate, and the B4
    Cycle Ledger advance boundary.
    """
    latest: str | None = None
    for memory in memories:
        if memory.current_status not in ("passed", "killed") or not memory.lifecycle:
            continue
        timestamp = memory.lifecycle[-1].timestamp
        if latest is None or timestamp > latest:
            latest = timestamp
    return latest


def cycle_digest(
    memories: list[HypothesisMemory],
    *,
    cycle_start: str | None = None,
) -> dict:
    """Structured cycle review for a human author (consumed by M5 tooling).

    cycle_start: optional ISO timestamp; when given, only hypotheses whose
    terminal lifecycle event occurred at/after it count toward passed/killed/
    backlog for the cycle (validation/decay stay unfiltered snapshot state).
    """
    passed: list[str] = []
    killed: list[DeathCause] = []
    backlog: list[str] = []
    for memory in memories:
        terminal = memory.lifecycle[-1] if memory.lifecycle else None
        if cycle_start is not None and (terminal is None or terminal.timestamp < cycle_start):
            continue
        if memory.current_status == "passed":
            passed.append(memory.hypothesis_id)
        elif memory.current_status == "killed":
            killed.append(memory.death_cause)  # type: ignore[arg-type]
        else:
            backlog.append(memory.hypothesis_id)

    death_causes = [cause for cause in killed if cause is not None]
    reasons: dict[str, list[str]] = {}
    for cause in death_causes:
        reasons.setdefault(cause.reason_primary, []).append(cause.hypothesis_id)

    return {
        "cycle_start": cycle_start,
        "total": len(memories),
        "passed": sorted(passed),
        "killed": sorted(cause.hypothesis_id for cause in death_causes),
        "backlog": sorted(backlog),
        "death_reasons": {reason: sorted(ids) for reason, ids in sorted(reasons.items())},
    }
