# Phase 1 Runtime Citizens Plan

> **日期:** 2026-07-18  
> **类型:** 规划（非实现步骤）  
> **依赖:** Phase 0 Exit Criteria 全部通过（见 `phase0-exit-report.md`）  
> **权威:** Accepted ADR > 本 Plan > Roadmap §Phase 1 摘要 > Blueprint  
> **关联 backlog:** `phase0-gap-backlog.md`

## 1. 目标

使 **Portfolio / Cache≠Snapshot / OMS 生命周期 / TradingState** 成为一等架构叙事与可验收边界；收敛预交易拦截原则；给出 Strategy 是否一等公民的过渡决议路径（ADR-0105）。

一句话：Phase 1 补齐运行时公民，而不是产品化组合优化器或大一统回测。

## 2. 非目标

- 完整 Portfolio Optimizer 产品化  
- 回测引擎大一统（Phase 2）  
- 多租户（Phase 4）  
- 默认 Agent Swarm / AI 直达 Broker（永久禁止，见 ADR-0002/0008）  
- 在未 Accepted 相关 ADR 前大规模搬迁包结构  

## 3. 运行时公民清单

| 公民 | 要达成的可读边界 | 主要 GAP | 主要 ADR |
|---|---|---|---|
| Portfolio Engine | Responsible/Forbidden；与 PM Agent / 因子组合回测语义区分 | GAP-004 | ADR-0101 |
| Trading Cache vs MarketSnapshot | 消费者与更新源不混淆 | GAP-005 | ADR-0102 |
| OMS 生命周期 | 任意样例可按六段讲述；无 success 混用；OrderCommand 裁决 | GAP-001/002/007/008 | ADR-0103 |
| TradingState | NORMAL/REDUCING/HALTED 行为差异有规范 | GAP-006 | ADR-0104 |
| Strategy（过渡） | 做或不做、如何过渡；禁止 Strategy≡Intent | （语言纪律） | ADR-0105 |
| 预交易唯一入口 | 拦截点收敛原则可叙述 | GAP-009 | ADR-0106 |

## 4. ADR-0101–0106（触发与建议序）

| ADR | 标题 | 建议时机 | 备注 |
|---|---|---|---|
| ADR-0101 | Portfolio Engine 一等公民边界 | WP-1.1 前 | 进 Phase 2 前至少 Accepted |
| ADR-0102 | Cache 与 Snapshot 分层 | WP-1.2 前 | 同上 |
| ADR-0103 | OMS 状态机与幂等 | WP-1.3 前 | 同上 |
| ADR-0104 | TradingState | WP-1.4 前 | 同上 |
| ADR-0105 | Strategy 是否一等公民 | 多策略需求出现或 WP-1.5 | 可晚于 0101–0104，但不得无限期口头拖延 |
| ADR-0106 | 预交易拦截唯一入口 | WP-1.6 前 | 建议 Phase 1 内完成 |

**硬依赖（Roadmap）：** 进入 Phase 2 前至少 **ADR-0101–0104 Accepted**。

## 5. 建议工作包（规划级）

| WP | 标题 | 关键产出（文档/边界优先） | 验收指针 |
|---|---|---|---|
| WP-1.1 | Portfolio 边界 | ADR-0101；Responsible/Forbidden；与 Intent 关系 | E1.1；GAP-004 |
| WP-1.2 | Cache ≠ Snapshot | ADR-0102；消费者矩阵 | E1.2；GAP-005 |
| WP-1.3 | OMS 生命周期硬化 | ADR-0103；OrderCommand 物化裁决；success 退役路径 | E1.3；GAP-001/002/007 |
| WP-1.4 | TradingState | ADR-0104；与 Hard Risk 关系 | E1.4；GAP-006 |
| WP-1.5 | Strategy 过渡决议 | ADR-0105 Proposed→Accepted | 语言纪律；ADR-0010 |
| WP-1.6 | 预交易入口收敛 | ADR-0106；拦截点地图 | E1.5/E1.6；GAP-009 |
| WP-1.7 | Phase 1 Gate | Phase 1 Exit Report；无新 Policy bypass | E1.1–E1.6 |

> 各 WP 开干时另写 writing-plans；**本文件不包含代码步骤**。

## 6. Exit Criteria（复述）

| # | 标准 | 通过条件 |
|---|---|---|
| E1.1 | Portfolio 边界可读 | Responsible/Forbidden 完整；语义区分写清 |
| E1.2 | Cache ≠ Snapshot | 消费者与更新源不混淆 |
| E1.3 | OMS 生命周期可审计叙述 | 样例按分段讲述，无 success 混用 |
| E1.4 | TradingState 可用 | 三态行为差异有规范 |
| E1.5 | 无新的 Policy bypass | 新增路径审查清单为零绕过 |
| E1.6 | 依赖红线无回归 | AI/Research/Signal 仍不可达 Execution |

## 7. 风险与纪律

| 风险 | 缓解 |
|---|---|
| 未 Exit Phase 0 就改代码 | 以 `phase0-exit-report.md` 签字为准 |
| 搬迁式大重构 | 先边界与 ADR，后搬迁 |
| 旁路 live | ADR-0009 / Dual-Track |
| 身份漂移 XX Plus | ADR-0001 / ADR-0011 |

## 8. 下一步

1. 确认 Phase 0 Exit 已签字  
2. 从 WP-1.1 起单独 brainstorming → spec → plan  
3. 创建 ADR-0101（及后续）时遵循 ADR-0012 流程  
