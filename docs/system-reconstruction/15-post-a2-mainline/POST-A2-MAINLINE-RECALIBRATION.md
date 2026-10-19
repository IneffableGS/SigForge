# Post-A2 Mainline Recalibration

> **Type:** read-only architecture / governance recalibration. No code, test,
> contract, governance, threshold or identity change; this report is the only
> artefact.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Purpose:** re-establish where the mainline actually stands after A2 and
> A2-CLOSURE, and what the next legitimate step is.

---

## 1. Executive Result

1. The mainline stands at the **PHASE C to PHASE D gate** of the governance
   roadmap (`2026-09-sigforge-development-roadmap.md`). PHASE C's exit criterion
   ("claim verdict reached, or an explicit insufficiency recorded") is **met**;
   PHASE D's entry preconditions are **not**.
2. PHASE D requires three things that are currently unsatisfied, and **none of
   them is an engineering gap**:
   (1) Phase B exit, a **LOCKed** Research Unit with FINAL classification
   (H03 has neither); (2) **R1/R2 criterion definitions** (A2 contract says
   `DEFERRED`); (3) the **22 bps net-edge contract satisfied for the claimed
   cell** (measured: `-3.9335 bps`).
3. Fact (3) is a **real research result**, not a defect: the current H03
   MA-crossover cell does not clear the Phase D bar. No human decision and no
   code change can make that bar "satisfied"; a different, passing cell must be
   researched under a **LOCKed** unit.
4. Therefore **no engineering slice can advance the mainline** under the
   precondition (semantics closed AND identity closed). The correct next step is
   a **Human semantic decision pack**, plus a parallel research-owner decision on
   which unit/cell to pursue.
5. `R1`/`R2` remain **semantically undefined**. Codex MUST NOT implement them,
   and no placeholder or reuse of `regime-sliced-edge-v1` /
   `cycle-agreement-v1` was created.

## 2. Baseline

| Item | Value |
|---|---|
| Branch / HEAD | `master` / `26130fa` |
| A2 commits | `4d0ec44` (contract), `8585326` (implementation) |
| A2-CLOSURE commit | `26130fa` (qualification persistence boundary) |
| Recalibration commit | `dde4007` (post-A2 reconciliation) |
| Frozen Zone | **ZERO-DIFF** |
| Working tree | pre-existing user WIP only (untouched) |
| Real run | `data/foundation_runs/vs02b-h03` (BTC/USDT 1h, 1000 real klines) |

## 3. Governing Guidance Read

| Document | What it settles for this recalibration |
|---|---|
| `docs/governance/2026-09-sigforge-development-roadmap.md` | the phase model A to J; **PHASE C exit** and **PHASE D preconditions** (the decisive text) |
| `docs/governance/2026-09-sigforge-development-constitution.md` | precedence; Human-owned semantics |
| `docs/governance/2026-09-ai-development-anti-drift-protocol.md` | no silent scope widening; WIP treated as user property |
| `docs/governance/2026-09-research-audit-protocol.md` | evidence and claims must be auditable |
| `docs/governance/2026-09-research-qualification-and-planes.md` | B2/B3: Claim Plane owns `sample_n` / `200` / `3`; Qualification references it |
| `docs/governance/2026-09-research-unit-admission-contract-v1.md` and `...-artifact-schema-v1.md` | tiered RU identity; LOCK required before downstream references |
| `docs/governance/KNOWN-AMBIGUITIES.md` | D-1 canonical (IC point semantics); AMB-002 / AMB-003 remain OPEN |
| `docs/governance/FORBIDDEN-SHORTCUTS.md` | threshold and identity shortcut bans |
| `docs/governance/CHANGE-LEDGER.md` | D-1, HG-D-1, HG-C1-1, STOP-7, DEC-CERTAUTH history |
| `docs/system-reconstruction/00-project-master/SIGFORGE-PROJECT-MASTER-CONTEXT.md` | navigation; Updates 1-6 record A1/A2 |
| `docs/system-reconstruction/` index, `11-vs02a/`, `11-vs02b/`, `12-vs02c/`, `13-a2-directional-claim/`, `14-post-a2/` | slice evidence used below |

## 4. Current Mainline

```text
Research → Evidence → Claim → Qualification → [PHASE C → D GATE] → Candidate
→ EvidencePackage → Certification → Authority → StrategyDecision → D7 → TradeIntent
→ Policy/Risk/HITL → C06 → C07 → C08 → OMS → Binance → ExecutionTruth
→ EconomicSample → Evaluation/Evolution
```

