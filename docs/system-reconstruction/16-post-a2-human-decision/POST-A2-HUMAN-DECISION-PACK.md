# Post-A2 Human Decision Pack

> **Type:** read-only Human Decision Pack. It analyses and documents; it decides
> nothing. No code, test, contract, governance, threshold or identity change.
> **Baseline:** `master` @ `26130fa` + the (uncommitted) recalibration report,
> 2026-09-30. Frozen Zone ZERO-DIFF.
> **Status of every item below:** `HUMAN DECISION REQUIRED`. No recommended
> answers are given, because none may be inferred from current governance.

---

## 1. Executive Summary

```text
Engineering Slice = NONE
Human Decision    = REQUIRED
Mainline          = PHASE C → PHASE D GATE
```

1. Everything the research mainline can do without new semantics is done: real
   data → real verdict → Qualification → canonical store → existing certification
   path → honest `NO_CANDIDATE / NOT_BUILT / NOT_RUN`.
2. PHASE D is gated by five Human-owned semantic/identity items (`S1`–`S5`) plus
   one research-owner choice (`R-OWNER`). None is an engineering gap.
3. Two of them (`S1`, `S2`) are not global thresholds at all: the qualification
   criteria are defined **per Research Unit in its frozen evaluation contract**,
   which is declared at LOCK. That ties `S1`/`S2` to `S3`.
4. `22 bps` is **not** a decision item: it is the existing PHASE D precondition
   (`roadmap PHASE D`: "22 bps net-edge contract satisfied for the claimed cell").
   The current H03 cell measures `LONG = -3.9335 bps`, `SHORT = FALSIFIED`, and
   those facts are preserved as-is.

## 2. Current Mainline

```text
Research → Evidence → Claim → Qualification → [PHASE C → D GATE] → Candidate
→ EvidencePackage → Certification → Authority → StrategyDecision → D7
→ TradeIntent → Policy/Risk/HITL → C06 → C07 → C08 → OMS → Binance
→ ExecutionTruth → EconomicSample → Evaluation/Evolution
```

```text
Dataset/Replay/ResearchRun/Evidence   REAL / VERIFIED
Claim (directional)                   REAL / VERIFIED  (LONG NOT_CLAIMED, SHORT FALSIFIED)
Qualification                         REAL  (NOT_QUALIFIED; store-resident)
Candidate and everything below        BLOCKED by S1-S5 + the 22 bps prerequisite
```

## 3. Governance Sources

| Source | Role for this pack |
|---|---|
| `docs/governance/2026-09-sigforge-development-roadmap.md` | phase model; **PHASE C exit** and **PHASE D preconditions** |
| `docs/governance/2026-09-sigforge-development-constitution.md` | precedence; Human-owned semantics |
| `docs/governance/2026-09-ai-development-anti-drift-protocol.md` | no scope widening; WIP is user property |
| `docs/governance/2026-09-research-audit-protocol.md` | auditability of evidence/claims |
| `docs/governance/2026-09-research-qualification-and-planes.md` | B2/B3 ownership of the Claim Plane |
| `docs/governance/2026-09-research-unit-admission-contract-v1.md` | tiered identity; `evaluation_contract` REQUIRED **at LOCK / immutable** |
| `docs/governance/2026-09-research-unit-artifact-schema-v1.md` (the file named `…-admission-artifact-schema-v1.md` in the command does not exist under that name) | `admission.json` (Tier 1, `BOUNDARY_ONLY`/`PENDING_IDENTITY`) vs `lock.json` (Tier 2, `FROZEN`/`FINAL`) |
| `docs/governance/KNOWN-AMBIGUITIES.md` | D-1 canonical; AMB-002/AMB-003 OPEN (not on this path) |
| `docs/governance/FORBIDDEN-SHORTCUTS.md` | threshold/identity shortcut bans |
| `docs/governance/CHANGE-LEDGER.md` | D-1, HG-D-1, HG-C1-1, STOP-7, DEC-CERTAUTH, RG-05/RG-06 |
| `docs/system-reconstruction/15-post-a2-mainline/POST-A2-MAINLINE-RECALIBRATION.md` | the frontier this pack elaborates |
| `docs/system-reconstruction/14-post-a2/A2-CLOSURE-IMPLEMENTATION.md` | the store/stop evidence |
| `docs/system-reconstruction/13-a2-directional-claim/` | approved contract + implementation |

