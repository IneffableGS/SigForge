# H-BBO-CD-BTCUSDT-H6 — Development Position and Discovery-Start Preflight Re-verification

> **Type:** TYPE B read-only development-position audit (navigation record)
> **Date (UTC):** 2026-09-15
> **Baseline HEAD:** `d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
> **Mode:** read-only. No repository file was modified by this audit except this
> record. No code, config, scheduler, collector, gate, threshold or evidence was
> changed.
> **Nature:** this document records a position and a verification result. It
> creates no Research Unit, authorizes no Discovery, and asserts no
> classification, LOCK, candidate, certification or trading authority.

Statement classes follow the AI Development Anti-Drift Protocol section 1:
`FACT` (verified, with `file:line` evidence), `INFERENCE` (derived),
`UNKNOWN` (not determinable from the repository), `BLOCKER` (needs a Human
decision).

---

## 1. Governing documents actually read

| Path | What it governs |
|---|---|
| `docs/architecture/constitution.md` | architecture identity; three hard boundaries; `TradeIntent → Policy → OMS/Execution` spine; red lines |
| `docs/governance/2026-09-sigforge-development-constitution.md` | process precedence; architecture invariants; hard thresholds; fail-closed; Frozen Zone; change classes TYPE A–H; mandatory task flow |
| `docs/governance/2026-09-sigforge-development-roadmap.md` | capability-ordered PHASE A–J sequencing, per-phase entry/exit criteria and Human Gates |
| `docs/governance/2026-09-ai-development-anti-drift-protocol.md` | mandatory statement classification, evidence hierarchy, stop conditions |
| `docs/governance/2026-09-research-unit-admission-contract-v1.md` | Research Unit identity tiers, R1–R5, admission states, clean-day accounting (§4.1), PDA (§6.1), Human Gates (§7), LOCK semantics |
| `docs/governance/2026-09-research-unit-artifact-schema-v1.md` | canonical shape/serialization/hashing of `preregistration.md`, `admission.json`, `lock.json`, `amendments/*.json` |
| `docs/governance/2026-09-research-qualification-and-planes.md` | B2/B3 plane separation (Claim Plane vs Research Qualification vs Certification Plane) |
| `docs/governance/2026-09-research-audit-protocol.md` | the 11-stage Research Unit audit chain (BLOCK, never "proceed with a caveat") |
| `docs/governance/FORBIDDEN-SHORTCUTS.md` | 15 prohibited shortcuts and their detection |
| `docs/governance/KNOWN-AMBIGUITIES.md` | AMB-001 CLOSED; AMB-002 OPEN (procedural), AMB-003 OPEN (future) |
| `docs/governance/CHANGE-LEDGER.md` | change history CHG-2026-09-001 … -011 |
| `docs/research/2026-09-05-btc-only-current-data-contract-draft.md` | the unit's binding contract: §7 Discovery, §7A pre-LOCK semantics, §10 Validation, §14 budget, §16 retention/Mode B, §17 Human Gates, §19 failure conditions |
| `docs/research/H-BBO-CD-BTCUSDT-H6/preregistration.md`, `preregistration.v2.md`, `admission.json`, `amendments/001-discovery-window.json` | the unit artifacts (admission spec v1, active spec v2, Tier 1 admission record, PDA-001) |
| `config/governance.yaml` | enabled governance checks, `frozen_paths`, thresholds (22.0 / 50) |
| `config/research/bbo_cd_collector.json` | the unit's collector configuration (`status = CONFIGURED / NOT STARTED`) |
| `docs/audits/2026-09-14-*`, `docs/audits/2026-09-06-*`, `docs/audits/2026-09-05-*` | the Phase A/B governance decisions, the prior (historical) Discovery attempt, the contract rebinding |

---

## 2. SIGFORGE DEVELOPMENT ROUTE (restored from the repository)

From `docs/governance/2026-09-sigforge-development-roadmap.md:1-276`:

~~~text
PHASE A  Research Unit Governance                 (governance skeleton + RUAC v1)
   -> PHASE B  Research Admission / Lock          (admission -> [PDA] -> Discovery Start Gate
                                                   -> Discovery -> Hypothesis -> Classification -> LOCK)
   -> PHASE C  Research Qualification             (validation / IC / claim plane)
   -> PHASE D  Candidate Formation                (authority decision; 22 bps net-edge contract)
   -> PHASE E  Certification                      (certification artifact + consistency checks)
   -> PHASE F  Human Pilot Mainnet                (venue cost / execution quality / TCA)
   -> PHASE G  Production Qualification           (readiness, item by item)
   -> PHASE H  Strategy Handoff                   (strategy registration + provenance)
   -> PHASE I  StrategyDecision -> TradeIntent    (under existing contracts)
   -> PHASE J  Controlled Production              (certified strategy inside the controlled chain)
~~~

Node classification (what each node is, not what it requires):

~~~text
development work (code/artifacts) : A, B(artifact+helper), C-H(downstream code), I
evidence accumulation  (waiting)  : Discovery days, Validation days, pilot rounds
Human Gate                        : Gate A (admission, TAKEN), Gate B (classification/LOCK),
                                    Discovery Start, candidate promotion, certification,
                                    Mainnet trading authorization, production enablement
production qualification          : G (decision), then H/I/J
~~~

The route above is the repository's route; it was not re-designed here.

---

## 3. CURRENT DEVELOPMENT STAGE

~~~text
CURRENT DEVELOPMENT STAGE
=========================
Phase      : PHASE B — Research Admission / Lock
Milestone  : first concrete Research Unit H-BBO-CD-BTCUSDT-H6
Sub-stage  : PRE-DISCOVERY — after ADMISSION and after PDA-001,
             before the Discovery Start Human Gate
Status     : admission APPROVED (Gate A); PDA-001 APPROVED;
             Discovery NOT started; LOCK absent; classification PENDING_IDENTITY

ENTRY CRITERIA (met)
  Phase A exit; AMB-001 closed (D1/D4); B1/B2/B3 landed; artifact schema adopted

COMPLETED
  Phase A governance skeleton (CHG-2026-09-001 … -011)
  H-BBO-CD Tier 1 admission artifact + hashes (CHG-2026-09-008)
  PDA mechanism + unit amendment 60 -> 30 clean UTC days (CHG-2026-09-009/-010)
  Discovery clean-day predicate/counter, clean-day-v1 (CHG-2026-09-011)
  Pre-LOCK Discovery observation + exploration accounting modules
  Collector configured, NOT started; watchdog/scheduler deployed (user WIP state)

IN PROGRESS
  none (no open Phase B development item is evidenced)

NOT STARTED (by governance, not by omission)
  Discovery (30 clean UTC days) -> Hypothesis Formation -> Classification -> LOCK

BLOCKED
  Discovery Start Human Gate — NOT authorized

HUMAN GATE
  Discovery Start (next), then Gate B (Classification / LOCK)

CURRENT OBJECTIVE
  obtain / decline the Discovery Start decision; do not start Discovery
  without it
~~~

Answer to the explicit question — **which stage are we in?**

> We are in **PHASE B, pre-Discovery** — i.e. *before* Discovery. We are **not**
> in Discovery, not in Research Qualification, not in Candidate, not in
> Certification, not in Production Qualification, and not at
> StrategyDecision→TradeIntent.

---

## 4. REMAINING ROUTE MAP (current → strategy-driven live trading)

~~~text
CURRENT  Phase B / pre-Discovery                     [Human Gate]  <- we are here
   |
NEXT     Phase B / Discovery (30 clean UTC days)     [EVIDENCE + WAIT]
   |
NEXT     Phase B / Hypothesis -> Classification -> LOCK  [dev + Human Gate B]
   |
NEXT     Phase C / Research Qualification            [dev + evidence; claim plane]
   |
NEXT     Phase D / Candidate Formation               [dev + evidence; 22 bps contract]
   |
NEXT     Phase E / Certification                     [dev + evidence + Human Gate]
   |
NEXT     Phase F / Human Pilot Mainnet               [Human authorization + HITL]
   |
NEXT     Phase G / Production Qualification          [Human Gate]
   |
NEXT     Phase H / Strategy Handoff                  [Human Gate]
   |
NEXT     Phase I / StrategyDecision -> TradeIntent   [dev]
   |
FINAL    Phase J / Controlled Production / Mainnet   [Human Gate]
~~~

| Stage | Governing documents | Implementation files | Evidence required | Acceptance criteria | Human Gate | Status | Remaining development |
|---|---|---|---|---|---|---|---|
| B / pre-Discovery *(current)* | roadmap Phase B; RUAC §4.1, §6.1, §7; schema | `docs/research/H-BBO-CD-BTCUSDT-H6/**`; `src/sigforge/layer7_evolution/research/clean_day.py`; `.../discovery_observation.py`; `.../exploration_accounting.py`; `config/research/bbo_cd_collector.json` | admission + PDA hashes; clean-day predicate; root/preflight state | Discovery Start authorized boundary; nothing counted before it | **Discovery Start** | code complete; **gate pending** | none evidenced |
| B / Discovery | unit contract §7, §7A, §16, §19; RUAC §4.1 | clean-day counter (exists); daily observation/receipt producers (exist) | 30 clean UTC days; non-clean days recorded with reasons; manifests/heartbeat/coverage/clock/watermark/WORM | clean count reaches 30; no auto-extension, no result dependence | — (waits) | not started | none required before Start |
| B / Hypothesis → LOCK | unit contract §8, §9; RUAC §2.2/§3/§8; schema §5 | `lock.json` (absent by design) | Tier 2 triple, timeframes, dataset refs + roles, fingerprint, evaluation contract | identity + R1–R5 frozen together with `identity_sha256` / `lock_sha256` | **Gate B** | not started | authoring at LOCK time (post-Discovery) |
| C / Research Qualification | roadmap Phase C; qualification-and-planes §3 | `alpha/validation_runner.py`; `alpha/measure.py`; `alpha/claim_policy.py`; `alpha/cycle_boundary.py`; `alpha/claim_verdict.py` | validation runs, IC series, OOS partitions, claim verdict or insufficiency, multiplicity | verdict under `claim_policy_v1` or explicit insufficiency | run-on-new-data | not started | consumes existing claim plane; no new threshold |
| D / Candidate Formation | roadmap Phase D | `alpha/authority.py`; `alpha/lifecycle_governance/registry.py` | authority decision + provenance to the LOCK identity; 22 bps net edge | candidate exists with a complete evidence chain | promotion (`human_approved`) | not started | not yet authorized |
| E / Certification | roadmap Phase E; `config/governance.yaml` (`certification_min_samples: 50`) | `governance/checks/governance_state.py`; certification artifacts | decision tree, evidence-chain recheck, thresholds used | consistency check passes, or explicit NOT CERTIFIED | certification decision | not started; repo holds one NOT_CERTIFIED artifact | not yet authorized |
| F / Human Pilot Mainnet | roadmap Phase F; unit contract §16/§17 | Layer 5 execution spine (Frozen Zone) | venue-verified cost, fills, reconciliation, incidents | predefined pilot scope completed with TCA recorded | trading authorization + per-order HITL | not started | not yet authorized |
| G / Production Qualification | roadmap Phase G; `config/governance.yaml` readiness inputs | readiness audits/verifiers | readiness items satisfied item by item | qualification granted or refused | production enablement | not started | not yet authorized |
| H / Strategy Handoff | roadmap Phase H | strategy registration | definition fingerprint + provenance | strategy addressable by the decision layer | handoff approval | not started | not yet authorized |
| I / StrategyDecision → TradeIntent | roadmap Phase I; `src/sigforge/contracts/intent.py` | decision pipeline | decision/intent artifacts traceable to the strategy and unit | intents only via the sanctioned path | intent-contract change (H9) | not started | not yet authorized |
| J / Controlled Production | roadmap Phase J; architecture constitution §3 | Policy / OMS / execution spine (Frozen Zone) | continuous reconciliation, monitoring, incidents | sustained operation inside the governed envelope | production go-live | not started | not yet authorized |

Distinctions that must not be collapsed (the point of the table):

~~~text
code development      != waiting for Discovery data
waiting for data      != waiting for Candidate evidence
evidence              != Human Gate
Human Gate            != Production qualification
~~~

---

## 5. DEVELOPMENT RULESET in force for this stage

Architecture invariants (development constitution §B; architecture constitution §2/§3):

~~~text
AI / Research -> Research Evidence -> Candidate -> Certification
             -> StrategyDecision -> TradeIntent -> Policy -> OMS -> Execution
Research != Execution; Executor != Brain; BBO/Trade != Alpha;
TCA != Alpha; Mainnet Pilot != Alpha Proof
~~~

Hard thresholds — unchanged, referenced only (development constitution §C;
`config/governance.yaml`):

~~~text
production_min_edge_bps = 22.0
certification_min_samples = 50
claim plane: min_samples = 200 per qualifying OOS cycle; min_oos_cycles = 3
IC bucket width = 1d ; OOS window 35d = legacy utility, NOT cycle identity
~~~

Evidence invariants: Claim Plane owns alpha claim statistics; Research
Qualification must reference it and is not an alias for it; qualification
verdicts never auto-map to Candidate or Certification; a Tier 1 boundary is
never a substitute for a LOCK identity
(`docs/governance/2026-09-research-qualification-and-planes.md:1-120`).

Evidence roles (`ALPHA_EVIDENCE | CONTEXT | EXECUTION_COST | TCA | EXPLORATORY`):
BBO/Trade data is `CONTEXT`; it may never serve as alpha evidence.

Safety invariants — not touched by this audit: Safety Gate, HITL, fail-closed
defaults, OMS, Execution Truth, Ledger, Reconciliation.

Frozen Zone (`config/governance.yaml`, `frozen_paths`):

~~~text
src/sigforge/layer5_execution
src/sigforge/core/config/binance_env.py
src/sigforge/core/secrets
src/sigforge/application/live_preflight.py
config/small_live
config/soak_demo
~~~

No file in this list was read-modified, and no exception was created.

Research integrity: no fabricated `ALPHA_EVIDENCE`; no promotion of exploratory
data; no editing of raw evidence; no editing of historical results; no automatic
promotion; no automatic certification.

Human Gate integrity — the gates that may not be self-issued:

~~~text
Gate A  ADMISSION                      TAKEN 2026-09-14 (Tier 1 boundary only)
Gate B  CLASSIFICATION / LOCK          OPEN
DISCOVERY START                        OPEN  <- the immediate next gate
GATE-DISCOVERY-RAW-DELETE              OPEN (per Discovery closure)
Candidate promotion / Certification    OPEN
Production qualification / trading     OPEN
~~~

---

## 6. CURRENT STAGE GAP ANALYSIS

Required by roadmap / RUAC for Phase B up to and including the Discovery Start:

| # | Required | Status | Evidence |
|---|---|---|---|
| 1 | Human Gate A admission artifact (Tier 1 only, real hashes) | implemented | `docs/research/H-BBO-CD-BTCUSDT-H6/admission.json` (`human_decision=APPROVED`, `identity_state=BOUNDARY_ONLY`, `classification_state=PENDING_IDENTITY`, `lock_state=NOT_LOCKED`) |
| 2 | Admission immutability + self-excluded hash | verified | `admission_sha256=922dc14f…` recomputes; `test_pre_discovery_amendment.py::test_original_admission_artifact_is_unchanged` |
| 3 | PDA mechanism + unit amendment, active-spec resolution rule | implemented (rule) + adopted (unit) | `amendments/001-discovery-window.json` (`old_value=60`, `new_value=30`, `human_decision=APPROVED`); `preregistration.v2.md` is the active spec |
| 4 | Discovery measured in clean UTC days, fail-closed, one count per day, no auto-extension, no result dependence | implemented | `src/sigforge/layer7_evolution/research/clean_day.py:1-237`; `tests/governance/test_clean_day_governance.py` |
| 5 | Pre-LOCK Discovery observation is OBSERVATION, never Alpha | implemented | `src/sigforge/layer7_evolution/research/discovery_observation.py` (forbidden-name guard) |
| 6 | Pre-LOCK exploration must be accounted in multiplicity/budget | implemented | `src/sigforge/layer7_evolution/research/exploration_accounting.py` |
| 7 | LOCK not created before Discovery | holds | no `lock.json` in the unit directory (only `admission.json`, `preregistration.md`, `preregistration.v2.md`, `amendments/`) |
| 8 | Tier 2 keys absent at admission | verified | scan of `admission.json`: no Tier 2 key, no `classification` key |
| 9 | Collector not started | holds | no bookTicker collector process; `config/research/bbo_cd_collector.json` `status = CONFIGURED / NOT STARTED` |
| 10 | Discovery Start boundary authorized | **NOT SATISFIED** | no Discovery-Start authorization artifact exists; `clean_day.count_discovery_clean_days(window_start_day=None)` counts 0 and returns `NO_DISCOVERY_START_BOUNDARY` by construction |

~~~text
Already implemented : 1-9
Partially implemented: none
Missing (code)      : none evidenced
Missing (governance): the Discovery Start authorization record itself — a Human
                      decision, not a development task
Not actually required now:
  - a runtime spec resolver / registry / CLI / database (RUAC §4.1 non-goals and
    contract §6.1 explicitly create none)
  - hypothesis-formation tooling (unit contract §8 runs only on Discovery data)
  - any Candidate / Certification / Production machinery (PHASE D+)
~~~

---

## 7. Verification performed (read-only), and one discrepancy

Commands and results (this session, baseline `d1ebdc9`):

~~~text
pytest tests/governance -q                       -> 125 passed
admission.json scan                              -> no Tier 2 key, no `classification`
                                                    key; BOUNDARY_ONLY; PENDING_IDENTITY
unit directory listing                           -> no lock.json
process scan (python/powershell)                 -> no bookTicker collector running
                                                     (only MCP code-review-graph servers)
G: disk watermark  D: 0.7241 (WARNING, write_allowed=true)
research budget    root bytes / 22 GB = 0.0017 (SAFE, write_allowed=true)
plugins/versions   websockets 15.0.1; collector is keyless
~~~

Discovery-Start precondition re-check against the **configured** root
`D:/sigforge_research/h-bbo-cd-btcusdt-h6`:

~~~text
FACT  preflight.root_conflicts(root) returns
      ["sealed manifest present: .../manifests/2026-09-05.json"]
      -> the blocking check ROOT_WORM_SAFETY would be FAIL
      (src/sigforge/layer1_data/sources/bookticker/preflight.py:43-51, :139-140
       and :223-224; verdict = PASS only if every check is PASS)
FACT  the root holds raw/2026-09-05, raw/2026-09-06, raw/2026-09-07
      (+ partial-day stopping state) and one sealed manifest 2026-09-05.json
FACT  the recorded `unit_preflight_live.json` PASS is dated 2026-09-06T00:43Z,
      i.e. before that manifest existed
INFERENCE
      the quoted state "TECHNICAL_PREFLIGHT = PASS" is not reproducible today
      against the configured root: it is reproducible only for a root that
      carries no sealed manifest and no same-day raw
FACT  the H-BBO-CD watchdog (`SigForge-HBboCD-Watchdog`, state Ready) is writing
      ~5-minute alerts with exit_code 1 to
      D:/sigforge_research/h-bbo-cd-btcusdt-h6/logs/monitor-alerts.log, whose
      payload is exactly: current_day_files=false, current_day_sealed=false,
      and the note "partial day (WORM: cannot resume in place; new root or
      human-approved cleanup required)"
FACT  a repository-wide search for "TECHNICAL_PREFLIGHT" and
      "DISCOVERY_BOUNDARY" returns zero hits
UNKNOWN which checks the state quoted as "TECHNICAL_PREFLIGHT = PASS" covered,
        on which root, and by whom it was produced: no artifact evidences it
~~~

Consequence, stated as a **BLOCKER for the Decision, not for development**:

~~~text
The Discovery Start package must settle the Discovery evidence namespace:
  (a) a NEW research root for the new Discovery (historical 3 days preserved
      untouched as CONTEXT/EXPLORATORY), or
  (b) a Human-approved cleanup of the current root
      (contract §16 retention state machine / GATE-DISCOVERY-RAW-DELETE).
WORM/immutability forbids re-sealing the historical days, and the contract
rebinding records them as preserved provenance, so this is a governance
decision and was NOT taken here.
~~~

The WebSocket coverage probe was deliberately **NOT** run in this round (no
external capture; the only collector is not started). It is therefore reported
as not verified, not as passing.

---

## 8. This iteration's objective and explicit non-actions

~~~text
THIS ITERATION OBJECTIVE
  locate the current development stage, restore the route, re-verify the
  Discovery Start preconditions from the repository, and record the result as
  navigation material for the pending Human Gate.

RESULT
  NO DEVELOPMENT GAP in PHASE B / pre-Discovery. The code prerequisites named by
  the roadmap and RUAC for this stage exist and pass their governance tests.
  The next step is a Human Gate plus, later, evidence accumulation — not code.

NON-ACTIONS (explicit)
  no code changed            no config changed         no threshold changed
  no Discovery started       no collector started      no scheduler touched
  no LOCK                    no candidate              no certification
  no raw evidence deleted or re-sealed
  no governance semantics defined or changed
  no CHANGE-LEDGER row (docs-only record; no semantics change to log)
  no commit, no push, no PR
~~~

---

## 9. Drift audit

~~~text
Roadmap alignment      : PASS  (Phase B, pre-Discovery; nothing skipped)
Governance alignment   : PASS  (no gate, threshold, contract or register edited)
Architecture alignment : PASS  (no production code touched; no cross-boundary change)
Evidence integrity     : PASS  (no evidence written, deleted, re-sealed or upgraded)
Frozen Zone            : UNCHANGED (no frozen path touched; no exception added)
Over-development       : PASS  (no speculative code; no future-phase work)
Route drift            : NO
~~~

~~~text
NEXT STEP CLASSIFICATION:  [HUMAN GATE]
  Discovery Start decision for H-BBO-CD-BTCUSDT-H6, including the Discovery
  evidence-namespace decision in section 7.
  After an APPROVED Start: [WAIT] 30 clean UTC days (evidence accumulation).
~~~
