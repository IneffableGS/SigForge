# Production Hardening Development Rules

适用于 SigForge 自 `v0.1.0-audit-baseline` 起的 Production Hardening 工作。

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

每个 P0 / P1 必须独立 commit。

示例：

```text
fix(P0-6): add live safety gate
fix(P0-2): fail-closed position sync on mismatch
fix(P0-1): enforce daily loss hard limit
```

要求：

- Commit message 含 Issue ID（`P0-x` / `P1-x`）
- 一个 commit 只服务一个主 Issue（允许必要的测试/文档陪同文件）
- 禁止「大爆炸」提交：无关格式化、无关重构、多 Issue 混装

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

- Phase 0 禁止改交易/策略/Alpha/OMS/EMS/Risk/Position/回测核心逻辑（本阶段仅治理与文档）。
- 未关闭 Tracker 中 P0-1…P0-6 前，**不得**建议或执行无门禁真实资金交易。
- 破坏性操作（force push、丢弃 baseline tag、跳过 hooks）需 Release Manager 显式批准。

---

## Related Documents

- `docs/audit/Quant_Trading_System_Production_Audit_Report.md`
- `docs/hardening/Production_Hardening_Roadmap.md`
- `docs/hardening/P0_Issue_Tracker.md`
- `docs/hardening/Change_Log.md`
