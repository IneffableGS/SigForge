# DEC-CERTAUTH section 10 — EvidencePackage ↔ canonical economic evidence binding

> **Type:** Implementation specification (deliverable of the open item
> `evidence_fingerprint semantic target` in DEC-CERTAUTH-2026-09-16 §10).
> **Date (UTC):** 2026-09-19
> **Status:** SPECIFICATION RECORDED + BINDING LAYER IMPLEMENTED (read-only
> layer; no threshold, authority, or contract-semantics change)
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` >
> `docs/governance/2026-09-16-certification-authority-consolidation.md` > this
> specification
> **This document closes no Human Gate decision and creates no new one.**

## 1. Definition (the §10 answer)

`CertificationDecision.evidence_fingerprint` binds the **sealed EvidencePackage
fingerprint** (`EvidencePackage.evidence_fingerprint`, fingerprint target
`sealed_evidence_package_v1`).

~~~text
CertificationDecision.evidence_fingerprint == EvidencePackage.evidence_fingerprint
CertificationDecision.evidence_fingerprint != dataset fingerprint
CertificationDecision.evidence_fingerprint != alpha_validation trace id
~~~

The canonical *economic* identity is bound by a separate, recomputable object,
`CanonicalEconomicBinding` (fingerprint target
`evidence_package_canonical_binding_v1`), whose fingerprint lives in its own
namespace and is never conflated with the three historical usages.

## 2. Identity model (one job per layer)

| Layer | Identity | Owns | Producer | Verified by |
|---|---|---|---|---|
| EvidencePackage | `evidence_fingerprint` / `package_id` | sealed package content the authority evaluates | `evidence_package_producer` | `EvidencePackage` model (unchanged) |
| Validation trace | `alpha_validation` `trace_id` | which measured ledger row is cited | sanctioned ledger writer (HG-01 boundary conversion + existing writer) | resolved from the bound ledger, never a caller string |
| Canonical economic binding | `binding_fingerprint` | the join between package, traces and substrate | `build_canonical_economic_binding` | `verify_canonical_economic_binding` (full recomputation) |
| ResearchRun | `research_run_id` / `run_fingerprint` | run declaration (+ sequence binding) | HG-13 | HG-13 `verify_run_binding` |
| CanonicalSequence | `sequence_id` / `sequence_fingerprint` | sample set, states, event-partition proof | HG-13 | HG-13 |
| EconomicSample | `economic_sample_id` | one lifecycle under one economic interpretation | HG-13 | recomputed from the sequence |
| DatasetIdentity | `dataset_identity_fingerprint` | byte-level dataset identity | HG-13 | equality with `EvidencePackage.dataset_fingerprint` |
| HypothesisIdentity | `mapping_fingerprint` | research→production hypothesis mapping | HG-13 | equality with the production hypothesis id + optional mapping-store revalidation |
| ExecutionModelRef | `ref_fingerprint` | execution model version | HG-13 | bound into the binding payload |

## 3. Canonicalization

Reuses the HG-13 substrate (`contracts/canonical_serialization.py`) without
re-inventing any second normalizer: sorted-key tight JSON, NFC text, no floats
in identity payloads, deterministic arrays via
`canonical_identifier_tuple` (sorted ascending; duplicates rejected — never a
new ordering semantic). Decimals appear as `canonical_decimal` strings.

## 4. Aggregation / homogeneity rule

An EvidencePackage may cite several validation traces. Every cited trace must:

1. resolve to exactly one bound `alpha_validation` ledger row;
2. declare `measurement_source == "measured"`;
3. declare the canonical economic identity tuple
   (`research_run_id`, `run_fingerprint`, `sequence_fingerprint` [== `sequence_id`],
   `dataset_identity_fingerprint`, `hypothesis_identity_fingerprint`,
   `economic_unit_version`);
4. declare `research_run_id`, `run_fingerprint`, `sequence_fingerprint` and
   `dataset_identity_fingerprint` equal to the substrate being bound;
5. declare `sample_n` equal to the canonical COMPLETE sample count and declare
   the bound `horizon`;
6. declare a non-empty `evidence_type`.

All traces in one package must agree with each other; otherwise the package is
`INHOMOGENEOUS_TRACE_AGGREGATION` and no binding exists. A trace that does not
correspond to the declared canonical sample set can therefore never be
aggregated into a binding.

## 5. Adversarial matrix (implemented, see `tests/test_evidence_binding.py`)

| # | Substitution / mutation | Expected |
|---|---|---|
| A | one EconomicSample replaced | FAIL (binding fingerprint changes; old binding cannot be replayed) |
| A′ | same sample ids, different measured economics | FAIL (net bps series is identity-bearing in the binding) |
| B | `research_run_id` replaced | FAIL (`PACKAGE_RUN_IDENTITY_MISMATCH`) |
| C | dataset identity replaced | FAIL (`PACKAGE_DATASET_IDENTITY_MISMATCH`) |
| D | hypothesis identity replaced | FAIL (`PACKAGE_HYPOTHESIS_IDENTITY_MISMATCH`) |
| E | execution model replaced | FAIL (run identity is content-addressed over it; binding carries `ref_fingerprint`) |
| F | trace id not corresponding to the declared canonical sample | FAIL (`VALIDATION_TRACE_UNRESOLVED` / `TRACE_CANONICAL_IDENTITY_MISMATCH`) |
| G | sequence content changed without updating the binding | FAIL (`RUN_SEQUENCE_BINDING_INVALID`) |
| H | array order changed, same set | same identity (HG-13 sorted-array rule); duplicates FAIL |
| I | declared n ≠ canonical COMPLETE count | FAIL (`PACKAGE_SAMPLE_COUNT_MISMATCH`) |
| J | injected / untyped / legacy trace row | FAIL |
| K | cross-run or inhomogeneous aggregation | FAIL |

## 6. Boundary — what this specification does NOT change

~~~text
EvidencePackage.canonical_payload()            UNCHANGED
EvidencePackage.to_authority_package() key set UNCHANGED
EvidencePackage.evidence_fingerprint semantics UNCHANGED
measurement_source (measured / injected)       UNCHANGED
HG-04 evidence_type semantics                  UNCHANGED
22 bps / n >= 50 / net > 0                     UNCHANGED
QualificationResult / QUALIFICATION_CRITERIA   UNCHANGED
Certification authority behaviour              UNCHANGED
alpha/measured_edge.py                         UNCHANGED
Frozen Zone / Safety / HITL / OMS / Truth / Ledger / Reconciliation UNCHANGED
~~~

## 7. Remaining open item (requires its own Human Gate)

~~~text
FOLDING THE CANONICAL ECONOMIC IDENTITY INTO EvidencePackage.canonical_payload()
= OPEN — REQUIRES EXPLICIT SEMANTIC HUMAN GATE

Today the canonical economic identity is proven by a separate recomputable
binding at the producer/consumer boundary. Making the package's own
evidence_fingerprint change when the canonical economic identity changes would
alter a locked fingerprint payload (DEC-CERTAUTH-2026-09-16 §12 item 13) and is
therefore NOT performed here.
~~~

## 8. Evidence references

* `src/sigforge/application/evidence_binding.py` (binding contract + verifier)
* `tests/test_evidence_binding.py` (adversarial matrix, 33 tests)
* `src/sigforge/contracts/evidence_package.py` (unchanged contract)
* `src/sigforge/contracts/canonical_serialization.py` (HG-13 substrate)
* `src/sigforge/application/research_certification.py` (`_verified_evidence_type`)
* `src/sigforge/application/hg01_evidence_boundary.py` (row producer contract)
* `docs/governance/2026-09-16-certification-authority-consolidation.md` §10, §12
