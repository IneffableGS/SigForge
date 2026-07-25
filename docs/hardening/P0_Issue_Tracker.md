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
| P0-1 | Daily Loss Risk | P0 | **IN_PROGRESS** (Design→Implementing; 3B RiskState DONE) | Phase3 Risk Control Plane |
| P0-2 | Position Sync / Execution Truth | P0 | IN_PROGRESS | Phase1 Execution Truth Plane |
| P0-3 | Stop Loss Protection | P0 | OPEN | Phase3 Risk Control Plane |
| P0-4 | Kill Switch | P0 | OPEN | Phase2 Safety Control Plane |
| P0-5 | Backtest Reliability | P0 | OPEN | Phase5 Research Trust Plane |
| P0-6 | Live Safety Gate | P0 | OPEN | Phase2 Safety Control Plane |

### Phase 1 Gate Blocking Issues (from Phase 1C)

| ID | Issue | Status | Closed in |
|---|---|---|---|
| BLK-1 | Skip flags bypass Fail Closed on testnet/live | **CLOSED** | Phase 1D |
| BLK-2 | Order/Fill reconciliation missing | **CLOSED** | Phase 1D |
| BLK-3 | Testnet Verification Evidence Pack missing | **CLOSED** | Phase 1D |

**Phase 1C-R (2026-07-25):** Re-Verification **PASS** · Phase 1 Gate **PASS** · Phase 1 Complete (Truth) **TRUE**  
**Next allowed:** `Start Phase 2 - Safety Control Plane` (not auto-started).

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
