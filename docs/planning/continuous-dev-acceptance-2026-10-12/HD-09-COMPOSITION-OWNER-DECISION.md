# HD-09 — Composition Owner 决策材料（DRAFT — NOT APPROVED）

> PAD-17 · 决策包 D-16 · 状态：OPEN / owner UNKNOWN · 决策建议，非批准。

## 1. 原始问题

哪个独立 composition root 负责协调 StrategyEngine、权威 inputs、canonical producer 与 DecisionStore？

## 2. 当前实现事实（调用关系核验）

- `strategy_decision_coordinator.py` 是 `produce_canonical_strategy_decision_from_evidence` 与 `decide_with_canonical_authority` 的**唯一**生产编排调用者（rg 全仓核验；其余命中均为测试）。
- `StrategyEngine.decide` 在 engine/coordinator 之外无生产调用（仅 layer4 legacy `_pm.decide`，非 StrategyEngine）。
- 职责分离清晰：gate（M06）→ engine（决策）→ producer（权威绑定+持久化）→ store（唯一写入）；coordinator 不解析权威、不做经济学、不触持久化细节。
- 失败语义一致：REJECT 短路 / 缺上下文 / 绑定缺失 / 回读失败全部 fail-closed（测试覆盖）。

## 3. 反证排查

- 无 CLI/API/后台入口绕过 coordinator 构建 StrategyContext（rg 核验）。
- 无第二套上下文组装或权威解析（produce 与 gate 同源 registry）。
- paper legacy 路径不产 StrategyDecision（resolver 产 TradeIntent），不属于本决策域。

## 4. 推荐：coordinator 为唯一正式编排入口

- 职责：接收权威 Market/Risk/EconomicQualified/ExecutionFeasible 输入 → 引擎 → producer → 持久化 → 回读。
- 允许依赖：authority registry、producer/store/resolver/adapter、引擎。
- 禁止依赖：venue/OMS/D7 创建/预测模型直连。
- 验收：现有 15 项 coordinator/整合/上下文测试 + 后续真实 provider 集成测试。

## 5. 边界声明（该决策不等于）

production caller 激活、真实交易、G-07/G-08/G-19 关闭、D8/OMS/Risk/HITL/Frozen Zone 变更——均不发生。

## 6. 最强反对理由

coordinator 目前仅在测试中被调用，真实运行时行为（重启恢复、可观测性）未验证——批准的是"组合根归属"，运行时成熟度仍需后续验证。
