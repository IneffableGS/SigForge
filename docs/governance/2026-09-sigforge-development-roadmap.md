# SigForge Development Roadmap

> **Type:** Capability-ordered development roadmap
> **Date (UTC):** 2026-09-14
> **Status:** ADOPTED (Human Gate 2026-09-14)
> **Companion:** `docs/governance/2026-09-sigforge-development-constitution.md`

This is not a TODO list. Phases are ordered by **capability dependency**: a
later phase may not start until the earlier phase's exit criteria are met and its
Human Gate has been passed.

~~~text
PHASE A  Research Unit Governance
   -> PHASE B  Research Admission / Lock
   -> PHASE C  Research Qualification
   -> PHASE D  Candidate Formation
   -> PHASE E  Certification
   -> PHASE F  Human Pilot Mainnet
   -> PHASE G  Production Qualification
   -> PHASE H  Strategy Handoff
   -> PHASE I  StrategyDecision -> TradeIntent
   -> PHASE J  Controlled Production
~~~

---

## Cross-phase — OOS Semantics (authoritative, frozen 2026-09-14)

Applies to PHASE C (Research Qualification) and PHASE D (Candidate Formation).
Decisions recorded: D1 (AMB-001 closed), D2 (planning constraint), D4 (semantics).

### Authoritative (the cycle-based claim path)

~~~text
IC point        : one valid IC observation of the applicable measurement path
                  (canonical wording: docs/governance/KNOWN-AMBIGUITIES.md,
                   "Canonical IC Point Semantics (D-1, 2026-09-27)")
                  factor IC : 1 IC point = 1 valid panel timestamp
                  signal IC : 1 IC point = 1 valid daily bucket
sample_n        : number of valid IC observations of one evidence run
                  (= len(ic_series); NOT a calendar-day count)
sample_counts[i]: IC-series length of evidence run i
OOS cycle       : real cycle identity from CycleLedger ADVANCED events
                  (fallback: hypothesis terminal event)
min_samples=200 : minimum valid IC-observation count per qualifying cycle
min_oos_cycles  : minimum number of qualifying cycles = 3
chain           : evaluate_claim -> resolve_cycle_boundaries ->
                  partition_by_boundaries -> ClaimVerdict
~~~

### Legacy / non-authoritative

~~~text
35-day calendar partition utility (src/sigforge/layer7_evolution/alpha/oos_split.py:
OOS_WINDOW_DAYS = 35; partition_oos / complete_windows / split_oos_windows)
  - retained for tests; NO production caller
  - it is NOT the OOS cycle identity for the authoritative claim path
  - renaming / deprecation deferred to PHASE 2 (D3)
~~~

### Planning constraint (D2) — explicitly NOT a threshold

~~~text
>= 200 qualifying daily IC points per OOS cycle
AND >= 3 qualifying OOS cycles

Derived: 1 IC point = 1 qualifying daily bucket
  => ~>= 200 qualifying calendar days per cycle
  => ~>= 600 qualifying calendar days in total when cycles do not overlap

CAUTION: "~600 days" is a PLANNING ESTIMATE, not a hard dataset threshold.
It must never be restated as a new frozen limit, and it must never be used to
replace the 35 / 200 / 3 / 1d contract values.
~~~

D-1 note: "~600 days" is the arithmetic consequence of the **signal-path**
daily-bucket reading only; it is not a factor-path requirement. Under D-1 the
factor path counts one IC point per valid 4h panel timestamp, so
200 x 3 = 600 IC observations correspond to ~630 distinct 4h panel timestamps,
i.e. ~105 calendar days at 6 timestamps/day. "~105 days" is a coverage
estimate under the current data shape, **not** a new threshold.

Evidence: `docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md`.

Plane separation and the Research Qualification to Claim Plane relationship
(B2 / B3) are defined in
`docs/governance/2026-09-research-qualification-and-planes.md`.

---

## PHASE A — Research Unit Governance

