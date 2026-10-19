# Small-live readiness 33-field producer map — 2026-10-14

> `DRAFT — EVIDENCE-BASED PRODUCER MAP — FORMAL SIGNATURE FIELDS PENDING`

## Contract

Canonical 33-field boolean contract:

`src/sigforge/application/readiness/small_live_readiness.py`

Application-owned assembler:

`src/sigforge/application/readiness/assembler.py`

`None` in `SmallLiveReadinessFacts` always becomes `False`; no field is promoted from missing evidence to success.

## Status legend

- `WIRED_BUT_SOURCE_UNVERIFIED` — producer is wired in `readiness/producers.py`; real production evidence is not yet verified.
- `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` — an authoritative subsystem exists, but is not yet connected to the readiness assembler.
- `PRODUCER_MISSING` — no current authoritative producer for the readiness semantic.

## Map

| # | field | authoritative producer / source | current status |
|---|---|---|---|
| 1 | `certified_candidate` | `certification_provenance.verify_certification_provenance` via `readiness/producers.py` | `WIRED_BUT_SOURCE_UNVERIFIED` |
| 2 | `certification_evidence_verified` | same provenance verifier | `WIRED_BUT_SOURCE_UNVERIFIED` |
| 3 | `positive_net_economics_verified` | `canonical_expected_economics.produce_expected_economics` | `WIRED_BUT_SOURCE_UNVERIFIED` |
| 4 | `ci_lower_ge_22bps_verified` | same economics producer; `PRODUCTION_MIN_EDGE_BPS` | `WIRED_BUT_SOURCE_UNVERIFIED` |
| 5 | `sample_count_ok` | same evidence producer; `research_certification.DEFAULT_MIN_SAMPLES` | `WIRED_BUT_SOURCE_UNVERIFIED` |
| 6 | `multiplicity_accounted` | `QualificationResult.criterion_results["multiplicity"] == PASS` | `WIRED_BUT_SOURCE_UNVERIFIED` |
| 7 | `no_leakage_verified` | no current authoritative readiness producer | `PRODUCER_MISSING` |
| 8 | `paper_shadow_pass` | R5 promotion evidence; no current evidence store wired to readiness | `PRODUCER_MISSING` |
| 9 | `demo_testnet_soak_pass` | R6 promotion evidence; no current evidence store wired to readiness | `PRODUCER_MISSING` |
| 10 | `soak_duration_ok` | R6 promotion evidence; no current evidence store wired to readiness | `PRODUCER_MISSING` |
| 11 | `venue_cost_verified` | TCA / venue cost pipeline; no readiness producer | `PRODUCER_MISSING` |
| 12 | `immutable_dataset_verified` | `DatasetIdentity` byte-level manifest contract | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 13 | `snapshot_fingerprint_verified` | canonical dataset / snapshot fingerprint family | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 14 | `strategy_engine_sole_intent_producer` | `ArchitectureBoundaryCheck` / coordinator ownership contract | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 15 | `risk_budget_sizing_sole_authority` | strategy engine / pipeline sizing authority | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 16 | `leverage_constraint_enforced` | strategy engine leverage checks | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 17 | `position_limits_ok` | strategy engine position limits | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 18 | `leverage_limits_ok` | strategy engine leverage limits | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 19 | `position_manager_sole_lifecycle_exit_authority` | `strategy_engine.exit_controller.ExitController` | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 20 | `reduce_only_close_verified` | strategy engine close path / OMS contract | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 21 | `reconciliation_verified` | `layer5_execution.truth.reconciliation` | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 22 | `watchdog_polling_verified` | `application.watchdog` | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 23 | `kill_switch_verified` | `layer5_execution.safety.kill.KillSwitch` / risk guard | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 24 | `emergency_flatten_verified` | emergency gate / protector escalation | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 25 | `hitl_verified` | `production_execution_authority` + approval policy | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 26 | `venue_gate_verified` | `application.venue_gate.evaluate_intent_venue_gate` | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 27 | `tca_attribution_verified` | `layer7_evolution.alpha.tca_record` | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 28 | `audit_evidence_verified` | `persistence.decision_ledger` | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 29 | `restart_recovery_verified` | `application.trading_runtime` startup recovery | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 30 | `rollback_plan_ok` | no current readiness producer | `PRODUCER_MISSING` |
| 31 | `credential_profile_isolated` | `core.secrets.provider.BinanceCredentialProvider` / secrets status | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |
| 32 | `operational_runbook_ready` | no current readiness producer | `PRODUCER_MISSING` |
| 33 | `operational_monitoring_ok` | alert contract / monitoring categories | `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED` |

## Counts

- `WIRED_BUT_SOURCE_UNVERIFIED`: 6
- `AUTHORITATIVE_PRODUCER_EXISTS_NOT_WIRED`: 20
- `PRODUCER_MISSING`: 7
- `CONTRACT_CONFLICT`: 0
- `OWNER_DECISION_REQUIRED`: 0

No readiness field should be marked true from this map alone.
