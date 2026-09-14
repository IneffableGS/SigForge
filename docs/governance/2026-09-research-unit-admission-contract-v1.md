# Research Unit Admission Contract v1

> **Type:** Research governance contract
> **Date (UTC):** 2026-09-14
> **Status:** v1 — ADMITTED by Human Gate (H1–H9 recorded 2026-09-14)
> **Scope:** research entry / identity / admission / lock. **Not** an alpha engine.
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` > this contract.
> This contract never overrides the Frozen Zone, the Claim Policy, or threshold invariants.

---

## 1. Purpose

A Research Unit (RU) is a **research governance boundary and evidence identity
container**. It records one auditable research commitment: which hypothesis
family is tested, on which data, under which evaluation contract, with which
failure condition, approved by whom.

It exists so a new line of research can enter the existing chain legally:

~~~text
Research Unit
  -> hypothesis_registry        (G1)
  -> validation_runner          (G4)
  -> claim plane                (G5)
  -> authority / gate           (G6)
  -> lifecycle governance       (G8)
  -> candidate / certification  (G7)
~~~

It is **not** an alpha engine, research engine, database, candidate engine,
certification engine, OMS, Layer 5, or trading system.

---

## 2. Identity

### 2.1 Root identity

`research_unit_id` is the **root identity of the research evidence chain only**.
It is not a universal SigForge identifier and must not be used as one.

The gap it closes (FACT): validation rows carry only `hypothesis_id`
(`src/sigforge/layer7_evolution/alpha/validation_runner.py`); claim submissions
are keyed by `hypothesis_id` (`alpha/oos_split.py::check_freeze_conflict`);
certification artifacts carry only `final_state`
(`governance/checks/governance_state.py::_validate_cert_artifacts`). Nothing in
the repository today proves that an experiment, a dataset and a candidate belong
to the same research line.

### 2.2 Field classes

| Field | Class |
|---|---|
| `research_unit_id` | REQUIRED / immutable / fingerprinted |
| `prereg_spec_path`, `spec_sha256` | REQUIRED / immutable |
| `hypothesis_family_id` | REQUIRED / immutable / fingerprinted |
| `factor_family_ids[]` | REQUIRED / immutable |
| `strategy_logic_fingerprint` | REQUIRED / immutable |
| `research_timeframe`, `strategy_timeframe` | REQUIRED / immutable |
| `data_universe` (market / venue / symbols) | REQUIRED / immutable |
| `dataset_fingerprint` | REQUIRED at LOCK / immutable |
| `evidence_roles` (per dataset) | REQUIRED / immutable |
| `oos_contract_ref` (name + version + hash) | REQUIRED / immutable (reference only) |
| `evaluation_contract` | REQUIRED / immutable |
| `failure_condition` | REQUIRED / immutable |
| `budget` (incl. `tests_conducted_max`) | REQUIRED / immutable after LOCK |
| `parent_unit_id`, `predecessor_ids[]` | REQUIRED (may be `null`) |
| `classification` | REQUIRED / human-supplied / immutable |
| `created_at_utc`, `admitted_at_utc`, `baseline_git_head` | REQUIRED |
| `owner`, `approver`, `human_decision`, `decided_at_utc` | REQUIRED / human-supplied |
| `lock_state`, `locked_at_utc` | REQUIRED / derived |
| `snapshot_timeframe` | runtime provenance — NOT part of RU identity |
| `execution_observation_timeframe` | FUTURE architecture item (no implementation) |

---

## 3. Classification Rules R1–R5

Comparison is performed against every CLOSED / KILLED unit in the repository, on
the triple:

~~~text
(hypothesis_family_id, factor_family_ids, strategy_logic_fingerprint)
~~~

### R1 — identical triple

All three identical to a CLOSED/KILLED unit with only `research_unit_id`
changed: **classification = CONTINUATION**. An identifier change alone never
creates a new unit, and a CLOSED/KILLED line must not be revived by renaming.

### R2 — disjoint triple

All three differ: **classification = NEW** is permitted. Human Admission is
still mandatory.

### R3 — partial / near match

Human decides `CONTINUATION` or `NEW` and must record the reason plus the
multiplicity impact.

### R4 — parameter-only change

Changing only parameter / window / threshold / `top_n` / sample interval can
never produce a NEW unit. It is a rerun or variant of the same line and must be
accounted for in multiplicity.

### R5 — dataset is not identity

Changing dataset, time window, or symbol count does not by itself change line
identity.

### 3.1 Decision matrix

| Situation | Classification | Human Gate |
|---|---|---|
| R1 triple identical | CONTINUATION (rename rejected) | required to record; cannot be bypassed |
| R2 triple disjoint | NEW | required |
| R3 partial overlap | CONTINUATION or NEW | required; reason + multiplicity recorded |
| R4 parameter only | not NEW | rerun/variant only; multiplicity required |
| R5 dataset/window/symbol change | no change | none (identity unchanged) |

---

## 4. Admission States

RU adds **one artifact-level state machine** and duplicates no existing
lifecycle:

~~~text
PROPOSED -> ADMITTED -> LOCKED -> ACTIVE -> {QUALIFIED | FAILED | KILLED | CLOSED}
~~~

Existing lifecycles remain authoritative and unchanged:

| Lifecycle | Owner | States |
|---|---|---|
| Hypothesis | `alpha/hypothesis_registry.py` + LifecycleLedger | backlog → validating → passed → shadow → small_capital → production → killed |
| Experiment admission | `experiments/store.py` + `experiments/guard.py` | APPROVED + status events |
| Alpha | `alpha/lifecycle_governance/registry.py` | research → shadow → live → suspended → retired |
| Claim | `alpha/claim_policy.py` + `alpha/oos_split.py` | complete windows / insufficiency / verdict |
| Candidate & Certification | certification artifacts + `governance/checks/governance_state.py` | artifact consistency |

RU states describe only: whether this research commitment is approved, frozen,
running, and how it ended.

---

## 5. Required Artifact (H7)

Per-unit governance root:

~~~text
docs/research/<research_unit_id>/
    preregistration.md
    admission.json
    lock.json
~~~

Canonical field classes, templates, serialization and hashing semantics for these
three artifacts are defined in
`docs/governance/2026-09-research-unit-artifact-schema-v1.md` (B1, 2026-09-14).
This contract remains the authority for *what* must be recorded; the schema is
the authority for *how* it is shaped.

Research evidence and data must not be mixed into Phase13, Experiment 0, OMS,
Layer 5, or production execution namespaces. A separate Research Unit evidence
namespace is required when data storage is needed.

### 5.1 `admission.json` minimum content

~~~text
research_unit_id, parent_unit_id, predecessor_ids[], classification
hypothesis_family_id, factor_family_ids[], strategy_logic_fingerprint
research_timeframe, strategy_timeframe, data_universe
dataset_refs[] {ref, evidence_role}
expected_evidence, failure_condition, budget
oos_contract_ref {name, version, hash}
evaluation_contract {entry, exit, split, cost_model, multiplicity_method}
baseline_git_head, created_at_utc, admitted_at_utc
human_decision, approver, decided_at_utc
lock_state, locked_at_utc, spec_sha256, admission_sha256
~~~

---

## 6. Immutable Fields (H3)

Immutable once LOCKED:

~~~text
research_unit_id, prereg_spec_path, spec_sha256
hypothesis_family_id, factor_family_ids[], strategy_logic_fingerprint
research_timeframe, strategy_timeframe, data_universe, dataset_fingerprint
evidence_roles, oos_contract_ref, evaluation_contract
failure_condition, budget
parent_unit_id, predecessor_ids[], classification
created_at_utc, admitted_at_utc, baseline_git_head
owner, approver, human_decision, lock_state, locked_at_utc
~~~

**Change rule:** any change to an immutable field requires a **new
`research_unit_id`** — new preregistration, new admission, new Human Gate, new
multiplicity accounting. This mirrors the existing project rule
(`docs/research/2026-09-06-h-bbo-cd-btcusdt-h6-preregistration.md`, LOCK
section).

Permitted after LOCK: appending `hypothesis_registry_ids`, appending execution
and result artifacts, and state transitions — none of which alter the fields
above.

---

## 7. Human Gate (H4)

~~~text
PROPOSAL -> HUMAN REVIEW -> DECISION -> LOCK
~~~

Decision set: `APPROVED | REJECTED | DEFERRED | SUPERSEDED`.

| Rule | Statement |
|---|---|
| REJECTED id reuse | a REJECTED `research_unit_id` must never be re-enabled; restart requires a new id |
| DEFERRED | may be resubmitted, but must be re-confirmed and re-locked |
| SUPERSEDED | must preserve lineage (`predecessor_ids`) |
| Self-approval | AI must never approve its own Research Unit |
| Recorded decision | `approver`, `decided_at_utc`, `human_decision` are mandatory |

Review is not "a glance": the decision must be an auditable record inside
`admission.json`. This mirrors the fail-closed precedent in
`src/sigforge/experiments/guard.py` (store-backed admission, `status=APPROVED`,
non-empty approver, fingerprint match).

---

## 8. LOCK Semantics

~~~text
spec_sha256         = sha256(preregistration.md)
dataset_fingerprint = sha256(canonical(dataset manifest))
admission_sha256    = sha256(canonical(immutable subset of admission.json))
baseline_git_head   = repository HEAD at admission
~~~

Any runner must verify these four values before producing evidence; any mismatch
fails closed (no run, no artifact). Precedent: the
`PREREG / LOCK / EXPECTED_FP / SPEC_SHA` assertion pattern already used by
existing cryptohftdata research units.

---

## 9. Old-Alpha Reuse / Revival Rule

Prior finding (FACT): `1H RULE-BASED ALPHA LINE = CLOSED` is a
**document-level decision record**
(`docs/research/2026-09-08-1h-rule-based-alpha-line-closure.md`) with **no
runtime enforcement**. R1–R5 are therefore the operational defence.

~~~text
timeframe alone never establishes line identity.
Identity is the (hypothesis_family, factor_family, strategy_logic) triple.
~~~

A new unit sharing any element of the triple with a CLOSED line is R3 and
requires an explicit Human classification. Parameter-only variance is R4 and is
never NEW.

---

## 10. Evidence Roles (H5)

Taxonomy: `ALPHA_EVIDENCE | CONTEXT | EXECUTION_COST | TCA | EXPLORATORY`.

| Role | May support claim / certification as alpha evidence |
|---|---|
| `ALPHA_EVIDENCE` | YES (still subject to G4/G5) |
| `CONTEXT` | NO |
| `EXECUTION_COST` | NO |
| `TCA` | NO |
| `EXPLORATORY` | NO |

Defaults and constraints:

~~~text
BBO / Trade      = CONTEXT
CONTEXT          != ALPHA_EVIDENCE
EXECUTION_COST   != ALPHA_EVIDENCE
TCA              != ALPHA_EVIDENCE
~~~

`EXECUTION_COST` and `TCA` may only be claimed with provider-backed venue-cost
evidence (`alpha/research/governance.py::venue_cost_verified_from_provider`
fails closed on any `None` spread). Implicit role upgrade is forbidden, and a
dataset may hold only one role within a Research Unit.

---

## 11. OOS Contract Reference (H6 — fail-closed, thresholds unchanged)

A Research Unit **references** the claim plane and never redefines it:

~~~text
oos_contract_ref = {
  "name": "claim_plane",
  "version": "claim_policy_v1",
  "hash": sha256(canonical thresholds),
  "components": ["alpha/claim_policy.py", "alpha/measure.py",
                 "alpha/cycle_boundary.py", "alpha/claim_verdict.py"],
  "legacy_components": ["alpha/oos_split.py (35-day calendar utility)"]
}
~~~

Ownership of OOS thresholds remains with `src/sigforge/layer7_evolution/alpha/`.

Forbidden in this phase: changing `35d`, `200`, or `3`; creating a second OOS
policy; guessing the meaning of `sample_n`; using an RU to bypass Claim Policy.

### 11.1 Settled semantics (D4, 2026-09-14)

~~~text
sample_n          = number of daily IC points of one evidence run
sample_counts[i]  = IC-series length of evidence run i
1 IC point        = one daily bucket IC
min_samples=200   = minimum daily IC-point count per qualifying OOS cycle
min_oos_cycles=3  = minimum number of qualifying OOS cycles
OOS cycle identity= CycleLedger ADVANCED (fallback: hypothesis terminal event)
~~~

The 35-day calendar utility in `alpha/oos_split.py` is **legacy and
non-authoritative**: it has no production caller and is not the OOS cycle
identity. Renaming it or `ClaimVerdict.complete_windows` is deferred to Phase 2
(D3).

### 11.2 Planning constraint (D2) — not a threshold

~~~text
>= 200 qualifying daily IC points per OOS cycle AND >= 3 qualifying cycles
=> ~>= 200 qualifying calendar days per cycle
=> ~>= 600 qualifying calendar days in total when cycles do not overlap

CAUTION: "~600 days" is a planning estimate. It is NOT a dataset threshold and
must never be restated as a frozen limit.
~~~

### 11.3 Status

AMB-001 is **CLOSED** (classification FALSE ALARM; secondary DOCUMENTATION
CLARIFICATION) per D1, on evidence recorded in
`docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md`. The
`35 / 200 / 3 / 1d` values remain unchanged.

### 11.4 Research Qualification and plane separation

How Research Qualification relates to the authoritative Claim Plane (B2), and how
the claim plane requirement (`>= 200` daily IC points per qualifying cycle AND
`>= 3` qualifying cycles) stays separate from the certification plane
requirement (`>= 50`, unchanged) is defined in
`docs/governance/2026-09-research-qualification-and-planes.md`.

---

## 12. Existing-Code Integration

| Question | Verdict |
|---|---|
| New `ResearchUnit` class | NOT NEEDED |
| New registry / database | NOT NEEDED (v1) |
| New CLI | NOT NEEDED |
| New governance check | APPROVED IN PRINCIPLE / NOT NOW (H8) — Phase 2 Human Gate; no runtime enforcement in this phase |
| Modifying existing gates or thresholds | FORBIDDEN |

Enforcement for v1 is **artifact-based**: preregistration + immutable
fingerprints + Human Gate + the existing lifecycles.

---

## 13. Candidate / Certification Boundary

~~~text
Research Unit = scope. It never promotes.
~~~

An RU does not create a candidate, does not alter `CERTIFIED_CANDIDATE = NONE`,
and does not touch `REAL_TRADING_ELIGIBLE`. Promotion remains exclusively with
the existing authority/certification path and its Human Gates.

---

## 14. TradeIntent Timeframe (H9)

Recorded as a **future architecture item** only. `TradeIntent` has no
`timeframe` field (`src/sigforge/contracts/intent.py`). No change to
`TradeIntent`, Policy, OMS, Layer 5, or the execution spine in this phase.

| Clock | Location |
|---|---|
| research timeframe | RU identity (immutable) |
| strategy timeframe | RU identity (immutable) |
| snapshot timeframe | runtime (`SnapshotQuery.timeframe`) |
| execution observation timeframe | future architecture item |

---

## 15. Explicit Non-Goals

No new alpha/research engine; no RU class, database, CLI, or runtime; no
threshold or claim policy change; no candidate or certification change; no
`TradeIntent` / OMS / Layer 5 change; no Phase13 or Experiment 0 coupling; no
trading.

---

## 16. Authority and Revision

Amendments require a Human Gate plus a Change Ledger entry
(`docs/governance/CHANGE-LEDGER.md`) with evidence and rollback. Any conflict
with `docs/architecture/constitution.md` or an Accepted ADR is resolved in their
favour; record the conflict rather than silently reconciling it.
