# ADR-0002: AI 权限宪法 — 无直接执行权

- Status: Accepted
- Date: 2026-07-17
- Phase: 0

## Context

SigForge 以 AI Native 为卖点，Agent、Tool、MCP、Workflow 节点会持续增强。若缺少硬权限宪法，会出现：LLM 直连 Broker、Tool 下单、或「紧急情况下绕过风控」等架构级不可接受路径。

## Decision

1. AI（含 Research/Agent/LLM Tool）**没有**直接执行权。
2. AI **可以**产出：ResearchReport / AgentEvidence、Signal 输入特征、讨论与合议材料、经 Supervisor 校验的 **TradeIntent**。
3. AI **不可以**：调用 Broker/Exchange API、发布 `OrderCommand`、修改 OMS 真相、绕过 Policy（Soft Gate / Hard Risk / Approval）。
4. Agent Tool 默认**无交易类权限**；若未来扩展，必须另开 ADR（如 ADR-0305）并保持本决策不被削弱。
5. 违规路径视为**架构缺陷**，不是可配置「功能开关」。

## Consequences

- 正面：Intent Integrity 与 Policy Bypass Count=0 有裁决依据；边界图不得出现 AI→Broker 合法边。
- 负面：某些「全自动一键成交」演示不可作为默认架构；HITL/Policy 成本保留。
- 检测：新增 Tool、MCP、Workflow 触达执行面时，必须做权限审查（对照本 ADR）。

## Alternatives Rejected

| 选项 | 拒绝原因 |
|---|---|
| LLM / Agent 直接下单 | 破坏架构级门禁与审计 |
| Agent 持有交易所密钥 | 执行权泄漏到认知面 |
| 「紧急时 AI 可绕过 Hard Risk」 | 紧急通道会变成默认旁路 |
| 用聊天/评级结果当作已授权订单 | 降级 TradeIntent 合同 |

## Phase Applicability

Phase 0 起全阶段有效；Phase 3 Tool 权限模型细化时不得与本 ADR 矛盾。

## Review Trigger

- 新增 Agent Tool / MCP 工具可能下单或改单
- Workflow 节点拟写 live OrderCommand
- 提案「自动驾驶」或关闭 Hard Risk
- 执行适配器回调试图改 Intent 并成交
