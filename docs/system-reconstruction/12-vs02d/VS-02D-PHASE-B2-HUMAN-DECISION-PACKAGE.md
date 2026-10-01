# VS-02D Phase B.2 — Human Decision Closure Package

> **STATUS: READY_FOR_HUMAN_DECISION.**
> This document decides nothing. Every numbered item below is a question for the
> Human. Every value shown is an `OPTION` and is `NOT ADOPTED`.
> **Type:** read-only decision preparation. No source, test, contract, governance,
> ADR, CHANGE-LEDGER, config, data or artifact was modified; no commit; no push;
> no data acquisition; no qualification run.
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs:** Phase A.1 discovery · Phase A.2 decision record · Phase A.3 adoption ·
> Phase B reconciliation · Phase B.1 parameter/blocking matrix.

---

## 1. Baseline

```text
HEAD              33b8066a355838f39b5c6ec9e3dd6dd985a7df9a   branch master
tracked WIP       20 files modified, +882 / -38 (pre-existing)
staged WIP        0
untracked WIP     114 entries (includes docs/system-reconstruction/12-vs02d/)
Frozen Zone       ZERO-DIFF
governance plane  unchanged (`rg -c "VS-02D" docs/governance/CHANGE-LEDGER.md` = 0)
prior phases      A.3 HUMAN APPROVAL RECORDED · B READ_ONLY_CONTINUE · B.1 READ_ONLY_CONTINUE
```

```text
Current three-way state (must not be conflated):
  Human approval ............... YES (semantic directions only; A.3)
  Governance materialization ... NO  (no artifact under docs/governance/, no ledger row)
  Implementation authorization . NO
```

---

## 2. D-R1 — Human Decisions Required

Adopted semantic direction: **PIT Regime Robustness** (primary) + temporal sub-period as supporting
evidence; criterion object = one directional EVENT claim (LONG / SHORT independently); method =
existing PIT-safe regime primitive + existing directional edge statistic.

### R1-1 Pass condition

```text
OPTION A   net edge > 0 in every sufficiently populated partition
OPTION B   CI lower bound > 0 in every sufficiently populated partition
OPTION C   sign consistency across sufficiently populated partitions
OPTION D   N-of-M rule (the Human must state N and M)
OPTION E   another rule stated explicitly by the Human

NOT ADOPTED — none of the above, and no combination, is adopted.
FORBIDDEN as a D-R1 rule: 22 bps · 17 bps · n >= 50 · net > 0 (Certification/Candidate plane).
```

### R1-2 Minimum sample (per partition)

```text
QUESTION   per-partition minimum sample = ?

FACTS (not rules)
  n = 10  is an existing CODE DEFAULT (`_edge_stats(min_samples=10)`) recorded by governance as a
          documentation gap — NOT an adopted D-R1 rule.
  n >= 50 is a Certification-plane value — NOT inherited by D-R1.

OPTION     the Human names a number, or names a rule that derives it, or decides that no
           per-partition floor applies
NOT ADOPTED — no value is adopted by this document.
```

### R1-3 Under-populated partition handling

```text
OPTION A   NOT_RUN
OPTION B   FAIL
OPTION C   EXCLUSION_WITH_RECORD (the partition is reported but excluded from the verdict)
OPTION D   OTHER — the Human defines the behaviour exactly

NOT ADOPTED — no option is selected.
NOTE  R1-2 and R1-3 are coupled: the handling rule is only meaningful once the floor is stated.
```

```text
Blocking evidence (Phase B.1 §4/§8)
  `_edge_stats(returns_bps, cost_bps, min_samples, min_edge_bps)` requires a floor argument — the
  producer cannot compute a partition statistic without R1-2.
  The criterion status vocabulary is PASS / FAIL / NOT_RUN — R1-3 determines which one a small
  partition produces.
```

---

## 3. D-R2 — Human Decisions Required

Adopted semantic direction: **Replication Evidence = Temporal Replication + Cross-Market Replication**,
as EVIDENCE DIMENSIONS (no new identity namespace, no new binding namespace, no automatic gate).

### R2-1 Acquisition scope

```text
QUESTION   symbol · interval · time window · provider
OPTION     the Human states the scope explicitly
OPTION     NO ACQUISITION (the Human records that no replication data may be acquired yet)

NOT ADOPTED — no scope exists; historical BTCUSDT / ETHUSDT / SOLUSDT usages are research
artifacts, not approved scope. No download, no network call, no replication run occurred.
```

### R2-2 Comparison metrics

