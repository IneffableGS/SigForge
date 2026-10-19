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

### 2.2 Field classes — two declaration tiers

Identity is declared in **two tiers with distinct declaration stages** (Human
Decision A, 2026-09-14). A field must hold a real value **at its stage**; before
that stage it is **absent from the artifact** — absence is not a placeholder, and
`UNKNOWN` / `TBD` / `TODO` / `<...>` are never permitted in any declared field.

**Tier 1 — Unit governance boundary (declared at ADMISSION, immutable)**

| Field | Class |
|---|---|
| `research_unit_id` | REQUIRED / immutable / fingerprinted |
| `parent_unit_id`, `predecessor_ids[]` | REQUIRED (may be `null`) |
| `classification_state` | REQUIRED / derived (`PENDING_IDENTITY` at admission) |
| `data_universe` (market / venue / symbols) | REQUIRED / immutable |
| `claim_boundary` | REQUIRED / immutable |
| `failure_condition` | REQUIRED / immutable |
| `budget` (incl. `tests_conducted_max`) | REQUIRED / immutable after LOCK |
| `oos_contract_ref` (name + version + hash) | REQUIRED / immutable (reference only) |
| `prereg_spec_path`, `spec_sha256` | REQUIRED at ADMISSION / immutable |
| `created_at_utc`, `admitted_at_utc`, `baseline_git_head` | REQUIRED |
| `owner`, `approver`, `human_decision` | REQUIRED / human-supplied (no human timestamp input) |
| `recorded_at_utc` | REQUIRED / SYSTEM-GENERATED Formal Recording Time (system-only; no human input; no backfill; write-once) |
| `lock_state` | REQUIRED / derived (`NOT_LOCKED` at admission) |
| `identity_state` | REQUIRED / derived (`BOUNDARY_ONLY` at admission) |

> Timestamp Removal Amendment (H03, human-approved): `decided_at_utc` is removed
> from future canonical governance and must not be requested from Human.
> `recorded_at_utc` is the sole future formal recording timestamp:
> SYSTEM-GENERATED at formal recording landing (UTC, canonical format,
> write-once; retries and reprints must not overwrite it). It is not Human
> decision time, not message-arrival time, and not a Human-origin time; it must
> not be human-supplied and must not be backfilled. Historical records carrying
> legacy `decided_at_utc` values stay frozen (no migration, deletion, backfill,
> or reinterpretation as `recorded_at_utc`).

**Tier 2 — Hypothesis identity (declared at LOCK, immutable thereafter)**

| Field | Class |
|---|---|
| `hypothesis_family_id` | REQUIRED at LOCK / immutable / fingerprinted |
| `factor_family_ids[]` | REQUIRED at LOCK / immutable |
| `strategy_logic_fingerprint` | REQUIRED at LOCK / immutable |
| `research_timeframe`, `strategy_timeframe` | REQUIRED at LOCK / immutable |
| `dataset_refs[]` + `evidence_roles` | REQUIRED at LOCK / immutable |
| `dataset_fingerprint` | REQUIRED at LOCK / immutable |
| `evaluation_contract` | REQUIRED at LOCK / immutable |
| `classification` | REQUIRED at LOCK / human-confirmed / immutable |
| `identity_sha256` | REQUIRED at LOCK / derived |
| `locked_at_utc` | REQUIRED at LOCK / derived |

**Not part of RU identity**

| Field | Class |
|---|---|
| `snapshot_timeframe` | runtime provenance — NOT part of RU identity |
| `execution_observation_timeframe` | FUTURE architecture item (no implementation) |

### 2.3 Identity declaration stages (Decision A)

~~~text
Admission : establishes the Research Unit governance identity boundary (Tier 1);
            the hypothesis identity triple is NOT fabricated here, and no final
            classification is asserted (classification_state = PENDING_IDENTITY).
Discovery : produces the observations from which a hypothesis may be formed.
Hypothesis: forms the real hypothesis_family_id / factor_family_ids[] /
            strategy_logic_fingerprint / timeframe / evaluation contract.
Classify  : compares the complete triple against historical lines and derives
            the R1-R5 result; Human decision where section 3.1 requires it.
LOCK      : writes the Tier 2 identity plus the classification and freezes them
            (identity_state = FROZEN, classification_state = FINAL,
             identity_sha256 and lock_sha256 recorded).
~~~

Consequences:

~~~text
1. qualification, candidate and certification artifacts may reference ONLY the
   post-LOCK frozen identity (via lock_sha256 / identity_sha256); a Tier 1
   boundary is never a substitute for a hypothesis identity
