# Development Strategy 与路线

## 工程单位建议：Vertical Slice（非 Gate 颗粒）

- 现状病：工作围绕 HG-C1-2/HG-C1-3/C-1/C-2 Gate 颗粒转，语义 Gate 超前实现 2-3 身位，每个 Gate 只关语义不授权实现，导致“全 CLOSED、零可跑”。
- 建议：以 End-to-End Vertical Slice 为单位（一个 slice = Research->Decision 或 Decision->Sample 可跑通+测试），Gate 只做 slice 出口放行。Major Module/Capability 为次级单位；Sprint 只做节奏，不做 scope 单位。

## Phase 0 — System Reconstruction（本任务）

- Goal：建立 Reality Model。Entry：HEAD 9d9eea3。Exit：本目录 + final report。Tests：无需跑全量（已抽测 binding 19 passed）。

## Phase 1 — Foundation Closure（先关 R1/R2）

- Goal：canonical StrategyDecision 可生产。Work：confidence producer Gate（Q3）+ 实现 + store 先验；cost carrier schema（HG-C1-2）+ Research store。Tests：C06 pre/post 回归 + binding precondition 保持。Gate：confidence-producer Gate + HG-C1-2。Prod impact：零（仍 offline）。

## Phase 2 — Research->Evidence->Qualification（证据面收敛）

- 补 Evidence confidence（如判 Research 派生）与 cost carrier 消费，关闭 expected_* producer（Research single owner）。

## Phase 3 — Candidate->Certification（终审收紧验证）

- 以 HEAD binding precondition 为基 solely 验证：22bps/n50/net>0 + mechanical + qualification 三重在真实 Package 上跑通（非 synthetic）。

## Phase 4 — Authority->StrategyDefinition（窗口与版本）

- exact-one ref + ACTIVE window + strategy_version 不可变，已有实现，只需补过期/撤销测试。

## Phase 5 — Decision->Authorization（D7 消费）

- C06 + D7 + attempt ledger 联调（过期/冒用/重放全部拒绝）。

## Phase 6 — Intent->Execution（最小真实执行）

- 单 symbol、最小 notional、reduce-only 先行，OMS->Binance demo fill 回灌，C07/C08 全拒绝路径测试。

## Phase 7 — Truth->Sample（经济闭环）

- fee/funding/slippage 三件套回灌，EconomicSample COMPLETE 率 + net_bps 对账。

## Phase 8 — Evaluation/Evolution（回环）

- EconomicSample->alpha-report->权重/阈值回流，关闭 Research 回环。

## 最短可行闭环

```text
Current（Decision 不可生产）
 -> Phase1（confidence+cost 两 producer，约 2 slices）
 -> First End-to-End Closure（offline Research->Decision 可生产 + C06 单测通过）
 -> Phase5-6（D7 + demo 单 intent 执行）
 -> Production-Ready Strategy Path（单策略 demo 闭环）
 -> Phase7（Real Execution Truth：fee/funding/slippage 回灌 + EconomicSample COMPLETE）
```

## Route A/B/C 比较

| Route | 优点 | 缺点 | 风险 | 时间 | 适配度 |
|---|---|---|---|---|---|
| A Architecture Completion | 合约全闭合 | 慢，语义完美但跑不起来 | 过度工程 | 长 | 低（已过度） |
| B Vertical Slice（推荐） | 最快跑通、可验证 | 局部文档后补 | 切片选错返工 | 短 | 高 |
| C Production Convergence | 倒推最少工作、直奔 live | 前期 governance 压力大 | live 风险 | 中 | 中（demo 先行可降 risk） |

推荐：B 先行（Phase1->5->6 demo slice），C 的 live 部分待 Phase7 后再议，A 只收敛必要合约（confidence/cost/expected_*），其余冻结。
