# Production Hardening Development Rules

适用于 SigForge 自 `v0.1.0-audit-baseline` 起的 Production Hardening 工作。

**Canonical architecture (FROZEN):** `docs/architecture/Production_Architecture_Specification.md`

---

## Planning Rule (Trading Planes)

排期与设计单位是 **Plane**，不是 P0 Issue 瀑布。

```text
Truth → Safety → Risk → Ops → Research → Validation → (Prop Desk)
```

禁止：

- P0 Issue Driven Development 作为主计划方式
- 边开发边改冻结架构（须 Freeze Amendment）
- 将 Institution / Multi-Venue 等 Non Goals 塞进 Hardening

P0 / P1 ID 仅作 **追踪标签**。

---

## Branch Rule

所有修改只能发生在：

```text
develop/production-hardening
```

禁止：

- 直接在 `main` / `master` 上做 Hardening 开发
- 在 audit baseline tag 所指向的提交上「就地」继续堆功能（应基于 hardening 分支前进）
- 绕过分支把交易核心改动混入无关分支后强行合并

---

## Commit Rule

在同一 Plane 内，每个逻辑交付（通常对应一个主 Issue 或一个合同切片）独立 commit。

示例：

```text
fix(P0-2): fail-closed position sync on mismatch
fix(phase1-truth): add fill reconciliation report contract
fix(P0-4): persist kill-switch safe-state
```

要求：

- 优先标注 Plane 或 Issue ID，便于追溯
- 一个 commit 只服务一个主交付切片（允许必要的测试/文档陪同文件）
- 禁止「大爆炸」提交：无关格式化、无关重构、跨 Plane 混装
- **不得**为了“关掉一个 P0”而破坏所属 Plane 合同

---

## Change Rule

每次功能修改必须包含：

```text
Code
Test
Documentation
```

缺一不可（纯文档治理变更除外，但仍须更新 `Change_Log.md`）。

---

## Review Rule

禁止一次提交大量无关修改。

Review 检查清单：

- [ ] 是否在正确分支
- [ ] 是否只触及声明的 Issue
- [ ] 是否有测试证明行为
- [ ] 是否更新 Tracker / Change Log / 相关 Runbook
- [ ] 是否引入 Live 旁路或削弱 fail-closed

---

## Safety Rule

- Phase 0 / 0.8：仅治理与文档；禁止交易核心实现。
- 未完成 Truth + Safety + Risk 强制验收前，**不得**建议或执行无门禁真实资金交易。
- 资本升档遵循 PAS Chapter 7 Capital Scaling Roadmap。
- 破坏性操作（force push、丢弃 baseline tag、跳过 hooks）需 Release Manager 显式批准。

---

## Related Documents

- `docs/architecture/Production_Architecture_Specification.md` (**FROZEN**)
- `docs/hardening/Architecture_Freeze_Confirmation.md`
- `docs/hardening/Production_Hardening_Roadmap_v2.md`
- `docs/hardening/P0_Issue_Tracker.md`
- `docs/hardening/Change_Log.md`
- `docs/audit/Quant_Trading_System_Production_Audit_Report.md`（historical）