2. a Tier 2 field MUST NOT appear in admission.json in any form (not null, not
   empty, not a sentinel) — it is omitted until LOCK
3. Tier 2 fields remain fingerprinted and immutable once LOCKED; any later change
   is a new research_unit_id (section 6)
4. this section reconciles the timing requirement of this contract with unit
   contracts that (per their own frozen text) form the hypothesis after
   Discovery and freeze features/thresholds/signals at LOCK
5. classification follows the same timing: it is derived from the triple and can
   therefore only be final at LOCK; `PENDING_IDENTITY` is a declaration-timing
   state, never a classification value (section 3)
~~~

---

## 3. Classification Rules R1–R5

Comparison is performed against every CLOSED / KILLED unit in the repository, on
the triple:

~~~text
(hypothesis_family_id, factor_family_ids, strategy_logic_fingerprint)
~~~

### 3.0 Classification timing (Decision A extension, 2026-09-14)

The classification is **derived from the Tier 2 triple**, and that triple does not
exist until LOCK. A final classification therefore cannot be asserted at
admission. The declaration stage is tracked by a single state field:

~~~text
classification_state = PENDING_IDENTITY   declared at ADMISSION
classification_state = FINAL              declared at LOCK
~~~

`PENDING_IDENTITY` is a **declaration-timing state, not a classification value**.
The only classification values remain the R1-R5 results below; there is no second
parallel classification system, and no `provisional_classification` /
`final_classification` pair.

Consequences:

~~~text
1. at ADMISSION the `classification` key is ABSENT from admission.json
   (not null, not empty, not a sentinel) — the same absence rule as Tier 2 identity
2. evidence available at admission (data source, universe, research objective,
   contract identity) may be recorded as PRE-COMPARISON CONTEXT only; it may
   never be recorded or reported as a classification
3. the classification is derived after Hypothesis Formation, by comparing the
   complete triple against historical lines, and confirmed at the LOCK Human Gate
4. qualification, candidate and certification may reference only a FINAL
   classification, i.e. one frozen together with the identity at LOCK
~~~

### R1 — identical triple

All three identical to a CLOSED/KILLED unit with only `research_unit_id`
changed: **classification = CONTINUATION**. An identifier change alone never
creates a new unit, and a CLOSED/KILLED line must not be revived by renaming.
Recorded at LOCK; a Human decision is required to continue that line.

### R2 — disjoint triple

All three differ: **classification = NEW** is permitted. Human Admission is
still mandatory (as the Tier 1 gate, which precedes the triple). The
classification itself is recorded at LOCK and confirmed at the LOCK Human Gate.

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

| Situation | Classification (declared at LOCK) | Human Gate |
|---|---|---|
| R1 triple identical | CONTINUATION (rename rejected) | required; cannot be bypassed |
| R2 triple disjoint | NEW | LOCK gate confirms the recorded result |
| R3 partial overlap | CONTINUATION or NEW | required; reason + multiplicity recorded |
| R4 parameter only | PARAMETER_ONLY (never NEW) | rerun/variant only; multiplicity required |
| R5 dataset/window/symbol change | no classification change | none (identity unchanged; recorded as a note) |

Before Hypothesis Formation the only admissible state is
`classification_state = PENDING_IDENTITY`; it is not a row of this matrix and must
never be reported as one of R1-R5.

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

### 4.1 Discovery window accounting (clean UTC days)

The Discovery duration (`discovery_window_days`, section 6.1) is counted in
**clean UTC calendar days**, never in elapsed 24h blocks, wall-clock hours,
process uptime or heartbeat counts.

**Predicate authority (unchanged, not redefined here).** The clean-day predicate
is the unit contract's Discovery clean-day definition
(`docs/research/2026-09-05-btc-only-current-data-contract-draft.md` sections 7
and 7A), recorded as governed ledger rules for the unit. For H-BBO-CD:

~~~text
clean day = complete UTC day with
              sealed manifest
              heartbeat continuity
              coverage audit PASS
              clock PASS
              storage watermark not THROTTLE / PAUSED
              WORM integrity
~~~

~~~text
predicate version : clean-day-v1   (pinned; any semantic change needs a new version)
implementation    : src/sigforge/layer7_evolution/research/clean_day.py
                    research plane, pure functions, no IO / registry / CLI / service
~~~

**Counting rules.**

~~~text
1  one UTC calendar day contributes at most one count
2  fail-closed: any missing, unknown or non-PASS signal -> NOT a clean day
3  a non-clean day is never repaired, re-sealed or reinterpreted; it is recorded
   with its reason and excluded from the clean counter (contract section 7)
