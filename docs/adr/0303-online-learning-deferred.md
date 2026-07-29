# ADR-0303: Online Learning 延后至 Alpha 验证闭环成熟后

- Status: Accepted
- Date: 2026-07-29
- Phase: 3 (Adaptive Alpha Engine)

## Context

在线学习（river/FTRL/SGD）零实现。现有权重更新为批次式：
`layer7_evolution/optimizer.py::RegimeWeightOptimizer`（lr=0.15，默认 dry_run，产出 ConfigPatch 提案），
注释明确 "never touches hard risk limits"；`retrain_scheduler` 每 24h 全量重训。
crypto 非平稳市场下在线学习易过拟合近期噪声。

## Decision

1. Online Learning Layer 移出 AAE Phase 主线，放 Phase 4。
2. 前置条件：AlphaScorecard + Governance 闭环先跑通（能判定 Alpha 好坏）。
3. 未来引入时**必须复用现有 dry_run 提案安全闸**，不得自动改权重、不得触碰硬风控限额。

## Consequences

- 正面：先建裁判再谈自动调权；避免噪声放大
- 负面：暂不享受在线自适应；仍依赖批次调权

## Alternatives Rejected

- 3B 直接上 FTRL 在线调权：非平稳风险最高，违背"先裁判后选手"
