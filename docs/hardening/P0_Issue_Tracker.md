# SigForge P0 Issue Tracker

| Field | Value |
|---|---|
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Audit** | `docs/audit/Quant_Trading_System_Production_Audit_Report.md` |
| **Status Legend** | `OPEN` · `IN_PROGRESS` · `BLOCKED` · `DONE` · `WONTFIX` |

---

## Active P0 Tracker

| ID | Issue | Severity | Status | Phase |
|---|---|---|---|---|
| P0-1 | Daily Loss Risk | P0 | OPEN | Phase3 |
| P0-2 | Position Sync | P0 | OPEN | Phase2 |
| P0-3 | Stop Loss Protection | P0 | OPEN | Phase2 |
| P0-4 | Kill Switch | P0 | OPEN | Phase3 |
| P0-5 | Backtest Reliability | P0 | OPEN | Phase5 |
| P0-6 | Live Safety Gate | P0 | OPEN | Phase1 |

---

## Notes

1. 本表为 **Production Hardening** 追踪 ID，与架构 Gap 分析中的 `P0-01`…`P0-08`（合同/引擎差距）编号空间不同，勿混用。
2. 每个 P0 必须独立 commit，格式见 `Development_Guidelines.md`。
3. 状态变更时同步更新本表，并在 `Change_Log.md` 追加一行。
4. **全部 P0 = DONE 之前，禁止无门禁真实资金交易。**

---

## Closure Checklist (per issue)

关闭任一 P0 前必须具备：

- [ ] 代码变更在 `develop/production-hardening`
- [ ] 自动化测试通过
- [ ] 审计/运维文档更新
- [ ] Change Log 条目
- [ ] Review：无无关大改
