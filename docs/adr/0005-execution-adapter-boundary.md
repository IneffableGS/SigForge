# ADR-0005: 外部执行适配器定位（含 Freqtrade 等）

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

Freqtrade 等外部执行系统易被误判为产品中轴；适配器「下单/入队成功」易与 Authorized、Filled 或 Intent 成功混用，污染生命周期语义（ADR-0004）与身份（ADR-0001）。

## Decision

1. 外部执行系统（含 Freqtrade）仅为 **可替换 Execution Adapter**，不是 alpha brain，也不是决策中枢。
2. Adapter 只接收 **已授权** 后的执行命令（目标态为 OrderCommand；现状 Pipeline 多为 TradeIntent 直达，差距见 spine §7）。
3. Adapter「接收/入队成功」最多映射生命周期 **Enqueued**，不得称为 Filled，也不得称为 Intent 成功。
4. **Fill / Position 真相以 OMS 为准**；外部回报必须映射入 OMS 后才可称 Filled。
5. Dual-Engine / Fallback 必须更保守，默认偏向减仓/平仓能力，而非扩大开仓。

## Consequences

- 正面：与 ADR-0001/0004 对齐；对账与运维叙述可分段
- 负面：不能再用「FT success」一笔带过全链路
- Phase 0 不修改 bridge / fill-ingest 代码

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Freqtrade Plus / FT 当大脑 | 身份漂移 |
| Adapter 内做 alpha 决策 | 执行器变大脑 |
| FT/适配器 success = Filled 或 Intent 成功 | 语义污染 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 引入新执行后端
- 修改 bridge / fill-ingest / 对账
- 定义「入队成功」或外部成功指标
