# VS-02D Phase B.1 — Human Decision Package / Governance Readiness

> **Type:** read-only preparation. ZERO-WRITE outside this file. No source, test,
> contract, governance, ADR, CHANGE-LEDGER, config, data or artifact was modified;
> no commit was made; no data was downloaded.
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Purpose:** turn the two Phase B blockers into exact Human-decision input —
> and determine, with code evidence, which unresolved parameters actually block a
> minimal implementation and which do not.

---

## 1. Baseline

```text
HEAD              33b8066a355838f39b5c6ec9e3dd6dd985a7df9a   branch master
tracked WIP       20 files modified, +882 / -38 (pre-existing; VS-02C and earlier slices)
staged WIP        0
untracked WIP     114 entries, including docs/system-reconstruction/12-vs02d/
Frozen Zone       ZERO-DIFF
data / orders     no acquisition · ZERO orders
prior phases      A (BLOCKED) -> A.1 -> A.2 -> A.3 (HUMAN APPROVAL RECORDED) -> B (READ_ONLY_CONTINUE)
```

```text
read-only commands only: git rev-parse / status / diff / show, rg over src tests docs
config data, and file reads. No pytest, no network, no research, no replication,
no criterion producer, no qualification, no certification.
```

---

## 2. Current Human Approval

```text
source: docs/system-reconstruction/12-vs02d/VS-02D-HUMAN-DECISION-RECORD.md (A.3)

D-R1  = ADOPTED  (PIT Regime Robustness + temporal supporting evidence)
D-R2  = ADOPTED  (Temporal Replication + Cross-Market Replication as EVIDENCE DIMENSIONS)
D-R3A = ADOPTED  (independent multiplicity verification; self-verification FORBIDDEN)
D-R3B = ADOPTED / NO NEW DECISION
D-R4  = OPEN

ADOPTED != ALL PARAMETERS DECIDED
ADOPTED != IMPLEMENTATION AUTHORIZED
```

---

## 3. Governance Materialization Status

```text
Human approval               = YES      (A.3, recorded)
Governance materialization   = NO       (no artifact under docs/governance/, no CHANGE-LEDGER row)
Implementation authorization = NO       (never granted)

these are three different things and must not be conflated
```

```text
read-only verification (identical to Phase B)
  docs/governance/ ........................ no VS-02D / D-R1 / D-R2 / D-R3A decision artifact
  rg -c "VS-02D" docs/governance/CHANGE-LEDGER.md ... 0
  new governance files dated 2026-10-01 ... none
  competing or duplicate decision ......... none

Codex created nothing in the governance plane (forbidden by this phase, and by Phase B §5).
```

---

## 4. D-R1 Parameter Analysis

### 4.1 Decisive structural finding — where the pass semantics actually live

```text
FACT  for `robustness` (and `replication`) the qualification producer does NOT inspect
      statistics: `build_qualification_result` resolves (path, sha256) and maps to PASS
      (application/qualification_result_producer.py:58-73). Only `multiplicity` is
      governed by a separate governance object (:75-86).

FACT  the only criterion wired by the directional path today is `oos`
      (application/directional_claim.py:278-280: `entries["oos"] = (measurement, sha)`).

CONSEQUENCE (the single most important implementation fact of this phase)
  * a robustness PRODUCER can be implemented with the pass condition undecided, as long as its
    artifact is NOT supplied as a criterion artifact -> the criterion stays NOT_RUN;
  * the WIRING step (`entries["robustness"] = (artifact, sha)`) turns the criterion into PASS
    without any adopted pass condition. So wiring is what must wait for the Human.

=> IMPLEMENTATION MAY BE DECOUPLED FROM PASS SEMANTICS (producer-only slice), but the
   qualification integration may NOT precede the pass-condition decision.
```

### 4.2 Feasibility of a producer-only robustness slice (evidence)

```text
available canonically in the real run (data/foundation_runs/vs02c-h03-foundation/)
  dataset/bars.jsonl                       121,919 bytes (1000 closed 1h bars)
  directional_claim/<d>/submission.json    point_timestamps: 14 event timestamps
  directional_claim/<d>/measurement.json   signed_returns_bps (per-event list), sample_n,
                                           returns_std_bps, first/last_observation_ts
primitives
  alpha/regime_label.py:132 label_regime_from_bars   (PURE, PIT: caller supplies bars ending at ts)
  canonical_research_measurement.py:232 filter_events_by_regime (PIT window ending at signal bar)
  alpha/evidence_pipeline.py:294 _edge_stats(returns_bps, cost_bps, min_samples, min_edge_bps)

=> a PIT-regime partition of the claim's own event population is derivable from canonical
   artifacts alone; no new dataset is required for D-R1.
```

