"""Shared helpers for certification authority consolidation tests (K-series).

These helpers produce REAL canonical CertificationDecision artifacts (via the
unique authority) and candidates whose provenance is verifiable. They are test
fixtures and must never be used as production evidence.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    SampleBinding,
    build_samples_and_partition,
    parse_execution_fill,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_certification import evaluate_certification
from sigforge.contracts.canonical_sequence import (
    CanonicalSequence,
    build_canonical_sequence,
)
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.economic_sample import (
    ECONOMIC_UNIT_VERSION_DEFAULT,
    EconomicSample,
)
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)
from sigforge.contracts.research_run import (
    ResearchRun,
    SequenceRef,
    compute_research_run_id,
)
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


def hex64(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def valid_authority_package(
    *,
    evidence_fingerprint: str | None = None,
    candidate_id: str = "cand-1",
    research_run_id: str = "run-1",
    hypothesis_id: str = "H-TEST",
    qualification_result_ref: str = "qual-ref-1",
    sample_count: int = 100,
    net_ci_low_bps: float = 25.0,
    net_edge_bps: float = 40.0,
) -> dict[str, Any]:
    """A package that satisfies the authority's frozen statistical gates."""
    return {
        "evidence_fingerprint": evidence_fingerprint or hex64("evidence"),
        "candidate_id": candidate_id,
        "research_run_id": research_run_id,
        "hypothesis_id": hypothesis_id,
        "qualification_result_ref": qualification_result_ref,
        "criteria": {
            name: "PASS"
            for name in (
                "oos",
                "robustness",
                "replication",
                "multiplicity",
                "evidence_integrity",
                "provenance_integrity",
            )
        },
        "numbers": {
            "net_ci_low_bps": net_ci_low_bps,
            "net_edge_bps": net_edge_bps,
            "sample_count": sample_count,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }


def seed_decision(
    store_root: Path | str,
    *,
    evidence_fingerprint: str | None = None,
    candidate_id: str = "cand-1",
    evidence_type_verified: str | None = DIRECTIONAL_TRADE_EDGE,
    **package_overrides: Any,
) -> tuple[CertificationDecision, DecisionStore]:
    """Evaluate + persist a canonical decision into a tmp DecisionStore.

    HG-04: the authority now requires an already-verified economic evidence
    type. This fixture models the *verified* DIRECTIONAL_TRADE_EDGE flow; pass
    ``evidence_type_verified=None`` to exercise the fail-closed default.
    """
    decision = evaluate_certification(
        valid_authority_package(
            evidence_fingerprint=evidence_fingerprint,
            candidate_id=candidate_id,
            **package_overrides,
        ),
        evidence_type_verified=evidence_type_verified,
    )
    root = Path(store_root)
    store = DecisionStore([root])
    store.write(decision, root / "certification_decision.json")
    return decision, store


def verified_candidate(
    decision: CertificationDecision,
    *,
    symbol: str = "BTC/USDT",
    evidence_fingerprint: str | None = None,
    **overrides: Any,
) -> FirstOrderCandidate:
    """A candidate whose provenance matches the seeded decision exactly."""
    base: dict[str, Any] = dict(
        symbol=symbol,
        horizon=6,
        direction="long",
        # GAP-B: default bindings match the decision's identity exactly.
        candidate_id=decision.candidate_id,
        strategy_id=decision.hypothesis_id,
        model_id="m1",
        gross_edge_bps=40.0,
        tca_bps=15.0,
        net_edge_bps=25.0,
        ci_low_bps=25.0,
        ci_high_bps=40.0,
        certified=True,
        evidence_fingerprint=(
            evidence_fingerprint
            if evidence_fingerprint is not None
            else decision.evidence_fingerprint
        ),
        certification_decision_ref=decision.decision_id,
        certification_decision_fingerprint=decision.decision_fingerprint,
        evidence_gate_passed=True,
    )
    base.update(overrides)
    return FirstOrderCandidate(**base)


def seed_registry(
    decision: CertificationDecision,
    *,
    path,
    strategy_version: str = "m1",
):
    """Seed a durable, ACTIVE production-registry record for a fixture decision.

    Ephemeral test fixture only: it must never be written into production
    persistence (tmp_path scopes the JSON store).
    """
    from datetime import datetime, timedelta, timezone

    from sigforge.application.production_strategy_registry import (
        ProductionStrategyRecord,
        ProductionStrategyRegistry,
    )

    now = datetime.now(timezone.utc)
    registry = ProductionStrategyRegistry(path)
    registry.upsert(
        ProductionStrategyRecord(
            strategy_id=decision.hypothesis_id,
            strategy_version=strategy_version,
            candidate_id=decision.candidate_id,
            certification_decision_ref=decision.decision_id,
            certification_decision_fingerprint=decision.decision_fingerprint,
            evidence_fingerprint=decision.evidence_fingerprint,
            effective_from=(now - timedelta(hours=1)).isoformat(),
            expires_at=(now + timedelta(days=365)).isoformat(),
        )
    )
    return registry


# ---------------------------------------------------------------------------
# Canonical Certification Entry substrate (P0-6 Commit 1)
# ---------------------------------------------------------------------------
#
# DEC-CERTAUTH section 10 / P0-6 Commit 1 makes the canonical economic binding a
# PRECONDITION of ``evaluate_evidence_package``. Tests exercising the
# certification authority therefore need a minimal, internally consistent HG-13
# canonical world: a registered hypothesis mapping, a ResearchRun +
# CanonicalSequence with COMPLETE economic samples, and one measured
# ``alpha_validation`` ledger row carrying the canonical identity keys.
#
# Synthetic contract fixture only (in-memory objects + artifacts confined to the
# caller's ``root``); never production evidence.

CERTAUTH_LOCK = "c" * 64
CERTAUTH_DATASET_FILE_SHA = "d" * 64
CERTAUTH_UNIT = "RG-CERTAUTH-ENTRY"
CERTAUTH_EXIT_PRICES = ("105", "106", "104", "105.5", "106.5", "104.5")
CERTAUTH_NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))

