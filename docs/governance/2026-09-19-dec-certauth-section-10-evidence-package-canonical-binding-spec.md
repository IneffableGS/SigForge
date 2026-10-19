# DEC-CERTAUTH section 10 — EvidencePackage ↔ canonical economic evidence binding

> **Type:** Implementation specification (deliverable of the open item
> `evidence_fingerprint semantic target` in DEC-CERTAUTH-2026-09-16 §10).
> **Date (UTC):** 2026-09-19
> **Status:** SPECIFICATION RECORDED + BINDING LAYER IMPLEMENTED (read-only
> layer; no threshold, authority, or contract-semantics change)
> **P0-5.1 closure (2026-09-27):** HG-P0-5 = APPROVED — `CanonicalEconomicBinding`
> is hereby the **Certification Entry Precondition** (NOT a Certification
> criterion). Approved for subsequent implementation; **NOT implemented in
> P0-5.1** (see §9/§10 below).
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

---

## 9. P0-5.1 CLOSURE — HG-P0-5 Dual-Evidence Binding Contract (APPROVED)

> **Human Decision:** `HG-P0-5 = APPROVED` (2026-09-27).
> **Status:** contract CLOSED for governance; implementation DEFERRED.
> **Canonical owner:** this document (§10 spec) — no parallel binding contract exists.

### 9.1 Three-layer model (the only approved model)

~~~text
Identity  →  Lineage  →  Compatibility
~~~

Only existing canonical identities may be reused:
`HypothesisIdentity` · `ResearchRun` · `CanonicalSequence` · `EconomicSample` ·
`EvidenceIdentityV1` · `Candidate` · `EvidencePackage` ·
`CanonicalEconomicBinding` · `CertificationDecision`.

FORBIDDEN (no new parallel identity namespace): `ResearchLineageId` ·
`DualEvidenceId` · `EconomicEvidenceIdentity` · `BindingIdentity` ·
`CertificationEvidenceIdentity` · any equivalent.

### 9.2 Canonical bridge (fixed composition)

~~~text
EvidenceIdentityV1        research-side ↔ economic-sample identity bridge (already bound by form_candidate)
+ HypothesisIdentity      research_hypothesis_ref ↔ production_hypothesis_id (registered mapping only)
+ CanonicalEconomicBinding  final package/run/sequence/ledger compatibility verifier
~~~

No new bridge object is created.

### 9.3 Governance positioning (binding is a PRECONDITION, not a criterion)

~~~text
BindingVerification  → PASS →  Certification Criteria (unchanged, 6 criteria)  →  CertificationDecision

NOT:  6 criteria + binding criterion = 7 criteria
~~~

`CanonicalEconomicBinding` is a **Certification Entry Precondition**.
The Certification criteria set, their names, their values and their
comparison semantics are unchanged.

### 9.4 Canonical flow (fixed order)

~~~text
ResearchHypothesis → ResearchRun → Claim → Qualification → Candidate
    → Research Evidence + Economic Evidence
    → CanonicalEconomicBinding → BindingVerification = PASS
    → Certification Criteria → CertificationDecision
    → Production Strategy Authority → StrategyDecision
~~~

**Holding Research Evidence never implies holding Economic Evidence.** A legal
Economic Evidence set must exist AND must pass `CanonicalEconomicBinding`.
Ordering is immutable: Candidate → Binding → Certification → Authority;
"Authority first, binding later" is forbidden.

### 9.5 Compatibility contract (frozen semantics)

| # | Dimension | Required rule |
|---|---|---|
| 1 | Hypothesis | `candidate.hypothesis_ref == economic ledger row.production_hypothesis_id` AND `HypothesisIdentity.mapping_fingerprint` is recomputable from the **registered mapping**. Caller-declared hypothesis provenance is forbidden. |
| 2 | Research run | `EvidenceIdentityV1.research_run_id == ResearchRun.research_run_id` AND `verify_run_binding(run, sequence) == PASS`. |
| 3 | Strategy definition | `Candidate.strategy_identity` / `.strategy_version` must match the canonical strategy definition, AND `CanonicalStrategyDefinition.source_hypothesis_ref == Candidate.hypothesis_ref`. Strategy-definition compatibility is a **required verification**. **No new field is added in this phase** — existing canonical identity / provenance is reused. |
| 4 | Universe / dataset | Universe compatibility must be verifiable. Preferred existing carrier: `dataset_identity_fingerprint` plus the unit's existing universe preregistration / LOCK / dataset reference. **No universe identity namespace is added.** If a later implementation proves the existing identity insufficient, a separate Human Gate is required. |
| 5 | Horizon | `Candidate / Research Evidence horizon == Economic Evidence horizon` (existing `REASON_TRACE_HORIZON` / `REASON_PACKAGE_HORIZON` semantics unchanged). |
| 6 | Economic unit version | Both sides must agree on `economic_unit_version`. |
| 7 | Provenance | Certification evidence keeps `measurement_source == "measured"`; the economic side keeps HG-01 / §10 provenance rules. Caller self-declared `DIRECTIONAL_TRADE_EDGE` remains forbidden. |

### 9.6 OOS / temporal contract