| Field | Content |
|---|---|
| Purpose | Establish the governance skeleton and the Research Unit admission contract. |
| Inputs | Existing governance docs (`docs/architecture/constitution.md`, master execution guide, CTD v2, global execution map); repository evidence audit. |
| Outputs | `docs/governance/` constitution, roadmap, anti-drift protocol, research audit protocol, change ledger, ambiguities register, forbidden shortcuts register; Research Unit Admission Contract v1. |
| Preconditions | None (documentation/governance only). |
| Human Gates | Adoption of H1–H9; adoption of this document set. |
| Forbidden shortcuts | Creating a `ResearchUnit` class/DB/CLI; changing thresholds; touching Frozen Zone. |
| Evidence required | Repository citations for every claim; explicit FACT/INFERENCE/UNKNOWN labelling. |
| Exit criteria | All Phase A documents adopted; contract v1 published; no production code changed. |
| Failure criteria | Any production/Frozen Zone file modified; any threshold restated inconsistently. |
| Rollback / stop | Revert the governance documents (docs-only change); STOP and request Human decision. |

---

## PHASE B — Research Admission / Lock

| Field | Content |
|---|---|
| Purpose | Admit one real Research Unit, form its hypothesis, classify it, and lock it. Sequence: Admission → Discovery → Hypothesis Formation → Classification → LOCK. |
| Inputs | Phase A contract; a concrete research question; dataset selection. |
| Outputs | `admission.json` (Tier 1 boundary; `identity_state = BOUNDARY_ONLY`, `classification_state = PENDING_IDENTITY`); governed Discovery observations; the real Tier 2 hypothesis identity; the R1-R5 classification; `lock.json` (`identity_state = FROZEN`, `classification_state = FINAL`) |
| Preconditions | Phase A exit; OOS ambiguity (AMB-001) either clarified or explicitly accepted as open. |
| Human Gates | **Gate A — Admission** (`APPROVED/REJECTED/DEFERRED/SUPERSEDED`) approving the Tier 1 boundary only, with no hypothesis identity and no R1-R5 classification asserted; **Gate B — Classification / LOCK**, after Hypothesis Formation, deriving R1-R5 from the complete triple, requiring a Human decision for R1/R3 and confirmation for R2/R4/R5. The two gates must never be collapsed. |
| Forbidden shortcuts | Reusing a CLOSED line's triple under a new id; parameter-only "new" units; asserting a classification before the triple exists; using data source / universe / objective / timeframe as an identity proxy; copying thresholds instead of referencing the claim plane. |
| Evidence required | Fingerprints (spec, dataset, admission); baseline HEAD; evidence-role assignment per dataset. |
| Exit criteria | Unit LOCKED with the Tier 2 identity and the R1-R5 classification frozen together, and all fingerprints recorded (`spec_sha256`, `admission_sha256`, `dataset_fingerprint`, `identity_sha256`, `lock_sha256`). |
| Failure criteria | Missing/ambiguous identity fields; a classification asserted before the triple exists; role assignment that upgrades context to alpha evidence. |
| Rollback / stop | Unit stays `PROPOSED`; the id may be abandoned but never reused after REJECTED. |

Artifact shape for this phase (B1): preregistration, admission and lock must
follow `docs/governance/2026-09-research-unit-artifact-schema-v1.md`. A unit may
not be admitted with an ad-hoc artifact shape.

Identity timing (Decision A, 2026-09-14): admission records the Tier 1 governance
boundary only (`identity_state = BOUNDARY_ONLY`); the hypothesis identity triple,
timeframes, dataset refs / evidence roles, dataset fingerprint and evaluation
contract are declared and frozen at LOCK (`identity_state = FROZEN`). Unit
contracts that form the hypothesis after Discovery therefore remain compatible
with the Admission Contract without inventing an identity.

Optional pre-start step — Pre-Discovery Amendment (PDA, contract v1 section 6.1):

~~~text
Admission -> [PDA, optional, max once] -> Discovery Start Human Gate
          -> Discovery -> Hypothesis Formation -> Classification -> LOCK -> Validation

PDA only before Discovery START
PDA max once per research_unit_id
PDA only changes the Discovery duration (discovery_window_days)
Validation remains separately governed (60 clean UTC days for H-BBO-CD)
the PDA is a governance/artifact mechanism, never a runtime subsystem
~~~

