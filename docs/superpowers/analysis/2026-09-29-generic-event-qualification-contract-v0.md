# Generic Event Qualification Contract v0 (DESIGN DRAFT — NOT APPROVED)

> Status: PROPOSAL. No code, schema, DB, or governance state changed by this text.
> Frozen inputs: P-01..P-10 (genericity, Claim/Certification parallelism, no 3×200
> copy, no 22/50/0 copy, n = independent outcomes, cost-aware, full downstream
> path, candidate agnosticism). Human policy values (HD-01..HD-08) all UNSET.

## 1. Purpose

Define the minimal generic contract by which event-based research evidence
(timestamp + direction + outcome + horizon) can reach a canonical
`QualificationResult` without passing through IC/Claim, without touching Claim,
Certification, Candidate, or Production semantics.

## 2. Scope

In scope: input binding, preconditions, sample semantics, statistical slots,
cost semantics, direction policy point, verdict reuse, result boundary, policy
fingerprint, downstream traversal. Out of scope: threshold values, direction
aggregation choice, H03 or any hypothesis content, any implementation.

## 3. Non-Goals

No new identity namespace; no H03-specific fields; no Claim rewrite; no
Certification rewrite; no production path; no threshold invention (all
`HUMAN_POLICY_VALUE_REQUIRED`).

## 4. Architecture Position

```text
IC / Factor path  → Claim / IC Qualification ─┐
                                              ├→ QualificationResult
Event / Return path → Event Qualification  ───┘         ↓
                                              form_candidate → … → Authority
```

## 5. Input Contract

Evidence refs (existing `evidence_refs` dict) + hypothesis identity +
research run identity + event subsets (timestamped, directed) + direction
declaration + horizon value + regime label refs + outcome series + cost basis
ref + PIT/OOS provenance refs + measurement statistics (n/mean/dispersion/CI).
All fields exist in current `AlphaEvidence` / `EvidenceIdentityV1` /
manifests; no new identity namespace.

## 6. Evidence Preconditions

Reuse, never reimplement: identity verification (existing verifiers),
hypothesis/run binding checks, PIT/OOS traceability, direction declaration
present, horizon consistency with contract, cost basis stated, sample
integrity (unique timestamps, finite values). Claim-plane checks (cycle
partition, panel membership) explicitly OUT.

## 7. Sample Semantics

`n = independent event outcomes` (duplicates removed; overlapping horizons
disclosed, absorbed by block-bootstrap precedent, never silently pooled
across directions). Claim 3×200 semantics forbidden here.

## 8. Statistical Semantics

Slots (values UNSET): gross edge, cost, net edge, confidence interval +
significance rule, stability rule, regime coverage. Mechanisms reusable:
`_edge_stats` shape, HG-3 block bootstrap, `rolling_ic_stability` pattern
(event analogue TBD by policy).

## 9. Cost Semantics

Mechanism (`conservative_tca` decomposition) ≠ policy (value UNSET) ≠ carrier
(current 17.0 bps Research-owned artifact, HG-C1-1; must never be presented
as realized truth). Event qual reuses mechanism + carrier pattern; value by
human.

## 10. Long / Short Semantics

`DIRECTION_AGGREGATION_POLICY_REQUIRED`. AND/OR/SEPARATE preserved unchosen;
each mode''s downstream effect documented in §15. No aggregation object created
by this text.

## 11. Verdict Semantics

Reuse QUALIFIED / NOT_QUALIFIED / INSUFFICIENT / NOT_RUN (no fifth verdict;
source proves four-state sufficiency for gate semantics).

## 12. QualificationResult Boundary

Universal fields fit as-is (unit/hypothesis/eval-contract/evidence-refs/
criteria names/producer/status/fingerprint). `claim_verdict_fingerprint`: empty
string permitted (verified optional). **Boundary gap (single, narrow):**
`claim_status` is a REQUIRED Literal with no event-compatible value
(CLAIMED/NOT_CLAIMED/INSUFFICIENT/FALSIFIED all describe claim outcomes).
Filling any value misstates; leaving empty violates the type. → HUMAN RULING
REQUIRED (allowlist reading vs type-boundary revision; no invention here).

## 13. Policy vs Population Identity

Threshold-only changes re-evaluate the same population (rules version
excluded from fingerprint, verified). Population changes (horizon/regime/
direction/cost-model/sample-rule) create new populations. Policy identity via
existing rules-version + threshold-fingerprint pattern (cf.
`threshold_fingerprint` provenance-only precedent).

## 14. Policy Fingerprint

Rules version + threshold fingerprint recorded provenance-only; verdicts
recomputed, never migrated.

## 15. Candidate Boundary

`form_candidate` reads status + unit/evidence/strategy bindings only (verified:
never reads claim fields) → consumes event-qual results with ZERO modification.
AND/OR need no change; SEPARATE needs the aggregation ruling (§10) first.

## 16. Certification Boundary

Consumes package numbers + verified qual ref; `claim_verdict_ref`
provenance-only (verified). No bypass created; 22/50/0 untouched.

## 17. Production Boundary

No path from event evidence/qual to TradeIntent/OMS/Execution exists or is
designed here. Authority remains sole gate.

## 18. Genericity Test

H03 crossover / H08 breakout / H09 reversion / volatility events: all express
as timestamp+direction+outcome+horizon+regime+cost. Zero H03 tokens above.
**PASS.**

## 19. Human Policy Values Required

HD-01 min_n / HD-02 min_net / HD-03 CI+significance / HD-04 stability /
HD-05 regime coverage / HD-06 cost_basis / HD-07 aggregation / HD-08 verdict
reuse confirmation. All UNSET.

## 20. Implementation Boundary

Future Major Module GENERIC EVENT QUALIFICATION (producer, statistics
adapter, policy evaluator, result writer, verifier, tests, docs) — separate
authorization required. Contract change during implementation → back to Human
Gate.

## 21. Open Questions

(a) §12 claim_status ruling; (b) HD-01..08 values; (c) SEPARATE-mode
aggregation object if chosen.

## 22. Human Approval Gate

Single gate: approve v0 text + rule on §12 + set HD values. No phased gates needed.