~~~text
Research claim cycles      : time-disjoint (UNCHANGED; D-1 untouched)
Research OOS vs Economic   : absolute time-disjointness NOT required,
                             BUT Economic Evidence must never participate in
                             hindsight selection of Claim / Qualification / Candidate
Economic validation timing : must occur AFTER Candidate formation
Forbidden                  : Economic Evidence → modify Research Hypothesis → Claim → Qualification → Candidate
RUAC / immutable identity semantics : UNCHANGED
~~~

### 9.7 Fail-closed contract

Every listed condition ⇒ **FAIL** (never fallback, never inference, never
caller-supplied provenance, never "looks like the same strategy"):

~~~text
hypothesis mismatch · candidate mismatch · strategy definition mismatch ·
universe mismatch · timeframe incompatibility · horizon incompatibility ·
provenance missing · economic sample incomplete · cost incomplete ·
OOS violation · caller self-declared evidence_type · identity cannot be established
~~~

### 9.8 Evidence-type boundary (UNCHANGED)

`DIRECTIONAL_TRADE_EDGE` remains an **Economic Evidence Type**. It must never be
redefined from factor IC / signal IC / claim evidence / predictive statistics,
and no implicit `IC → DIRECTIONAL_TRADE_EDGE` conversion may be introduced.
How predictive evidence reaches Certification is already decided (Option A/C):
Research Evidence → Candidate → **Independent Economic Validation** →
`DIRECTIONAL_TRADE_EDGE` → Certification.

### 9.9 ZERO-CHANGE declarations (this closure changes none of these)

~~~text
22 bps · n >= 50 · net > 0 · all existing Certification criteria  UNCHANGED
D-1 (factor IC = 1 valid panel timestamp; signal IC = 1 valid daily bucket;
     sample_n = len(ic_series); sample_n_min = 200; min_oos_cycles = 3;
     cross-cycle windows time-disjoint)                            UNCHANGED
HG-01 (Economic Evidence boundary) · HG-04 (evidence_type semantics)  UNCHANGED
Claim semantics · Qualification semantics                          UNCHANGED
EvidencePackage.canonical_payload() / to_authority_package() key set /
     evidence_fingerprint semantics                                UNCHANGED
Frozen Zone · Execution Spine · Production Strategy Authority semantics ·
     StrategyDecision semantics                                    UNCHANGED
~~~

Dual-Evidence Binding is a **lineage/compatibility gate**; it is not a
threshold modification and must never be used as an "equivalent threshold".

### 9.10 5m impact

~~~text
5m ≠ new identity       5m ≠ new binding contract       5m ≠ new lineage namespace
5m = panel cadence variation only.
~~~

If the HG-① cadence whitelist `{4h, 5m}` is approved, 4h and 5m share **the
same** Dual-Evidence Binding Contract. No 5m-specific identity / evidence
identity / candidate identity / binding namespace may be introduced. Any future
cross-cadence identity semantics requires its own Human Gate.

### 9.11 Implementation boundary

MAY (subsequent phase only — NOT this phase):

~~~text
1. Call verify_canonical_economic_binding(...) at the Certification entry
2. Define how the Certification caller supplies: package, run, sequence, ledger, mapping_store
3. Decide the binding_fingerprint persistence / propagation strategy
4. Complete the necessary runtime verifier integration
5. (later) stage 7→8 production entries: authority grant · canonical strategy decision
~~~

MUST NOT be touched by that implementation:

~~~text
DIRECTIONAL_TRADE_EDGE semantics · Certification thresholds · D-1 · HG-01 · HG-04 ·
Claim semantics · Qualification semantics · EvidencePackage.evidence_fingerprint semantics ·
Frozen Zone · Execution Spine · 5m implementation ·
Production Strategy Authority semantics · StrategyDecision semantics
~~~

### 9.12 Canonical answer (the contract's normative answer)

> 一个 Candidate 如何在不改变 Evidence Type、Claim、Qualification、Certification
> 语义的情况下，被证明其 Economic Evidence 属于同一 Research Lineage？

~~~text
1. candidate.hypothesis_ref == economic ledger row.production_hypothesis_id,
   AND the registered HypothesisIdentity.mapping_fingerprint is recomputable.
2. Both sides share: research_unit_ref · lock_sha256 · dataset_identity_fingerprint ·
   hypothesis_identity_fingerprint · economic_unit_version.
3. EvidenceIdentityV1 supplies research_run_id · sequence identity · economic_sample_ids ·
   production_hypothesis_id · economic_unit_version.
4. CanonicalEconomicBinding canonically verifies package / run / sequence / ledger / mapping.
5. Any mismatch, missing provenance or incomplete evidence fails closed.
6. Certification continues only after BindingVerification = PASS.
~~~

No new identity namespace is introduced.

## 10. P0-5.1 Status

~~~text
HG-P0-5                       = APPROVED (2026-09-27)
Contract closure              = CLOSED (this document, §9)
CanonicalEconomicBinding      = Certification Entry Precondition (not a criterion)
Implementation                = NOT STARTED (deferred to the next phase; no src change)
Certification runtime         = UNCHANGED (evaluate_evidence_package untouched)
Commit / push                 = NOT AUTHORIZED in P0-5.1
~~~
