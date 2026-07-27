# SigForge P0 Issue Tracker

| Field | Value |
|---|---|
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Canonical Architecture** | `docs/architecture/Production_Architecture_Specification.md` (**FROZEN**) |
| **Roadmap** | `docs/hardening/Production_Hardening_Roadmap_v2.md` (**FROZEN**) |
| **Status Legend** | `OPEN` 路 `IN_PROGRESS` 路 `BLOCKED` 路 `DONE` 路 `WONTFIX` |

> Phase 鍒椾笌 Trading Planes / Roadmap v2 瀵归綈銆侾0 IDs 涓鸿拷韪爣绛撅紱浜や粯鍗曚綅鏄?Plane銆?
---

## Active P0 Tracker

| ID | Issue | Severity | Status | Phase (v2 / FROZEN) |
|---|---|---|---|---|
| P0-1 | Daily Loss Risk | P0 | **DONE** (Phase 3C鈥?E COMPLETE; Daily-Loss/DD/Exposure closed-loop 鈫?Safety HALT, non-bypassable; evidence: `docs/hardening/Phase3E_Integration_Report.md`) | Phase3 Risk Control Plane |
| P0-2 | Position Sync / Execution Truth | P0 | **DONE** (Phase 1 Complete; 1C-R Re-Verification PASS) | Phase1 Execution Truth Plane |
| P0-3 | Stop Loss Protection | P0 | **DONE** (Phase 3F COMPLETE; graded protective-stop escalation 鈫?Safety HALT/EMERGENCY, non-bypassable, flag-gated; evidence: `docs/hardening/Phase3F_Protective_Stops_Report.md`) | Phase3 Risk Control Plane |
| P0-4 | Kill Switch | P0 | **DONE** (Phase 2B COMPLETE; KillSwitch + admin CLI + durable HALT) | Phase2 Safety Control Plane |
| P0-5 | Backtest Reliability | P0 | **DONE** (Phase 5 COMPLETE; BacktestDisclosure + WalkForwardService + ResearchTrustGate) | Phase5 Research Trust Plane |
| P0-6 | Live Safety Gate | P0 | **DONE** (Phase 2B COMPLETE; Trading Safety Gate v1 fail-closed) | Phase2 Safety Control Plane |

### Phase 1 Gate Blocking Issues (from Phase 1C)

| ID | Issue | Status | Closed in |
|---|---|---|---|
| BLK-1 | Skip flags bypass Fail Closed on testnet/live | **CLOSED** | Phase 1D |
| BLK-2 | Order/Fill reconciliation missing | **CLOSED** | Phase 1D |
| BLK-3 | Testnet Verification Evidence Pack missing | **CLOSED** | Phase 1D |

**Phase 1C-R (2026-07-25):** Re-Verification **PASS** 路 Phase 1 Gate **PASS** 路 Phase 1 Complete (Truth) **TRUE**  
**Phase 2 (2026-07-25):** Safety Control Plane **COMPLETE** (2B-1鈥?B-5; 65 tests passed) 鈥?Kill / Gate / Flatten / State Machine.  
**Phase 3 (2026-07-27):** 3A design **APPROVED**; 3B RiskState **COMPLETE**; 3C Rule Engine (Daily Loss + Max DD + Guard/Safety wire) **COMPLETE**; 3D Exposure/Margin **COMPLETE**; 3E Integration + service wiring + P0-1 close **COMPLETE**; 3F Protective Stops + P0-3 close **COMPLETE**. **P0-1 + P0-3 CLOSED. Phase 3 DONE.**  
**Phase 4 (2026-07-27):** Operational Reliability Plane **COMPLETE** 鈥?ops health scorer + Notifier (audit always-on, file sink flag-gated) + durable IncidentLog + `auto:ops` escalation boundary (flag-gated) + enriched `/health` + Restart/Kill drill runbook. Evidence: `docs/hardening/Phase4_Operational_Reliability_Report.md`. 鏀跺熬浜や粯 (2026-07-27): per-check incident 鑷姩鍏抽棴 (`auto:recovered`) + 搴撳紡 `OpsReliabilityRunner.tick()` + `admin ops-health-tick` CLI + `ops_block_open_v0` 寮€浠撶‖闂ㄧ (CLOSE 璞佸厤)銆侱eferred (documented): external alert transport, `last_order_age`.  
**Next allowed:** `Start Phase 5 - Research Trust Plane (P0-5)` (not auto-started).

**Phase 5 (2026-07-27):** Research Trust Plane **COMPLETE** — BacktestDisclosure + ResearchEvidence trust fields + WalkForwardService + WalkForwardSpineRunner + LiveComparisonService + alpha_gate research_trust_v0 gate + admin walk-forward CLI. Evidence: `docs/hardening/Phase5_Research_Trust_Report.md`. P0-5 CLOSED.

**Phase 6 Engineering Prep (2026-07-28):** 6-0 Gate Evidence Package (`phase6_gate.py` + `admin live-gate` + `Phase6_GoNoGo_Template.md`) COMPLETE. 6-1 Observation Window Log (`observation_log.py` + `admin observation-log`) COMPLETE. 10/10 tests pass. **Phase 6 工程准备 COMPLETE — 待 Testnet 配置 + Gate 证据包生成 + 书面批准。**

### Plane contract additions

| Capability | Plane |
|---|---|
| Fill Confirmation / Fill Truth / Full Reconciliation | Phase1 Truth |
| Startup Recovery / State Persistence / Skip Policy | Phase1 Truth |
| Emergency Flatten / Trading Safety Layer | Phase2 Safety |
| Equity Service / Drawdown / Exposure | Phase3 Risk |

---

## Notes

1. Hardening P0-1鈥0-6 鈮?architecture Gap `P0-01`鈥P0-08`銆? 
2. 鏈畬鎴?Truth+Safety+Risk 寮哄埗椤瑰墠锛岀姝㈡棤闂ㄧ鐪熷疄璧勯噾浜ゆ槗銆? 
3. Phase 1 Complete 浠嶅彇鍐充簬 Re-Verification Gate PASS銆?