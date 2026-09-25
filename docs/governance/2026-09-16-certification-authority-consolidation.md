# Certification Authority Consolidation — Governance Decision Record

> **Type:** Governance decision record (TYPE C/E Human Gate) — no runtime, no code, no threshold change
> **Date (UTC):** 2026-09-16
> **decision_id:** DEC-CERTAUTH-2026-09-16
> **Change Ledger:** CHG-2026-09-015
> **Status:** APPROVED — Human Gate "Certification Authority Consolidation Semantic Decision" (task-issued 2026-09-16)
> **Baseline HEAD:** `d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
> **Implementation:** NOT INCLUDED — follow-up TYPE D/E implementation tasks are required
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this record

## 1. Scope

Allowed and performed in this Gate: **this decision record + the corresponding
Change Ledger row only**. Production code, contracts, `candidate_lifecycle`,
`strategy_authority`, resolver, evidence validation, promotion, CLI, tests,
Frozen Zone, configuration values, execution / OMS / Ledger / Reconciliation
were **not modified**. No EvidencePackage / decision producer was implemented;
`certify_candidate` was not retired; `AlphaEvidence.certified` was not renamed;
no commit; no push.

## 2. Problem

The 2026-09-16 read-only audits (CERTIFICATION AUTHORITY CONSOLIDATION SPIKE and
PRE-IMPLEMENTATION DESIGN GRILL) established, with repository evidence:

* three competing certification implementations (A `evaluate_certification`,
  B `certify_candidate`, C `scripts/h_xsec_certification_decision.py`), none of
  which is wired as a runtime authority;
* dual certified semantics: `AlphaEvidence.certified` (a 22 bps CI numeric gate)
  versus `CertificationDecision` (canonical contract), with the boolean already
  consumed by the first-order authorization gate and `StrategyEngine`;
* a dangling join: runtime candidates are produced from evidence that never
  carries `certification_decision_ref` / `certification_decision_fingerprint`;
* reference validation is format-only (64-hex / `cert-` prefix) at
  `trade_service._decision_reference_valid` and
  `StrategyIntentResolver.certification_reference_valid` — no artifact-existence
  or fingerprint-match verification;
* an ordering conflict: constitution §B declares `Candidate → Certification`,
  while the committed binding chain and promotion R4/R5 require
  `CertificationDecision → CERTIFIED Candidate`;
* undefined certification lifetime semantics (append-only artifact with no
  expiry, re-certification triggers with no runtime evaluator);
* `CertificationDecision.evidence_fingerprint` has three mutually exclusive
  usages (opaque package hex, validation trace id, dataset fingerprint);
* `n >= 50` statistical semantics (observation count vs independent samples,
  CI method) are undefined.

These are semantic questions that must be fixed by Human decision before any
EvidencePackage / decision-producer implementation.

## 3. DECISION-1 — Certification Ordering

The normative mainline is:

~~~text
Research / Discovery
    -> Evidence
    -> Qualification
    -> CertificationPackage
    -> CertificationDecision
    -> FirstOrderCandidate(CERTIFIED + decision refs)
    -> Binding
    -> StrategyDecision
    -> TradeIntent
~~~

Normative statements:

~~~text
UNCERTIFIED Candidate MAY EXIST BEFORE Certification
CERTIFIED Candidate MUST NOT EXIST WITHOUT A VALID CertificationDecision
Candidate -> Certification is NOT the normative CERTIFIED promotion direction
CertificationDecision -> CERTIFIED Candidate IS the normative promotion direction
~~~

The `Candidate → Certification` wording in the Development Constitution §B is
registered as **governance drift requiring amendment in a follow-up Human
Gate**. This record deliberately does NOT edit the constitution text.

## 4. DECISION-2 — Unique Certification Authority

`application.research_certification.evaluate_certification` is designated the
**unique Certification Authority**. Its canonical output, the
`CertificationDecision` contract, is the only final decision artifact of the
certification plane.

* `strategy_candidate.certify_candidate` loses independent certification
  authority semantics; it may only be retired or become a compatibility helper
  in follow-up implementation.
* `scripts/h_xsec_certification_decision.py` is reclassified as a
  research/evidence/package producer. Its evidence-chain rechecks, discovery
  evidence, multiplicity, replication, robustness, cost semantics and
  provenance may become `EvidencePackage` inputs / criteria evidence, but its
  `final_state` is no longer a production certification authority.
* The final CERTIFIED / NOT_CERTIFIED / INVALID judgment belongs exclusively to
  `evaluate_certification -> CertificationDecision`.

## 5. DECISION-3 — AlphaEvidence.certified Semantics

`AlphaEvidence.certified` no longer represents final Certification. It is
redefined as an **evidence-level validation / evidence-gate result**. The
recommended canonical semantic name is `evidence_gate_passed`; this Gate does
NOT implement the rename.

Core invariant:

~~~text
AlphaEvidence evidence-level pass  !=  CertificationDecision CERTIFIED
~~~

`AlphaEvidence.certified` must not continue to act as an independent
certification authority. Follow-up implementation MUST eliminate the direct
authorization propagation `candidate.certified <- AlphaEvidence.certified`. A
CERTIFIED Candidate's certification status must derive from a valid
`CertificationDecision`, not from the 22 bps CI gate alone.

## 6. DECISION-4 — Certification Reference MUST BE REAL

`certification_decision_ref` and `certification_decision_fingerprint` are
provenance/security invariants. Format validity (64-hex / `cert-` prefix) is
NOT sufficient. Production runtime must finally verify, fail-closed on any
failure:

~~~text
1. the referenced CertificationDecision artifact exists
2. the artifact is a canonical CertificationDecision
3. the decision is append-only / immutable
4. decision_id / ref matches
5. decision_fingerprint matches the artifact
6. decision.evidence_fingerprint matches candidate/package provenance
7. decision == CERTIFIED
~~~

`format-valid fake ref -> CERTIFIED candidate -> StrategyDecision ->
TradeIntent` is prohibited. This is a mandatory implementation requirement.

## 7. DECISION-5 — Certification Lifetime / Current Authorization

`CertificationDecision` is an **immutable historical certification artifact**:
it records that a specific sealed research/evidence package satisfied the
certification rules at a point in time. It is append-only, immutable, never
mutated by time, and does not carry real-time eligibility.

~~~text
CertificationDecision  !=  current trading authorization
~~~

Current authorization is decided jointly by: CertificationDecision + Binding +
current evidence validity + runtime eligibility + Safety / HITL / Approval +
I1-I6 + OMS gates. Follow-up implementation must define the owner, invocation
point and frequency of re-certification-trigger evaluation. Until then: **no
silent assumption of perpetual trading authorization**; historical CERTIFIED
must never be interpreted as currently authorized to trade.

## 8. Immutable Numerical Invariants

Unchanged and confirmed:

~~~text
22 bps  (net-edge CI-low certification/evidence threshold — NOT a cost threshold)
50 samples (certification evidence-chain minimum)
200 IC points / 3 qualified OOS cycles (Claim Plane, non-substitutable)
35d legacy oos_split semantics (per AMB-001 D1)
14 bps / 17 bps / 18.1 bps (research assumption / production conservative TCA /
unit-frozen venue cost — each keeps its existing provenance and semantic role)
~~~

## 9. Frozen / Safety Invariants

Unchanged: Frozen Zone; OMS; Ledger; Reconciliation; Binance environment
isolation; live_preflight; small_live / soak_demo; HITL; Approval; I1-I6;
fail-closed; no-silent-retry; no-evidence-upgrade; evidence role taxonomy
(CONTEXT != ALPHA, TCA != ALPHA); Qualification != Certification; append-only
CertificationDecision.

## 10. OPEN Semantics (explicitly NOT decided by this Gate)

~~~text
CERTIFICATION_N50_STATISTICAL_SEMANTICS = OPEN
  n >= 50 numeric value unchanged. A future Human Decision must define:
  statistical unit; whether overlapping labels are allowed; purge / embargo;
  autocorrelation treatment; CI estimation method; bootstrap / effective
  sample size requirements. This is NOT an engineering default.

evidence_fingerprint semantic target = OPEN FOR IMPLEMENTATION SPECIFICATION
  The three current usages (dataset fingerprint; validation trace id; canonical
  package fingerprint) must not be conflated. The EvidencePackage implementation
  specification must first define what CertificationDecision.evidence_fingerprint
  binds: raw evidence / sealed EvidencePackage / research package /
  qualification + evidence composite.
~~~

## 11. Qualification Boundary

~~~text
Qualification != Certification
ClaimVerdict   != CertificationDecision
~~~

The Claim Plane (200 / 3) remains an independent, non-substitutable
qualification gate. `ClaimVerdict = CLAIMED` must never auto-convert into
`CertificationDecision = CERTIFIED`.

## 12. Implementation Consequences / Required Follow-Up

All items below are FOLLOW-UP work (TYPE D/E), not implemented by this Gate:

1. canonical sealed `EvidencePackage`; 2. package producer; 3. production caller
for `evaluate_certification`; 4. canonical decision-writer integration;
5. certified candidate decision refs; 6. artifact-existence + fingerprint
verification (DECISION-4); 7. `AlphaEvidence.certified` semantic
rename/de-authorization; 8. `certify_candidate` retirement/redirection;
9. h-xsec script reclassification; 10. `governance_state` strict canonical
decision validation; 11. constitution §B ordering correction; 12. certification
lifetime / re-certification evaluation semantics; 13. fingerprint semantics
definition; 14. n=50 statistical semantics decision; 15. cost provenance
minimum set for CertificationPackage; 16. `min_samples=10` governance
documentation gap; 17. `StrategyRegistry` vs `FirstOrderCandidate` boundary
clarification.

## 13. Evidence References

* `src/sigforge/application/research_certification.py`
* `src/sigforge/layer7_evolution/alpha/strategy_candidate.py`
* `src/sigforge/layer7_evolution/alpha/evidence_validation.py`
* `src/sigforge/application/candidate_lifecycle.py`
* `src/sigforge/application/strategy_authority.py` (uncommitted Gate-1 work)
* `src/sigforge/application/trade_service.py` (`_decision_reference_valid`)
* `src/sigforge/application/strategy_engine/strategy_intent_resolver.py`
* `src/sigforge/application/strategy_engine/engine.py`
* `src/sigforge/application/first_order_authorization.py`
* `src/sigforge/application/candidate_authorization_adapter.py`
* `src/sigforge/application/promotion/contract.py`
* `scripts/h_xsec_certification_decision.py`
* `docs/governance/2026-09-sigforge-development-constitution.md` (§B/§C)
* `docs/governance/2026-09-research-qualification-and-planes.md`
* `docs/governance/KNOWN-AMBIGUITIES.md` (AMB-001/002/003)
* `docs/governance/FORBIDDEN-SHORTCUTS.md`
* Prior session records: CERTIFICATION AUTHORITY CONSOLIDATION SPIKE;
  PRE-IMPLEMENTATION DESIGN GRILL (2026-09-16)

## 14. Human Gate Classification & Status

~~~text
classification = TYPE C/E (governance artifact + candidate/certification semantics)
status         = APPROVED
approver       = Human (task-issued authorization, 2026-09-16)
implementation = BLOCKED UNTIL SEPARATE IMPLEMENTATION TASK
~~~

## 15. Non-Goals

No production code change; no contract change; no threshold change; no Frozen
Zone change; no EvidencePackage implementation; no decision producer wiring; no
test run; no commit; no push.
