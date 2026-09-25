# Gate 2 Ready Package — 1H Rolling-30D Mainline (Gate 1 execution record)

> **Date (UTC):** 2026-09-16 · **Baseline HEAD:** `d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
> **Human Gate 1:** `1H Rolling-30D Strategy-Driven Production Mainline Reframe` = APPROVED
> **Governance record:** `docs/governance/2026-09-16-1h-rolling-30d-mainline-reframe.md`
> Statement classes: FACT / OBSERVED / INFERENCE / UNKNOWN

## 1. Mainline Architecture Decision

FACT — the long-term mainline is:

~~~text
Latest closed 1H + rolling 30D context -> features/factors -> qualification ->
AlphaEvidence -> Candidate -> Certification(=strategy/alpha VERSION) ->
Certified Strategy Version -> per-1H StrategyDecision -> TradeIntent -> Policy ->
Safety/HITL -> OMS -> Binance -> long-term production
~~~

H-BBO-CD is a **parallel** research/microstructure/TCA stream (section 7).

## 2. Rolling-30D Window Contract

FACT — `src/sigforge/layer7_evolution/research/rolling_window.py`

~~~text
build_rolling_window(bars, symbol, as_of_ms, source, source_identity,
                     window_bars=720, max_staleness_ms=3_600_000)
  -> RollingWindow{symbol, timeframe="1h", as_of_ms, window_start_ms, window_end_ms,
                   latest_closed_open_time_ms, latest_closed_close_time_ms, bar_count,
                   source, source_identity, fingerprint, bars, dropped_unclosed_bars}
closed-only     : bars with open_time + 1h > as_of_ms are dropped (in-progress tail)
continuity      : strict ordering, no duplicates, spacing must equal exactly 1h
no filling      : a gap is a hard failure (REASON gap), bars are never invented
as-of           : as_of_ms is the single frozen boundary; window_end == latest closed close
freshness       : explicit parameter (default = 1 interval); max_staleness_ms=0 = strictest
provenance      : dataset_fingerprint(manifest) reuses research/governance helper
reject codes    : NO_BARS · DUPLICATE_OR_OUT_OF_ORDER_TIMESTAMP · WRONG_TIMEFRAME_OR_GAP ·
                  NO_CLOSED_BAR · INSUFFICIENT_BARS · STALE_DATA
~~~

## 3. Hourly Cycle Contract

FACT — `src/sigforge/application/hourly_research_cycle.py`

~~~text
run_hourly_cycle(bars, symbol, as_of_ms, source, source_identity, certified_version,
                 market, risk, exit_plan, evidence, window_bars, max_staleness_ms)
  -> HourlyCycleResult{action, reason, context, decision, intent, strategy_version_id}
actions: NO_CERTIFIED_STRATEGY | NO_DECISION | HOLD | OPEN | REJECT
~~~

* window failure / stale / gap -> `NO_DECISION` with the precise reason code, no intent;
* no certified version -> `NO_CERTIFIED_STRATEGY`, never a decision or intent;
* certified version -> `evaluate_strategy_authority` -> `StrategyDecision` -> `strategy_decision_to_intent`;
* evidence facts (`sample_count`, `confidence`, versions) come **only** from the supplied certified
  `EvidenceMeta`; without them `sample_count=0` and the engine rejects fail-closed (never invented);
* module imports no `layer5_execution` / OMS / Policy / approval (asserted by test) and returns
  objects only — driving Policy/Safety/HITL/OMS stays with the operator/CLI.

## 4. Certified Strategy Version Contract

FACT — `src/sigforge/application/strategy_authority.py`

~~~text
bind_certified_strategy_version(candidate, certification_decision, evaluation_contract_fingerprint)
  -> CertifiedStrategyVersion | None      (fail-closed)
fields: strategy_id, version_id, candidate, candidate_ref, certification_decision_ref,
        certification_fingerprint, evidence_fingerprint, evaluation_contract_fingerprint,
        model_version, feature_version, created_at_utc, valid_from_utc, status,
        invalidation_conditions, binding_fingerprint
~~~

* binds only: does not certify; reuses `research_certification.CertificationDecision`
  and `StrategyIntentResolver.certification_reference_valid` (sole bridge validation);
* refuses: uncertified candidate · decision != CERTIFIED · missing strategy_id ·
  ref/fingerprint mismatch · `ci_low < 22 bps` · `net_edge <= 0`;
* no second production strategy selector: decisions still flow through `StrategyEngine`;
* `requires_recertification(prev, cur)` is definitional (version/evidence/contract/model),
  never hourly; `supersede()` returns a SUPERSEDED copy (no mutation).

## 5. 8bps / 22bps Threshold Semantics

FACT — layer separation is now asserted by test `tests/test_threshold_semantics.py`:

~~~text
alpha.min_edge_bps = 8   (config/sigforge.yaml)  = research/exploratory screening only
PRODUCTION_MIN_EDGE_BPS = 22.0 (alpha/production_contract.py) = certification / production eligibility
certification min samples = 50   (research_certification.DEFAULT_MIN_SAMPLES, governance.yaml:55)
governance.yaml thresholds.production_min_edge_bps = 22.0
~~~

OBSERVED — an edge that clears only the 8 bps screening knob yields
`NOT_CERTIFIED` with `ci_low_ge_22bps=FAIL` (test `test_research_screening_threshold_is_not_a_production_threshold`).
No numeric change was made.

## 6. R7 33-Flag Evidence Matrix

FACT — `current_readiness_verdict()` returns `eligible=False` with **33 blockers**; no writer exists.
Class legend: **A** = real evidence source exists, only a writer/adapter is missing ·
**B** = needs a new research/production artifact · **C** = needs Human authorization / real-world action ·
**D** = needs a Frozen execution-spine change (not modified).

| # | flag | predicate / evidence required | current producer | class |
|---|---|---|---|---|
| 1 | `certified_candidate` | a CERTIFIED certification artifact exists | none (governance-derived) | **C** |
| 2 | `certification_evidence_verified` | certification evidence-chain recheck PASS | `governance/checks/governance_state.py` validates artifacts | B |
| 3 | `positive_net_economics_verified` | measured net edge > 0 | `alpha/evidence_validation.validate_alpha_evidence` | B |
| 4 | `ci_lower_ge_22bps_verified` | measured CI-low ≥ 22 bps | same | B |
| 5 | `sample_count_ok` | measured n ≥ 50 | same | B |
| 6 | `multiplicity_accounted` | multiplicity ledger record | `research/exploration_accounting.py` + `alpha/b4*` gates | A |
| 7 | `no_leakage_verified` | leakage audit PASS | `research/validation.py` (OOS/purge) | A |
| 8 | `paper_shadow_pass` | paper shadow evidence | paper pipeline + `production_simulation` (TEST ONLY) | B |
| 9 | `demo_testnet_soak_pass` | demo/testnet soak completed | pilot/soak machinery exists | C |
| 10 | `soak_duration_ok` | real elapsed soak duration | — (needs real time) | C |
| 11 | `venue_cost_verified` | real L1 spread provider returns non-None | `research/governance.venue_cost_verified_from_provider` + `MicrostructureStore` (currently DATA_INSUFFICIENT) | B/C |
| 12 | `immutable_dataset_verified` | dataset manifest + fingerprint | `research/governance.dataset_fingerprint` | A |
| 13 | `snapshot_fingerprint_verified` | canonical snapshot fingerprint | same family | A |
| 14 | `strategy_engine_sole_intent_producer` | architecture boundary proof | `governance/checks/architecture_boundary.py` | A |
| 15 | `risk_budget_sizing_sole_authority` | risk-spine proof | `layer5_execution/risk/*` + pipeline tests | A |
| 16 | `leverage_constraint_enforced` | leverage limits proof | risk limits + capital_thin_limits | A |
| 17 | `position_limits_ok` | position caps | `capital_thin_limits` / risk limits | A |
| 18 | `leverage_limits_ok` | leverage caps | same | A |
| 19 | `position_manager_sole_lifecycle_exit_authority` | single exit authority | `strategy_engine/position_lifecycle.py` | A |
| 20 | `reduce_only_close_verified` | reduce-only close proof | `layer5_execution/oms.py` + tests | A |
| 21 | `reconciliation_verified` | reconciliation PASS evidence | submission ledger + reconciliation | A |
| 22 | `watchdog_polling_verified` | watchdog heartbeat | observability watchdog | A |
| 23 | `kill_switch_verified` | kill switch proof | `kill_switch_v0` | A |
| 24 | `emergency_flatten_verified` | emergency flatten proof | `emergency_gate_v0` + protector | A |
| 25 | `hitl_verified` | HITL mandatory (no auto-confirm) | approval manager + `auto_confirm_modes=[]` | A |
| 26 | `venue_gate_verified` | live venue readiness 3/3 | `ensure_live_venue_readiness` | C |
| 27 | `tca_attribution_verified` | real-fill TCA record | `alpha/tca_record.py` | B/C |
| 28 | `audit_evidence_verified` | research audit record | Research Audit Protocol (governance) | B |
| 29 | `restart_recovery_verified` | restart drill evidence | `recovery_v0` | C |
| 30 | `rollback_plan_ok` | rollback/runbook ready | docs/ops runbooks | C |
| 31 | `credential_profile_isolated` | credential isolation proof | `core/secrets` boundary + tests | A/C |
| 32 | `operational_runbook_ready` | runbook ready | docs/ops | C |
| 33 | `operational_monitoring_ok` | monitoring/observability ready | observability config | A |

**Scoping decision (FACT + rationale):** only the *matrix* is delivered here. No writer was
implemented for any flag, because (a) `current_readiness_verdict()` ignores externally written
state, so a writer alone cannot change I4 without editing the readiness consumer, and (b) editing
that consumer to make I4 reachable is exactly the change GATE-E2 refused to approve and Phase 8
of this Gate forbids ("never hardcode/default/infer/mirror to make I4 true").
→ Writers are `REQUIRED_CHANGE` items under a dedicated Gate (section 9/10).

## 7. H-BBO-CD Separation Proof

FACT — repository-wide search (`rg`, excluding `.codegraph`) for
`clean.?day|discovery_window|clean UTC` returns hits **only** in
`src/sigforge/layer7_evolution/research/` (`clean_day.py`, and the new `rolling_window.py` docstring).
No file under `src/sigforge/application/**`, `src/sigforge/layer5_execution/**` or
`src/sigforge/contracts/**` references clean-day or discovery windows.

FACT — R7's 33 flags contain no BBO/discovery/clean-day entry; `application/promotion/contract.py`
(R4–R7) inputs/exit-evidence contain none; `layer7_evolution/alpha/**` has no bookticker/BBO import.

FACT — the unit contract scopes `discovery_window_days` to the unit
(`docs/research/2026-09-05-btc-only-current-data-contract-draft.md` §7;
`preregistration.v2.md` §3 "D is unit-local and not part of identity").

INFERENCE — therefore `H-BBO-CD 30 clean days != 1H rolling 30D != production qualification
!= certification timer`, and the 1H mainline is not blocked by the H-BBO-CD window.

OBSERVED — H-BBO-CD Discovery state during this Gate: the collector started at
`2026-09-16T05:23:04Z` and **exited at 05:37:13Z** with
`RuntimeError: collector reconnect failed after 5 attempts` (6 reconnect attempts) preceded by
repeated `websockets` internal errors (`AttributeError: 'ClientConnection' object has no attribute
'recv_messages'` on `connection_lost(ConnectionResetError())`).
`bookticker status` verdict = `PARTIAL_DAY_PRESENT`; same-day resume is refused by WORM design.
No clean day was lost (the start day was partial → NON_CLEAN by construction).
This Gate neither restarted nor modified the collector.

## 8. Test Evidence

FACT — targeted suites (all green):

~~~text
pytest tests/test_rolling_window.py            -> 11 passed
pytest tests/test_hourly_research_cycle.py     -> 10 passed
pytest tests/test_threshold_semantics.py       ->  4 passed
~~~

Coverage: exact 720-bar window · unclosed bar dropped (never used) · gap/duplicate/out-of-order/
wrong-timeframe/insufficient/stale all fail-closed · deterministic content-bound fingerprint ·
no certified version → no decision/intent · certified version → StrategyDecision → TradeIntent ·
parity with the sanctioned `StrategyIntentResolver` · certified version without evidence →
fail-closed (no fabricated sample_count) · stale/gapped window → no intent · future bars do not
change the hourly context · re-certification is definitional (not hourly) · supersede marks
previous inactive · 8 bps screens but never certifies · 22 bps / n≥50 enforced ·
cycle/authority modules never import execution/Policy/OMS.

## 9. Remaining Human Gates

~~~text
Gate 2  R7/I4 evidence wiring approval (33-flag matrix → writers + readiness-consumer change;
        architecture work, adjacent to the Frozen execution spine)
Gate 3  1H Research Unit Admission (new unit: preregistration + admission for the 1H strategy)
Gate 4  1H strategy/alpha version Certification decision (PHASE E)
Gate 5  1H strategy Production Handoff registration (PHASE H) + live authorization (PHASE F/G)
Gate 6  H-BBO-CD collector continuity decision (restart policy for the next UTC day;
        WS reconnect hardening) — Discovery-scope, not this Gate
~~~

## 10. Remaining Frozen Change Proposals

~~~text
FR-1  (PROPOSAL ONLY) Provide an explicit, auditable mechanism for a certified EXPERIMENTAL
      execution scope in live mode. Holds the GATE-E2 conclusion: NOT APPROVABLE under current
      governance; no change proposed here.
FR-2  (PROPOSAL ONLY) `layer5_execution/pipeline.py` LIVE I6 gate currently rejects ALL OPEN
      intents while I4 is unreachable. Any change to that gate is a TYPE G Frozen change and
      requires its own Human Gate + Change Ledger row + Frozen exception (C1-FZ pattern).
Nothing in FR-1/FR-2 was implemented or modified.
~~~

## Status roll-up

~~~text
DONE        : R1 rolling window · R2 hourly cycle · R4 certified strategy version ·
              R5 threshold semantics (+ documentation + tests)
BLOCKED     : nothing in this Gate's scope
HUMAN GATE  : Gate 2 (R7/I4 wiring) · Gate 3 (1H unit admission) · Gate 4 (certification) ·
              Gate 5 (handoff + live) · Gate 6 (H-BBO-CD continuity)
FROZEN      : FR-1 · FR-2 (proposals only)
UNKNOWN     : real measured evidence, certification outcome, and live readiness remain unknown
              by design (no evidence exists yet)
~~~