```text
QUESTION   which primary metric(s) and which replication metric(s) are compared?
OPTION     the claim's own directional edge statistic on both sides
OPTION     a distribution characteristic (e.g. dispersion) in addition
OPTION     another explicitly stated metric set
SUB-QUESTION  is the requirement "same statistic", "same distribution characteristic",
              "same edge measure", or something else?

NOT ADOPTED — the h-xsec research-only metric set is NOT inherited.
```

### R2-3 Acceptance condition

```text
OPTION A   absolute delta <= X (X stated by the Human)
OPTION B   relative deviation <= X% (X stated by the Human)
OPTION C   same sign
OPTION D   interval overlap
OPTION E   another explicitly stated condition

NOT ADOPTED — and in particular the h-xsec determinism tolerance `1e-6 bps` is NOT adopted.
```

### R2-4 Minimum sample

```text
QUESTION   Temporal replication minimum sample = ?
           Cross-market replication minimum sample = ?
OPTION     the two may be declared "same rule" — but only if the Human says so explicitly;
           Codex must not assume they are equal.
NOT ADOPTED.
```

### R2-5 Under-populated handling (per dimension)

```text
QUESTION   Temporal = ?     Cross-market = ?
OPTION     NOT_RUN · FAIL · EXCLUSION_WITH_RECORD · OTHER (per dimension)
NOT ADOPTED.
```

### R2-6 Symbol compatibility

```text
QUESTION   what makes a second market "compatible"?
CANDIDATE DISCUSSION ITEMS ONLY (each NOT ADOPTED): spot vs spot · same quote asset ·
           same venue · same market type · same liquidity class · another stated criterion
```

### R2-7 Provider rule

```text
QUESTION   is the same provider required? is the same venue required? is a provider identity
           binding required?
NOT ADOPTED — the current data source was not used to infer a rule.
```

### R2-8 One-vs-both requirement

```text
OPTION A   Temporal only
OPTION B   Cross-Market only
OPTION C   Temporal AND Cross-Market
OPTION D   Temporal OR Cross-Market

This is an EVIDENCE COMPOSITION RULE — it does not create an identity namespace.
NOT ADOPTED — neither AND nor OR may be assumed.
Blocking evidence: `QUALIFICATION_CRITERIA` holds a single `replication` slot, so the composition
rule determines what a replication PASS means at the qualification boundary.
```

```text
Earliest D-R2 blocker: R2-1. Without an authorized scope there is nothing to replicate, so
R2-2..R2-5 have no runtime meaning yet. All seven are required before a replication slice can be
implemented and verified.
```

---

## 4. D-R3A — Human Decisions Required

Adopted semantic direction: producer → independent verifier → mechanical recomputation → comparison →
`VERIFIED`; producer self-verification is FORBIDDEN.

### R3-1 Verifier ownership

```text
existing candidates (architecture evidence only — none is currently commissioned as the
multiplicity verifier):
  application/certification_provenance.py           verify_certification_provenance
  application/candidate_provenance.py               verify_candidate_provenance_binding
  application/qualification_result_verifier.py      verify_qualification_result
  application/measurement_qualification_verifier.py verify_measurement_qualification_*
  application/production_execution_authorization_verifier.py

OPTION A   an existing owner
OPTION B   an existing owner + a bounded responsibility statement
OPTION C   a new owner  ->  STOP: a new owner may constitute a new architecture / governance
                           decision and cannot be created inside this slice

NOT ADOPTED — no owner is selected or created.
```

### R3-2 Verification schema

```text
QUESTION   what is the verification artifact, and which of its fields are canonical contract
           versus artifact metadata?

CANDIDATE FIELDS (all NOT ADOPTED): verification artifact identity · input identity ·
  producer identity · recomputed result · comparison result · verifier identity · timestamp ·
  fingerprint · final outcome

If a NEW canonical identity is required  ->  STOP.
NOT ADOPTED — no schema, type, identity or fingerprint target was created.
```

### R3-3 Verification-failure representation

```text
OPTION A   verification does not reach VERIFIED; the criterion simply remains NOT_RUN
OPTION B   the failure is recorded inside the verification artifact's outcome, leaving
           MULTIPLICITY_STATUSES untouched
OPTION C   other — the Human defines it

FORBIDDEN in every option: reinterpreting `BLOCKED` as verification failure
  (`BLOCKED` already means "correction method missing", multiplication_governance.py:65-73),
  and inventing FAILED / REJECTED / NOT_VERIFIED.
NOT ADOPTED.
```

```text
Blocking evidence (Phase B.1 §6)
  legal vocabulary is exactly NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED;
  `rg 'status = "VERIFIED"' src` = 0 hits, so no path can reach VERIFIED today;
  a verifier that cannot express failure cannot be fail-closed.
```