4  counting starts at the authorized Discovery Start boundary; when no boundary
   is authorized nothing is counted (NO_DISCOVERY_START_BOUNDARY)
5  days excluded by governance (historical context / exploratory days) never
   enter the window
6  no automatic extension and no early stop: the window completes when the clean
   count reaches `discovery_window_days`; a shortfall stays NOT_COMPLETE
7  no result dependence: performance, PnL, IC and signal values are not inputs
   to the predicate or the count
8  Validation accounting is separate and unchanged (contract section 10)
9  the target is resolved statically, exactly like the active spec (section 6.1):
   no APPROVED amendment -> the admission spec's duration; APPROVED amendment ->
   the amended `discovery_window_days` (H-BBO-CD: 60 -> 30 via PDA-001)
~~~

Non-clean days are listed with reasons so the Discovery-budget decision
(contract section 19: "Discovery budget exhausted -> STOP") stays a Human Gate.
This contract defines no numeric non-clean budget.

**Signal vocabulary (existing producers, cited).**

~~~text
sealed manifest   bookticker day manifest seal             -> sealed / unsealed
heartbeat         DiscoveryObservation.heartbeat_status    -> "HEALTHY"
clock             DiscoveryObservation.clock_status        -> "SYNCED"
data integrity    DiscoveryObservation.data_integrity_status -> "PASS"
coverage audit    l1_acquisition per-symbol verdict        -> "PASS" / "FAIL"
storage watermark bookticker disk_watermark.classify()     -> SAFE / WARNING /
                                                              THROTTLE / PAUSED
~~~

Translation from that vocabulary into the predicate is explicit and fail-closed
(only the exact literals above are accepted; anything else fails the day).

**Clock PASS semantics (Gate 2 clock contract — Human adjudication 2026-09-15).**

~~~text
requirement    : local UTC clock offset <= 1.0 s relative to a trusted NTP/UTC
                 reference
not a criterion: the forward network latency of an exchange HTTP request — a slow
                 exchange request is never clock drift and must never fail a
                 correct local clock
evidence       : a measured local clock offset, taken against the current active
                 time source by the operating system's NTP client; the
                 `clock_status = SYNCED` literal requires that measured offset
                 evidence to exist
not sufficient : the time service merely running, a zero leap indicator, or
                 stratum > 0 are prerequisite / evidence context only and are
                 never on their own a clock PASS
recorded only  : RTT-like quantities (root delay, root dispersion, sample timing)
                 may be recorded for audit and are NOT thresholds
threshold      : 1.0 s, unchanged; this clarification introduces no
                 consecutive-pass count, no sample count and no stability window
implementation : src/sigforge/layer1_data/sources/bookticker/utc_drift.py
                 (predicate `UTC_OFFSET_CHECK`; fail-closed — unreadable status,
                 unmet prerequisite or unmeasurable offset yield UNKNOWN, never
                 PASS)
~~~

This states the semantics of the existing `clock PASS` predicate item only. It
changes no other clean-day item, no threshold, and no state machine, and it
introduces no runtime enforcement beyond the existing fail-closed collector gate.

Non-goals: no ResearchUnit class, no registry, no database, no CLI, no runtime
resolver, no automatic Discovery start and no automatic LOCK. The Discovery
Start boundary remains a separate Human Gate (section 7).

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
identity_state            = BOUNDARY_ONLY
classification_state      = PENDING_IDENTITY
research_unit_id, parent_unit_id, predecessor_ids[]
data_universe {market, venue, symbols}
claim_boundary, failure_condition, budget
oos_contract_ref {name, version, hash}
prereg_spec_path, spec_sha256
baseline_git_head, created_at_utc, admitted_at_utc
human_decision, approver
recorded_at_utc (SYSTEM-GENERATED Formal Recording Time; system-only, no human input, no backfill)
lock_state, admission_sha256
~~~

Tier 2 identity fields (hypothesis family, factor families, strategy logic,
timeframes, dataset refs / evidence roles, dataset fingerprint, evaluation
contract) are **absent** from admission.json and are declared at LOCK
(`lock.json`, section 8, and the Artifact Schema). The `classification` key is
absent for the same reason (section 3.0): it is derived from the triple and is
declared at LOCK together with it.

---

## 6. Immutable Fields (H3)

Immutable **from admission** (Tier 1):

~~~text
research_unit_id, parent_unit_id, predecessor_ids[]
data_universe, claim_boundary, failure_condition, budget
oos_contract_ref, prereg_spec_path, spec_sha256
created_at_utc, admitted_at_utc, baseline_git_head
owner, approver, human_decision
recorded_at_utc (SYSTEM-GENERATED Formal Recording Time; write-once; no human input; no backfill)
~~~