| Layer | Mark | Basis |
|---|---|---|
| Research (data to evidence) | `REAL / VERIFIED` | byte-verified dataset, real run, `RESEARCH_OOS_EDGE` |
| Claim (IC + Directional) | `REAL / VERIFIED` (directional), `PARTIAL` (IC) | A2: real verdicts `NOT_CLAIMED` / `FALSIFIED`; IC path intact but needs a 10-symbol/4h panel |
| Qualification | `REAL / VERIFIED`, outcome `NOT_QUALIFIED` | producer + store + verifier, honest stop |
| Candidate | `SEMANTICALLY BLOCKED` | PHASE D preconditions + `QUALIFIED` hard requirement |
| EvidencePackage | `SEMANTICALLY BLOCKED (upstream)` | needs a Candidate; plus `evidence_gate_passed` (22 bps) |
| Certification | `NOT RUN` (never entered) | entry needs package + economic binding |
| Authority | `NOT AUTHORIZED` | human-only grant; needs `CERTIFIED` |
| StrategyDecision / D7 / TradeIntent | `PARTIAL` (VS-01A/B offline) | execution spine; out of scope here |
| C06/C07/C08/OMS/Binance | `NOT AUTHORIZED` | no live path |
| ExecutionTruth / EconomicSample | `NOT IMPLEMENTED` | zero fills (by design) |
| Evaluation/Evolution | `PARTIAL` | generic OUTCOME wiring; no canonical feedback edge |

## 5. Qualification Frontier

### A - CLOSED / verified

```text
OOS boundary + criterion artifact   CLOSED (A2 contract + measurement artifact)
Directional Claim (type+direction)  CLOSED, implemented, real-data verified
Claim binding (run/evidence/seq)    CLOSED (fail-closed, exact-match)
Qualification producer              CLOSED (build_qualification_result, unchanged)
Qualification persistence + verify  CLOSED (A2-CLOSURE: store + round-trip)
claim to qualification to stop      CLOSED (machine-visible NO_CANDIDATE → NOT_BUILT → NOT_RUN)
```

### B - Semantic debt (Human-owned)

| Item | Status | Evidence |
|---|---|---|
| `R1` robustness | **DEFERRED, semantically undefined** | no criterion definition in code or governance; only the run-defined `criterion/robustness.json` |
| `R2` replication | **DEFERRED, semantically undefined** | no independent-segment / dataset-separation contract; `cycle-agreement-v1` is same-dataset |
| H03 Research Unit identity / LOCK / FINAL classification | **unresolved** | `H03-direct-no-unit`; `no_unit_lock.json` forbids reading its hash as a LOCK |
| H03 `production_hypothesis_id` / `StrategyDefinition` | **undefined** | mapping record and evidence identity carry `"no-production-counterpart"`; no canonical H03 StrategyDefinition |
| multiplicity `VERIFIED` production semantics | **undefined** | see section 8 |

### C - Engineering debt (not automatically the next slice)

```text
multiplicity VERIFIED producer        (unlocks nothing until R1/R2 exist)
canonical H03 StrategyDefinition      (identity-owned first)
package / downstream seams            (unreachable until QUALIFIED)
29 execution-plane failures           (OUT-OF-SCOPE, different mainline)
```

## 6. R1 / R2

```text
R1 robustness  = semantic decision missing   (NOT "contract closed, producer missing")
R2 replication = semantic decision missing   (NOT "contract closed, producer missing")
Codex MUST NOT implement R1/R2.
```

Evidence: no governance document defines either criterion. The roadmap's PHASE C
outputs mention "multiplicity accounting" but never define robustness or
replication semantics; the only artefacts are run-defined
(`build_criterion_artifacts` gives `regime-sliced-edge-v1` and
`cycle-agreement-v1`), both non-canonical by the reconciliation. A producer
cannot be written without inventing the semantics, which the STOP rules forbid.
No placeholder was created.

## 7. H03

| Question | Answer |
|---|---|
| H03 canonical identity closed? | **No** |
| Research Unit identity closed? | **No** - no tracked Admission/LOCK; the tiered identity contract exists but was never applied to H03 |
| Is `production_hypothesis_id = "no-production-counterpart"` transient, designed, or unresolved? | it is the **designed default for a unit with no production counterpart**, but the decision to keep H03 without one, and what a counterpart would be, is **unresolved** |
| Does the `StrategyDefinition` that Candidate needs exist? | **No** canonical H03 StrategyDefinition |
| Is that a semantic or engineering gap? | **semantic/identity-owned first**; the producer tail is engineering |
| Owner | **Human governance owner** (identity semantics) |