Pre-start accounting — Discovery clean-day counter (contract v1 section 4.1):
Discovery is measured in **clean UTC calendar days** (sealed manifest, heartbeat
continuity, coverage audit PASS, clock PASS, watermark not THROTTLE/PAUSED, WORM
integrity). The count is produced by
`src/sigforge/layer7_evolution/research/clean_day.py` — pure research-plane
functions, pinned predicate version `clean-day-v1`, no runtime, CLI, registry or
database — and is compared with the active spec's `discovery_window_days`
(resolved statically through the amendment chain: 60 → 30 for H-BBO-CD). A
non-clean day is recorded with its reason and never counted; there is no
automatic extension and no result dependence. Discovery START remains a separate
Human Gate, so with no authorized boundary the count is zero by construction.

---

## PHASE C — Research Qualification

| Field | Content |
|---|---|
| Purpose | Produce and qualify research evidence under the frozen evaluation contract. |
| Inputs | Locked unit; `ALPHA_EVIDENCE` datasets; existing `validation_runner` / claim plane. |
| Outputs | Validation runs, IC series, OOS partitions, claim verdicts (or insufficiency), multiplicity accounting. |
| Preconditions | Phase B exit (unit LOCKED); data availability proven; runner verifies the LOCK fingerprints; only the LOCKed identity (`lock_sha256` / `identity_sha256`) and the FINAL classification may be referenced — a Tier 1 admission boundary is never a substitute. |
| Human Gates | Starting an evaluation run on new data; any interpretation of an ambiguous claim contract. |
| Forbidden shortcuts | Treating CONTEXT/TCA as alpha evidence; re-running with tuned parameters and reporting the best; bypassing multiplicity. |
| Evidence required | Machine-readable artifacts with hashes; sample counts; leakage and multiplicity audits. |
| Exit criteria | Claim verdict reached under `claim_policy_v1`, or an explicit insufficiency recorded. |
| Failure criteria | Cannot satisfy the claim plane, or ambiguity blocks interpretation. |
| Rollback / stop | Record insufficiency; do not relax thresholds; STOP for Human decision. |

---

## PHASE D — Candidate Formation

| Field | Content |
|---|---|
| Purpose | Turn qualified research into a candidate candidate record without touching certification. |
| Inputs | Phase C qualified evidence; authority/gate evaluation; the LOCKed identity and FINAL classification of the owning Research Unit. |
| Outputs | Candidate artifact + authority decision (`ENHANCE_ACTIVE` or blocked). |
| Preconditions | Phase C exit; 22 bps net-edge contract satisfied for the claimed cell. |
| Human Gates | Promotion of an alpha to `shadow`/`live` states (`lifecycle_governance`, `human_approved`). |
| Forbidden shortcuts | Creating a candidate without qualification; editing candidate state to satisfy certification. |
| Evidence required | Authority decision + provenance chain back to the Research Unit id. |
| Exit criteria | Candidate exists with a complete evidence chain. |
| Failure criteria | Authority blocked; missing provenance; uncertified candidate ranked or recommended. |
| Rollback / stop | Candidate remains unborn; STOP. |

---

## PHASE E — Certification

| Field | Content |
|---|---|
| Purpose | Certify a candidate under the frozen certification contract. |
| Inputs | Phase D candidate; certification evidence chain. |
| Outputs | `certification_decision.json` consistent with `governance_state` validation. |
| Preconditions | Phase D exit; evidence chain recheck complete; venue cost verified where claimed. |
| Human Gates | Certification decision; any change to certification thresholds. |
| Forbidden shortcuts | `final_state=CERTIFIED` with any decision-tree FAIL; `real_trading_eligible` without a certified candidate. |
| Evidence required | Decision tree, evidence-chain recheck, execution-blocked flag, thresholds used. |
| Exit criteria | Certification artifact passes the governance consistency check, or an explicit NOT CERTIFIED outcome. |
| Failure criteria | Consistency findings; unverifiable evidence chain. |
| Rollback / stop | Certification not granted; `REAL_TRADING_ELIGIBLE` remains false. |

---

## PHASE F — Human Pilot Mainnet

