# Research Audit Protocol

> **Type:** Mandatory audit chain for every Research Unit
> **Date (UTC):** 2026-09-14
> **Status:** ADOPTED (Human Gate 2026-09-14)
> **Companion:** `docs/governance/2026-09-research-unit-admission-contract-v1.md`

Every Research Unit must pass the following audit chain in order. Any stage that
cannot be proven results in **BLOCK** — never in "proceed with a caveat".

~~~text
Identity Audit
  -> Preregistration Audit
  -> Dataset Audit
  -> Evidence Role Audit
  -> Leakage Audit
  -> Multiplicity Audit
  -> OOS Audit
  -> Claim Audit
  -> Authority Audit
  -> Candidate Audit
  -> Certification Audit
~~~

## 1. Identity Audit

| Item | Requirement |
|---|---|
| Prove | `research_unit_id` is unique, immutable and referenced by every downstream artifact |
| Evidence | `admission.json` + `lock.json` + downstream provenance fields |
| BLOCK when | identity missing, reused, or not derivable from artifacts |

## 2. Preregistration Audit

| Item | Requirement |
|---|---|
| Prove | hypothesis, scope, evaluation contract, failure condition and budget were frozen **before** evidence was produced |
| Evidence | `preregistration.md` + `spec_sha256` + `frozen_at_utc` preceded by any result artifact |
| BLOCK when | spec changed after results existed; fingerprint mismatch |

## 3. Dataset Audit

| Item | Requirement |
|---|---|
| Prove | dataset identity, window, timeframe, symbol set and fingerprint are frozen and reproducible |
| Evidence | dataset manifest + `dataset_fingerprint` |
| BLOCK when | dataset not reproducible, or window/symbols changed after LOCK |

## 4. Evidence Role Audit

| Item | Requirement |
|---|---|
| Prove | every dataset has exactly one declared role and no implicit upgrade occurred |
| Evidence | `dataset_refs[].evidence_role` |
| BLOCK when | CONTEXT / EXECUTION_COST / TCA is used as alpha evidence |

## 5. Leakage Audit

| Item | Requirement |
|---|---|
| Prove | no look-ahead, no label leakage, no survivorship or selection leakage; purge/embargo respected |
| Evidence | split definitions, purge/embargo parameters, leakage audit notes |
| BLOCK when | split or feature construction cannot be shown causal |

## 6. Multiplicity Audit

| Item | Requirement |
|---|---|
| Prove | the number of tests conducted is recorded and covered by the declared primary commitment |
| Evidence | `budget.tests_conducted`, multiplicity method, family decision rule |
| BLOCK when | multiple tests were run but no primary commitment or correction is declared |

## 7. OOS Audit

| Item | Requirement |
|---|---|
| Prove | out-of-sample evidence exists and matches the referenced claim contract |
| Evidence | OOS partitions, cycles, sample counts |
| BLOCK when | the claim contract's semantics cannot be applied unambiguously (see AMB-001) |

## 8. Claim Audit

| Item | Requirement |
|---|---|
| Prove | verdict produced by the existing claim plane, not by an ad-hoc re-implementation |
| Evidence | claim verdict artifacts + `oos_contract_ref` hash |
| BLOCK when | a second threshold set was introduced, or thresholds were relaxed |

## 9. Authority Audit

| Item | Requirement |
|---|---|
| Prove | authority decision derived from measured evidence under the 22 bps net-edge contract |
| Evidence | authority decision + measured edge provenance |
| BLOCK when | edge derived from IC/confidence/factor score rather than measured returns |

## 10. Candidate Audit

| Item | Requirement |
|---|---|
| Prove | candidate provenance traces to the Research Unit id and to qualified evidence |
| Evidence | candidate artifact + lifecycle events with `human_approved` |
| BLOCK when | candidate exists without qualification, or state was mutated to pass certification |

## 11. Certification Audit

| Item | Requirement |
|---|---|
| Prove | certification artifact passes the governance consistency check; execution stays blocked when not certified |
| Evidence | `certification_decision.json` + governance check result |
| BLOCK when | any decision-tree FAIL coexists with a CERTIFIED final state |

## 12. Audit record

Each audit produces a record containing: unit id, stage, verdict
(`PASS` / `BLOCK`), evidence pointers, operator, timestamp. Audit records are
evidence, not authority: they never replace a Human Gate.