No H03 StrategyDefinition, production hypothesis identity or ResearchRequirement
identity was created.

## 8. Multiplicity

```text
METHOD closed      : Holm step-down (RG-06, Human Gate 2026-09-17) + existing
                     one_sided_p_value (P5-A explicitly accepts i.i.d. normal)
ENFORCEMENT closed : correction_required = tests_conducted > 1 (RG-05, CHG-2026-09-018)
FAMILY closed      : M1-A - LONG + SHORT share one declared attempt/hypothesis family
PRODUCTION SEMANTICS of "VERIFIED" : NOT CLOSED
```

Consequence at the producer level: `evaluate_multiplicity` can return
`NOT_REQUIRED`, `BLOCKED`, `DECLARED` or `COMPUTED`, but never `VERIFIED`; and
`build_qualification_result` maps only `VERIFIED` / `NOT_REQUIRED` to `PASS`. So a
multi-direction unit (m >= 2 by M1-A) can never PASS the multiplicity criterion
through the existing producer.

**Distinction confirmed:** "the method is closed" is not the same as "the
`VERIFIED` production semantics is closed". What counts as independent
verification of a correction is not defined by any governance document.

**No `VERIFIED` was invented**, and it is not the next slice: a `VERIFIED`
producer would not unlock `QUALIFIED` while `R1`/`R2` are `NOT_RUN`.

## 9. Candidate Boundary

| Requirement | Kind |
|---|---|
| `QUALIFIED` status | closed contract, **but currently unreachable** (real negative result + R1/R2) |
| store-resident, verifiable qualification | **closed** (A2-CLOSURE satisfies this mechanically) |
| `research_unit_ref` match | closed contract; H03's value exists but its **identity** is unresolved |
| `hypothesis_ref` match | closed contract (`H03`) |
| `production_hypothesis_id == hypothesis_ref` | **missing identity** (`"no-production-counterpart"`) |
| `StrategyDefinition` bound to the hypothesis | **missing producer** (and identity-owned) |
| evidence identity binding | closed contract (exactly one matching `evidence_ref`) |

```text
Net: Candidate is blocked by SEMANTIC/IDENTITY debt plus a real negative result,
not by an implementation gap Codex may close. Nothing was fabricated.
```

## 10. EvidencePackage Boundary

| Item | Assessment |
|---|---|
| `evidence_gate_passed` (`ci_low >= 22 bps`) | **downstream gate**, and a genuine Phase D precondition (roadmap PHASE D: "22 bps net-edge contract satisfied for the claimed cell") |
| `ci_low = -25.9431` (directional long leg) | **real measurement**, NOT an engineering problem to fix; the 22 bps value must not be touched |
| candidate binding | upstream blocker (no Candidate) |
| qualification reference | satisfied mechanically (A2-CLOSURE) |
| economic binding | upstream precondition (no fills) |

## 11. Certification Boundary

```text
Certification = NOT_RUN  because  Certification was NEVER ENTERED
                 (no Candidate AND no EvidencePackage)
```

It is **not** "entered and rejected by a criterion" (that would be a
`NOT_CERTIFIED` decision artefact). The entry would additionally require a
verified qualification reference, a verified `DIRECTIONAL_TRADE_EDGE` evidence
type (HG-04), and the P0-6 canonical economic binding as a precondition.

## 12. Authority Boundary

`production_strategy_authority.grant(...)` requires, in code: a **`CERTIFIED`**
`CertificationDecision` (`CERTIFICATION_NOT_CERTIFIED` otherwise), a matching
candidate, an explicit `strategy_definition`, an effective window, and a
non-empty human `granted_by`. It is **human-owned**; nothing downstream of
Certification may be inferred from a mechanically produced Candidate.

## 13. Execution Boundary

```text
StrategyDecision / D7 / TradeIntent / C06 / C07 / C08 / OMS / Binance /
ExecutionTruth / REAL_TRADING_ELIGIBLE : UNCHANGED, no new evidence
VS-01A/B : PARTIAL (offline/mocked)   VS-01C : mocked roundtrip
VS-01D   : NOT PROVEN, STOP-BEFORE-ORDER
```

