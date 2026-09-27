# Research Qualification and Governance Planes (B2 / B3)

> **Type:** Governance relationship contract (no runtime, no code)
> **Date (UTC):** 2026-09-14
> **Status:** ADOPTED (Human Decisions B2 and B3, 2026-09-14)
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` > this document.

## 1. Purpose

This document settles two governance relationships that the Phase B preflight
flagged as ambiguous:

~~~text
B2  how Research Qualification relates to the authoritative Claim Plane
B3  how the claim / research-qualification sample requirement relates to the
    certification plane's sample requirement (they are different planes)
~~~

It creates no threshold, changes no code, and adds no runtime enforcement.

## 2. Plane map

| Plane | Owns | Evidence |
|---|---|---|
| Claim Plane | alpha claim statistics: OOS cycle identity, `sample_n`, `sample_counts`, `min_samples=200`, `min_oos_cycles=3`, and the `ClaimVerdict` | `src/sigforge/layer7_evolution/alpha/claim_policy.py`; `alpha/claim_verdict.py`; `alpha/cycle_boundary.py` |
| Research Qualification | the higher-level qualification judgement for one Research Unit: whether the unit's evidence satisfies its frozen evaluation contract, failure condition and evidence-role rules | `docs/governance/2026-09-research-audit-protocol.md`; Research Unit Admission Contract v1 |
| Candidate Plane | formation and authority of a candidate from qualified, measured evidence | `alpha/authority.py`; `alpha/lifecycle_governance/registry.py` |
| Certification Plane | certification artifact and its consistency checks | `docs/audits/**/certification_decision.json`; `governance/checks/governance_state.py` |

## 3. B2 — Research Qualification and the authoritative Claim Plane

### 3.1 Governance relationship

~~~text
Research Unit
    -> Research Qualification
    -> validation / IC / leakage / multiplicity evidence
    -> authoritative Claim Plane
    -> ClaimVerdict
    -> Research Qualification interprets and records the claim result
    -> qualification conclusion
~~~

Stated precisely:

> Research Qualification **must reference** the authoritative Claim Plane result
> when judging whether the alpha claim satisfies the frozen statistical
> semantics, but Research Qualification is **not** an alias for `ClaimVerdict`,
> and a `ClaimVerdict` alone can never produce a Candidate or a Certification.

### 3.2 Responsibilities

| Owner | Responsibility |
|---|---|
| Claim Plane | alpha claim statistical semantics; OOS cycle identity; `sample_n` / `sample_counts`; `min_samples=200`; `min_oos_cycles=3`; produce `CLAIMED` / `NOT_CLAIMED` / `INSUFFICIENT` / `FALSIFIED` |
| Research Qualification | combine the `ClaimVerdict` with validation evidence, leakage checks, multiplicity accounting, evidence provenance, declared failure conditions, and any other existing qualification requirement; then record a qualification conclusion |

Authoritative claim path (unchanged):

~~~text
evaluate_claim
  -> resolve_cycle_boundaries
  -> partition_by_boundaries
  -> ClaimVerdict
~~~

### 3.3 Prohibited conflations

~~~text
Research Qualification may NOT:
  - invent a second set of alpha claim sample / cycle semantics
  - treat a ClaimVerdict as an automatic Candidate or Certification
  - treat Research Qualification as Certification
  - bypass Candidate / Certification governance
  - restate 200 / 3 / 35d / 1d as its own thresholds
  - treat a Tier 1 admission boundary as a hypothesis identity: only the post-LOCK
    frozen identity (lock_sha256 / identity_sha256) may be referenced by
    qualification, candidate or certification artifacts
~~~

The claim plane remains audit-only with respect to promotion: its own statement
is that a verdict "does not automatically convert ... into Alpha Validity"
(HR-C2, `src/sigforge/layer7_evolution/alpha/claim_verdict.py`).

## 4. B3 — Claim plane and Certification plane are separate

### 4.1 Claim / Research Qualification Plane

~~~text
>= 200 valid IC observations per qualifying OOS cycle
AND
>= 3 qualifying OOS cycles
~~~

This is the authoritative Claim Plane requirement (unchanged).

Canonical IC-point wording (**D-1, 2026-09-27**):
`docs/governance/KNOWN-AMBIGUITIES.md` — "Canonical IC Point Semantics".
factor IC = 1 valid panel timestamp; signal IC = 1 valid daily bucket;
`sample_n` = number of valid IC observations (= `len(ic_series)`), and
`sample_n_min = 200` is an IC-observation count, **not** a calendar-day count.

### 4.2 Certification Plane

~~~text
>= 50   (existing certification evidence-chain requirement, unchanged)
~~~

Reference: `config/governance.yaml` thresholds and the certification artifact
evidence-chain item `5_oos_sample_count_ge_50`.

### 4.3 Separation rule

~~~text
independent      : neither plane derives its requirement from the other
non-substitutive : satisfying one never satisfies the other
unchanged        : 200, 3, 50 and 35d/1d are all untouched by this decision

200/cycle x 3  !=  50 certification evidence requirement
~~~

Forbidden:

~~~text
using 50 in place of 200/cycle x 3
using 200 in place of 50
merging them into a single new threshold
inventing a combined threshold
restating the D2 planning estimate (~600 days) as a threshold of either plane
~~~

## 5. Planning constraint (D2), restated for both planes

~~~text
>= 200 qualifying daily IC points per OOS cycle AND >= 3 qualifying cycles
  => ~>= 200 qualifying calendar days per cycle
  => ~>= 600 qualifying calendar days in total when cycles do not overlap

CAUTION: "~600 days" is a PLANNING ESTIMATE only. It is not a threshold of any
plane and must never be written into the claim policy or the certification
contract.
~~~

D-1 note: "~600 days" is the arithmetic of the **signal-path** daily-bucket
reading only. Under D-1 the factor path counts 1 IC point per valid 4h panel
timestamp, so 200 x 3 = 600 IC observations correspond to ~630 distinct 4h
panel timestamps, i.e. ~105 calendar days at 6 timestamps/day. "~105 days" is a
coverage estimate under the current data shape, **not** a threshold of either
plane.

## 6. What Research Qualification must not do

~~~text
must not modify ClaimVerdict / claim_policy / cycle_boundary / validation_runner
must not modify sample_n / sample_counts
must not modify 35 / 200 / 3 / 1d
must not map ClaimVerdict to Candidate or Certification automatically
must not treat qualification as certification
must not bypass Candidate / Certification governance or their Human Gates
~~~

## 7. Non-goals

~~~text
no new plane, registry, database, CLI or runtime enforcement
no new threshold and no threshold reinterpretation
no change to production code, config, tests or the Frozen Zone
~~~