## 4. S1 — R1 Robustness Semantics

| Field | Content |
|---|---|
| **Current Truth** | `criterion_results.robustness = NOT_RUN`. The only artefact is the run-defined `criterion/robustness.json` (`method = regime-sliced-edge-v1`), computed LONG-side-only on the same dataset with the 22 bps bar internally, and verified by existence + sha256 only. |
| **Existing Governance** | Roadmap PHASE C lists "multiplicity accounting" among outputs but **never defines robustness**. `2026-09-research-qualification-and-planes.md` lets Qualification "combine … any other existing qualification requirement" without defining one. RUAC v1 requires a per-unit `evaluation_contract` at LOCK / immutable; the producer's docstring calls the criteria "unit-level frozen evaluation contract" items. |
| **Closed Semantics** | (a) that a `robustness` criterion exists with statuses `PASS/FAIL/NOT_RUN`; (b) that `NOT_RUN` is fail-closed and blocks `QUALIFIED`; (c) that criterion artefacts are existence+sha256 verified, never semantically inspected. |
| **Unknown Semantics** | robustness **object**; **input population**; **subgroups / partitions** (regimes? time slices? parameter perturbations?); **statistic**; **acceptance condition**; **minimum evidence**; **independence requirement**; **provenance requirement**. |
| **Human Decision Required** | all eight dimensions above, and whether the criterion is defined **globally** or **per unit at LOCK** (the contract shape suggests the latter). |
| **Forbidden Shortcut** | adopting `regime-sliced-edge-v1` as canonical (LONG-only, same-dataset, 22 bps-internal, hash-only verification); inventing thresholds; placeholder criteria. |
| **Downstream Impact** | `robustness` can never PASS ⇒ `build_qualification_result` can never return `QUALIFIED` ⇒ PHASE D unreachable. |

## 5. S2 — R2 Replication Semantics

| Field | Content |
|---|---|
| **Current Truth** | `criterion_results.replication = NOT_RUN`. The only artefact is `criterion/replication.json` (`method = cycle-agreement-v1`) = **same dataset split into thirds**. |
| **Existing Governance** | No governance document defines replication. `scripts/h_xsec_4h_replication.py` is the only genuine independent-replication pattern, but `CHG-2026-09-016` item (9) reclassified h_xsec as **research-only, `AUTHORITY=NONE`**. |
| **Closed Semantics** | that a `replication` criterion exists; `NOT_RUN` is fail-closed; artefact integrity is checked mechanically. |
| **Unknown Semantics** | replication **object**; **independent segment** definition; **dataset separation**; **replication identity**; **statistic**; **acceptance condition**; **minimum number of replications**; **provenance**. |
| **Human Decision Required** | all eight dimensions, plus whether "same-dataset thirds" is permitted as any part of the criterion (currently it is **NOT canonical**). |
| **Forbidden Shortcut** | calling same-dataset thirds "independent replication"; canonicalising `cycle-agreement-v1` or `h_xsec_4h_replication.py`. |
| **Downstream Impact** | identical to S1: `replication = NOT_RUN` ⇒ `QUALIFIED` unreachable ⇒ PHASE D unreachable. |

## 6. S3 — H03 Research Unit Identity