The 29 pre-existing execution-plane failures are **OUT-OF-SCOPE ENGINEERING
DEBT** for the research mainline: no governing document re-promotes VS-01C/D to a
current mainline blocker, and this recalibration must not reopen them.

## 14. Semantic Debt

```text
S1  R1 robustness criterion undefined                      -> Human
S2  R2 replication criterion undefined                     -> Human
S3  H03 Research Unit identity / LOCK / FINAL class        -> Human
S4  H03 production-hypothesis identity + StrategyDefinition-> Human (identity)
S5  multiplicity "VERIFIED" production semantics           -> Human (if stricter than a recompute)
```

## 15. Engineering Debt

```text
E1  multiplicity VERIFIED producer            (blocked on S5; unlocks nothing before S1/S2)
E2  canonical H03 StrategyDefinition          (blocked on S3/S4)
E3  package / downstream wiring for directional (blocked on QUALIFIED)
E4  29 execution-plane failures               (OUT-OF-SCOPE, separate mainline)
```

None of E1-E3 can advance the mainline today: each is downstream of an
unresolved semantic or identity item.

## 16. Architecture Frontier

| Layer | Current State | Canonical Producer | Blocker | Blocker Type | Human Decision? | Next Action |
|---|---|---|---|---|---|---|
| Dataset | REAL/VERIFIED | L1 dataset builders | none | — | no | — |
| ReplayManifest | REAL/VERIFIED | L1 replay builder | none | — | no | — |
| ResearchRun | REAL/VERIFIED | `build_canonical_research_run` | none | — | no | — |
| Evidence | REAL/VERIFIED | `build_directional_evidence` / `build_evidence` | none | — | no | — |
| Claim | PASS (directional) | claim plane + `directional_claim.py` | none | — | no | maintain |
| Qualification | NOT_QUALIFIED | `build_qualification_result` (plus store via A2-CLOSURE) | R1/R2 undefined | semantic | **yes** | Human decision |
| Candidate | NOT_CREATED | `form_candidate` | Phase D preconditions: LOCK + 22 bps + QUALIFIED | semantic + real data | **yes** | Human decision |
| EvidencePackage | NOT_CREATED | `build_evidence_package_from_alpha_evidence` | upstream Candidate; `evidence_gate_passed` | downstream gate | no (code) | blocked |
| Certification | NOT_RUN | `evaluate_evidence_package` | never entered; needs package + economic binding | upstream | no | blocked |
| Authority | NOT AUTHORIZED | `production_strategy_authority.grant` | needs CERTIFIED + human grant | human gate | **yes** | — |
| StrategyDecision | PARTIAL | `production_strategy_decision` | offline-only evidence | engineering (other mainline) | no | out of scope |
| TradeIntent | PARTIAL | `strategy_decision_to_intent` | offline-only | engineering (other mainline) | no | out of scope |
| Execution | NOT AUTHORIZED | C06/C07/C08 | — | authorization | **yes** | — |
| ExecutionTruth | NOT IMPLEMENTED | — | zero fills | data / authority | yes | — |
| EconomicSample | NOT IMPLEMENTED | `economic_lifecycle` | zero fills | data / authority | yes | — |
| Evaluation/Evolution | PARTIAL | `EvolutionService` (OUTCOME) | no canonical feedback edge | engineering / semantic | yes (eventually) | later phase |

## 17. Candidate Next Slices

**A - Human semantic decision pack** (recommended)

```text
what : decision-ready definitions for S1 R1, S2 R2, S3/S4 H03 identity +
       production counterpart + StrategyDefinition ownership, S5 multiplicity
       VERIFIED semantics
why now : they are the only things gating the mainline; nothing else moves
why not code : the precondition requires semantics closed; none of them is
Human decision : YES (this IS the deliverable's purpose)
Frozen Zone / execution spine : untouched
```

**B - multiplicity engineering (`VERIFIED` producer)**

```text
why tempting : easy, and the code path is short
why not now  : S5 (what independent verification means) is undefined, and it
               unlocks nothing while S1/S2 keep QUALIFIED unreachable
Human decision : YES first
```

**C - H03 identity / StrategyDefinition closure**

```text
why now : Candidate needs it
why not now : the identity decision is Human-owned (admitting/amending/LOCK-ing a
              unit is a governance act); Codex must not mint it
Human decision : YES
```

**D - Candidate boundary engineering**

