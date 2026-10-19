# VS-02T2 — Replication Implementation Authorization Gate

> **Type:** additive governance materialization — a Human implementation authorization. It records
> a decision already taken by the Human Owner and deletes, relaxes or rewrites no existing rule.
> No source, test, contract, schema, fingerprint, identity, replay, threshold, config or data change;
> no data download; no DatasetIdentity / ReplayManifest / ResearchRun / EvidenceIdentityV1; no
> replication artifact; no roadmap/Wave; no commit; no push. This document is the only file created.
> **Decision ID:** `DEC-VS02T2-REPLICATION-IMPLEMENTATION-AUTHORIZATION-2026-10-01`
> **Status:** `APPROVED — replication implementation authorized (scope bounded, sections 1-4)`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.
> **Inputs read (read-only):** `VS-02Q-replication-reality-audit.md` ·
> `VS-02R-replication-data-scope-decision-gate.md` · `VS-02S-replication-data-scope-approval.md` ·
> `VS-02T1-replication-window-decision.md` · `DEC-VS02D-QUAL-CRITERIA-2026-10-01` ·
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01`.
> **Position in the chain:** VS-02S approved the replication scope and VS-02T1 froze the window.
> This gate closes the last governance conditions before implementation: the R2-1 reading (U1), the
> acquisition scope (U2), the provider/requirement binding strategy (U3) and the implementation
> authorization itself (U4).
> **Not a new Human Gate / authority / identity:** this document records a decision; it creates no
> Gate, no authority, no identity, no binding, no namespace, no status token and no vocabulary.
> **Change Ledger:** not touched by this task (a ledger row is left to a separate, explicitly
> authorized act).
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` >
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01` >
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` >
> `DEC-VS02D-QUAL-CRITERIA-2026-10-01` > this document > working/reconstruction documents.

---

## 1. Decisions recorded (verbatim)

### U1 — R2-1 interpretation

```text
U1  R2-1 interpretation confirmed.
    Reading adopted: R-b —
      a Human pre-declared FUTURE window is acceptable,
      provided no acquisition occurs before the declaration,
      and no result-driven selection.
```

```text
this closes VS-02T1 section 7 (which recorded the R-a / R-b tension without resolving it).
the binding conditions of R-b are recorded here as the operative reading:
  (i)   the window is declared by a Human governance act BEFORE any acquisition and BEFORE any
        replication measurement (declaration = VS-02T1, 2026-10-01);
  (ii)  no acquisition occurred before that declaration (recorded fact: no data exists inside the
        window; the repository holds zero bytes for 2026-10-01T00:00Z onward);
  (iii) the window was not selected from any measured result — it is a forward period that could not
        have been observed at declaration time, so no result-driven selection is possible.
```

### U2 — Replication dataset acquisition scope

```text
U2  replication dataset acquisition scope APPROVED:
      symbol   : BTC/USDT
      market   : spot
      interval : 1h
      window   : 2026-10-01T00:00:00Z ~ 2026-11-12T16:00:00Z
                 [2026-10-01T00:00:00Z, 2026-11-12T16:00:00Z)   (half-open, per VS-02T1)
                 length 1024 h · expected closed 1h candles 1024
                 must NOT overlap 2026-08-19T22:00Z ~ 2026-09-30T13:00Z

    ACQUISITION EXECUTION IS NOT PERFORMED IN THIS GATE.
```

### U3 — Replication provider / requirement binding strategy

```text
U3  replication uses INDEPENDENT REQUIREMENT BINDING.
    The primary H03 requirement semantics (`req-h03-direct-v2`) are NOT reused for the replication
    acquisition.
```

### U4 — Replication capability implementation authorization

```text
U4  replication capability implementation AUTHORIZED — only:
      * artifact
      * producer
      * verifier
      * verification record
      * qualification consumer wiring

    FORBIDDEN:
      * threshold change
      * qualification boundary change
      * candidate / certification change
      * production / live trading change
```

---

## 2. Binding conditions attached to each decision

### U1