Immutable **from LOCK** (Tier 2):

~~~text
hypothesis_family_id, factor_family_ids[], strategy_logic_fingerprint
research_timeframe, strategy_timeframe
dataset_refs[], evidence_roles, dataset_fingerprint
evaluation_contract, classification, identity_sha256
locked_at_utc, lock_state
~~~

Stage markers (`identity_state`, `classification_state`) move with their stage:
`BOUNDARY_ONLY` / `PENDING_IDENTITY` at admission, `FROZEN` / `FINAL` at LOCK.

**Change rule:** any change to an immutable field requires a **new
`research_unit_id`** — new preregistration, new admission, new Human Gate, new
multiplicity accounting. This mirrors the existing project rule
(`docs/research/2026-09-06-h-bbo-cd-btcusdt-h6-preregistration.md`, LOCK
section).

Permitted after LOCK: appending `hypothesis_registry_ids`, appending execution
and result artifacts, and state transitions — none of which alter the fields
above.

### 6.1 Pre-Discovery Amendment (PDA) — minimal carve-out

The **only** permitted change between admission and Discovery START. It exists
because unit contracts treat the Discovery duration as a Human-selectable
parameter decided *before* START (for H-BBO-CD:
`docs/research/2026-09-05-btc-only-current-data-contract-draft.md` section 7 plus
`docs/audits/2026-09-05-btc-only-current-data-feasibility/report.md` section 12
item 4: "Discovery 长度 60d（或批准其他 D；D 决定后不可改）"), while the spec that
carries that value is admission-immutable under section 6.

~~~text
only amendable field : discovery_window_days
everything else      : unchanged by PDA (see the not-in-scope list below)
~~~

**Admission bindings stay immutable.** A PDA never rewrites them:

~~~text
research_unit_id, parent_unit_id, predecessor_ids[]
data_universe, claim_boundary, failure_condition, budget, oos_contract_ref
prereg_spec_path, spec_sha256          <- spec_sha256 stays the ADMISSION-time (v1) hash, forever
created_at_utc, admitted_at_utc, baseline_git_head
owner, approver, human_decision
recorded_at_utc (system-generated at formal recording; never human-supplied, never backfilled)
admission_sha256                       <- the admission record itself is never rewritten
~~~

**Preconditions (fail-closed; all must hold).**

~~~text
admission_approved            : true
discovery_started             : false
lock_absent                   : true
hypothesis_absent             : true
classification_state          : PENDING_IDENTITY
collector_running             : false
discovery_data_for_window     : none (structurally impossible to be result-dependent)
pda_previously_used           : false
human_gate                    : APPROVED
~~~

**One-time rule.** At most **one APPROVED PDA per `research_unit_id`**. Any
subsequent change of the Discovery duration requires a **new
`research_unit_id`** (section 6 change rule), not a second amendment.

**D is not identity.** The Tier 2 identity hash is unchanged:

~~~text
identity_sha256 = sha256(canonical({hypothesis_family_id, factor_family_ids,
                   strategy_logic_fingerprint, research_timeframe,
                   strategy_timeframe}))
discovery_window_days is NOT a member of that set
=> a PDA does not change research_unit_id and does not change identity_sha256
~~~

**Active spec resolution (static, no runtime).**

~~~text
no APPROVED amendment under <unit>/amendments/
    -> the admission spec (prereg_spec_path / spec_sha256) is the active spec
an APPROVED amendment exists
    -> that amendment's active_spec_path / active_spec_sha256 is authoritative
Runners and verifiers resolve the active spec by this rule; they must not assume
the admission-time v1 spec is still the effective one once an APPROVED PDA exists.
~~~

**Amendment artifacts (append-only).**

~~~text
docs/research/<research_unit_id>/amendments/<NNN>-<slug>.json   the amendment record
docs/research/<research_unit_id>/preregistration.v2.md          the revised spec (v1 is never edited)
canonical hashing: the Artifact Schema rules (UTF-8, LF, sort_keys,
                   ensure_ascii=False, separators=(",", ":"), sha256,
                   self-excluding for admission_sha256 / amendment_sha256)
~~~

**Not in scope for a PDA (each requires its own Human Gate, and most require a
new `research_unit_id`).**

~~~text
validation_window_days (stays 60 for H-BBO-CD; contract section 10)
data_universe, claim_boundary, failure_condition, budget, oos_contract_ref
any Tier 2 identity field, any threshold, the claim plane, certification
~~~

