# Research Unit Artifact Schema v1 (B1)

> **Type:** Governance artifact schema / template (no runtime, no code)
> **Date (UTC):** 2026-09-14
> **Status:** ADOPTED (Human Decision B1, 2026-09-14)
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` > this schema.
> This schema **instantiates** the contract; it never introduces a second semantics.

## 1. Purpose and scope

This document is the canonical schema and template for the three artifacts of one
Research Unit. It exists so the first concrete Research Unit can be admitted with
a uniform, auditable artifact shape instead of an ad-hoc one.

~~~text
in scope : layout, field classes, serialization and hashing semantics, templates,
           instantiation rules, manual validation checklist
out of scope : runtime enforcement, registries, databases, CLIs, code of any kind
~~~

It resolves Phase B preflight blocker **B1** only. It creates no Research Unit.

## 2. Canonical layout

~~~text
docs/research/<research_unit_id>/
    preregistration.md   human-readable research commitment
    admission.json       Human Admission decision snapshot
                         (identity_state = BOUNDARY_ONLY, classification_state = PENDING_IDENTITY)
    preregistration.v2.md  revised spec — present only after an APPROVED amendment
                           (preregistration.md is never edited)
    amendments/            append-only Pre-Discovery Amendment records
        <NNN>-<slug>.json
    lock.json            post-LOCK immutable identity / fingerprint snapshot
                         (identity_state = FROZEN, classification_state = FINAL)
~~~

Identity is declared in two stages (Contract v1 sections 2.2 / 2.3, Human
Decision A): the admission record carries the Tier 1 governance boundary only;
the hypothesis identity triple (plus timeframe, dataset and evaluation contract)
is declared and frozen in `lock.json`. Classification follows the same timing
(Contract v1 section 3.0): it is derived from the triple, so it is declared at
LOCK and never asserted at admission.

Research evidence and data live in a separate Research Unit evidence namespace
(never inside `docs/research/`), and never inside Phase13, Experiment 0, OMS,
Layer 5 or production execution namespaces.

Placeholder tokens used throughout this schema — never ship them as real values:

~~~text
<RESEARCH_UNIT_ID>   <sha256>   <iso8601-utc>   <git-head-sha>
<TBD-AT-LOCK>        <TBD-BY-HUMAN>
~~~

## 3. preregistration.md — responsibilities

The Human-readable research commitment. It must state, in prose plus explicit
key/value blocks, at least:

| Section | Content |
|---|---|
| hypothesis | the falsifiable economic hypothesis, direction, and invalidation condition — declared in full only after Discovery; before LOCK the section states the intended search boundary |
| identity | at admission: the governance boundary (unit id, scope). At LOCK: `hypothesis_family_id`, `factor_family_ids[]`, `strategy_logic_fingerprint` |
| timeframe | `research_timeframe` and `strategy_timeframe` (distinct fields, never merged) — declared at LOCK |
| universe | market, venue, symbols, contract type |
| dataset identity | dataset refs, intended window, expected bars/rows — frozen at LOCK |
| evidence roles | one role per dataset: `ALPHA_EVIDENCE | CONTEXT | EXECUTION_COST | TCA | EXPLORATORY` — assigned at LOCK |
| OOS contract reference | `claim_plane` / `claim_policy_v1` + hash; never re-stated thresholds |
| evaluation contract | entry, exit, split, cost model, multiplicity method — declared at LOCK |
| success criterion | what counts as a qualifying result |
| failure condition | the explicit endpoint at which the unit fails |
| budget | `tests_conducted_max` and any exploration budget |
| lineage | `parent_unit_id`, `predecessor_ids[]` (may be null); any pre-comparison context is recorded as context only, never as a classification |

A preregistration authored at admission MAY mark sections that will be completed
at LOCK with the single defined marker `[LOCK:FIELD]` plus the field name. That
marker is a statement about declaration timing, not a value: it is forbidden in
any declared field of `admission.json` or `lock.json`.

## 4. admission.json — responsibilities and fields

The Human Admission decision snapshot. It records what was decided, by whom, and
the **Tier 1 governance boundary** that decision binds. Every key below is
derived from Research Unit Admission Contract v1 sections 2.2, 2.3, 5.1, 6 and 7.

Tier 2 hypothesis identity is declared at LOCK (section 5). Tier 2 keys MUST be
**absent** from this file — not null, not empty, not a sentinel.

| Field | Class | Mutable after LOCK |
|---|---|---|
| `schema_version` | REQUIRED (`"ru-admission-v1"`) | no |
| `research_unit_id` | REQUIRED / human | no |
| `parent_unit_id`, `predecessor_ids[]` | REQUIRED (may be null) / human | no |
| `identity_state` | REQUIRED / derived (`BOUNDARY_ONLY`) | no |
| `classification_state` | REQUIRED / derived (`PENDING_IDENTITY`) | no |
| `data_universe` (market, venue, symbols) | REQUIRED / human | no |
| `claim_boundary` | REQUIRED / human | no |
| `failure_condition` | REQUIRED / human | no |
| `budget{tests_conducted_max, ...}` | REQUIRED / human | no |
| `oos_contract_ref{name, version, hash}` | REQUIRED / human + derived hash | no |
| `prereg_spec_path` | REQUIRED / human | no |
| `baseline_git_head` | REQUIRED / derived | no |
| `created_at_utc`, `admitted_at_utc` | REQUIRED / derived | no |
| `human_decision` | REQUIRED / human (`APPROVED`, `REJECTED`, `DEFERRED`, `SUPERSEDED`) | no |
| `approver` | REQUIRED / human (no human timestamp input) | no |
| `recorded_at_utc` | REQUIRED / SYSTEM-GENERATED Formal Recording Time (system-only; UTC canonical format; write-once; no manual input; no backfill; not decision time; not message-arrival time) | no |
| `lock_state` | REQUIRED / derived (`NOT_LOCKED` at admission) | no |
| `spec_sha256` | REQUIRED / derived | no |
| `admission_sha256` | REQUIRED / derived (self-excluded hash, section 5.3) | no |
| `expected_evidence` | OPTIONAL / human (prose statement of the intended evidence) | append allowed |
| `notes` | OPTIONAL / human | append allowed |

Declared at LOCK instead (see section 5): `hypothesis_family_id`,
`factor_family_ids[]`, `strategy_logic_fingerprint`, `research_timeframe`,
`strategy_timeframe`, `dataset_refs[]` + `evidence_roles`, `dataset_fingerprint`,
`evaluation_contract`, `classification` (R1-R5 result), `identity_sha256`,
`locked_at_utc`.

### 4.1 admission.json template (placeholders only)

~~~json
{
  "schema_version": "ru-admission-v1",
  "research_unit_id": "<RESEARCH_UNIT_ID>",
  "parent_unit_id": null,
  "predecessor_ids": [],
  "identity_state": "BOUNDARY_ONLY",
  "classification_state": "PENDING_IDENTITY",
  "data_universe": {"market": "usdt-m-futures", "venue": "binance", "symbols": []},
  "claim_boundary": "<TBD-BY-HUMAN>",
  "failure_condition": "<TBD-BY-HUMAN>",
  "budget": {"tests_conducted_max": 0},
  "oos_contract_ref": {"name": "claim_plane", "version": "claim_policy_v1", "hash": "<sha256>"},
  "prereg_spec_path": "<path>",
  "baseline_git_head": "<git-head-sha>",
  "created_at_utc": "<iso8601-utc>",
  "admitted_at_utc": "<TBD-BY-HUMAN>",
  "human_decision": "<TBD-BY-HUMAN>",
  "approver": "<TBD-BY-HUMAN>",
  "recorded_at_utc": "<SYSTEM-GENERATED-ONLY>",
  "lock_state": "NOT_LOCKED",
  "spec_sha256": "<sha256>",
  "admission_sha256": "<sha256>"
}
~~~

The template is a shape reference for authoring, not a shippable artifact: every
`<...>` token and every `<TBD-...>` value MUST be replaced with a real value
before an admission record is created. Tier 2 keys do not appear above by design.

## 5. lock.json — responsibilities and hashing semantics

The post-LOCK immutable snapshot. Minimum content:

~~~text
lock_type           : "ru-lock-v1"
research_unit_id
identity_state      : "FROZEN"
classification_state: "FINAL"
lock_state          : "LOCKED"
locked_at_utc
--- Tier 2 hypothesis identity (declared here, immutable thereafter) ---
hypothesis_family_id
factor_family_ids[]
strategy_logic_fingerprint
research_timeframe
strategy_timeframe
dataset_refs[] {ref, evidence_role}
dataset_fingerprint
evaluation_contract
classification      : R1 / R2 / R3 / R4 / R5 derived result
identity_sha256
--- bindings carried forward from admission ---
spec_sha256
admission_sha256
baseline_git_head
human_approval      : required where the unit contract requires a LOCK Human Gate
lock_sha256
immutable           : the Research Unit Admission Contract v1 section 6 field sets
~~~

### 5.1 Canonical serialization

~~~text
S1  encoding      : UTF-8, no BOM
S2  line endings  : LF
S3  json dumps    : json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":"))
S4  json bytes    : the S3 string encoded as UTF-8
S5  hash          : sha256 hex digest, lowercase, of the S4 bytes
S6  md files      : spec_sha256 is the sha256 of the file bytes as committed
~~~

### 5.2 dataset_fingerprint

Reuse the existing helper semantics; do not define a second one:

~~~text
src/sigforge/layer7_evolution/research/governance.py :: dataset_fingerprint(manifest)
  = sha256 hex of canonical JSON of the dataset manifest (S3 + S5)
~~~

### 5.3 admission_sha256 (self-exclusion rule)

~~~text
1. take the admission.json object
2. remove the "admission_sha256" key
3. serialize per S3/S4 and hash per S5
   -> admission_sha256
This makes the hash stable against its own storage and re-serialization.
~~~

### 5.4 baseline_git_head

~~~text
baseline_git_head = git rev-parse HEAD at admission time
~~~

### 5.5 identity_sha256 and lock_sha256 (self-exclusion rules)

~~~text
identity_sha256
  1. take {hypothesis_family_id, factor_family_ids, strategy_logic_fingerprint,
           research_timeframe, strategy_timeframe}
  2. serialize per S3/S4 and hash per S5

lock_sha256
  1. take the lock.json object
  2. remove the "lock_sha256" key
  3. serialize per S3/S4 and hash per S5

Both hashes are stable against storage and re-serialization. Downstream
artifacts (validation, claim, qualification, candidate, certification) cite
lock_sha256 / identity_sha256; a Tier 1 boundary may never be cited in their
place.
~~~

## 5A. amendments/<NNN>-<slug>.json — Pre-Discovery Amendment (PDA)

Contract v1 section 6.1 defines the mechanism; this section defines the artifact.
A PDA is the **only** permitted change between admission and Discovery START and
may change **only** `discovery_window_days`.

| Field | Class |
|---|---|
| `schema_version` | REQUIRED (`"ru-amendment-v1"`) |
| `amendment_id` | REQUIRED / human (`PDA-001`, `PDA-002`, …; unit-scoped) |
| `research_unit_id` | REQUIRED / must equal the admitted unit |
| `amends` | REQUIRED / `{artifact: "admission.json", admission_sha256: <original>}` |
| `field` | REQUIRED / `"discovery_window_days"` (the only permitted value) |
| `old_value`, `new_value` | REQUIRED / integers (days) |
| `reason` | REQUIRED / human |
| `impact_assessment` | REQUIRED / `{storage, statistical, validation, claim_plane, certification, identity}` |
| `spec_transition` | REQUIRED / `{supersedes_spec_path, supersedes_spec_sha256, active_spec_path, active_spec_sha256}` |
| `preconditions` | REQUIRED / `{admission_approved, discovery_started, lock_absent, hypothesis_absent, collector_running}` |
| `human_decision` | REQUIRED / human (`APPROVED` or `REJECTED`) |
| `approver` | REQUIRED / human (no human timestamp input) |
| `recorded_at_utc` | REQUIRED / SYSTEM-GENERATED Formal Recording Time (system-only; UTC canonical format; write-once; no manual input; no backfill; not decision time; not message-arrival time) |
| `amendment_sha256` | REQUIRED / derived (canonical self-excluded hash, section 5.5 rules) |

Minimum content:

~~~text
schema_version, amendment_id, research_unit_id
amends {artifact, admission_sha256}
field = "discovery_window_days", old_value, new_value, reason, impact_assessment
spec_transition {supersedes_spec_path, supersedes_spec_sha256,
                 active_spec_path, active_spec_sha256}
preconditions {admission_approved, discovery_started, lock_absent,
               hypothesis_absent, collector_running}
human_decision, approver, recorded_at_utc (SYSTEM-GENERATED ONLY), amendment_sha256
~~~

Rules:

~~~text
1. append-only: an amendment record is immutable once written; a rejected
   amendment is recorded too, but it does not change the active spec
2. at most ONE APPROVED PDA per research_unit_id (contract v1 section 6.1);
   a second Discovery-duration change requires a new research_unit_id
3. the amendment JSON must not carry keys for validation_window_days,
   data_universe, claim_boundary, failure_condition, budget, oos_contract_ref,
   identity fields or any threshold
4. hashing follows section 5.1 (S1-S5); amendment_sha256 excludes itself
5. the revised spec is written as a NEW file (preregistration.v2.md);
   preregistration.md and admission.json are never edited
A runner or verifier resolves the active spec statically:
   no APPROVED amendment -> admission spec (prereg_spec_path / spec_sha256)
   APPROVED amendment    -> its active_spec_path / active_spec_sha256
~~~

## 6. Instantiation rules

~~~text
I1  a Research Unit directory is created ONLY after a Human Admission decision
I2  placeholders must never be shipped as final values
I3  no fabricated dataset fingerprint, no fabricated approval, no fabricated hash
I4  any change to an immutable field (contract section 6) requires a NEW
    research_unit_id: new preregistration, new admission, new Human Gate,
    new multiplicity accounting
I5  permitted after LOCK: appending hypothesis_registry_ids, appending execution
    and result artifacts, and state transitions only
I6  identity timing (Human Decision A): admission declares the Tier 1 boundary
    (identity_state = BOUNDARY_ONLY); the hypothesis identity triple, timeframe,
    dataset refs / evidence roles, dataset fingerprint and evaluation contract
    are declared at LOCK (identity_state = FROZEN); no UNKNOWN / TBD / placeholder
    / invented family id is ever used to stand in for a missing identity
I7  downstream artifacts (validation, claim, qualification, candidate,
    certification) cite lock_sha256 / identity_sha256 only
I8  classification timing (Contract v1 section 3.0): admission declares
    classification_state = PENDING_IDENTITY and omits the `classification` key;
    the R1-R5 result is derived after Hypothesis Formation from the complete
    triple and declared at LOCK with classification_state = FINAL, frozen
    together with the identity. Pre-comparison evidence (data source, universe,
    research objective, contract identity) is context only and is never recorded
    as a classification
~~~

## 7. Manual validation checklist (no code, no runtime enforcement)

~~~text
[ ] directory name equals research_unit_id exactly
[ ] admission.json validates against section 4 (all REQUIRED keys present)
[ ] admission.json declares identity_state = BOUNDARY_ONLY
[ ] admission.json declares classification_state = PENDING_IDENTITY
[ ] admission.json contains no `classification` key (derived at LOCK only)
[ ] admission.json contains NO Tier 2 key (not null, not empty, not sentinel)
[ ] no placeholder token remains in any declared field of admission.json / lock.json
[ ] pre-comparison context (if recorded) is labelled as context, not classification
[ ] oos_contract_ref carries name + version + hash and restates no threshold
[ ] spec_sha256 / admission_sha256 recomputed per section 5 at admission
[ ] lock.json declares identity_state = FROZEN with the full Tier 2 identity
[ ] lock.json declares classification_state = FINAL plus the R1-R5 result and its rationale
[ ] identity_sha256 / dataset_fingerprint / lock_sha256 recomputed per section 5 at LOCK
[ ] evidence_role assigned to every dataset_ref, exactly one role per dataset, at LOCK
[ ] lock.json immutable sets equal contract section 6 (Tier 1 + Tier 2)
[ ] Human decision carries approver (no human timestamp input) + SYSTEM-GENERATED recorded_at_utc (Formal Recording Time; UTC; write-once; no backfill)
[ ] LOCK carries human_approval where the unit contract requires a LOCK Human Gate
[ ] no Phase13 / Experiment 0 / production namespace is referenced as storage
~~~

## 8. Non-goals

~~~text
no ResearchUnit class, registry, database, CLI or runtime enforcement
no automatic admission, no automatic LOCK, no automatic promotion
no second OOS / claim / certification semantics
no real research_unit_id and no real docs/research/<id>/ in this phase
~~~
