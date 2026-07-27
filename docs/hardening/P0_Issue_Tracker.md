# SigForge P0 Issue Tracker

| Field | Value |
|---|---|
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Canonical Architecture** | `docs/architecture/Production_Architecture_Specification.md` (**FROZEN**) |
| **Roadmap** | `docs/hardening/Production_Hardening_Roadmap_v2.md` (**FROZEN**) |
| **Status Legend** | `OPEN` · `IN_PROGRESS` · `BLOCKED` · `DONE` · `WONTFIX` |

> Phase 列与 Trading Planes / Roadmap v2 对齐。P0 IDs 为追踪标签；交付单位是 Plane。

---

## Active P0 Tracker

| ID | Issue | Severity | Status | Phase (v2 / FROZEN) |
|---|---|---|---|---|
| P0-1 | Daily Loss Risk | P0 | **DONE** (Phase 3C–3E COMPLETE; Daily-Loss/DD/Exposure closed-loop → Safety HALT, non-bypassable; evidence: `docs/hardening/Phase3E_Integration_Report.md`) | Phase3 Risk Control Plane |
| P0-2 | Position Sync / Execution Truth | P0 | **DONE** (Phase 1 Complete; 1C-R Re-Verification PASS) | Phase1 Execution Truth Plane |
| P0-3 | Stop Loss Protection | P0 | **DONE** (Phase 3F COMPLETE; graded protective-stop escalation → Safety HALT/EMERGENCY, non-bypassable, flag-gated; evidence: `docs/hardening/Phase3F_Protective_Stops_Report.md`) | Phase3 Risk Control Plane |
| P0-4 | Kill Switch | P0 | **DONE** (Phase 2B COMPLETE; KillSwitch + admin CLI + durable HALT) | Phase2 Safety Control Plane |
| P0-5 | Backtest Reliability | P0 | **DONE** (Phase 5 COMPLETE; BacktestDisclosure + WalkForwardService + ResearchTrustGate) | Phase5 Research Trust Plane |
| P0-6 | Live Safety Gate | P0 | **DONE** (Phase 2B COMPLETE; Trading Safety Gate v1 fail-closed) | Phase2 Safety Control Plane |

### Phase 1 Gate Blocking Issues (from Phase 1C)

| ID | Issue | Status | Closed in |
|---|---|---|---|
| BLK-1 | Skip flags bypass Fail Closed on testnet/live | **CLOSED** | Phase 1D |
| BLK-2 | Order/Fill reconciliation missing | **CLOSED** | Phase 1D |
| BLK-3 | Testnet Verification Evidence Pack missing | **CLOSED** | Phase 1D |

**Phase 1C-R (2026-07-25):** Re-Verification **PASS** · Phase 1 Gate **PASS** · Phase 1 Complete (Truth) **TRUE**  
**Phase 2 (2026-07-25):** Safety Control Plane **COMPLETE** (2B-1…2B-5; 65 tests passed) — Kill / Gate / Flatten / State Machine.  
**Phase 3 (2026-07-27):** 3A design **APPROVED**; 3B RiskState **COMPLETE**; 3C Rule Engine (Daily Loss + Max DD + Guard/Safety wire) **COMPLETE**; 3D Exposure/Margin **COMPLETE**; 3E Integration + service wiring + P0-1 close **COMPLETE**; 3F Protective Stops + P0-3 close **COMPLETE**. **P0-1 + P0-3 CLOSED. Phase 3 DONE.**  
**Phase 4 (2026-07-27):** Operational Reliability Plane **COMPLETE** — ops health scorer + Notifier (audit always-on, file sink flag-gated) + durable IncidentLog + `auto:ops` escalation boundary (flag-gated) + enriched `/health` + Restart/Kill drill runbook. Evidence: `docs/hardening/Phase4_Operational_Reliability_Report.md`. 收尾交付 (2026-07-27): per-check incident 自动关闭 (`auto:recovered`) + 库式 `OpsReliabilityRunner.tick()` + `admin ops-health-tick` CLI + `ops_block_open_v0` 开仓硬门禁 (CLOSE 豁免)。Deferred (documented): external alert transport, `last_order_age`.  
**Next allowed:** `Start Phase 5 - Research Trust Plane (P0-5)` (not auto-started).

### Plane contract additions

| Capability | Plane |
|---|---|
| Fill Confirmation / Fill Truth / Full Reconciliation | Phase1 Truth |
| Startup Recovery / State Persistence / Skip Policy | Phase1 Truth |
| Emergency Flatten / Trading Safety Layer | Phase2 Safety |
| Equity Service / Drawdown / Exposure | Phase3 Risk |

---

## Notes

1. Hardening P0-1…P0-6 ≠ architecture Gap `P0-01`…`P0-08`。  
2. 未完成 Truth+Safety+Risk 强制项前，禁止无门禁真实资金交易。  
3. Phase 1 Complete 仍取决于 Re-Verification Gate PASS。
