# ADR-0007: Policy Plane 分层 — 软门禁 / 硬风控 / Approval

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

Soft Gate、Hard Risk、Approval 易被混用；CLI 交互或 Agent 对话可能被误认为 HITL 权威；紧急绕过 Hard Risk 的诱惑会制造 Policy bypass。

## Decision

1. Policy 分三层，决策权以 `docs/architecture/policy-plane-charter.md` 矩阵为准。
2. Soft Gate 默认仅降权/提示/延迟，**不**单独构成最终放行；配置阻断开仓须显式视为提升特例。
3. Hard Risk 可一票否决交易；未通过不得 Authorized。
4. HITL 权威在 Approval，不在聊天或临时 `y/N` 交互前台。
5. 任何自动调权、Workflow、Tool 不得绕过 Hard Risk。

## Consequences

- 正面：门禁评审有层级语言；Policy Bypass Count 可审计
- 负面：部分「软拒绝即硬拒绝」的口语需改写
- Phase 0 不收敛代码拦截点，只登记差距

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Soft 默认等于硬拒绝 | 混淆降级与否决 |
| 交互 y/N 取代 Approval | 权威错位 |
| 紧急时 AI/Tool 绕过 Hard Risk | 旁路永久化 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 新增 Gate 或改变 Soft→Hard 提升规则
- 修改 Approval 流程
- 提议绕过 Hard Risk 的「紧急通道」
