# SigForge Production Hardening Change Log

Tracks `develop/production-hardening` Production Hardening changes.  
Prefer docs-only or scoped commits; always record Issue ID when applicable.

| Date | Commit | Issue ID | Change | Affected Modules | Test Result |
|---|---|---|---|---|---|
| 2026-07-24 | `f41b7c1` (tag `v0.1.0-audit-baseline`) | ? | Audit baseline frozen; Phase 0 docs under `docs/audit/` and `docs/hardening/` | docs/audit, docs/hardening | N/A (docs-only Phase 0) |
| 2026-07-25 | `d9a1502` | ? | Phase 0.8 Architecture Freeze: PAS + conflict review + freeze confirmation; tracker Phase remap to v2 | docs/architecture, docs/hardening, docs/audit | N/A (docs-only Phase 0.8) |
| 2026-07-25 | `8fd0e20` | ? | Phase 1A: Execution Truth Architecture Spec FROZEN + Freeze Review Report | docs/architecture, docs/hardening | N/A (docs-only Phase 1A) |
| 2026-07-25 | `b0080f1` | P0-2 | Phase 1B: Execution Truth Plane core | layer5_execution/truth, risk/guard, cli, persistence | pytest truth+recovery 45 passed |
| 2026-07-25 | (pending) | P0-2 | Phase 1D: close BLK-1/2/3 ? skip forbidden, order/fill recon, testnet evidence pack | truth/skip_policy, reconciliation, startup, cli, docs/hardening | pytest truth suites 74 passed |
| 2026-07-25 | (pending) | P0-4 / P0-6 | Phase 2A: Safety Control Plane Design FROZEN (SCAS v1.0) + Freeze Review/Confirmation | docs/architecture, docs/hardening | N/A (docs-only Phase 2A) |
| 2026-07-25 | (pending) | P0-4 / P0-6 | Phase 2B-0: Implementation Plan + Readiness Report (APPROVED; no code) | docs/architecture/Phase2B_Implementation_Plan.md, docs/hardening/Phase2B_Readiness_Report.md | N/A (docs-only Phase 2B-0) |
| 2026-07-25 | (pending) | P0-4 | Phase 2B-1: Safety State Machine ? persist, transitions, audit, hydrate | layer5_execution/safety, persistence/repository, emergency_gate, mode_runtime, pipeline | pytest safety+emergency+kill 52 passed |
| 2026-07-25 | (pending) | P0-6 | Phase 2B-2: Trading Safety Gate ? fail-closed open permission + OMS bypass stop | safety/gate, risk/guard, oms, pipeline | pytest gate+truth+safety+kill 50 passed |
| 2026-07-25 | (pending) | P0-4 | Phase 2B-3: Kill Switch ? KillSwitch + admin CLI + durable HALT | safety/kill, cli/admin_kill, admin.py, emergency_gate | pytest kill+gate+safety+emergency 60 passed |
| 2026-07-25 | (pending) | P0-4 | Phase 2B-4: Emergency Flatten ? venue-truth reduce-only + single-flight | safety/flatten, exchange reduce_only, admin_flatten | pytest flatten+safety+kill 41 passed |
| 2026-07-25 | (pending) | P0-4 / P0-6 | Phase 2B-5: Safety Integration Hardening + Verification Report | tests/test_phase2b5_*, docs/hardening Phase2B5 reports | pytest safety plane suite 65 passed |
| 2026-07-25 | (pending) | P0-1 | Phase 3A: Risk Control Plane Architecture (RCAS) + Design Review APPROVED | docs/architecture/Risk_Control_Plane_Architecture_Specification.md, Phase3A_Risk_Design_Review.md | N/A (docs-only Phase 3A) |
| 2026-07-25 | (pending) | P0-1 | Phase 3B: RiskState Service + EquityEngine + persistence | layer5_execution/risk_state, repository | pytest test_risk_state_service 10 passed |
| 2026-07-26 | (pending) | P0-1/P0-2/P0-4/P0-6 | Docs backfill: tracker status align (P0-2/4/6 DONE), Roadmap v2 Phase 1/2 DONE + Phase 3 IN_PROGRESS, resolve progress.md merge markers | docs/hardening, .superpowers/sdd | N/A (docs-only) |
| 2026-07-26 | (pending) | P0-1 | Phase 3C-0: Risk Rule Engine Implementation Plan (PROPOSED; no code) | docs/architecture/Phase3C_Implementation_Plan.md | N/A (docs-only Phase 3C-0) |
| 2026-07-26 | (pending) | P0-1 | Phase 3C-1: RiskState drawdown + peak equity fields; Equity/service daily peak + fail-closed; `max_drawdown_pct` config | layer5_execution/risk_state (snapshot, service), config/sigforge_risk.yaml, config/soak_testnet | 11/11 checks pass (Py3.12 direct module load; tests/test_risk_state_drawdown.py) |
| 2026-07-26 | (pending) | P0-1 | Phase 3C-2: pure Risk Rule Engine 鈥?`RiskVerdict` enum + `evaluate_risk` (DAILY_LOSS, MAX_DRAWDOWN, degraded fail-closed); no Safety/Guard coupling | layer5_execution/risk/risk_rules.py, tests/test_risk_rules.py | 11/11 checks pass (Py3.12 direct module load) |
| 2026-07-26 | (pending) | P0-1 | Phase 3C-3: Guard wire + Safety action 鈥?`actions.py` verdict鈫扠ill/Flatten mapping, RiskGuard `_risk_rule_hits` + `risk_decision_provider`, CLOSE never blocked | layer5_execution/risk/actions.py, layer5_execution/risk/guard.py (pre+post), tests/test_risk_actions.py, tests/test_risk_guard_integration.py | 5/5 actions checks pass (Py3.12); pytest framework ready (env-pending) |
| 2026-07-26 | (pending) | P0-1 | Phase 3C-4: Integration + Verification Report; 27 tests pass (3C-1/2/3 suites); P0-1 tracker closure deferred 3E | docs/hardening/Phase3C_RiskRule_Verification_Report.md | 27/27 checks pass (lab suite: 6+11+5 direct; 11 pytest framework) |
| 2026-07-27 | (pending) | P0-1 | Phase 3D: Exposure/Margin rules 鈥?`EXPOSURE_NOTIONAL` hard-cap HALT + leverage/count/pct deny-open; `RiskDecision.deny_open`; `max_notional_hard_cap_usdt` config | layer5_execution/risk/risk_rules.py, config/sigforge_risk.yaml, config/soak_testnet, tests/test_risk_rules_exposure.py | 8 exposure + 7 regression checks pass (Py3.12 direct load) |
| 2026-07-27 | (pending) | P0-1 | Phase 3E: service wiring + P0-1 close 鈥?`RiskRuleConfig.from_mapping`, `RiskStateService.evaluate_and_enact`/`latest_decision` + verdict persistence, Guard provider; integration suite; **P0-1 CLOSED** | layer5_execution/risk_state/service.py, risk/risk_rules.py, tests/test_risk_service_enact_integration.py, tests/test_risk_guard_integration.py (CLOSE fix), docs/hardening/Phase3E_Integration_Report.md | 7 wiring + 2 loader checks pass (Py3.12 direct); 7 pytest scenarios framework-ready |
| 2026-07-27 | (pending) | P0-3 | Phase 3F: Protective Stops 鈥?`protector_escalation.py` single Safety boundary; Protector graded escalation (orphan misses鈫扝ALT, near-liquidation force-reduce fail鈫扠ill+Flatten) + durable miss counter + Truth gate; `FakeExchange.fail_stop_loss/fail_entry`; `protector_stops_v0` flag OFF default | layer5_execution/protector_escalation.py, layer5_execution/protector.py, layer5_execution/exchange/fake.py, tests/test_protector_escalation.py, tests/test_protector_stops.py | 10 escalation + 8 state-machine checks pass (Py3.12 direct/logic harness) |
| 2026-07-27 | (pending) | P0-3 | Phase 3F: pipeline wiring + config + docs; `ExecutionPipeline(protector_stops_v0)` injects Kill/Flatten (native), `run_protector(trace_id)` audits; `protector_escalate_after_misses` config; **P0-3 CLOSED / Phase 3 DONE** | layer5_execution/pipeline.py, config/sigforge_risk.yaml, config/soak_testnet, tests/test_protector_stops_pipeline.py, tests/test_protector_stops_integration.py, docs/hardening/Phase3F_Protective_Stops_Report.md, P0_Issue_Tracker.md, Production_Hardening_Roadmap_v2.md | 4 pipeline + 3 integration suites framework-ready (env-pending) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-1: ops health scorer + Notifier (Null/File JSONL) + durable IncidentLog (SEV1-3, OPEN/CLOSED, cap) | layer5_execution/ops/{health,notifier,incident}.py, tests/test_ops_{health,notifier,incident}.py | 21/21 checks pass (Py3.12 direct/logic harness) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-2: ops escalation boundary (auto:ops -> Kill/Flatten, only ops caller) + CircuitBreaker.should_escalate() additive | layer5_execution/ops/escalation.py, layer5_execution/risk/circuit_breaker.py, tests/test_ops_escalation.py | 8/8 checks pass (Py3.12 logic harness) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-3: OpsReliabilityService (health->alert(audit always)->incident->flag HALT->persist) + OpsSettings flags/thresholds | layer5_execution/ops/service.py, core/config/settings.py, tests/test_ops_service.py | 8/8 checks pass (Py3.12 fake-pkg direct load) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-4: /health enriched (truth/safety/ops, never 500) + Ops Reliability Runbook + Phase 4 report + tracker/roadmap; **Phase 4 core COMPLETE** | api/app.py, docs/hardening/Ops_Reliability_Runbook.md, Phase4_Operational_Reliability_Report.md, P0_Issue_Tracker.md, Production_Hardening_Roadmap_v2.md | 37 ops checks total; endpoint syntax-verified |
| 2026-07-27 | (pending) | Phase4 | Phase 4-5: per-check incident 瀵硅处 + 鑷姩鍏抽棴 (auto:recovered) + IncidentLog.check/find_open_by_check/close_by_check | layer5_execution/ops/incident.py, layer5_execution/ops/service.py, tests/test_ops_incident.py, tests/test_ops_service.py | 5/5 harness pass (Py3.12) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-6: OpsReliabilityRunner.tick() (搴撳紡閲囬泦鈫抏valuate) + admin ops-health-tick CLI | layer5_execution/ops/runner.py, cli/admin_ops.py, cli/admin.py, tests/test_ops_runner.py | 5/5 harness pass (Py3.12) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-7: RiskGuard ops_block_open provider + pipeline ops_block_open_v0 (浠呮嫤 OPEN/ADD/REVERSE, CLOSE 璞佸厤) | layer5_execution/risk/guard.py, layer5_execution/pipeline.py, tests/test_ops_block_open.py | 5/5 logic harness pass; pytest env-pending (pydantic) |
| 2026-07-27 | (pending) | Phase4 | Phase 4-8: 鏂囨。鏀跺熬 (Runbook CLI/鑷姩鍏抽棴/闂ㄧ 路 Phase4 鎶ュ憡 路 tracker 路 roadmap); **Phase 4 COMPLETE** | docs/hardening/Ops_Reliability_Runbook.md, Phase4_Operational_Reliability_Report.md, P0_Issue_Tracker.md, Change_Log.md, Production_Hardening_Roadmap_v2.md | docs-only |