---

## 5. D-R4 Status

```text
D-R4 = OPEN  (H03 Research Unit admission / LOCK / classification)

not resolved here, not rejected here, and NOT a prerequisite of the criterion slice.

evidence
  qualification requires only a non-empty lock hash (`qualification_result_producer.py:88-95`);
  the verifier checks non-emptiness only (`qualification_result_verifier.py:56-64`);
  H03 supplies the hash of `no_unit_lock.json`.

recorded risk (not resolved here)
  `contracts/research_run.py:3-9,99-115` — `research_run_id` hashes `lock_sha256`.
  A future H03 LOCK therefore changes the run identity, so criterion artifacts produced before
  the LOCK may have to be regenerated for the locked lineage.
```

---

## 6. Governance Materialization Status

```text
Human approval ............... YES (A.3)
Governance materialization ... OUTSTANDING
Implementation authorization . OUTSTANDING

what is missing
  an adopted governance decision under docs/governance/ recording the D-R1 / D-R2 / D-R3A
  semantic directions (and, once decided, their parameters), plus its append-only
  CHANGE-LEDGER row, plus a separate explicit implementation authorization.

ownership
  the artifact is HUMAN-OWNED. Codex prepared draft content only:
  `VS-02D-GOVERNANCE-MATERIALIZATION-DRAFT.md` in this directory, marked
  DRAFT / NOT ADOPTED / NOT GOVERNANCE.
  Codex did NOT create anything under docs/governance/ and did NOT write a ledger row.
```

---

## 7. Producer-Only Decoupling Boundary

```text
PERMITTED IN PRINCIPLE (still requiring R1-2 and R1-3, and not authorized here)
  a bounded producer-only slice for D-R1 that consumes only existing canonical artifacts of the
  current run — `dataset/bars.jsonl`, `submission.json:point_timestamps`,
  `measurement.json:signed_returns_bps` — together with the existing PIT label primitive
  (`label_regime_from_bars`) and `_edge_stats`.
  It produces an artifact that is NOT registered as a criterion artifact, so the criterion stays
  NOT_RUN and no PASS is manufactured.

NOT PERMITTED BEFORE THE HUMAN DECIDES
  D-R2 producer work of any kind (no authorized acquisition scope exists),
  D-R3A verifier work (no owner, schema or failure representation),
  and any wiring of a new artifact into `criterion_artifacts`.
```

---

## 8. Qualification Wiring Protection

```text
producer -> artifact                         may be developed when the semantics allow it
artifact -> criterion_artifacts -> PASS      requires ALL THREE:
                                               (1) Human-approved pass semantics
                                               (2) governance materialization
                                               (3) implementation authorization

REASON (Phase B.1 §4.1, code evidence)
  `build_qualification_result` maps `robustness` / `replication` to PASS on artifact presence +
  sha256 alone (`qualification_result_producer.py:58-73`); only `oos` is wired today
  (`directional_claim.py:278-280`). Wiring an artifact without an adopted pass condition
  would therefore manufacture PASS.

Any instruction of the form "wire the artifact in first and see" MUST be refused.
```

---

## 9. Final Decision Sheet

| Decision | Human must decide | Current status |
|---|---|---|
| D-R1 pass condition | YES | OPEN |
| D-R1 minimum sample | YES | OPEN |
| D-R1 under-populated | YES | OPEN |
| D-R2 acquisition scope | YES | OPEN |
| D-R2 metrics | YES | OPEN |
| D-R2 acceptance | YES | OPEN |
| D-R2 minimum sample | YES | OPEN |
| D-R2 under-populated | YES | OPEN |
| D-R2 symbol compatibility | YES | OPEN |
| D-R2 provider rule | YES | OPEN |
| D-R2 one-vs-both | YES | OPEN |
| D-R3A verifier owner | YES | OPEN |
| D-R3A schema | YES | OPEN |
| D-R3A failure representation | YES | OPEN |
| D-R4 | NO | OPEN / separate |
| Governance materialization | HUMAN | OUTSTANDING |
| Implementation authorization | HUMAN | OUTSTANDING |

```text
no-defaulting reminder (order §13): n = 10 · n = 50 · edge > 0 · CI lower > 0 · same sign ·
AND · OR · 1e-6 · BTCUSDT · ETHUSDT · SOLUSDT · Binance appear in this document ONLY as
OPTION / FACT markers. None of them is adopted semantics.
```

---

## 10. Files Created By This Phase

