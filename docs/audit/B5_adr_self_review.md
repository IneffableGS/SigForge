# B5 ADR Self-Review — Outcome Wiring（逐条评审）

> **Review:** 2026-08-04 · 对象 `docs/adr/0505-outcome-wiring.md` v0.1 · 基准 = 代码事实核验 + A2/B1-B4 冻结延续
> **处置:** 必须修复（并入 ADR 才能冻结）/ 应该修复（Issue Breakdown 阶段落实）/ 记录即可（不改）

## 逐条核验（F1–F6 / BC1–BC7）

| 条目 | 结论 | 证据 |
|---|---|---|
| F1 candidate/pool 层就绪但止于可查询 | 属实 | `loop.py` `ResearchStrategyCandidate` / `bandit_eligible_pool`（`verdict_status == passed` 单源门槛）/ `_assert_not_arms`；`cycle.py check_exit_d` 已消费 pool |
| F2 Bandit 生产无调用方 | **属实（本自审新增代码核验）** | `rg "BanditRecorder" src` 仅 `bandit/__init__.py` 导出 + `tests/test_bandit_recorder.py`；`reward.py:27` `OutcomeRewardHook` = Protocol 桩（"Batch 2: interface only, not implemented"）——生产路径未接线 |
| F3 奖励唯一来源 counterfactual | 属实 | `recorder.py settle`：`(price_after - price_at_signal)/price_at_signal` → `counterfactual_reward(lambda_*)`；`policy.py DiscountedLinUCB.update` 内存态 + `bandit_state` 快照 |
| F4 结果源存在且 append-only | 属实 | `ledger.py` `evaluation_entries` append-only；kind 有 `paper_alpha`（paper-trading UX 规范 FillIngest）、`live_alpha`（metrics / restart_drill 只读统计）、`forecast_outcome`（`ledger_sync`）、`alpha_validation`（A2） |
| F5 归属元数据缺口 | **实证属实（本自审新增代码核验）** | `ResearchStrategyCandidate` 字段无 school/arm；`ResearchDirective` 仅 symbols/sources/contexts/budget/allowed_lineage/reference_cycle；`ARM_IDS` = 4 固定学派——candidate→arm 无数据来源 |
| F6 回滚 / 可查询缺位 | 属实 | policy 状态无按 trace 撤销 / checkpoint 重放通道；`bandit_state` 是增量快照；B-E4 未实现 |
| BC-1 结果真相源 = EvaluationLedger | 合理（推荐冻结） | 双路径原则"不引入平行存储"；只读派生；写路径仍走 append |
| BC-2 hook 实现契约 | 合理 | 无 outcome → None + counterfactual 兜底（不伪造奖励）；复用 RewardConfig 校准 |
| BC-3 归属契约 | **必须冻结（B5 落地前置）** | 无归属则回注目标不明（F5）；"缺归属不入池 + 不猜测"符合机器不判定研究价值（ADR-0501）的边界 |
| BC-4 回注路径 | 合理 | `policy.update(attributed_arm, ...)` + `bandit_settled` 携带 trace/hypothesis/arm/reward/context |
| BC-5 可查询 + 可回滚 | 合理 | B4 `restore_from_ledger` 同型重投影；append-only 零删除 |
| BC-6 执行层隔离 | 合理 | 蓝图"B5 之前不触碰执行层"延续；Reward 默认 counterfactual |
| BC-7 范围边界 | 合理 | Strategy Implementation / Execution Policy 仅评估；实盘 / 自动交易 / B4.1 不做 |

## 必须修复（2 项，已并入 ADR v0.1）

| # | 发现 | 处置 |
|---|---|---|
| M1 | F5 归属缺口是 **B5 落地的硬前置**——没有 candidate→arm 归属契约，`policy.update` 的回注目标不可审计；ADR 必须显式冻结 BC-3（directive 可选 `school` 字段 + 无归属不入池 + `_assert_not_arms` 延续），并把 B5-E2 列为验收 | 已并入 ADR v0.1：F5 / BC-3 / B5-E2 |
| M2 | F2 的 hook 接缝必须显式化——`OutcomeRewardHook` 目前是 Protocol 桩，B5 的实现形态（输入 outcome 记录 → RewardConfig 校准 → `bandit_outcome_reward` 落账）必须在 ADR 冻结，否则 Issue Breakdown 无契约可拆 | 已并入 ADR v0.1：F2 / BC-2 / B5-E1 |

## 应该修复（3 项，Issue Breakdown 阶段落实）

| # | 发现 | 处置 |
|---|---|---|
| S1 | `bandit_pending` 记录的 context 快照在 settle 时被重新 `np.array(pending["context"])`——回注记录（BC-4）应携带**同一** context 快照（含 dim 序），重放/回滚才可复现 | Breakdown 冻结 `bandit_settled` payload 字段集（trace_id / hypothesis_id / arm / reward / context 快照 / return 来源） |
| S2 | `OutcomeRewardHook` 的输入"outcome 记录"需按 kind 定义解析契约（`paper_alpha` payload 字段名：return_pct / excess_alpha_bps / price 轨迹） | Breakdown 冻结每种 outcome kind 的解析映射 + 缺字段降级（→ None） |
| S3 | 回滚的"void 标记"落账 kind 需命名（如 `bandit_reward_void`），且 void 语义要定义"同 trace 后续回注是否禁止" | Breakdown 冻结 void 事件 schema + 幂等规则 |

## 记录即可（4 项，不改代码）

| # | 发现 | 说明 |
|---|---|---|
| R1 | `BanditRecorder` 无生产调用方意味着回注入口（谁在 outcome 落账后触发 hook）需要编排方 | B5 提供 hook / CLI 显式触发（`sf alpha outcome settle`），不做自动定时器（延续 B4 人类治理断点） |
| R2 | `ContextV1Provider` 缺元数据降级零向量（永不 raise）——回注 context 可能全零 | 记录在 payload，重放一致即可；维度质量监控留 B5.1 |
| R3 | 既有 `observation_log.py:3` docstring 含 GBK 乱码（U+9225 + `?`），非本变更集（A2-B4 提交不含该文件） | 顺带记录，不阻塞 B5；后续可统一修复 |
| R4 | `live_alpha` 是统计计数（metrics / restart drill），无 trace_id 粒度 | 故 v0.1 只冻结 `paper_alpha` 作 hook 输入；live 粒度补全属运营侧演进 |

## 待评审问题（已并入 ADR Approval Record）

1. "真实结果"范围：v0.1 只冻结 `paper_alpha` 通道？
2. 归属来源：directive 可选 `school` 字段 + 无归属不入池？
3. 回滚语义：void 标记 + checkpoint 重放（B4 同型）？
4. hook 覆盖策略：outcome 存在时完全覆盖 counterfactual？