| Field | Content |
|---|---|
| Purpose | Measure **venue cost, execution quality and TCA** with real capital under Human authorization. |
| Inputs | Certified candidate; explicit trading authorization; frozen execution configuration. |
| Outputs | TCA / venue-cost measurements; execution evidence; incident records. |
| Preconditions | Phase E exit; live preflight and readiness gates pass; Human authorization recorded. |
| Human Gates | The trading authorization itself, and every order-level confirmation required by HITL. |
| Forbidden shortcuts | Using pilot fills as alpha evidence; interpreting pilot PnL as alpha proof; bypassing HITL. |
| Evidence required | Venue-verified cost inputs, fills, reconciliation, and incident log. |
| Exit criteria | Predefined pilot scope completed with TCA measurement recorded. |
| Failure criteria | Any safety/reconciliation breach, or an attempt to back-fill alpha evidence from the pilot. |
| Rollback / stop | Halt trading; preserve evidence; STOP for Human decision. |

---

## PHASE G — Production Qualification

| Field | Content |
|---|---|
| Purpose | Decide production enablement from certified candidate plus verified operational evidence. |
| Inputs | Phase E/F outputs; readiness audit; operational evidence. |
| Outputs | Production qualification decision; updated readiness state. |
| Preconditions | Certification + pilot TCA evidence + operational readiness. |
| Human Gates | Production enablement decision. |
| Forbidden shortcuts | Enabling production because "the pilot looked good"; treating readiness as certification. |
| Evidence required | Readiness criteria satisfied item by item, with evidence. |
| Exit criteria | Qualification granted or explicitly refused. |
| Failure criteria | Any unmet readiness item. |
| Rollback / stop | Keep `REAL_TRADING_ELIGIBLE = false`; STOP. |

---

## PHASE H — Strategy Handoff

| Field | Content |
|---|---|
| Purpose | Hand a qualified strategy to the decision layer with full provenance. |
| Inputs | Phase G qualification; strategy definition + versions. |
| Outputs | Strategy registration with frozen definition and provenance chain. |
| Preconditions | Phase G exit. |
| Human Gates | Handoff approval. |
| Forbidden shortcuts | Handing off an unqualified strategy; editing the definition after handoff without a new registration. |
| Evidence required | Definition fingerprint, version identifiers, evidence pointers. |
| Exit criteria | Strategy registered and addressable by the decision layer. |
| Failure criteria | Missing provenance or version drift. |
| Rollback / stop | Registration withdrawn; STOP. |

---

## PHASE I — StrategyDecision -> TradeIntent

| Field | Content |
|---|---|
| Purpose | Have the strategy-driven path emit `StrategyDecision` and `TradeIntent` under existing contracts. |
| Inputs | Phase H registration; market data; existing decision pipeline. |
| Outputs | Strategy decisions and TradeIntents with provenance. |
| Preconditions | Phase H exit; decision/invariant tests passing. |
| Human Gates | Any change to the intent contract (see H9 timeframe item). |
| Forbidden shortcuts | An external script producing LONG/SHORT; the executor deciding direction. |
| Evidence required | Decision and intent artifacts traceable to the strategy and the Research Unit. |
| Exit criteria | Intents produced only through the sanctioned path, with provenance. |
| Failure criteria | Direction produced outside the research/candidate chain. |
| Rollback / stop | Disable the path; STOP. |

---

## PHASE J — Controlled Production

| Field | Content |
|---|---|
| Purpose | Operate the certified, qualified strategy inside the controlled execution chain. |
| Inputs | Phase I; production authorization. |
| Outputs | Operating system with monitoring, reconciliation, incident handling and rollback. |
| Preconditions | Phase I exit; all Frozen Zone controls intact. |
| Human Gates | Production go-live; any boundary change. |
| Forbidden shortcuts | Bypassing Policy/OMS; disabling gates for convenience. |
| Evidence required | Continuous reconciliation, monitoring, and incident records. |
| Exit criteria | Sustained operation within the governed envelope. |
| Failure criteria | Gate bypass, reconciliation failure, or unauthorized change. |
| Rollback / stop | Engage kill switch / halt; preserve evidence; STOP for Human decision. |
