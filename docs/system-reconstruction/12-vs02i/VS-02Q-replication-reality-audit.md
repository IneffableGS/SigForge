# VS-02Q — Replication Reality Audit

> **Type:** read-only architecture audit after VS-02M. No source, test, contract, schema,
> fingerprint, identity, replay, threshold, config, data or Frozen Zone change; no roadmap/Wave;
> no implementation; no commit. This document is the only file created.
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.
> **Question:** does the `replication` criterion have the minimum conditions to be implemented, and
> thus to restore the reachability of `QUALIFIED`?

---

## Stage 1 — Repository scan

| file / location | current responsibility | canonical? | historical legacy? |
|---|---|---|---|
| `src/sigforge/contracts/qualification_result.py:34` | names `replication` as one of the four `QUALIFICATION_CRITERIA` | **canonical** (vocabulary only; no artifact schema) | — |
| `src/sigforge/application/qualification_result_producer.py:134` | the consumer rule: `replication` → **NOT_RUN**, always | **canonical (current)** | — |
| `src/sigforge/application/qualification_result_verifier.py:442` | the registry comment: `"replication"` deliberately absent (no verifier) | **canonical (current)** | — |
| `src/sigforge/application/research_foundation_run.py:156-163` | legacy producer of `criterion/replication.json` with method `cycle-agreement-v1` (chronological thirds, `stats.all_positive`) | **NOT canonical** (run-defined; the A2 contract records it as "NOT independent replication") | **YES — legacy** |
| `src/sigforge/application/claim_plane_adapter.py:242-257` | wires the four legacy criterion files by path+sha for the IC-claim run | not canonical for criteria (consumer now reads them as NOT_RUN) | **YES — legacy** |
| `src/sigforge/application/event_qualification_verdict.py:22-28,126` | maps `replication ← Short directional gate` ("independent directional replication") for the non-canonical EVQ result | **NOT canonical** (A1 decision: not adopted) | pre-existing non-canonical code |
| `scripts/h_xsec_4h_replication.py` + `tests/test_h_xsec_replication.py` | research-only independent re-implementation on the **same data**; produced `docs/audits/2026-08-27-h-xsec-official-evidence/replication_result.json` (delta/tolerance + reproducibility verdict) | **NOT canonical** (`AUTHORITY=NONE`) | **YES — research precedent** |
| `scripts/h_xsec_4h_robustness.py` | imports the replication script's data path for its own checks | research-only | YES — research precedent |
| `data/foundation_runs/vs02b-h03/criterion/replication.json` | the only in-tree replication artifact besides `e2e-real-1`; content: `method = cycle-agreement-v1`, `stats = {cycle_edges_bps: [5.594, -19.062, -5.446], all_positive: false, cycles: 3}` | NOT canonical (run-defined) | YES — legacy |
| `data/foundation_runs/e2e-real-1/criterion/replication.json` | same run-defined shape | NOT canonical | YES — legacy |
| `docs/system-reconstruction/13-a2-directional-claim/*` · `docs/governance/2026-10-01-vs02i-…` were consulted for `replication` semantics | decision/analysis records | governance/supporting | — |

```text
NOT found anywhere: an out_of_sample / second-period / independent-validation artifact type,
a replication contract, or a replication verifier. The H03 canonical run
(data/foundation_runs/vs02c-h03-foundation) has NO criterion/ directory at all.
```

## Stage 2 — Current replication object

| # | question | answer | evidence |
|---|---|---|---|
| 1 | is there a replication **artifact**? | **Only legacy/research ones.** No canonical artifact. The canonical H03 run has none. | `research_foundation_run.py:156-163` (run-defined, two legacy runs on disk); h-xsec `replication_result.json` (research-only) |
| 2 | is there a replication **producer**? | **No canonical producer.** Only the legacy run-defined builder and the research-only script. | same |
| 3 | is there a replication **verifier**? | **No.** The criterion verifier registry contains exactly `robustness` and `multiplicity`; `"replication"` is deliberately absent. | `qualification_result_verifier.py:442` + `CRITERION_VERIFIER_OWNERS` |
| 4 | is there a replication **verification record**? | **No.** No producer emits one and no kind constant exists for it. | the two verification kinds are `directional-robustness-verification-v1` and `multiplicity-family-verification-v1` only |
| 5 | is there a canonical **schema**? | **No.** The only contract reference is the criterion *name* in `QUALIFICATION_CRITERIA`; there is no artifact contract, no declared-verdict field and no fingerprint target for replication. | `contracts/qualification_result.py:34`; `rg replication src/sigforge/contracts` finds only the criteria tuple |

## Stage 3 — Pattern comparison and reuse potential

```text
robustness    artifact (declared criterion_status)  -> registry verifier -> persisted record
              -> consumer requires verdict + bound, VERIFIED record
multiplicity  MultiplicityGovernance (status)       -> registry verifier -> persisted record
              -> consumer requires valid status + positive record

replication   (nothing)                             -> (no registry entry) -> (no record)
              -> consumer hard-codes NOT_RUN
```

