# VS-02D — Implementation Authorization DRAFT

> ```text
> DRAFT
> NOT AUTHORIZED
> NOT GOVERNANCE
> HUMAN REVIEW REQUIRED
> ```
>
> This file authorizes nothing. It exists so the Human can grant (or refuse) a
> bounded authorization with one explicit act. Until the Human records
> `AUTHORIZED`, the state remains `NOT AUTHORIZED` and no implementation may start.
>
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Path:
> `docs/system-reconstruction/12-vs02d/` (draft area only). Frozen Zone ZERO-DIFF.

---

## 1. Authorization state

```text
Human approval (A.3) ............... YES — semantic directions only
Governance materialization ......... OUTSTANDING
Implementation authorization ....... NOT GRANTED            <-- this file does not change that

Human Approval  !=  Implementation Authorization
```

---

## 2. Proposed authorization boundary (for review — NOT AUTHORIZED)

```text
Proposed slice name : VS-02D Qualification Criterion Slice only
Effect if granted   : permits ONLY the items under ALLOWED, and only after the referenced
                      Human decisions exist and the governance record is materialized.
```

### ALLOWED (proposed)

```text
D-R1 producer            production of a PIT-regime robustness artifact from the existing
                         canonical run artifacts (bars.jsonl · point_timestamps ·
                         signed_returns_bps) using existing primitives
D-R2 producer            ORCHESTRATION ONLY against an authorized acquisition scope —
                         the acquisition itself requires its own authorization
D-R3A verifier           a verifier separate from the producer, recomputing the declared
                         multiplicity values and recording the outcome
criterion artifact assembly
qualification wiring     ONLY after (a) Human-approved pass semantics, (b) governance
                         materialization and (c) this authorization are all present
```

### Conditions required before anything under ALLOWED may start

```text
1. governance materialization recorded (decision artifact + CHANGE-LEDGER row)
2. D-R1 parameters decided (pass condition · minimum sample · under-populated handling)
3. D-R2 parameters decided (scope · metrics · acceptance · minimum sample · under-populated ·
   symbol compatibility · provider rule · one-vs-both)
4. D-R3A parameters decided (verifier ownership · schema · failure representation)
5. this authorization explicitly recorded as AUTHORIZED
```

### FORBIDDEN (proposed, regardless of authorization)

```text
Candidate changes · EvidencePackage changes · Certification changes · Authority changes
D7 · TradeIntent · OMS · Binance · ExecutionTruth · EconomicSample
threshold changes (22 bps · 17 bps · n >= 50 · net > 0)
Frozen Zone changes · new identity namespace · new binding namespace · new status vocabulary ·
new Human Gate · ReplayManifest authority change · ResearchRun semantic change ·
EvidenceIdentity change · Qualification semantic change · Claim semantic change
H03 unit LOCK (D-R4 stays OPEN)
real orders / demo orders / testnet / mainnet
```

---

## 3. Wiring protection clause (binding on any granted authorization)

```text
producer -> artifact                       may proceed when the semantics allow it
artifact -> criterion_artifacts -> PASS    requires Human-approved pass semantics +
                                           governance materialization + this authorization

Evidence: `build_qualification_result` maps `robustness` / `replication` to PASS on artifact
presence + sha256 alone (`qualification_result_producer.py:58-73`); only `oos` is wired today
(`directional_claim.py:278-280`). Wiring earlier would manufacture PASS.

Any future instruction of the form "wire it in first and see" must be refused under this clause.
```

---

## 4. Proposed revocation / rollback

```text
withdraw = record AUTHORIZATION WITHDRAWN (or delete this file if never granted)
effect   = any produced artifact may remain as an un-wired research artifact; no code,
           contract, identity, threshold or Frozen Zone content is affected
           any artifact already wired into a criterion artifact must be un-wired and the
           affected qualification result treated as superseded, never silently kept
```

---

## 5. Human decision block

```text
[ ] AUTHORIZED        — with the boundary of section 2 and the clause of section 3
[ ] NOT AUTHORIZED    — no implementation; continue read-only

granted/refused by : ______________________  date : ______________
scope note         : ____________________________________________________
```

```text
STOP.
```
