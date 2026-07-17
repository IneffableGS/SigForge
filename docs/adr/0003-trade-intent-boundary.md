# ADR-0003: TradeIntent 作为决策—执行边界合同

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

系统易把评级文本、Signal、Agent 聊天或执行适配器回报误当作「已经可交易/已经交易」。需要冻结 TradeIntent 作为认知与执行之间的唯一边界合同，并明确创建/失效与字段主权。

## Decision

1. TradeIntent 是决策—执行边界合同，是 AI 认知侧最高可提交产物，**不是** Order。
2. 创建权、失效权、字段主权以 `docs/architecture/trade-intent-spine.md` 为准。
3. 可交易路径必须经 `TradeIntent → Policy → OrderCommand → OMS/Execution`。
4. Execution/Adapter 不得自造 Intent 并成交以绕过 Policy。

## Consequences

- 正面：审计与评审有统一边界；与 ADR-0002 同向强化
- 负面：演示型「一键成交」叙事必须改写
- Phase 0 与代码冲突只登记差距，不改 `src/`

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| LLM/Agent 直接下单 | 破坏边界与 ADR-0002 |
| 用 rating/decision 文本当订单 | 降级合同 |
| Adapter 自造 Intent 并成交 | 执行器变大脑 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 修改 TradeIntent schema
- 新增 Intent 提出点（含 Tool/MCP/Workflow）
- 执行适配器回调试图改 Intent 语义