| Question | Current truth |
|---|---|
| Research Unit admission exists? | **No** |
| Admission artifact exists? | **No** — `docs/research/` contains no H03 artifact (0 hits); the run root has only a local `no_unit_lock.json` |
| LOCK exists? | **No** — `no_unit_lock.json` states no LOCK exists and that its carried hash must not be read as one |
| FINAL classification exists? | **No** (`classification_state` would only become `FINAL` at LOCK) |
| `research_unit_ref` canonical? | the literal `H03-direct-no-unit` is used consistently, but it is a **marker for "no unit"**, not an admitted unit |
| `production_hypothesis_id` | `"no-production-counterpart"` (in the run's hypothesis mapping record and the evidence identity) |

```text
Human Decision Required:
  whether H03 is formally admitted as the Research Unit for any downstream
  candidate path, and if so which existing governance actions are required
  (Tier 1 admission boundary; Tier 2 LOCK with hypothesis identity triple,
  timeframes, dataset refs/fingerprint, evaluation_contract, human-confirmed
  classification; FINAL classification)
```

| Field | Content |
|---|---|
| **Closed Semantics** | the tiered identity procedure itself (RUAC v1 + Artifact Schema v1) and the rule that downstream artifacts may cite only post-LOCK frozen identity. |
| **Forbidden Shortcut** | minting identity, LOCK, FINAL classification, a new namespace, or a `ResearchRequirement` identity; reinterpreting the existing document hash as a LOCK. |
| **Downstream Impact** | Candidate's `research_unit_ref` match and PHASE D's "LOCKed identity and FINAL classification" precondition. |

## 7. S4 — Production Hypothesis / StrategyDefinition

| Question | Current truth |
|---|---|
| Why `"no-production-counterpart"`? | the hypothesis mapping record declares no production counterpart for the H03 research hypothesis; it is the designed default, not a placeholder value |
| Why does Candidate require `production_hypothesis_id == hypothesis_ref`? | `form_candidate` binds the evidence identity to the qualification hypothesis (fail-closed provenance); the identity object's production field is the only such binding available |
| Does a legitimate `StrategyDefinition` exist? | **No** canonical H03 `CanonicalStrategyDefinition` (contract requires `strategy_lineage_id`, `strategy_version`, `decision_definition`, `feature_dependency_identity`, and `source_hypothesis_ref`) |
| Who owns this semantic decision? | **Human governance owner** (hypothesis/strategy identity), because the definition is the production-expression of a unit's frozen hypothesis identity |

```text
Human Decision Required:
  whether H03 should have a production counterpart at all; if yes, who defines
  its canonical identity and the StrategyDefinition that binds to it
```

| Field | Content |
|---|---|
| **Forbidden Shortcut** | creating a `production_hypothesis_id`, a `StrategyDefinition`, or a binding identity by inference. |
| **Downstream Impact** | Candidate eligibility (`EVIDENCE_HYPOTHESIS_MISMATCH` today) and, later, Authority's `strategy_definition` requirement. |

## 8. S5 — Multiplicity `VERIFIED` Production Semantics

```text
CLOSED   : Holm method (RG-06, Human Gate 2026-09-17)
CLOSED   : correction_required = tests_conducted > 1 (RG-05, CHG-2026-09-018)
CLOSED   : family definition = declared attempt/hypothesis family (M1-A)
CLOSED   : p-value input = existing one_sided_p_value, i.i.d. normal (P5-A)
NOT CLOSED : the production semantics of the VERIFIED status
```

| Question (Human Decision Questions only) | Why it is Human-owned |
|---|---|
| What fact(s) may set multiplicity to `VERIFIED`? | the status vocabulary exists (`MULTIPLICITY_STATUSES`) but no governance text defines the qualifying fact |
| Who verifies? | an independent verifier is implied by the name; nothing defines the actor |
| What is the object of verification? | corrected statistics? the family enumeration? the ledger reconciliation? |
| Is independent recomputation required? | not defined |
| Is an independent producer required? | not defined (and no producer emits `VERIFIED` today) |
| Is an independent artefact required? | not defined |
| May the same code path recompute and self-declare? | not defined — and the STOP rules forbid assuming yes |
| How is it bound to the claim family? | family identity is closed, but the verification binding is not |

| Field | Content |
|---|---|
| **Current Truth** | for H03: `tests_conducted = 2`, `enumerated_attempt_count = 1`, status `DECLARED`, criterion `NOT_RUN`. |
| **Forbidden Shortcut** | implementing `DECLARED → VERIFIED`; declaring `VERIFIED` after a simple recomputation; inventing a producer. |
| **Downstream Impact** | the multiplicity criterion for any multi-direction unit (m ≥ 2) can never PASS until this is defined. |

## 9. Research Owner / Passing Cell Decision

```text
RESEARCH OWNER DECISION
  Current truth : H03 LONG = -3.9335 bps · SHORT = FALSIFIED
  Consequence   : H03 cannot satisfy the existing 22 bps PHASE D prerequisite
```

The next candidate path requires a **new, genuinely researched cell that
satisfies the existing 22 bps contract**, attached to a **legitimately LOCKed
Research Unit**. The pack records only that the Human research owner must choose:
Research Unit · Strategy / hypothesis · symbol / dataset scope · cell.

```text
NOT performed here: starting research; hunting "the most profitable" strategy;
modifying the research protocol; adjusting 22 bps / cost / sample / CI / threshold.
```

## 10. Unified Decision Matrix

| ID | Decision | Current Truth | Why Human-Owned | Decision Needed | Codex Action Now |
|---|---|---|---|---|---|
| S1 | R1 robustness | UNDEFINED | criterion semantics | Human definition | NONE |
| S2 | R2 replication | UNDEFINED | criterion semantics | Human definition | NONE |
| S3 | H03 Research Unit | UNLOCKED, no admission artifact | identity / admission | Human decision | NONE |
| S4 | production counterpart + StrategyDefinition | UNDEFINED | identity / StrategyDefinition | Human decision | NONE |
| S5 | multiplicity `VERIFIED` | UNDEFINED | verification semantics | Human definition | NONE |
| R-OWNER | future passing cell | H03 fails 22 bps | research ownership | choose next unit/cell | NONE |

## 11. Dependency Graph

```text
S1 / R1 ─┐
S2 / R2 ─┴→ Qualification (robustness & replication criteria)
S5      ──→ multiplicity criterion PASS / Qualification
S3 / S4 ──→ Candidate eligibility (identity + strategy definition)

Passing Cell (R-OWNER) → 22 bps PHASE D prerequisite → Candidate
   → EvidencePackage → Certification → Authority → …
```

```text
Until these semantics/identities are decided there is NO legitimate next
engineering implementation. Every candidate engineering slice is downstream of
an undecided item, and S1/S2 are additionally tied to a unit LOCK (S3).
```

## 12. Forbidden Shortcuts

```text
adopt regime-sliced-edge-v1 as canonical robustness
adopt cycle-agreement-v1 / same-dataset thirds as canonical replication
canonicalise h_xsec_4h_replication.py (research-only, AUTHORITY=NONE)
implement R1 / R2 without a Human definition
implement DECLARED → VERIFIED, or self-declare VERIFIED after recomputation
mint H03 identity / LOCK / FINAL classification / namespace
create production_hypothesis_id / StrategyDefinition / binding identity
lower or reinterpret 22 bps · 17 bps · n>=50 · 200x3
modify cost / sample / CI / window / seed / bootstrap R / direction
create Candidate / EvidencePackage / Certification / Authority
synthesise EconomicSample or fills
```

## 13. Exact Human Decisions Required

```text
D-S1 : define the robustness criterion (object, population, subgroups, statistic,
       acceptance condition, minimum evidence, independence, provenance), and say
       whether it is global or per-unit-at-LOCK.
D-S2 : define the replication criterion (object, independent segment, dataset
       separation, replication identity, statistic, acceptance condition, minimum
       replications, provenance), and whether same-dataset thirds are allowed.
D-S3 : decide whether H03 is admitted as a Research Unit for downstream candidate
       paths, and authorise the corresponding admission/LOCK/classification acts.
D-S4 : decide whether H03 has a production counterpart, and who owns its canonical
       identity and StrategyDefinition.
D-S5 : define what makes multiplicity VERIFIED (actor, object, independence,
       producer, artefact, binding) — or explicitly leave it undefined.
D-OWNER : choose the next Research Unit / strategy / dataset scope / cell to be
       researched toward the existing 22 bps PHASE D prerequisite.
```

## 14. Post-Decision Engineering Frontier

Recorded for planning only; nothing here is authorised now.

```text
after D-S1/D-S2 : robustness / replication producers + validators (per unit)
after D-S5      : a multiplicity VERIFIED producer with the decided semantics
after D-S3/D-S4 : H03 (or the new) research-unit identity, LOCK and
                  StrategyDefinition binding, then Candidate formation
after D-OWNER   : a real research run whose cell satisfies the 22 bps contract
then            : EvidencePackage → Certification → Authority (each still gated)
```

```text
Certification / D7 / C06-C08 / OMS / real orders remain unauthorised regardless
of the above; no economic synthesis is permitted at any point.
```

## 15. Final Verdict

```text
HUMAN DECISION REQUIRED

Engineering Slice = NONE
Mainline          = PHASE C → PHASE D GATE

Frozen Zone        : ZERO-DIFF
Code Changes       : NONE
Test Changes       : NONE
Governance Changes : NONE
Contract Changes   : NONE
Threshold Changes  : NONE
Identity Created   : NONE
Commit             : NOT AUTHORIZED (none made)
Push               : NOT DONE
```
