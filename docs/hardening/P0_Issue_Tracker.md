# SigForge P0 Issue Tracker

| Field | Value |
|---|---|
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Canonical Architecture** | `docs/architecture/Production_Architecture_Specification.md` (**FROZEN**) |
| **Roadmap** | `docs/hardening/Production_Hardening_Roadmap_v2.md` (**FROZEN**) |
| **Status Legend** | `OPEN` · `IN_PROGRESS` · `BLOCKED` · `DONE` · `WONTFIX` |

> **Phase 0.8 note:** Phase 列已与 Trading Planes / Roadmap v2 对齐。  
> P0 IDs 是追踪标签；**交付规划单位是 Plane，不是 Issue 瀑布。**

---

## Active P0 Tracker

| ID | Issue | Severity | Status | Phase (v2 / FROZEN) |
|---|---|---|---|---|
| P0-1 | Daily Loss Risk | P0 | OPEN | Phase3 Risk Control Plane |
| P0-2 | Position Sync | P0 | IN_PROGRESS | Phase1 Execution Truth Plane |
| P0-3 | Stop Loss Protection | P0 | OPEN | Phase3 Risk Control Plane |
| P0-4 | Kill Switch | P0 | OPEN | Phase2 Safety Control Plane |
| P0-5 | Backtest Reliability | P0 | OPEN | Phase5 Research Trust Plane |
| P0-6 | Live Safety Gate | P0 | OPEN | Phase2 Safety Control Plane |

### Plane contract additions (tracked with Planes, may use Change Log `—` or future IDs)

| Capability | Plane |
|---|---|
| Fill Confirmation / Fill Truth / Reconciliation | Phase1 Truth |
| Startup Recovery / State Persistence | Phase1 Truth |
| Emergency Flatten / Trading Safety Layer | Phase2 Safety |
| Equity Service / Drawdown / Exposure | Phase3 Risk |

---

## Notes

1. Hardening P0-1…P0-6 ≠ architecture Gap `P0-01`…`P0-08` — 勿混用。  
2. 实现按 **Plane** 排期；commit 可标注 Issue ID 以便追溯。  
3. 状态变更同步 `Change_Log.md`。  
4. **未完成 Truth+Safety+Risk 强制项前，禁止无门禁真实资金交易。**

---

## Closure Checklist (per issue)

关闭任一 P0 前必须具备：

- [ ] 代码变更在 `develop/production-hardening`
- [ ] 所属 Plane 合同未破坏（无假安全）
- [ ] 自动化测试通过
- [ ] 审计/运维文档更新
- [ ] Change Log 条目
- [ ] Review：无无关大改
