# VS-02D — Governance Materialization DRAFT

> ```text
> DRAFT
> NOT ADOPTED
> NOT GOVERNANCE
> HUMAN REVIEW REQUIRED
> ```
>
> This file is **not** an adopted governance decision, **not** a Change Ledger entry
> and **not** an authorization. It exists only so the Human can review, amend and
> adopt a governance record with minimal effort. Nothing here may be cited as adopted
> semantics, and this file must not be moved into `docs/governance/` by Codex.
>
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Path:
> `docs/system-reconstruction/12-vs02d/` (draft area only). Frozen Zone ZERO-DIFF.

> **SUPERSEDED (2026-10-01):** this draft has been materialized by the Human Owner as
> `docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md`
> (`DEC-VS02D-QUAL-CRITERIA-2026-10-01`, Change Ledger `CHG-2026-09-071`), with all 14 parameters
> filled in. This file is retained only as the pre-materialization draft and carries no authority.

---

## 1. Why a governance record is still missing

```text
Human approval (A.3) ......... given, for the semantic DIRECTIONS only
Governance materialization ... outstanding (no artifact under docs/governance/, no ledger row)

precedent: HG-A1-DIRECTIONAL-CLAIM-2026-09-30 →
  docs/governance/2026-09-30-directional-return-claim-a1-decision.md + CHG-2026-09-070,
  where the ledger row records that a decision without such an artifact and row could not be
  treated as adopted by the project's navigation documents.
```

---

## 2. Proposed record stub (for Human review — NOT ADOPTED)

```text
Decision ID          <to be assigned by the Human; none is invented here>
Decision document    docs/governance/<date>-vs02d-qualification-criteria-decision.md   (to be created by the Human)
Change Ledger row    <to be appended by the Human>
Status               PROPOSED (this file) -> ADOPTED only when the Human records it
Approved by          <Human; no identity is inferred or invented>
Scope                qualification criterion semantics only
Rollback             withdraw = delete the decision document and its ledger row; no code,
                     contract, identity, artifact or Frozen Zone content is affected
```

---

## 3. Content to record (adopted semantic directions — restated, nothing added)

### D-R1 — Directional Robustness

```text
primary criterion   PIT Regime Robustness
criterion object    one directional EVENT claim; LONG and SHORT evaluated independently
method              existing PIT-safe regime-labeling primitives
                    + the existing directional edge statistic
temporal sub-period SUPPORTING EVIDENCE only — not a separate mandatory criterion
NOT extended into   a Certification criterion, an Economic criterion, an ExecutionTruth
                    criterion, or a new Qualification Gate
parameters          pass condition · minimum sample · under-populated handling
                    -> to be filled in by the Human (section 4 below)
```

### D-R2 — Replication

```text
Replication Evidence = Temporal Replication + Cross-Market Replication
                       (EVIDENCE DIMENSIONS; no new identity namespace, no new binding
                        namespace, no automatically-added Qualification gate)
Temporal             same symbol · same hypothesis · same measurement contract ·
                     same statistical method · a different non-overlapping time window that
                     was not used for selection / refinement / threshold tuning
Cross-Market         different compatible symbol / market · same hypothesis ·
                     same measurement contract · same statistical method
parameters           acquisition scope · comparison metrics · acceptance condition ·
                     minimum sample · under-populated handling · symbol compatibility ·
                     provider rule · one-vs-both composition
                     -> to be filled in by the Human (section 4 below)
```

### D-R3A — Multiplicity Verification

```text
pattern             producer -> independent verifier -> mechanical recomputation ->
                    comparison -> VERIFIED
prohibited          producer self-verification
parameters          verifier ownership · verification artifact schema ·
                    verification-failure representation
                    -> to be filled in by the Human (section 4 below)
no change to        Holm method · multiplicity m = 2 · p-value source ·
                    Qualification PASS accounting semantics (D-R3B stays closed)
```

### Explicit non-changes (to record verbatim)

```text
no threshold change (22 bps · 17 bps · n >= 50 · net > 0)
no new identity namespace · no new binding namespace · no new status vocabulary
no new Human Gate · no ReplayManifest authority change · no ResearchRun semantic change
no EvidenceIdentity change · no Qualification semantic change
no change to Claim / Certification / Authority / D7 / C06 / C07 / C08 / OMS /
ExecutionTruth / EconomicSample / REAL_TRADING_ELIGIBLE
D-R4 (H03 unit / LOCK) is NOT part of this record and remains OPEN
```

---

## 4. Parameter table for the Human to complete

```text
D-R1
  pass condition ................ ______________________  (option / custom rule)
  minimum sample (per partition)  ______________________
  under-populated handling ...... NOT_RUN / FAIL / EXCLUSION_WITH_RECORD / other: ______

D-R2
  acquisition scope ............. symbol ______ interval ______ window ______ provider ______
                                  or: NO ACQUISITION
  comparison metrics ............ ______________________________________________
  acceptance condition .......... ______________________________________________
  minimum sample (per dimension)  Temporal ______  Cross-Market ______
  under-populated handling ...... Temporal ______________  Cross-Market ______________
  symbol compatibility .......... ______________________________________________
  provider rule ................. ______________________________________________
  one-vs-both ................... Temporal only / Cross-Market only / AND / OR

D-R3A
  verifier ownership ............ existing owner: ______________________________
                                  (a NEW owner requires a separate architecture/governance decision -> STOP)
  verification schema ........... canonical fields: _____________________________
                                  artifact metadata: ____________________________
                                  (a new canonical identity -> STOP)
  failure representation ........ A (criterion stays NOT_RUN) / B (artifact outcome) / other: ______
                                  (`BLOCKED` must not be reinterpreted; no new status may be invented)
```

```text
Every blank above is HUMAN-DECISION-REQUIRED. This draft fills none of them and proposes
no default. Values such as n = 10 / 22 bps / 17 bps / n >= 50 / net > 0 / 1e-6 / BTCUSDT /
ETHUSDT / SOLUSDT / Binance are NOT adopted and must not be copied in as if they were.
```

---

## 5. Adoption instructions (Human-owned)

```text
1. create the decision document under docs/governance/ with the ID the Human assigns
2. append the corresponding CHANGE-LEDGER row
3. state the scope and the rollback clause exactly as in section 2
4. record separately whether an implementation authorization is granted

Codex must not perform steps 1-4.
```

```text
STOP.
```