```text
R-b is valid ONLY while (i)-(iii) above hold. It does not license:
  * a window chosen after seeing any replication or primary measurement;
  * a window that overlaps the primary canonical window;
  * reasoning of the form "the window happened to produce the acceptance result".
If R-b is later found to have been applied to a result-driven window, the replication criterion is
void and must read NOT_RUN (fail-closed, DEC-VS02I B1/B5).
```

### U2

```text
scope approved ≠ acquisition executed. The acquisition is a SEPARATE act and remains bound by:
  * DEC-VS02D R2-1 "NO DATA ACQUISITION" — lifted only to the extent that U2 permits this one
    bounded acquisition, for this window only;
  * closed-candle policy SYNTACTIC_INCLUSIVE (unchanged): a bar is admitted only when
    close_time = open_time + 1h <= observed_at, with observed_at = venue server time;
  * window semantics HALF_OPEN_START_INCLUSIVE_END_EXCLUSIVE (unchanged), with requested_start_ms /
    requested_end_ms recorded in the acquisition manifest exactly as the primary run does;
  * earliest instant at which the full 1024-bar dataset can exist:
        observed_at >= 2026-11-12T16:00:00Z
    (the last bar opens 2026-11-12T15:00:00Z and closes at 16:00:00Z). Any earlier acquisition
    necessarily yields a SHORTER dataset, which is a different dataset identity and is not this one.
  * no acquisition is performed, scheduled or fetched by this gate.
```

### U3

```text
consequence, stated plainly: the replication acquisition must carry its OWN requirement declaration
and its own requirement identity. It may NOT inherit:
  * `req-h03-direct-v2` (H03 primary: required_provider ccxt_ohlcv · required_closed_candles true ·
    required_replay_semantics true · research_unit_ref H03-direct-no-unit), nor
  * any research-unit / lock / classification semantics attached to the primary H03 hypothesis.

what this gate does NOT do:
  * it does not create, edit or append any requirement declaration (`config/research/requirements-*.jsonl`
    is untouched);
  * it does not resolve the requirement-selector behaviour. The repository resolves by
    `kind + hypothesis_id` and fails closed with REQUIREMENT_AMBIGUOUS when two declarations match;
    an independent replication requirement must therefore be selectable unambiguously. Resolving that
    is an acquisition-time step (open item U3-a below), not part of this document.

what stays decided:
  * provider identity binding = YES, same provider = NO, same venue = NO (DEC-VS02D R2-7);
  * VS-02S approved provider = `ccxt-binance-spot-public` compatible;
  * spot <-> spot + same quote asset (DEC-VS02D R2-6).
```

### U4

```text
authorized surface — exactly five items, nothing else:

  A1 artifact      a replication artifact carrying a DECLARED VERDICT (the pattern VS-02Q Stage 3
                   identified as reusable: mirror `directional-pit-regime-robustness-v1` —
                   `criterion_status` + per-partition verdicts). Run-defined artifact shape, NOT a
                   contract module.
  A2 producer      a replication producer that constructs the criterion's statistical meaning from
                   the replication run's own dataset/run/evidence instances, using the already
                   ADOPTED acceptance parameters (DEC-VS02D R2-2 metrics = canonical directional edge
                   statistic + sign agreement; R2-3 acceptance = same sign; R2-4 Temporal >= 10;
                   R2-5 n < 10 -> NOT_RUN). No new statistical method.
  A3 verifier      a replication verifier registered as the criterion owner — one descriptor added to
                   the existing `CRITERION_VERIFIER_OWNERS` registry (VS-02M M1). Verifier != producer.
  A4 verification record — reuse the existing verification-record writer/reader and the existing
                   `contract_fingerprint` provenance convention (VS-02M M2). Multiplicity's value
                   binding is the precedent for a value-bound criterion.
  A5 qualification consumer wiring — the `replication` branch in
                   `qualification_result_producer.py` replacing the hard-coded `NOT_RUN` with the
                   DEC-VS02I General rule (G1 canonical semantic owner · G2 declared verdict ·
                   G3 consumption-path verification where a verifier exists · G4 covered by policy),
                   fail-closed to `NOT_RUN`.

explicitly NOT authorized by U4:
  * any threshold change (22 bps · 17 bps · n >= 50 · net > 0);
  * any qualification boundary change (criterion set, the all-four-PASS precondition, criterion
    status vocabulary, any "not applicable" state);
  * any candidate / certification / production / live-trading change;
  * any contract mutation (QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES);
  * any identity / fingerprint / replay change;
  * a new status token, a new Human Gate, a new identity or binding namespace;
  * promotion of any legacy replication artifact (VS-02I B6/L2, VS-02S, VS-02T1 all forbid it);
  * relaxing the fail-closed default: until a canonical replication artifact exists and verifies,
    `replication` continues to read NOT_RUN.
```

