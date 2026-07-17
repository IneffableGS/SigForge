# ADR-0004: 执行生命周期分段语义

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

若用单一 success 覆盖 Intent/授权/入队/提交/成交/归因，将污染审计、对账与 Research-to-Execution 对齐讨论。

## Decision

1. 强制使用六段：IntentProposed → Authorized → Enqueued → Submitted → Filled → Outcome。
2. 分段定义、反例与禁止混用词以 `docs/architecture/execution-lifecycle.md` 为准。
3. 成交真相以 OMS 的 Fill/Position 为准，不以讨论事件或适配器口语「成功」为准。
4. 文档、日志、CLI 叙述必须点名生命周期段，禁止笼统 success。

## Consequences

- 正面：语义可审计；为 Phase 1 OMS/E1.3 与 Phase 2 R2E 奠基
- 负面：现有 `OrderResult.success` 等命名需在 Phase 1 治理（本阶段只登记）

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 单布尔 success 覆盖全链路 | 不可审计 |
| 用讨论/研究事件当 Fill | 真相错位 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 引入新执行后端或改 OrderResult 语义
- 定义回测/纸面「成功」指标
- 对账与 bridge 回报映射变更