_OWN_LEDGER = object()


@dataclass(frozen=True)
class CanonicalSubstrate:
    """One consistent synthetic HG-13 world (run / sequence / ledger / mapping)."""

    run: ResearchRun
    sequence: CanonicalSequence
    ledger: EvaluationLedger
    mapping_store: HypothesisMappingStore
    trace_id: str
    horizon: int

    @property
    def complete_samples(self) -> tuple[EconomicSample, ...]:
        return tuple(
            sample for sample in self.sequence.samples if sample.state == "COMPLETE"
        )

    @property
    def sample_count(self) -> int:
        """``n`` - the canonical COMPLETE count a package must declare."""
        return len(self.complete_samples)

    @property
    def series(self) -> tuple[Decimal, ...]:
        return tuple(
            sample.net_bps
            for sample in sorted(
                self.complete_samples, key=lambda item: item.economic_sample_id
            )
            if sample.net_bps is not None
        )

    def row(
        self,
        *,
        trace_id: str | None = None,
        evidence_type: str | None = DIRECTIONAL_TRADE_EDGE,
        window_returns: list[float] | None = None,
        horizon: int | None = None,
        sample_n: int | None = None,
        timestamp: str | None = None,
        hypothesis_id: str | None = None,
        **overrides: Any,
    ) -> dict:
        """A canonical ``alpha_validation`` payload for this substrate.

        ``evidence_type=None`` omits the key entirely (the deficient-provenance
        case). ``timestamp`` defaults to now because the runtime evidence gate
        rejects stale records.
        """
        trace = self.trace_id if trace_id is None else trace_id
        payload: dict[str, Any] = {
            "hypothesis_id": (
                self.run.hypothesis_identity.production_hypothesis_id
                if hypothesis_id is None
                else hypothesis_id
            ),
            "measurement_source": "measured",
            "window_returns": (
                [float(value) / 10000.0 for value in self.series]
                if window_returns is None
                else list(window_returns)
            ),
            "window_returns_source": "certauth-entry-fixture-v1",
            "sample_n": self.sample_count if sample_n is None else sample_n,
            "horizon": str(self.horizon if horizon is None else horizon),
            "timestamp": (
                datetime.now(timezone.utc).isoformat()
                if timestamp is None
                else timestamp
            ),
            "_evidence_trace_id": trace,
            "research_run_id": self.run.research_run_id,
            "run_fingerprint": self.run.run_fingerprint,
            "sequence_id": self.sequence.sequence_id,
            "sequence_fingerprint": self.sequence.sequence_fingerprint,
            "dataset_identity_fingerprint": (
                self.run.dataset_identity.dataset_identity_fingerprint
            ),
            "hypothesis_identity_fingerprint": (
                self.run.hypothesis_identity.mapping_fingerprint
            ),
            "economic_unit_version": self.run.economic_unit_version,
        }
        if evidence_type is not None:
            payload["evidence_type"] = evidence_type
        payload.update(overrides)
        return payload

    def ledger_with(
        self, *payloads: dict, name: str = "ledger.json.db"
    ) -> EvaluationLedger:
        """A fresh ledger holding exactly the given payloads."""
        ledger = EvaluationLedger(Path(self.ledger.db_path).parent / name)
        for payload in payloads:
            ledger.append(
                trace_id=str(payload["_evidence_trace_id"]),
                symbol="SOL/USDT",
                kind="alpha_validation",
                payload=payload,
            )
        return ledger

    def canonical_inputs(self, *, evidence_ledger: Any = _OWN_LEDGER) -> dict:
        """The Certification Entry precondition inputs for this substrate.

        ``evidence_ledger=None`` omits the keyword so the authority falls back
        to its own ledger resolution.
        """
        ledger = self.ledger if evidence_ledger is _OWN_LEDGER else evidence_ledger
        inputs: dict[str, Any] = {
            "run": self.run,
            "sequence": self.sequence,
            "mapping_store": self.mapping_store,
        }
        if ledger is not None:
            inputs["evidence_ledger"] = ledger
        return inputs

    def package(
        self,
        *,
        candidate_id: str = "cand-1",
        research_unit_id: str | None = None,
        qualification_result_ref: str = "",
        window_returns_source: str = "certauth-entry-fixture-v1",
        producer_identity: str = "certauth-entry-fixture",
        sample_count: int | None = None,
        horizon: int | None = None,
        **overrides: Any,
    ) -> EvidencePackage:
        """A sealed package whose run/hypothesis/dataset/horizon/n come from the run."""
        base: dict[str, Any] = dict(
            research_run_id=self.run.research_run_id,
            hypothesis_id=self.run.hypothesis_identity.production_hypothesis_id,
            candidate_id=candidate_id,
            research_unit_id=(
                self.run.research_unit_ref
                if research_unit_id is None
                else research_unit_id
            ),
            preregistration_lock_sha256=self.run.lock_sha256,
            measurement_source="measured",
            window_returns_source=window_returns_source,
            alpha_validation_trace_ids=(self.trace_id,),
            dataset_fingerprint=(
                self.run.dataset_identity.dataset_identity_fingerprint
            ),
            evidence_gate_passed=True,
            sample_count=self.sample_count if sample_count is None else sample_count,
            net_edge_bps=40.0,
            net_ci_low_bps=25.0,
            horizon=self.horizon if horizon is None else horizon,
            qualification_result_ref=qualification_result_ref,
            producer_identity=producer_identity,
        )
        base.update(overrides)
        return EvidencePackage(**base)