```text
STOP condition inside U4 (unchanged from DEC-VS02D R3-2 and DEC-VS02I C)
  if implementing A1-A5 would require persisting the declared verdict or the verification reference
  INSIDE QualificationResult, or changing CriterionArtifactRef / CRITERION_STATUSES / the fingerprint
  payload, implementation MUST STOP and return for a new governance decision. It may not change the
  contract to make itself fit.
```

---

## 3. Effect on the R2 blocked state

```text
before this gate
  DEC-VS02I B5/C1     canonical replication wiring NOT ALLOWED while R2 is BLOCKED
  consumer            `replication` -> NOT_RUN, hard-coded (VS-02M M3)
  QUALIFIED           NOT REACHABLE (VS-02P)

after this gate
  R2 BLOCKED          LIFTED for the purpose of implementing the capability (U1 window reading
                      satisfied, U2 scope approved, U4 implementation authorized).
  R2 is NOT yet satisfied in the measurement sense: no canonical replication dataset, artifact,
  verification record or evidence exists, and none can exist before 2026-11-12T16:00:00Z.

  therefore, unchanged today:
    `replication` in the qualification consumer   -> NOT_RUN
    QUALIFIED / CERTIFIED / Candidate / Production Strategy Authority -> NOT REACHABLE

  the wiring authorized by A5 becomes MEANINGFUL (able to yield PASS) only once a canonical
  replication artifact exists and its verification record is positive; until then the fail-closed
  default holds. Wiring the branch must not be able to manufacture a PASS from a missing artifact.
```

---

## 4. Consistency check against the read inputs

| item | VS-02Q | VS-02R | VS-02S | VS-02T1 | DEC-VS02D | DEC-VS02I | consistent? |
|---|---|---|---|---|---|---|---|
| U1 R-b reading | — | Stage 3 lists window as open | "window declared later" | §7 records R-a/R-b unresolved | §R2-1 literal wording; §4 names a Human data-scope decision as the mechanism | `B5/C1` blocked-while-R2-blocked | **YES — R-b is the reading the chain operated under; the VS-02T1 §7 tension is now explicitly closed** |
| U2 scope + window | Stage 4 Option A | Option A + Stage 3 window item | APPROVED scope | window frozen | `R2-1` non-overlapping window; `R2-6`/`R2-7` | `B5/C3` | **YES** |
| U3 independent requirement | Stage 3 "missing ingredient is the data scope" | Stage 1 records `req-h03-direct-v2` | §5 O3 provider/requirement binding OPEN | §1 window; §5 requirement binding noted | `R2-7` provider binding YES / same provider NO | `B5` | **YES — O3 now decided** |
| U4 implementation authorization | Stage 4 Option A prerequisites: "a separate implementation authorization" | — | §5 O4 implementation authorization OPEN | — | §7 "IMPLEMENTATION = NOT AUTHORIZED" for R1/R2/R3A | `D` allowed future: verifier registry · verification record · qualification consumer update | **YES — O4 now granted, bounded to A1-A5** |

```text
no conflict found. The two items VS-02T1 left open (U2 acquisition authorization, U4 implementation
authorization) plus the two items VS-02S left open (O2, O3) are exactly what this gate closes; U1
closes the reading recorded in VS-02T1 §7. Nothing here re-opens a decided parameter: metrics,
acceptance, minimum sample, under-populated behaviour, compatibility and provider rules are taken
verbatim from DEC-VS02D §R2 and are not re-litigated.
```