The PDA is a governance/artifact mechanism only: it creates no runtime class,
registry, database, CLI, service or resolver.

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
| Recorded decision | `approver`, `human_decision` are mandatory (human-supplied; no human timestamp input); `recorded_at_utc` is SYSTEM-GENERATED Formal Recording Time (system-only, no backfill, write-once) |

Review is not "a glance": the decision must be an auditable record inside
`admission.json`. This mirrors the fail-closed precedent in
`src/sigforge/experiments/guard.py` (store-backed admission, `status=APPROVED`,
non-empty approver, fingerprint match).

**Scope of the admission decision (Decision A).** Admission approves the
**Tier 1 governance boundary** only. It does not and cannot approve a hypothesis
identity, because no hypothesis identity exists at that stage. The hypothesis
identity is formed after Discovery and frozen at LOCK; where a unit contract
requires Human authorization for LOCK, that is a separate Human Gate and must be
recorded in `lock.json` (`human_approval`).

Two Human Gates are therefore distinct and must never be collapsed:

~~~text
Human Gate A - ADMISSION
    approves: Tier 1 boundary (research_unit_id, parent/predecessor, data_universe,
              claim_boundary, failure_condition, budget, oos_contract_ref,
              prereg_spec, owner, admission decision)
    declares: identity_state = BOUNDARY_ONLY, classification_state = PENDING_IDENTITY
    does NOT approve: the hypothesis identity triple or any R1-R5 classification

Human Gate B - CLASSIFICATION / LOCK
    occurs after Discovery and Hypothesis Formation, once the real triple exists
    derives: R1-R5 classification by comparing the triple against historical lines
    records : classification + classification_state = FINAL in lock.json together
              with the frozen Tier 2 identity (identity_sha256, lock_sha256)
    required: for R1 and R3 as a judgement; as confirmation for R2/R4/R5
              (section 3.1)
~~~

---

## 8. LOCK Semantics

~~~text
spec_sha256          = sha256(preregistration.md)
dataset_fingerprint  = sha256(canonical(dataset manifest))
admission_sha256     = sha256(canonical(Tier 1 subset of admission.json),
                               excluding admission_sha256 itself)
identity_sha256      = sha256(canonical({hypothesis_family_id,
                               factor_family_ids, strategy_logic_fingerprint,
                               research_timeframe, strategy_timeframe}))
lock_sha256          = sha256(canonical(Tier 2 subset of lock.json including the
                               classification and classification_state = FINAL),
                               excluding lock_sha256 itself)
baseline_git_head    = repository HEAD at admission
~~~

Any runner must verify these values before producing evidence; any mismatch
fails closed (no run, no artifact). Precedent: the
`PREREG / LOCK / EXPECTED_FP / SPEC_SHA` assertion pattern already used by
existing cryptohftdata research units.

Downstream artifacts (validation, claim, qualification, candidate,
certification) reference the **LOCK** identity through `lock_sha256` /
`identity_sha256`; referencing a Tier 1 boundary in place of a hypothesis
identity is forbidden.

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

> The IC-point **unit** in the D4 block below was partially superseded by
> **D-1 (2026-09-27)**: D4 described only the signal path. The canonical
> dual-path statement lives in `docs/governance/KNOWN-AMBIGUITIES.md`
> ("Canonical IC Point Semantics (D-1, 2026-09-27)").

~~~text
sample_n          = number of valid IC observations of one evidence run
                    (= len(ic_series); NOT a calendar-day count)
sample_counts[i]  = IC-series length of evidence run i
1 IC point        = one valid IC observation of the applicable measurement path
                    factor IC : 1 valid panel timestamp    (D-1, 2026-09-27)
                    signal IC : 1 valid daily bucket       (D-1, 2026-09-27)
min_samples=200   = minimum valid IC-observation count per qualifying OOS cycle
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

D-1 note: "~600 days" follows only from the signal-path daily-bucket reading.
For the factor claim path (1 IC point = 1 valid 4h panel timestamp) the same
600 IC observations correspond to ~630 distinct 4h panel timestamps, i.e.
~105 calendar days at 6 timestamps/day — a coverage estimate, not a threshold.

### 11.3 Status

AMB-001 is **CLOSED** (classification FALSE ALARM; secondary DOCUMENTATION
CLARIFICATION) per D1, on evidence recorded in
`docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md`. The
`35 / 200 / 3 / 1d` values remain unchanged.

### 11.4 Research Qualification and plane separation

How Research Qualification relates to the authoritative Claim Plane (B2), and how
the claim plane requirement (`>= 200` valid IC observations per qualifying cycle AND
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