```text
why not now : blocked by QUALIFIED (S1/S2) and by S3/S4
```

**E - Certification foundation**

```text
why not now : strictly downstream; requires a passing cell, a Candidate and an
              economic binding (no fills implies NOT_AVAILABLE)
```

**F - Research (find a cell that clears the Phase D bar under a LOCKed unit)**

```text
why relevant : the 22 bps Phase D precondition is a real-data gate; the current
               H03 cell measures -3.93 bps, so the only way to Phase D is a
               different, passing, LOCKed research unit
why not now  : unit admission/LOCK is Human-owned (S3) and the research owner
               must choose the cell
Human decision : YES
```

## 18. Recommended Next Step

```text
Recommended Next Step = HUMAN DECISION (no engineering slice is legitimate yet)
```

| Field | Value |
|---|---|
| **Goal** | Produce a decision-ready pack for S1-S5 so the PHASE C to D preconditions can be met on a future unit/cell. |
| **Inputs** | this report; `A2-DIRECTIONAL-CLAIM-CONTRACT.md`; the A2/A2-CLOSURE artefacts; RU Admission Contract v1 and Artifact Schema v1; roadmap PHASE C/D |
| **Existing producers** | none needed (analysis only) |
| **Minimal changes** | none (a document, not a code change) |
| **Tests** | none |
| **Expected state transition** | none; the mainline stays at the PHASE C to D gate until the Human decides |
| **Why now** | every candidate engineering slice is downstream of an unresolved semantic or identity item |
| **Why not another slice** | B/C/D/E are blocked or unlock nothing; F requires the same Human decisions |
| **STOP conditions** | if satisfying a decision required changing 22/17/50/200x3, Certification, D7/C06-C08/OMS, R1/R2 without a Human decision, an identity, a Human Gate, or synthetic economic evidence, STOP |

## 19. Human Decision Required

```text
Decision needed : S1 R1 robustness definition · S2 R2 replication definition ·
                  S3 H03 Research Unit identity/LOCK/FINAL classification ·
                  S4 H03 production-hypothesis identity + StrategyDefinition
                  ownership · S5 multiplicity "VERIFIED" production semantics
Why needed      : these are the only items gating PHASE C to D; each is a
                  semantic/identity choice, not an implementation detail
Not decidable by code : the criterion definitions, the unit identity/LOCK, the
                  production counterpart, the verification semantics
                  (inventing them = new governance by code)
Downstream unlock : Candidate (PHASE D) then EvidencePackage then Certification
                  then Authority then StrategyDecision, once a measured cell also
                  clears the 22 bps claim contract
```

Not reported as Human decisions: the 22 bps bar (a measurement, not a choice),
the execution plane (not authorised), and AMB-002 / AMB-003 (open, but not on
this path).

## 20. STOP Conditions Checked

```text
governance semantics change            NONE
R1/R2 redefinition or implementation   NONE (explicitly refused)
new identity / new Human Gate          NONE
22 / 17 / 50 / 200x3 change            NONE
Certification / D7 / C06-C08 / OMS     NONE
Binance entry / synthetic economics    NONE
code / test / contract changes         NONE
Frozen Zone diff                       NONE
```

## 21. Final Verdict

```text
POST-A2 RECALIBRATION = COMPLETE

Current Mainline   : late PHASE C (Research Qualification), at the PHASE C to D gate
Current Frontier   : Qualification reached a real NOT_QUALIFIED verdict and is
                     canonical-store resident; Candidate is the next node and is gated
Semantic Blockers  : S1 R1 · S2 R2 · S3 H03 identity/LOCK · S4 production
                     hypothesis + StrategyDefinition · S5 multiplicity VERIFIED
Engineering Blockers: E1 VERIFIED producer · E2 H03 StrategyDefinition ·
                     E3 package wiring (all downstream of the semantic blockers)
Human Decision Required : yes, S1-S5 (plus the research-owner choice of a passing cell)
Recommended Next Slice  : NONE (engineering). Recommended next step = Human decision pack.
Do Not Touch       : R1/R2 implementation · H03 identity minting · 22/17/50/200x3 ·
                     Certification / D7 / C06-C08 / OMS · execution spine ·
                     Frozen Zone · the 29 out-of-scope execution-plane failures

Frozen Zone        : ZERO-DIFF
Code Changes       : NONE
Test Changes       : NONE
Governance Changes : NONE
Push               : NOT DONE
```
