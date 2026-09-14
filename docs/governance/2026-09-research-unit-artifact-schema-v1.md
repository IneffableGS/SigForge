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
    lock.json            post-LOCK immutable identity / fingerprint snapshot
~~~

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
| hypothesis | the falsifiable economic hypothesis, direction, and invalidation condition |
| identity | `hypothesis_family_id`, `factor_family_ids[]`, `strategy_logic_fingerprint` basis |
| timeframe | `research_timeframe` and `strategy_timeframe` (distinct fields, never merged) |
| universe | market, venue, symbols, contract type |
| dataset identity | dataset refs, intended window, expected bars/rows |
| evidence roles | one role per dataset: `ALPHA_EVIDENCE | CONTEXT | EXECUTION_COST | TCA | EXPLORATORY` |
| OOS contract reference | `claim_plane` / `claim_policy_v1` + hash; never re-stated thresholds |
| evaluation contract | entry, exit, split, cost model, multiplicity method |
| success criterion | what counts as a qualifying result |
| failure condition | the explicit endpoint at which the unit fails |
| budget | `tests_conducted_max` and any exploration budget |
| lineage | `parent_unit_id`, `predecessor_ids[]` (may be null), and R1-R5 classification intent |

## 4. admission.json — responsibilities and fields

The Human Admission decision snapshot. It records what was decided, by whom, and
the identity inputs that decision binds. Every key below is derived from
Research Unit Admission Contract v1 sections 2.2, 5.1, 6 and 7.

| Field | Class | Mutable after LOCK |
|---|---|---|
| `schema_version` | REQUIRED (`"ru-admission-v1"`) | no |
| `research_unit_id` | REQUIRED / human | no |
| `parent_unit_id`, `predecessor_ids[]` | REQUIRED (may be null) / human | no |
| `classification` | REQUIRED / human (`NEW`, `CONTINUATION`, `PARAMETER_ONLY`, `SUPERSEDED`) | no |
| `hypothesis_family_id` | REQUIRED / human | no |
| `factor_family_ids[]` | REQUIRED / human | no |
| `strategy_logic_fingerprint` | REQUIRED / derived | no |
| `research_timeframe`, `strategy_timeframe` | REQUIRED / human | no |
| `data_universe` (market, venue, symbols) | REQUIRED / human | no |
| `dataset_refs[]{ref, evidence_role}` | REQUIRED / human | no |
| `dataset_fingerprint` | REQUIRED at LOCK / derived | no |
| `expected_evidence` | REQUIRED / human | no |
| `failure_condition` | REQUIRED / human | no |
| `budget{tests_conducted_max, ...}` | REQUIRED / human | no |
| `oos_contract_ref{name, version, hash}` | REQUIRED / human + derived hash | no |
| `evaluation_contract{entry, exit, split, cost_model, multiplicity_method}` | REQUIRED / human | no |
| `baseline_git_head` | REQUIRED / derived | no |
| `created_at_utc`, `admitted_at_utc` | REQUIRED / derived | no |
| `human_decision` | REQUIRED / human (`APPROVED`, `REJECTED`, `DEFERRED`, `SUPERSEDED`) | no |
| `approver`, `decided_at_utc` | REQUIRED / human | no |
| `lock_state`, `locked_at_utc` | REQUIRED / derived | no |
| `spec_sha256` | REQUIRED / derived | no |
| `admission_sha256` | REQUIRED / derived (self-excluded hash, section 5.3) | no |
| `hypothesis_registry_ids[]` | OPTIONAL / append-only backfill before LOCK | append allowed |
| `notes` | OPTIONAL / human | append allowed |

### 4.1 admission.json template (placeholders only)

~~~json
{
  "schema_version": "ru-admission-v1",
  "research_unit_id": "<RESEARCH_UNIT_ID>",
  "parent_unit_id": null,
  "predecessor_ids": [],
  "classification": "<TBD-BY-HUMAN>",
  "hypothesis_family_id": "<TBD-BY-HUMAN>",
  "factor_family_ids": ["<TBD-BY-HUMAN>"],
  "strategy_logic_fingerprint": "<sha256>",
  "research_timeframe": "1h",
  "strategy_timeframe": "1h",
  "data_universe": {"market": "usdt-m-futures", "venue": "binance", "symbols": []},
  "dataset_refs": [{"ref": "<dataset-ref>", "evidence_role": "ALPHA_EVIDENCE"}],
  "dataset_fingerprint": "<TBD-AT-LOCK>",
  "expected_evidence": "<TBD-BY-HUMAN>",
  "failure_condition": "<TBD-BY-HUMAN>",
  "budget": {"tests_conducted_max": 0},
  "oos_contract_ref": {"name": "claim_plane", "version": "claim_policy_v1", "hash": "<TBD-AT-LOCK>"},
  "evaluation_contract": {
    "entry": "<TBD-BY-HUMAN>",
    "exit": "<TBD-BY-HUMAN>",
    "split": "<TBD-BY-HUMAN>",
    "cost_model": "<TBD-BY-HUMAN>",
    "multiplicity_method": "<TBD-BY-HUMAN>"
  },
  "baseline_git_head": "<git-head-sha>",
  "created_at_utc": "<iso8601-utc>",
  "admitted_at_utc": "<TBD-BY-HUMAN>",
  "human_decision": "<TBD-BY-HUMAN>",
  "approver": "<TBD-BY-HUMAN>",
  "decided_at_utc": "<TBD-BY-HUMAN>",
  "lock_state": "<TBD-AT-LOCK>",
  "locked_at_utc": "<TBD-AT-LOCK>",
  "spec_sha256": "<TBD-AT-LOCK>",
  "admission_sha256": "<TBD-AT-LOCK>"
}
~~~

## 5. lock.json — responsibilities and hashing semantics

The post-LOCK immutable snapshot. Minimum content:

~~~text
lock_type           : "ru-lock-v1"
research_unit_id
lock_state          : "LOCKED"
locked_at_utc
spec_sha256
dataset_fingerprint
admission_sha256
baseline_git_head
immutable          : the Research Unit Admission Contract v1 section 6 field set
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
~~~

## 7. Manual validation checklist (no code, no runtime enforcement)

~~~text
[ ] directory name equals research_unit_id exactly
[ ] admission.json validates against section 4 (all REQUIRED keys present)
[ ] no placeholder token remains in any shipped field
[ ] classification recorded together with the R1-R5 rationale
[ ] evidence_role assigned to every dataset_ref, exactly one role per dataset
[ ] oos_contract_ref carries name + version + hash and restates no threshold
[ ] spec_sha256 / dataset_fingerprint / admission_sha256 recomputed per section 5
[ ] lock.json immutable set equals contract section 6
[ ] Human decision carries approver + decided_at_utc
[ ] no Phase13 / Experiment 0 / production namespace is referenced as storage
~~~

## 8. Non-goals

~~~text
no ResearchUnit class, registry, database, CLI or runtime enforcement
no automatic admission, no automatic LOCK, no automatic promotion
no second OOS / claim / certification semantics
no real research_unit_id and no real docs/research/<id>/ in this phase
~~~
