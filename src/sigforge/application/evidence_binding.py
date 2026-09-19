"""DEC-CERTAUTH section 10 - canonical economic binding for EvidencePackage.

SCOPE
-----
Defines and mechanically verifies how a sealed ``EvidencePackage`` is bound to
the HG-13 canonical economic substrate (``ResearchRun`` / ``CanonicalSequence``
/ ``EconomicSample``) and to the authoritative ``alpha_validation`` evidence
rows it cites. It is the *definition* of the section-10 binding target plus a
recomputable verification layer - **not** a new identity system and **not** an
evidence producer.

WHAT ``CertificationDecision.evidence_fingerprint`` BINDS (frozen answer)
-----------------------------------------------------------------------
``CertificationDecision.evidence_fingerprint`` binds the **sealed
EvidencePackage fingerprint** (``EvidencePackage.evidence_fingerprint``,
target ``sealed_evidence_package_v1``). It is NEVER a dataset fingerprint and
NEVER a validation trace id - the three historical usages must not be
conflated. The canonical *economic* identity is bound separately by
:class:`CanonicalEconomicBinding`, whose fingerprint is a different namespace
(:data:`BINDING_FINGERPRINT_TARGET`) and is recomputable from
``(package, run, sequence, ledger)`` alone.

IDENTITY LAYERS (each layer owns exactly one job)
-------------------------------------------------
``EvidencePackage.evidence_fingerprint``
    sealed package content: which evidence claims / numbers / references the
    authority evaluated. UNCHANGED by this module.
``alpha_validation`` trace id
    which ledger row was measured. Resolved here, never trusted as a string.
``CanonicalEconomicBinding.binding_fingerprint``
    the join between the package, the cited traces and the canonical economic
    substrate (run / sequence / samples / dataset / hypothesis / execution
    model / economic unit version / declared evidence type).
``ResearchRun.research_run_id`` / ``run_fingerprint``
    content-addressed run declaration (+ sequence binding). HG-13 owns it.
``CanonicalSequence.sequence_id``
    the run's sample set, states and event-partition proof. HG-13 owns it.
``EconomicSample.economic_sample_id``
    one lifecycle under one economic interpretation. HG-13 owns it.
``DatasetIdentity`` / ``HypothesisIdentity`` / ``ExecutionModelRef``
    byte-level dataset identity, hypothesis-mapping identity and execution
    model identity. HG-13 owns them; this module only re-checks agreement.

BOUNDARIES (unchanged by this module)
-------------------------------------
* ``EvidencePackage.canonical_payload()`` / ``to_authority_package()`` /
  ``evidence_fingerprint`` semantics: untouched (folding the canonical
  economic identity INTO the package fingerprint would be a semantic change
  requiring its own Human Gate - recorded as an open item).
* 22 bps / n >= 50 / net > 0, ``QUALIFICATION_CRITERIA``, ``QualificationResult``,
  ``measurement_source`` (``measured`` / ``injected`` only), HG-04
  ``evidence_type`` semantics, ``alpha/measured_edge.py``, the Frozen Zone and
  the whole execution spine: untouched.
* no evidence is produced here: every function is read-only and returns
  ``None`` / a failing verdict when anything cannot be proven.

FAIL-CLOSED
-----------
Any missing, unverifiable, ambiguous or substituted input yields no binding (or
a failing :class:`BindingVerdict`). Traces are resolved from the bound ledger
rows, so a caller-supplied string can never manufacture a binding.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.canonical_serialization import (
    CanonicalizationError,
    canonical_decimal,
    canonical_identifier_tuple,
    fingerprint,
)
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence

BINDING_FINGERPRINT_TARGET = "evidence_package_canonical_binding_v1"

#: Frozen answer to section 10: what ``CertificationDecision.evidence_fingerprint``
#: binds. It is the sealed EvidencePackage payload - nothing else.
CERTIFICATION_DECISION_EVIDENCE_FINGERPRINT_BINDS = "sealed_evidence_package_v1"

#: Ledger rows that may back a canonical economic binding must be measured.
REQUIRED_MEASUREMENT_SOURCE = "measured"
LEDGER_KIND = "alpha_validation"

# -- reason codes ----------------------------------------------------------

REASON_PACKAGE_MISSING = "EVIDENCE_PACKAGE_MISSING"
REASON_RUN_MISSING = "RESEARCH_RUN_MISSING"
REASON_SEQUENCE_MISSING = "CANONICAL_SEQUENCE_MISSING"
REASON_RUN_SEQUENCE_BINDING = "RUN_SEQUENCE_BINDING_INVALID"
REASON_SEQUENCE_BLOCKED = "SEQUENCE_BLOCKED"
REASON_PACKAGE_RUN_IDENTITY = "PACKAGE_RUN_IDENTITY_MISMATCH"
REASON_PACKAGE_DATASET_IDENTITY = "PACKAGE_DATASET_IDENTITY_MISMATCH"
REASON_PACKAGE_HYPOTHESIS_IDENTITY = "PACKAGE_HYPOTHESIS_IDENTITY_MISMATCH"
REASON_PACKAGE_HORIZON = "PACKAGE_HORIZON_INVALID"
REASON_PACKAGE_SAMPLE_COUNT = "PACKAGE_SAMPLE_COUNT_MISMATCH"
REASON_NO_COMPLETE_SAMPLE = "NO_COMPLETE_ECONOMIC_SAMPLE"
REASON_SAMPLE_MISSING_NET_BPS = "SAMPLE_MISSING_NET_BPS"
REASON_SAMPLE_IDENTITY_MISMATCH = "SAMPLE_ECONOMIC_IDENTITY_MISMATCH"
REASON_LEDGER_MISSING = "EVIDENCE_LEDGER_MISSING"
REASON_LEDGER_UNREADABLE = "EVIDENCE_LEDGER_UNREADABLE"
REASON_TRACE_UNRESOLVED = "VALIDATION_TRACE_UNRESOLVED"
REASON_TRACE_DUPLICATE = "VALIDATION_TRACE_DUPLICATE"
REASON_TRACE_SELF_IDENTITY = "TRACE_SELF_IDENTITY_MISMATCH"
REASON_TRACE_MEASUREMENT_SOURCE = "TRACE_MEASUREMENT_SOURCE_NOT_MEASURED"
REASON_TRACE_IDENTITY_MISSING = "TRACE_CANONICAL_IDENTITY_MISSING"
REASON_TRACE_IDENTITY_MISMATCH = "TRACE_CANONICAL_IDENTITY_MISMATCH"
REASON_TRACE_EVIDENCE_TYPE_MISSING = "TRACE_EVIDENCE_TYPE_MISSING"
REASON_TRACE_SAMPLE_COUNT = "TRACE_SAMPLE_COUNT_MISMATCH"
REASON_TRACE_HORIZON = "TRACE_HORIZON_MISMATCH"
REASON_INHOMOGENEOUS_AGGREGATION = "INHOMOGENEOUS_TRACE_AGGREGATION"
REASON_HYPOTHESIS_MAPPING = "HYPOTHESIS_MAPPING_INVALID"
REASON_BINDING_FINGERPRINT = "BINDING_FINGERPRINT_MISMATCH"

#: Canonical economic identity a bound ``alpha_validation`` row must declare.
_TRACE_IDENTITY_KEYS = (
    "research_run_id",
    "run_fingerprint",
    "sequence_fingerprint",
    "dataset_identity_fingerprint",
    "hypothesis_identity_fingerprint",
    "economic_unit_version",
)


@dataclass(frozen=True)
class CanonicalEconomicBinding:
    """Recomputable join between an EvidencePackage and the HG-13 substrate.

    Carries no authority of its own: the verifier recomputes the whole binding
    from ``(package, run, sequence, ledger)`` and compares fingerprints, so a
    stored binding can never be trusted over the substrate it describes.
    """

    evidence_fingerprint: str
    research_run_id: str
    run_fingerprint: str
    sequence_id: str
    sequence_fingerprint: str
    dataset_identity_fingerprint: str
    hypothesis_identity_fingerprint: str
    production_hypothesis_id: str
    execution_model_ref_fingerprint: str
    economic_unit_version: str
    evidence_type: str
    horizon: int
    validation_trace_ids: tuple[str, ...]
    economic_sample_ids: tuple[str, ...]
    net_bps_series: tuple[str, ...]
    sample_n: int

    def identity_payload(self) -> dict[str, Any]:
        """Canonical (float-free) identity payload of the binding itself."""
        return {
            "fingerprint_target": BINDING_FINGERPRINT_TARGET,
            "evidence_fingerprint": self.evidence_fingerprint,
            "research_run_id": self.research_run_id,
            "run_fingerprint": self.run_fingerprint,
            "sequence_id": self.sequence_id,
            "sequence_fingerprint": self.sequence_fingerprint,
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "hypothesis_identity_fingerprint": self.hypothesis_identity_fingerprint,
            "production_hypothesis_id": self.production_hypothesis_id,
            "execution_model_ref_fingerprint": self.execution_model_ref_fingerprint,
            "economic_unit_version": self.economic_unit_version,
            "evidence_type": self.evidence_type,
            "horizon": self.horizon,
            "validation_trace_ids": list(self.validation_trace_ids),
            "economic_sample_ids": list(self.economic_sample_ids),
            "net_bps_series": list(self.net_bps_series),
            "sample_n": self.sample_n,
        }

    @property
    def binding_fingerprint(self) -> str:
        return fingerprint(self.identity_payload())


@dataclass(frozen=True)
class BindingVerdict:
    ok: bool
    reasons: tuple[str, ...] = field(default=())
    binding_fingerprint: str = ""


@dataclass(frozen=True)
class BoundEvidencePackage:
    """A sealed package plus the binding that was verified when it was formed."""

    package: EvidencePackage
    binding: CanonicalEconomicBinding


# ---------------------------------------------------------------------------
# build / verify
# ---------------------------------------------------------------------------


def build_canonical_economic_binding(
    *,
    package: EvidencePackage | None,
    run: ResearchRun | None,
    sequence: CanonicalSequence | None,
    ledger: Any | None = None,
    mapping_store: Any | None = None,
) -> CanonicalEconomicBinding | None:
    """Derive the binding, or ``None`` (fail-closed) when it cannot be proven."""
    binding, _reasons = _evaluate(
        package=package,
        run=run,
        sequence=sequence,
        ledger=ledger,
        mapping_store=mapping_store,
    )
    return binding


def verify_canonical_economic_binding(
    *,
    binding: CanonicalEconomicBinding | None,
    package: EvidencePackage | None,
    run: ResearchRun | None,
    sequence: CanonicalSequence | None,
    ledger: Any | None = None,
    mapping_store: Any | None = None,
) -> BindingVerdict:
    """Recompute the binding and compare; any difference fails closed."""
    recomputed, reasons = _evaluate(
        package=package,
        run=run,
        sequence=sequence,
        ledger=ledger,
        mapping_store=mapping_store,
    )
    if binding is None:
        return BindingVerdict(ok=False, reasons=reasons or (REASON_PACKAGE_MISSING,))
    if recomputed is None:
        return BindingVerdict(ok=False, reasons=reasons)
    if recomputed.binding_fingerprint != binding.binding_fingerprint:
        return BindingVerdict(
            ok=False,
            reasons=(REASON_BINDING_FINGERPRINT,),
            binding_fingerprint=recomputed.binding_fingerprint,
        )
    return BindingVerdict(
        ok=True, reasons=(), binding_fingerprint=recomputed.binding_fingerprint
    )


def produce_bound_evidence_package(
    *,
    evidence: AlphaEvidence | None,
    run: ResearchRun | None,
    sequence: CanonicalSequence | None,
    candidate_id: str,
    ledger: Any | None = None,
    mapping_store: Any | None = None,
    horizon: int = 0,
    research_unit_id: str = "",
    preregistration_lock_sha256: str = "",
    window_returns_source: str = "",
    qualification_result_ref: str = "",
    evaluation_contract_ref: str = "",
    claim_verdict_ref: str = "",
    producer_identity: str = "sigforge-certification-pipeline-v1",
    produced_at_utc: str = "",
    qualification_criteria_claims: dict[str, str] | None = None,
) -> BoundEvidencePackage | None:
    """Producer-side entry: assemble the package, then require the binding.

    The package is assembled by the EXISTING producer (single assembler, no
    duplicated construction logic). The run-derived identity fields
    (``research_run_id`` / ``hypothesis_id`` / ``dataset_fingerprint``) are
    taken from the ``ResearchRun`` itself, never from a caller string, so a
    package can not be built against a foreign run.

    ``None`` when the package cannot be assembled or the binding cannot be
    verified. Nothing is written and no authority is conferred.
    """
    from sigforge.application.evidence_package_producer import (
        build_evidence_package_from_alpha_evidence,
    )

    if run is None:
        return None
    package = build_evidence_package_from_alpha_evidence(
        evidence=evidence,
        research_run_id=run.research_run_id,
        candidate_id=candidate_id,
        hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
        dataset_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        horizon=int(horizon),
        research_unit_id=research_unit_id,
        preregistration_lock_sha256=preregistration_lock_sha256,
        window_returns_source=window_returns_source,
        qualification_result_ref=qualification_result_ref,
        evaluation_contract_ref=evaluation_contract_ref,
        claim_verdict_ref=claim_verdict_ref,
        producer_identity=producer_identity,
        produced_at_utc=produced_at_utc,
        qualification_criteria_claims=qualification_criteria_claims,
    )
    if package is None:
        return None
    binding = build_canonical_economic_binding(
        package=package,
        run=run,
        sequence=sequence,
        ledger=ledger,
        mapping_store=mapping_store,
    )
    if binding is None:
        return None
    return BoundEvidencePackage(package=package, binding=binding)


# ---------------------------------------------------------------------------
# internals
# ---------------------------------------------------------------------------


def _evaluate(
    *,
    package: EvidencePackage | None,
    run: ResearchRun | None,
    sequence: CanonicalSequence | None,
    ledger: Any | None,
    mapping_store: Any | None,
) -> tuple[CanonicalEconomicBinding | None, tuple[str, ...]]:
    if package is None:
        return None, (REASON_PACKAGE_MISSING,)
    if run is None:
        return None, (REASON_RUN_MISSING,)
    if sequence is None:
        return None, (REASON_SEQUENCE_MISSING,)

    from sigforge.application.research_run_store import verify_run_binding

    ok, reasons = verify_run_binding(run, sequence)
    if not ok:
        return None, (REASON_RUN_SEQUENCE_BINDING, *reasons)
    if sequence.blocked:
        return None, (REASON_SEQUENCE_BLOCKED,)

    if mapping_store is not None:
        mapping_ok, _mapping_reasons = mapping_store.validate(run.hypothesis_identity)
        if not mapping_ok:
            return None, (REASON_HYPOTHESIS_MAPPING,)

    dataset_identity = run.dataset_identity.dataset_identity_fingerprint
    hypothesis_identity = run.hypothesis_identity.mapping_fingerprint
    production_hypothesis_id = run.hypothesis_identity.production_hypothesis_id

    mismatch: list[str] = []
    if package.research_run_id != run.research_run_id:
        mismatch.append(REASON_PACKAGE_RUN_IDENTITY)
    if package.dataset_fingerprint != dataset_identity:
        mismatch.append(REASON_PACKAGE_DATASET_IDENTITY)
    if package.hypothesis_id != production_hypothesis_id:
        mismatch.append(REASON_PACKAGE_HYPOTHESIS_IDENTITY)
    if not isinstance(package.horizon, int) or package.horizon < 0:
        mismatch.append(REASON_PACKAGE_HORIZON)
    if mismatch:
        return None, tuple(mismatch)

    complete = [sample for sample in sequence.samples if sample.state == "COMPLETE"]
    if not complete:
        return None, (REASON_NO_COMPLETE_SAMPLE,)
    if any(sample.net_bps is None for sample in complete):
        return None, (REASON_SAMPLE_MISSING_NET_BPS,)
    # the package's declared n is the measured-sample count; it must be exactly
    # the canonical COMPLETE sample count of this sequence
    if _as_int(package.sample_count) != len(complete):
        return None, (REASON_PACKAGE_SAMPLE_COUNT,)
    if any(
        sample.dataset_identity_fingerprint != dataset_identity
        or sample.hypothesis_identity_fingerprint != hypothesis_identity
        or sample.economic_unit_version != run.economic_unit_version
        or sample.research_unit_ref != run.research_unit_ref
        or sample.lock_sha256 != run.lock_sha256
        for sample in complete
    ):
        return None, (REASON_SAMPLE_IDENTITY_MISMATCH,)

    try:
        sample_ids = canonical_identifier_tuple(
            [sample.economic_sample_id for sample in complete],
            field="economic_sample_ids",
        )
    except CanonicalizationError:
        return None, (REASON_SAMPLE_IDENTITY_MISMATCH,)
    try:
        trace_ids = canonical_identifier_tuple(
            list(package.alpha_validation_trace_ids), field="validation_trace_ids"
        )
    except CanonicalizationError as exc:
        if exc.reason == "DUPLICATE_IDENTIFIER_IN_ARRAY":
            return None, (REASON_TRACE_DUPLICATE,)
        return None, (REASON_TRACE_IDENTITY_MISSING,)

    rows, row_reasons = _resolve_trace_rows(ledger, trace_ids)
    if row_reasons:
        return None, row_reasons

    declared = _trace_claims(
        rows,
        expected_run_id=run.research_run_id,
        expected_run_fingerprint=run.run_fingerprint,
        expected_sequence_fingerprint=sequence.sequence_fingerprint,
        expected_dataset_identity=dataset_identity,
        expected_sample_n=len(complete),
        horizon=int(package.horizon),
    )
    if isinstance(declared, tuple):
        return None, declared

    series = tuple(
        canonical_decimal(sample.net_bps, field="net_bps")
        for sample in sorted(complete, key=lambda item: item.economic_sample_id)
    )
    binding = CanonicalEconomicBinding(
        evidence_fingerprint=package.evidence_fingerprint,
        research_run_id=run.research_run_id,
        run_fingerprint=run.run_fingerprint,
        sequence_id=sequence.sequence_id,
        sequence_fingerprint=sequence.sequence_fingerprint,
        dataset_identity_fingerprint=dataset_identity,
        hypothesis_identity_fingerprint=hypothesis_identity,
        production_hypothesis_id=production_hypothesis_id,
        execution_model_ref_fingerprint=_execution_model_fingerprint(run),
        economic_unit_version=run.economic_unit_version,
        evidence_type=declared["evidence_type"],
        horizon=int(package.horizon),
        validation_trace_ids=trace_ids,
        economic_sample_ids=sample_ids,
        net_bps_series=series,
        sample_n=len(complete),
    )
    return binding, ()


def _execution_model_fingerprint(run: ResearchRun) -> str:
    ref = run.execution_model_ref
    return ref.ref_fingerprint if ref is not None else ""


def _resolve_trace_rows(
    ledger: Any | None, wanted: tuple[str, ...]
) -> tuple[dict[str, dict], tuple[str, ...]]:
    if ledger is None:
        return {}, (REASON_LEDGER_MISSING,)
    try:
        rows = ledger.by_kind(LEDGER_KIND) or []
    except Exception:  # noqa: BLE001 - an unreadable ledger is unresolvable
        return {}, (REASON_LEDGER_UNREADABLE,)

    wanted_set = set(wanted)
    found: dict[str, list[dict]] = {}
    for row in rows:
        trace_id = str(row.get("trace_id") or "")
        if trace_id in wanted_set:
            found.setdefault(trace_id, []).append(row)

    reasons: list[str] = []
    resolved: dict[str, dict] = {}
    for trace_id in wanted:
        matches = found.get(trace_id, [])
        if not matches:
            reasons.append(f"{REASON_TRACE_UNRESOLVED}:{trace_id}")
        elif len(matches) > 1:
            reasons.append(f"{REASON_TRACE_DUPLICATE}:{trace_id}")
        else:
            resolved[trace_id] = matches[0]
    if reasons:
        return {}, tuple(reasons)
    return resolved, ()


def _trace_claims(
    rows: dict[str, dict],
    *,
    expected_run_id: str,
    expected_run_fingerprint: str,
    expected_sequence_fingerprint: str,
    expected_dataset_identity: str,
    expected_sample_n: int,
    horizon: int,
) -> dict[str, str] | tuple[str, ...]:
    """Validate every bound trace row against the binding and against each other.

    Returns the shared claims, or the reason tuple when anything fails. The
    declared ``evidence_type`` is read from the BOUND ledger rows, never from a
    caller-supplied string.
    """
    seen: list[tuple[str, ...]] = []
    evidence_types: list[str] = []
    for trace_id in sorted(rows):
        payload = rows[trace_id].get("payload") or {}
        if not isinstance(payload, dict):
            return (f"{REASON_TRACE_IDENTITY_MISSING}:{trace_id}",)

        declared_trace = payload.get("_evidence_trace_id")
        if declared_trace not in (None, "") and str(declared_trace) != trace_id:
            return (f"{REASON_TRACE_SELF_IDENTITY}:{trace_id}",)

        if str(payload.get("measurement_source") or "") != REQUIRED_MEASUREMENT_SOURCE:
            return (f"{REASON_TRACE_MEASUREMENT_SOURCE}:{trace_id}",)

        claims: list[str] = []
        for key in _TRACE_IDENTITY_KEYS:
            value = payload.get(key)
            if value is None or str(value).strip() == "":
                return (f"{REASON_TRACE_IDENTITY_MISSING}:{trace_id}:{key}",)
            claims.append(str(value))
        if claims[0] != expected_run_id:
            return (f"{REASON_TRACE_IDENTITY_MISMATCH}:{trace_id}:research_run_id",)
        if claims[1] != expected_run_fingerprint:
            return (f"{REASON_TRACE_IDENTITY_MISMATCH}:{trace_id}:run_fingerprint",)
        if claims[2] != expected_sequence_fingerprint:
            return (
                f"{REASON_TRACE_IDENTITY_MISMATCH}:{trace_id}:sequence_fingerprint",
            )
        if claims[3] != expected_dataset_identity:
            return (
                f"{REASON_TRACE_IDENTITY_MISMATCH}:{trace_id}:dataset_identity_fingerprint",
            )
        if str(payload.get("sequence_fingerprint")) != str(
            payload.get("sequence_id") or ""
        ):
            return (f"{REASON_TRACE_IDENTITY_MISMATCH}:{trace_id}:sequence_identity",)

        declared_type = str(payload.get("evidence_type") or "")
        if not declared_type.strip():
            return (f"{REASON_TRACE_EVIDENCE_TYPE_MISSING}:{trace_id}",)
        evidence_types.append(declared_type)

        if _as_int(payload.get("sample_n")) != expected_sample_n:
            return (f"{REASON_TRACE_SAMPLE_COUNT}:{trace_id}",)
        if str(payload.get("horizon")) != str(horizon):
            return (f"{REASON_TRACE_HORIZON}:{trace_id}",)

        seen.append(tuple(claims))

    if len(set(seen)) != 1 or len(set(evidence_types)) != 1:
        return (REASON_INHOMOGENEOUS_AGGREGATION,)
    return {"evidence_type": evidence_types[0]}


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None