### 4.3 Parameter-by-parameter

| Parameter | adopted semantics? | candidate behaviour in code? | contract field? | Qualification consumer depends? | must be decided before implementation? |
|---|---|---|---|---|---|
| **pass condition** | NO | NO (the rejected `regime-sliced-edge-v1` has no pass condition at all) | NO | **YES** — but only through wiring (4.1) | **YES for the wiring slice; NO for a producer-only slice** |
| **minimum sample** | NO | `_edge_stats` **requires** `min_samples` positionally (no default) | NO | indirectly (the artifact's content) | **YES** — the producer cannot compute a partition statistic without a number; `n = 10` is an unadopted code default (`docs/governance/2026-09-16-certification-authority-consolidation.md` §12 item 16) |
| **under-populated handling** | NO | `_edge_stats` returns `edge_bps = None` below the floor (that is a *statistic* behaviour, not a criterion status) | NO | YES (artifact content) | **YES** — the producer must emit *some* status for such a partition; choosing NOT_RUN / FAIL / exclusion is a semantic act |

```text
value-promotion check (order §5/§17): none of  n = 10 · 22 bps · 17 bps · n >= 50 · net > 0
has been promoted to D-R1 semantics anywhere; config/governance.yaml carries only
production_min_edge_bps 22.0 and certification_min_samples 50, both Certification-plane.
They appear here only as UNADOPTED OPTIONS, never as engineering defaults.

pass-condition candidates (NOT selected): C1 edge > 0 · C2 CI lower bound > 0 ·
C3 sign consistency · C4 N-of-M — all still HUMAN-DECISION-REQUIRED.
```

---

## 5. D-R2 Parameter Analysis

| Parameter | existing code | existing contract | existing test | existing governance | existing primitive | Phase B dependency |
|---|---|---|---|---|---|---|
| comparison metrics | research-only `h_xsec_4h_replication.py` (delta table); no canonical producer | NO | NO (only the research script) | NO | `_edge_stats` exists | **BLOCKS artifact content** |
| acceptance condition | NO canonical | NO | NO | NO | — | **BLOCKS artifact content** |
| minimum sample | NO canonical | NO | NO | NO (`n = 10` is an unadopted default) | — | **BLOCKS artifact content** |
| under-populated handling | NO canonical | NO | NO | NO | — | **BLOCKS artifact content** |
| symbol compatibility rule | NO | NO | NO | NO | — | **BLOCKS acquisition scope** |
| provider rule | NO | NO | NO | NO | — | **BLOCKS acquisition scope** |
| one-vs-both requirement | NO | `QUALIFICATION_CRITERIA` has one `replication` slot — a single artifact slot, so the composition rule determines what "replication PASS" means | NO | NO | — | **BLOCKS wiring** (same coupling as 4.1) |

```text
dimension check (order §7): Temporal Replication and Cross-Market Replication are
EVIDENCE DIMENSIONS. No new identity namespace, no new binding namespace and no
automatically-added Qualification gate exists or was created for them.

acquisition boundary (order §8)
  symbol = UNDECIDED · interval = UNDECIDED · window = UNDECIDED · provider = UNDECIDED
  no Human-approved acquisition scope exists in the repository
  historical examples (BTCUSDT / ETHUSDT / SOLUSDT) are research artifacts, NOT approved scope
  => Replication Data = ZERO; no download, no network call, no replication run in this phase

earliest blocker for D-R2 is the acquisition scope, not the comparison contract: without an
authorized dataset there is nothing to compare.
```

---

## 6. D-R3A Parameter Analysis

```text
adopted principle : producer -> independent verifier -> mechanical recomputation -> comparison -> VERIFIED
                    producer self-verification = FORBIDDEN
```

| Parameter | evidence | classification |
|---|---|---|
| **verifier ownership** | independent-verification owners that already exist: `application/certification_provenance.py` (`verify_certification_provenance`), `application/candidate_provenance.py` (`verify_candidate_provenance_binding`), `application/qualification_result_verifier.py`, `application/measurement_qualification_verifier.py`, `application/production_execution_authorization_verifier.py`. None of them owns multiplicity; no governance text assigns it. | architecture evidence only — **BLOCKS the verifier implementation** (`HUMAN-DECISION-REQUIRED`); Codex must not pick an owner |
| **verification schema** | no contract, type or fingerprint target exists for a multiplicity verification artifact; A.2 proposed `multiplicity_verification.json` but explicitly left the schema to approval | **BLOCKS the verifier artifact** |
| **verification-failure representation** | legal status vocabulary is exactly `NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED` (`application/multiplicity_governance.py:28-34`); `BLOCKED` already means "correction method missing" (:65-73); no code path can produce `VERIFIED` (`rg 'status = "VERIFIED"' src` = 0 hits) | **BLOCKS fail-closed behaviour** — analysis below |

```text
failure-representation analysis (order §11; analysis only — no option selected)
  A. reuse the existing downstream semantics (the criterion stays NOT_RUN because the status never
     reaches VERIFIED) — requires no vocabulary change, but records no reason for the failure
  B. add a new status — requires changing an adopted status vocabulary (a contract-level act)
  C. express the outcome in the verifier artifact only (for example an outcome field with a
     REJECTED value) while leaving MULTIPLICITY_STATUSES untouched — needs a schema decision
  FORBIDDEN in all three: reinterpreting `BLOCKED` as a verification failure.
  All three remain HUMAN-DECISION-REQUIRED.
```

---

## 7. D-R4 Dependency Analysis

```text
question: does D-R4 (H03 unit admission / LOCK / classification) block the minimal
criterion implementation?

EVIDENCE
  application/qualification_result_producer.py:88-95
      locked = bool(research_unit_lock_sha256)  -> required only for QUALIFIED
  application/directional_claim.py:281-291
      the claim path passes `research_unit_lock_sha256=run.lock_sha256`; H03 supplies the
      hash of `no_unit_lock.json`.
  application/qualification_result_verifier.py:56-64
      the verifier checks non-emptiness only; it does not resolve the LOCK.

ANSWER
  D-R4 does NOT block criterion production or criterion consumption for the current H03 run.
  D-R4 DOES gate the meaning of a real QUALIFIED result and everything above it.

CAVEAT (recorded because it creates re-work risk, not a blocker)
  contracts/research_run.py:3-9,99-115 — `research_run_id` hashes `lock_sha256`.
  If H03 is LOCKed later, the run identity (and therefore the evidence/claim lineage) changes,
  so criterion artifacts bound to the current run id cannot be carried over unchanged.

D-R4 remains OPEN. It was not resolved, and no LOCK was created.
```

---

## 8. Parameter Blocking Matrix

```text
BLOCKS IMPLEMENTATION means: a minimal slice cannot be implemented and verified
without this Human decision. YES / NO / UNKNOWN only — no hedging.
```

| # | Parameter | Blocks? | Evidence (file · symbol · contract · consumer) |
|---|---|---|---|
| 1 | D-R1 pass condition | **YES for wiring · NO for a producer-only slice** | `qualification_result_producer.py:58-73` (existence+sha256 → PASS) · `directional_claim.py:278-280` (only `oos` wired today) |
| 2 | D-R1 minimum sample | **YES** | `evidence_pipeline.py:294-299` `_edge_stats(..., min_samples, ...)` — mandatory argument, no default |
| 3 | D-R1 under-populated handling | **YES** | same function returns `edge_bps = None` below the floor; the criterion status for that case is undefined (`contracts/qualification_result.py:27` allows only PASS/FAIL/NOT_RUN) |
| 4 | D-R2 acquisition scope (symbol · interval · window · provider) | **YES** (earliest) | no approved scope anywhere in `docs/governance`; A.3 leaves it open |
| 5 | D-R2 comparison metrics | **YES** | no canonical producer; only research-only `scripts/h_xsec_4h_replication.py` |
| 6 | D-R2 acceptance condition | **YES** | idem |
| 7 | D-R2 minimum sample | **YES** | idem (and `n = 10` is an unadopted default) |
| 8 | D-R2 under-populated handling | **YES** | idem |
| 9 | D-R2 symbol compatibility / provider rule | **YES** | no rule exists; required before any acquisition |
| 10 | D-R2 one-vs-both requirement | **YES for wiring** | single `replication` slot in `QUALIFICATION_CRITERIA` (`contracts/qualification_result.py:34`) |
| 11 | D-R3A verifier ownership | **YES** | five existing verifier owners exist, none owns multiplicity; no governance assignment |
| 12 | D-R3A verification schema | **YES** | no contract/type/fingerprint target for a verification artifact |
| 13 | D-R3A failure representation | **YES** | `MULTIPLICITY_STATUSES` has no failure state; `BLOCKED` is taken (`multiplicity_governance.py:28-34,65-73`) |
| 14 | D-R4 unit / LOCK | **NO** (with a recorded lineage caveat) | `qualification_result_producer.py:88-95`, `qualification_result_verifier.py:56-64`, `contracts/research_run.py:99-115` |

```text
UNKNOWN entries: none — every parameter above could be resolved to YES or NO from code,
contract and consumer evidence. No value was guessed (§16 of the order).
```

---

## 9. Governance Materialization Readiness

```text
1. what must be materialized
     the adopted semantic directions of D-R1 / D-R2 / D-R3A as an adopted governance decision,
     plus (separately) any parameter decisions the Human takes, plus a Change Ledger row.

2. Human-owned governance artifact
     the decision document under docs/governance/ and the ledger row. Precedent: A1 =
     docs/governance/2026-09-30-directional-return-claim-a1-decision.md + CHG-2026-09-070,
     where the ledger row records that a decision without such an artifact could not be
     treated as adopted by the navigation documents.

3. what Codex may prepare
     a DRAFT text of that decision (content, wording, scope, rollback), offered inside
     12-vs02d/ only. Codex must not create the file under docs/governance/ or the ledger row.

4. what only the Human can do
     submit / adopt the governance artifact, decide every parameter in section 8, and grant
     implementation authorization.

5. does implementation authorization need a separate record?
     YES — per the A.3 principle Human Approval != Implementation Authorization, and per the
     Master Context HUMAN-OWNED CHANGE PROTOCOL, an explicit implementation authorization is
     its own act; the A.3 approval does not supply it.
```

```text
three-way status (must not be conflated)
  Human approval ............... YES
  Governance materialization ... NO
  Implementation authorization . NO
```

---

## 10. Minimal Implementation Entry Criteria

| # | Entry criterion | Status |
|---|---|---|
| 1 | Governance materialized (artifact + CHANGE-LEDGER row) | **NO** |
| 2 | D-R1 required parameters decided | **NO** |
| 3 | D-R2 required parameters decided | **NO** |
| 4 | D-R3A required parameters decided | **NO** |
| 5 | Implementation authorization present | **NO** |
| 6 | Contracts capable of expressing the adopted semantics | **NO** (they are consistent but cannot encode PIT-regime robustness, replication dimensions or the verification act) |
| 7 | No competing producer | **YES** |
| 8 | No identity conflict | **YES** (`NO NEW IDENTITY NAMESPACE`; a replication is a new instance of existing types) |
| 9 | No new Human Gate required | **YES** (none of the adopted decisions creates a gate) |
| 10 | Frozen Zone clean | **YES** (ZERO-DIFF) |
| 11 | D-R4 not required for a criterion slice | **YES** (section 7) |

```text
Overall: NOT READY for implementation. 8 of the 11 items are clean; items 1-6 are open.
```

---

## 11. Mainline Drift Check

```text
Research -> Evidence -> Claim -> Qualification -> Candidate -> EvidencePackage ->
Certification -> Authority -> StrategyDecision -> D7 -> TradeIntent -> Policy/Risk/HITL ->
C06/C07/C08 -> OMS -> Binance -> ExecutionTruth -> EconomicSample -> Evaluation/Evolution

VS-02D touches exactly ONE stage: Qualification criterion semantics
  it does not require, and must not acquire, changes to Claim semantics, Certification
  semantics, Authority, execution or economic truth.
  none of the adopted decisions introduces a threshold, an identity, a gate or an
  economic-plane object, and none of the unresolved parameters would require one:
  every candidate option is expressible inside the existing four-criterion contract.

DRIFT = NONE.  No expansion beyond Qualification was found or needed.
```

---

## 12. Human Decisions Still Required

```text
D-R1 (3)
  1. pass condition .................. C1 edge > 0 · C2 CI lower bound > 0 · C3 sign consistency ·
                                        C4 N-of-M (N, M stated) · another explicitly stated rule
  2. minimum sample .................. per partition; the only existing number (n = 10) is an
                                        unadopted code default recorded as a governance documentation gap
  3. under-populated handling ........ NOT_RUN · FAIL · exclusion-with-record · another stated rule

D-R2 (7)
  4. acquisition scope ............... symbol · interval · window · provider (nothing is approved today)
  5. comparison metrics .............. which statistics are compared between primary and replication
  6. acceptance condition ............ what makes the replication acceptable (no tolerance may be
                                        inherited from the h-xsec determinism precedent)
  7. minimum sample .................. per replication dimension
  8. under-populated handling ........ as above
  9. symbol compatibility rule ....... what makes a second market "compatible"
 10. provider rule ................... provider identity / acquisition policy
 11. one-vs-both requirement ......... whether Temporal, Cross-Market, or both are required for PASS

D-R3A (3)
 12. verifier ownership .............. which owner performs the independent verification
 13. verification artifact schema .... what the verification record contains
 14. failure representation .......... how a failed verification is expressed without inventing a
                                        status vocabulary (analysis in section 6; incl. the
                                        `BLOCKED` prohibition)

D-R4 (1, separate)
 15. H03 unit admission / LOCK / classification  -> stays OPEN; not required for criterion work

Additionally Human-owned (governance plane)
 16. materialize D-R1 / D-R2 / D-R3A as an adopted governance decision + Change Ledger row
 17. grant (or withhold) explicit implementation authorization for a named minimal slice
```

```text
NOT to be decided by Codex (order §17): no default of n = 10 / 22 bps / 17 bps / n >= 50 / net > 0,
no automatic AND or OR of the replication dimensions, no default symbol or provider, and no
default NOT_RUN / FAIL / PASS.
```

---

## 13. Next Authorized Action

```text
NEXT AUTHORIZED ACTION
  = Human decisions (section 12, items 1-17) and governance materialization

IF the Human wants engineering to progress before every parameter is decided, the only slice
this phase can justify as legally decoupled is a bounded, producer-only, non-wired slice:

  candidate decoupled slice (permitted in principle, NOT authorized here):
    * implement a robustness producer that consumes ONLY the existing canonical run artifacts
      (bars.jsonl · point_timestamps · signed_returns_bps) and the existing PIT label primitive
    * it still needs the D-R1 minimum-sample and under-populated decisions, because
      `_edge_stats` requires a sample floor and the criterion status for a small partition is undefined
    * it must NOT add the artifact to `criterion_artifacts`, because that would manufacture a
      PASS without an adopted pass condition (section 4.1)
    * it must not touch contracts, thresholds, identity or the qualification producer

  conclusion: even the decoupled slice is not free of Human decisions; it is smaller, not open.

Not authorized: implementation of D-R1 / D-R2 / D-R3A, dataset acquisition, replication,
criterion production, qualification integration, certification, any order.
```

---

## 14. Final Verdict

```text
VS-02D Phase B.1 = READ_ONLY_CONTINUE

BLOCKER-1  Governance materialization outstanding ................ confirmed (section 3/9)
BLOCKER-2  Implementation parameters HUMAN-DECISION-REQUIRED ...... confirmed (section 8)

new findings produced by this phase
  * the pass semantics of `robustness` / `replication` live in the WIRING, not in the producer:
    artifact presence + sha256 alone yields PASS (section 4.1) — so wiring must wait for the
    Human, while a producer-only slice is legally decoupled (still needing the sample rule)
  * every parameter resolved to YES/NO from code evidence; no UNKNOWN and no guessed value
  * D-R4 does not block a criterion slice, but a later LOCK would change the run identity and
    therefore the artifact lineage (section 7)
  * the governance plane still holds nothing for D-R1 / D-R2 / D-R3A: approval exists,
    materialization does not (sections 3, 9)

not BLOCKED, because no governance conflict, contract conflict, identity conflict, Replay-authority
conflict, Human-decision contradiction or Master Context substantive conflict was found.
The pre-existing CONFLICTED rows declared by Master Context (EVQ authority, H03 v1/v1b,
HG-P0-5 worktree-only) remain recorded and out of this slice's scope.
```

---

## Boundary

```text
Source .................... ZERO-DIFF
Tests ..................... ZERO-DIFF
Contracts ................. ZERO-DIFF (pre-existing WIP diffs untouched)
Governance ................ ZERO-DIFF
ADR ....................... ZERO-DIFF
CHANGE-LEDGER ............. ZERO-DIFF
Frozen Zone ............... ZERO-DIFF
Config .................... ZERO-DIFF
Data ...................... ZERO NEW DATA
Replication ............... NOT RUN
Research .................. NOT RUN
Qualification ............. NOT RUN
Certification ............. NOT RUN
Real Orders ............... ZERO
Commit = NOT DONE          Push = NOT DONE
modified in this phase .... this document only
```

```text
STOP.
```