def canonical_substrate(
    root: Path | str,
    *,
    unit: str = CERTAUTH_UNIT,
    lock_sha256: str = CERTAUTH_LOCK,
    dataset_file_sha256: str = CERTAUTH_DATASET_FILE_SHA,
    research_hypothesis_ref: str = "H-TEST-RESEARCH",
    production_hypothesis_id: str = "H-TEST",
    economic_unit_version: str = ECONOMIC_UNIT_VERSION_DEFAULT,
    sample_count: int = 2,
    trace_id: str = "trace-certauth-entry",
    horizon: int = 6,
    evidence_type: str = DIRECTIONAL_TRADE_EDGE,
    ledger_name: str = "sigforge_evaluation.db",
    window_returns: list[float] | None = None,
    declared_cost: bool = True,
) -> CanonicalSubstrate:
    """Build a minimal consistent HG-13 canonical world under ``root``.

    ``sample_count`` COMPLETE economic samples are produced (entry/exit fill
    pairs with declared slippage + funding), the hypothesis mapping is
    registered, and one measured ``alpha_validation`` row carrying the full
    canonical identity is written to ``root / ledger_name``.

    ``declared_cost=False`` omits the declared slippage/funding, which makes
    every lifecycle a ``FAIL`` sample: a consistent canonical world with no
    COMPLETE sample (used to exercise the binding's incomplete-sample path).
    """
    base_root = Path(root)
    fills = []
    legs = []
    declared = dict(CERTAUTH_NO_COST) if declared_cost else {}
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(sample_count):
        entry_at = (start + timedelta(hours=6 * index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        exit_at = (start + timedelta(hours=6 * index + 3)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        entry_id = f"entry-{index}"
        exit_id = f"exit-{index}"
        fills.append(
            parse_execution_fill(
                {
                    "fill_id": entry_id,
                    "symbol": "SOLUSDT",
                    "side": "buy",
                    "amount": "2",
                    "price": "100",
                    "filled_at": entry_at,
                    "fee_usdt": "0.1",
                }
            )
        )
        fills.append(
            parse_execution_fill(
                {
                    "fill_id": exit_id,
                    "symbol": "SOLUSDT",
                    "side": "sell",
                    "amount": "2",
                    "price": CERTAUTH_EXIT_PRICES[index % len(CERTAUTH_EXIT_PRICES)],
                    "filled_at": exit_at,
                    "fee_usdt": "0.1",
                }
            )
        )
        legs.append(
            FillLegSpec(
                entry_fill_ids=(entry_id,),
                exit_fill_ids=(exit_id,),
                **declared,
            )
        )

    record = HypothesisMappingRecord(
        research_unit_ref=unit,
        lock_sha256=lock_sha256,
        research_hypothesis_ref=research_hypothesis_ref,
        production_hypothesis_id=production_hypothesis_id,
        effective_version="v1",
    )
    identity = HypothesisIdentity.from_record(record)
    mapping_store = HypothesisMappingStore.from_root(base_root / "registries")
    mapping_store.register(record)

    dataset = DatasetIdentity(
        dataset_ref="certauth-entry-dataset",
        lock_sha256=lock_sha256,
        files=(
            DatasetFileEntry(
                path="data/sol/klines_1h.csv",
                sha256=dataset_file_sha256,
                bytes=10,
            ),
        ),
    )
    run_id = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=unit,
        lock_sha256=lock_sha256,
        dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=identity.mapping_fingerprint,
        economic_unit_version=economic_unit_version,
    )
    samples, proof = build_samples_and_partition(
        fills=tuple(fills),
        legs=tuple(legs),
        binding=SampleBinding(
            research_unit_ref=unit,
            lock_sha256=lock_sha256,
            dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=identity.mapping_fingerprint,
            economic_unit_version=economic_unit_version,
        ),
    )
    sequence = build_canonical_sequence(
        research_run_id=run_id, samples=samples, event_partition_proof=proof
    )
    assert not sequence.blocked, sequence.block_reasons
    run = ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=unit,
        lock_sha256=lock_sha256,
        dataset_identity=dataset,
        hypothesis_identity=identity,
        economic_unit_version=economic_unit_version,
        sequence_ref=SequenceRef(
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
        ),
    )
    ledger = EvaluationLedger(base_root / ledger_name)
    substrate = CanonicalSubstrate(
        run=run,
        sequence=sequence,
        ledger=ledger,
        mapping_store=mapping_store,
        trace_id=trace_id,
        horizon=horizon,
    )
    ledger.append(
        trace_id=trace_id,
        symbol="SOL/USDT",
        kind="alpha_validation",
        payload=substrate.row(
            evidence_type=evidence_type, window_returns=window_returns
        ),
    )
    return substrate