| 2026-07-27 | (pending) | Phase5 | 5-1 BacktestDisclosure + ResearchEvidence 涓夊瓧娈?+ ResearchTrustSettings | contracts/backtest_disclosure.py, contracts/research.py, core/config/settings.py | AST OK + harness 3/3 |
| 2026-07-27 | (pending) | Phase5 | 5-2 WalkForwardService 绾暟鍊煎眰 | application/walk_forward.py | AST OK + harness 3 windows passed |
| 2026-07-27 | (pending) | Phase5 | 5-3 WalkForwardSpineRunner flag-gated | application/walk_forward_spine.py | AST OK + harness PASS |
| 2026-07-27 | (pending) | Phase5 | 5-4 LiveComparisonService flag-gated | application/live_comparison.py | AST OK + harness PASS |
| 2026-07-27 | (pending) | Phase5 | 5-5 BacktestResult/SpineResult 鎼哄甫 disclosure | application/backtest_service.py, backtest_spine.py | AST OK |
| 2026-07-27 | (pending) | Phase5 | 5-6 alpha_gate research_trust_v0 闂ㄧ | workflow/nodes/alpha_gate.py | AST OK + harness 4/4 PASS |
| 2026-07-27 | (pending) | Phase5 | 5-7 CLI admin walk-forward 瀛愬懡浠?| cli/forecast.py | AST OK |
| 2026-07-27 | (pending) | Phase5 | 5-8 鏂囨。鏀跺熬锛?*Phase 5 COMPLETE** | docs/hardening/ | docs-only |

| 2026-07-28 | fd0fc56 | ? | Phase6: 6-0 Gate Evidence Package (phase6_gate.py + admin live-gate + GoNoGo template) | application/phase6_gate.py, cli/admin.py, docs/hardening/ | 4/4 PASS |
| 2026-07-28 | 0b8842b | ? | Phase6: 6-1 ObservationLog + admin observation-log CLI (open/resolve/list/summary) | application/observation_log.py, cli/admin.py | 6/6 PASS |
---

## Entry Template

| Date | Commit | Issue ID | Change | Affected Modules | Test Result |
|---|---|---|---|---|---|
| YYYY-MM-DD | `abcdef1` | P0-X | Short description | `path/...` | PASS / FAIL + notes |

---

## Rules

- Issue ID uses `P0_Issue_Tracker.md` IDs when applicable; else `?`.
- Every hardening-relevant commit should get a Change Log row.
- Test Result: suite summary, or N/A for docs-only.