```text
docs/system-reconstruction/12-vs02d/VS-02D-PHASE-B2-HUMAN-DECISION-PACKAGE.md   (this document)
docs/system-reconstruction/12-vs02d/VS-02D-GOVERNANCE-MATERIALIZATION-DRAFT.md  (DRAFT — NOT ADOPTED)
docs/system-reconstruction/12-vs02d/VS-02D-IMPLEMENTATION-AUTHORIZATION-DRAFT.md (DRAFT — NOT AUTHORIZED)

nothing outside docs/system-reconstruction/12-vs02d/ was created or modified.
```

---

## 11. Boundary

```text
Source / Tests / Contracts / Governance / ADR / CHANGE-LEDGER / Config / Frozen Zone = ZERO-DIFF
Data = ZERO NEW · Research · Replication · Qualification · Certification = NOT RUN
Orders = ZERO · Commit = NOT DONE · Push = NOT DONE
```

```text
STOP.
```

---

## 12. Human Decision Closure — Intake Status

> **Type:** intake record. The Human Decision Closure form was received with every
> field blank. No value was supplied, inferred, defaulted or copied. No
> implementation, wiring, artifact, acquisition, commit or push followed.
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.

### 12.1 What was received

```text
form fields inspected            received value
  R1-1 pass condition .......... (blank)
  R1-2 minimum sample .......... (blank)      (D: N = ____ , M = ____ — not supplied)
  R1-3 under-populated ......... (blank)
  R2-1 acquisition scope ....... (blank — neither a scope nor an explicit NO ACQUISITION)
  R2-2 comparison metrics ...... (blank; same statistic YES/NO not supplied)
  R2-3 acceptance condition .... (blank; X not supplied)
  R2-4 minimum sample .......... (blank; "same rule" not written)
  R2-5 under-populated ......... (blank, both dimensions)
  R2-6 symbol compatibility .... (blank)
  R2-7 provider rule ........... (blank)
  R2-8 one-vs-both ............. (blank)
  R3-1 verifier ownership ...... (blank)
  R3-2 verification schema ..... (blank; "new canonical identity = NO" not stated)
  R3-3 failure representation .. (blank)

NO value was inferred. In particular n = 10 / 50 · edge > 0 · CI lower > 0 · same sign ·
AND · OR · 1e-6 · BTCUSDT · ETHUSDT · SOLUSDT · Binance remain OPTION / FACT markers only
and were NOT promoted to adopted semantics.
```

### 12.2 Human Closure Gate (all items still unchecked)

```text
[ ] R1-1 decided      [ ] R1-2 decided      [ ] R1-3 decided
[ ] R2-1 decided      [ ] R2-2 decided      [ ] R2-3 decided      [ ] R2-4 decided
[ ] R2-5 decided      [ ] R2-6 decided      [ ] R2-7 decided      [ ] R2-8 decided
[ ] R3-1 decided      [ ] R3-2 decided      [ ] R3-3 decided
[ ] D-R4 remains explicitly OPEN            (it does remain OPEN — no action taken)
[ ] Governance materialization authorized/completed
[ ] Implementation authorization explicitly GRANTED
```

### 12.3 Three-way status

```text
Human Decision ............... CLOSED / OPEN      -> OPEN
Governance ................... MATERIALIZED / OUTSTANDING -> OUTSTANDING
Implementation Authorization . GRANTED / NOT GRANTED      -> NOT GRANTED

Only CLOSED + MATERIALIZED + GRANTED permits IMPLEMENT. None of the three holds.
```

### 12.4 D-R4

```text
D-R4 = OPEN (unchanged). H03 unit admission / LOCK / classification was NOT resolved.
Not an implementation prerequisite of this slice; recorded risk unchanged —
a future LOCK may change `research_run_id`, so pre-LOCK criterion artifacts may need
regeneration.
```

### 12.5 Actions taken in this intake

```text
none beyond this record: no implementation · no criterion artifact · no qualification wiring ·
no data acquisition · no research · no replication · no qualification run · no certification ·
no governance artifact · no CHANGE-LEDGER row · no commit · no push
```

### 12.6 Verdict

```text
VS-02D = READY_FOR_HUMAN_DECISION
```

```text
SUPERSEDED (2026-10-01): the Human Owner subsequently recorded all 14 decisions and the
governance record was materialized —
  docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md (CHG-2026-09-071)
  docs/system-reconstruction/12-vs02d/VS-02D-PHASE-B4-HUMAN-DECISION-SHEET.md (recorded decisions)
The §9 table above is kept as the pre-decision record; implementation remains NOT AUTHORIZED.
```
