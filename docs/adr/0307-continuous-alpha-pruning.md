# ADR-0307: 持续 Alpha 淘汰 (Continuous Alpha Pruning)

- Status: Accepted
- Date: 2026-07-31
- Phase: 4 (Online Learning - first cut)

## Context

ADR-0303 确立了「在线学习延后至 Alpha 验证闭环成熟后」的决策。Phase 3A 已完成前置条件：
- AlphaScorecard 能够判定单个假设的质量（准确率、盈亏比、样本量）
- Governance 闭环能够发现并提出对低质量假设的处置建议

真正的在线学习器（FTRL/SGD）仍因非平稳市场过拟合风险推迟实现。Phase 4 的首版 Online Learning 不实现任何在线学习算法，而是落地为「离线持续淘汰治理」机制。

## Decision

1. **Phase 4 首版定位**：离线持续淘汰器 (Continuous Alpha Pruning)，不含在线学习算法
2. **只减不加**：只产生 kill（淘汰）或 downgrade（降级）提案，不产生增权或调权提案
3. **滚动窗口稳健确认**：连续 N 次评分不达标或占比达阈值才触发，过滤单次噪声事件
4. **复用 dry_run 安全闸**：输出 ConfigPatch (dry_run=True)，target_file 指向新增的 `sigforge_alpha_status.yaml`（暂无消费者，预留未来接入）
5. **默认 OFF、纯离线、可回测、可撤销**：
   - 默认不开启，需显式启用
   - 所有决策基于历史数据离线分析
   - 输出提案供人工审批，不自动修改 hypothesis status
   - 沿用 spec 4.2 阈值，不放松质量红线
6. **绝不越界**：不自动改 status、不碰冻结区（Execution Truth / OMS Contract / RiskGate / Safety 状态机 / Fill-Outcome / L5）

## Consequences

### 正面
- 先建裁判再谈淘汰，符合 ADR-0303「先裁判后选手」原则
- 风险削减方向，避免噪声放大
- 纯提案模式，保留人工最终决策权
- 为未来真正在线学习积累治理经验

### 负面
- 暂不享受在线自适应增权
- 仍需人工审批，未实现全自动闭环

## Alternatives Rejected

1. **单次快照即判**：单次评分低于阈值立即淘汰 → 噪声误杀
2. **自动改 hypothesis status**：越过「提案 vs 自动生效」红线 → 违背 dry_run 安全闸设计
3. **首版即上 FTRL**：非平稳市场过拟合风险最高，违背 ADR-0303 前置条件