| reusable element | available for replication? |
|---|---|
| verifier registry + lookup (M1) | **YES** — adding a `"replication"` descriptor is one mapping entry (no new module/namespace/contract) |
| verification-record writer/reader (M2) + provenance convention | **YES** — the record shape and `contract_fingerprint` convention are criterion-agnostic |
| consumer rule shape (declared verdict + bound record + fail-closed) | **YES** — the robustness branch is the template; replication would need its own branch replacing the hard-coded NOT_RUN |
| artifact-with-declared-verdict pattern | **YES** — the R1 robustness artifact (`criterion_status` + per-partition verdicts) is the shape to mirror |
| **a canonical replication dataset / run** | **NO** — this is the missing ingredient, and it is a *data-scope* decision, not a code decision (R2-1; `DEC-VS02D` §`R2-1` recorded: every existing BTCUSDT spot 1h window overlaps the canonical window, and the SOLUSDT run is a different symbol/market) |
| replication acceptance parameters | **DECIDED** — `DEC-VS02D`: metrics = edge + sign agreement; acceptance = same sign; Temporal minimum sample = 10; under-populated → NOT_RUN; symbol compatibility = spot↔spot + same quote; provider binding = YES (same provider NO); composition = Temporal only |

```text
conclusion: the ARCHITECTURE is reusable as-is; the blocker is the DATA SCOPE (plus, of course, an
authorized implementation slice to write the producer/verifier/branch).
```

## Stage 4 — Options

### Option A — implement the canonical replication capability

```text
content: an authorized second, non-overlapping temporal window acquired as its own canonical
dataset (new DatasetIdentity / ReplayManifest / ResearchRun / EvidenceIdentityV1 INSTANCES), a
replication producer whose artifact carries a declared verdict, an R3-style verifier registered as
the replication owner, a persisted verification record, and a consumer branch replacing the
hard-coded NOT_RUN — using the already-decided acceptance parameters.
```

| criterion | assessment |
|---|---|
| conforms to `DEC-VS02I`? | **YES** — §B5 states that a canonical replication artifact, once it exists, enters under the General rule (verdict + verification); this option implements exactly that |
| contract change? | **NO** — the criterion slot, `CRITERION_STATUSES` and `CriterionArtifactRef` are untouched |
| identity change? | **NO** — only new *instances* of existing identity types (explicitly allowed; no new namespace) |
| Frozen Zone? | **NO** |
| Candidate / Certification impact? | **restores reachability** — it is the only option that can make `QUALIFIED`, and therefore Candidate, Certification and Production Strategy Authority, reachable |
| prerequisites outside this audit | a Human **data-scope decision** (authorized symbol / interval / window / provider, per the still-open R2-1) and a separate **implementation authorization** |

### Option B — keep replication BLOCKED and continue other research chains

| criterion | assessment |
|---|---|
| conforms to `DEC-VS02I`? | **YES** — this is the currently adopted posture (§B5/B6 + F5: no allowance) |
| contract change? | **NO** |
| identity change? | **NO** |
| Frozen Zone? | **NO** |
| Candidate / Certification impact? | none mechanically, but `QUALIFIED`/`CERTIFIED`/Candidate/Production Authority stay **NOT_REACHABLE** (VS-02P) — the qualification plane can only produce NOT_QUALIFIED / INSUFFICIENT |

### Option C — redefine the qualification boundary

```text
content: change what the boundary requires — e.g. drop `replication` from the criterion set, accept
an N-of-4 rule, or introduce a "not applicable" state for a criterion the project cannot measure.
```

| criterion | assessment |
|---|---|
| conforms to `DEC-VS02I`? | **NO, not as it stands** — the adopted policy lists `replication` as covered-but-blocked (B5), not as removable; a redefinition would require a new governance decision superseding part of it |
| contract change? | **YES** — `QUALIFICATION_CRITERIA` and/or the `QUALIFIED` precondition (all four PASS) would change, i.e. a contract + `QualificationResult` semantics change |
| identity change? | **NO** (unless the redefinition also touched identities, which it need not) |
| Frozen Zone? | **NO** |
| Candidate / Certification impact? | would restore reachability **by lowering the four-criteria bar** — the exact move the A2/A1 lineage and FORBIDDEN-SHORTCUTS #6/#14 exist to prevent; any such change must be an explicit, recorded Human decision |

```text
this audit recommends none of the three; the options are stated for a Human decision.
```

---

## Result

```text
VS-02Q = COMPLETE

Stage 1  no canonical replication artifact, producer, verifier, record or schema exists; only
         run-defined legacy artifacts (two runs) and the research-only h-xsec precedent
Stage 2  all five capability questions answer NO (canonical sense)
Stage 3  the robustness pattern is fully reusable; the missing ingredient is the DATA SCOPE plus a
         producer/verifier/consumer implementation slice
Stage 4  A = implement (consistent with DEC-VS02I B5; no contract/identity/Frozen Zone change;
             restores QUALIFIED reachability; needs a data-scope decision + implementation
             authorization)
         B = keep blocked (current adopted posture; QUALIFIED stays unreachable)
         C = redefine the boundary (requires a contract + qualification-semantics change and a new
             governance decision; lowers the four-criteria bar)

no implementation, no replication code, no contract/identity/threshold change

Source diff: ZERO (this document is the only file created)
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
```

```text
STOP.
```