---

## 5. Explicit non-changes

```text
source / tests / contracts / schema / config / data .......................... ZERO-DIFF
QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES ........ UNCHANGED
fingerprint semantics · identity (DatasetIdentity · ResearchRun · EvidenceIdentityV1) . UNCHANGED
replay (ReplayManifest authority · replay semantics) ......................... UNCHANGED
H03 statistical contract v1 (immutable) / v2 (locked) ........................ UNCHANGED
H03 EVENT semantics · horizon 9 · MBB L=3 R=5000 .............................. UNCHANGED
thresholds (22 bps · 17 bps · n >= 50 · net > 0) .............................. UNCHANGED
Claim / Qualification boundary / Certification / Candidate / Production authority . UNCHANGED
multiplicity status vocabulary ............................................... UNCHANGED
legacy replication artifacts ................................................. NOT PROMOTED
cross-market replication ..................................................... NOT ADOPTED (R2-8)
Frozen Zone .................................................................. ZERO-DIFF
new status vocabulary · new Human Gate · new identity/binding namespace ........ NONE
```

```text
Artifacts: no acquisition manifest, no dataset, no DatasetIdentity, no ReplayManifest, no
ResearchRun, no EvidenceIdentityV1, no replication artifact, no verification record, no
QualificationResult, no candidate, no certification decision and no order was produced.
No data was downloaded. No code was written.
```

---

## 6. Residual open items (recorded, not decided here)

```text
U3-a  requirement selectability — the independent replication requirement must be resolvable
      unambiguously (`kind + hypothesis_id` resolution fails closed on REQUIREMENT_AMBIGUOUS).
      Resolved at acquisition time; not created here.
U5    acquisition execution — remains a separate act; not performed, scheduled or fetched by this
      gate. Earliest realizable full-window acquisition: observed_at >= 2026-11-12T16:00:00Z.
U6    measurement timing — with A5 wired, `replication` still reads NOT_RUN until a canonical
      replication dataset + artifact + positive verification record exist (>= 2026-11-12T16:00:00Z).
U7    test strategy without a canonical dataset — the implementation slice must be verifiable
      before the window exists (fixtures / synthetic in-memory instances), without creating a
      canonical dataset, artifact or identity outside an authorized run.
U8    VS-02I follow-ups F1-F5 (ADR-0517 status is Accepted; F5 legacy handling decided as
      "no allowance").
```

---

## Result

```text
VS-02T2 = COMPLETE

U1  R2-1 interpretation = R-b ADOPTED (Human pre-declared future window acceptable; no acquisition
    before declaration; no result-driven selection) — closes VS-02T1 §7
U2  acquisition scope APPROVED: BTC/USDT · spot · 1h · [2026-10-01T00:00:00Z, 2026-11-12T16:00:00Z)
    (1024 h · 1024 expected closed 1h candles) · acquisition execution NOT performed in this gate
U3  provider/requirement binding = INDEPENDENT requirement binding; primary H03 requirement
    semantics (`req-h03-direct-v2`) NOT reused
U4  implementation AUTHORIZED for exactly: artifact · producer · verifier · verification record ·
    qualification consumer wiring. FORBIDDEN: threshold change · qualification boundary change ·
    candidate/certification change · production/live trading change

effect      R2 BLOCKED lifted for capability implementation; `replication` still reads NOT_RUN and
            QUALIFIED / CERTIFIED / Candidate / Production Authority remain NOT REACHABLE until a
            canonical replication dataset + artifact + positive verification record exist

changed files: docs/system-reconstruction/12-vs02i/VS-02T2-replication-implementation-authorization.md
               (created — this document is the only file created)

Source diff: ZERO
Frozen Zone: ZERO-DIFF
Contracts / schema / identity / fingerprint / replay / thresholds / config / data: UNCHANGED
Commit:      NOT DONE
Push:        NOT DONE
Next Authorized Action: REPLICATION IMPLEMENTATION SLICE (A1-A5) — see section 2/U4 boundary;
                        acquisition execution remains a separate act (U5)
```

```text
STOP.
```
