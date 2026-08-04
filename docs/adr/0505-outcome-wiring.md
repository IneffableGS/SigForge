# ADR Review: B5 Outcome Wiring（评审版）

> **Status: Draft for Review — v0.1**
> **Architecture Freeze:** B5 v0.1（待评审冻结）
> **前置:** ADR-0504（BC-7：B5 Outcome Wiring / Bandit 回注留待 B5）；`loop.py`（M3 研究循环：Hypothesis ≠ Strategy ≠ Bandit Arm 硬分层 + `_assert_not_arms`）；`bandit/`（arms / reward / policy / recorder / context）；`EvaluationLedger`（append-only 结果账本）
> **关联:** `docs/B_Autonomous_Alpha_Operating_System.md` §4 B5 / §5 双路径原则 / §6 B-E4；`docs/A2_Alpha_Research_Infrastructure.md` M3（Reward 保持 counterfactual，真实结果回注留 B）

## Context

B5 = **Outcome Wiring（分配深化）**：`OutcomeRewardHook` 把真实结果接入 Bandit 分配；Strategy Implementation / Execution Policy 层评估。蓝图明确"独立 ADR，v0.1 不展开"。

B5 解决的三个现状缺口（B4 遗留）：

1. **Bandit 生产路径未接线**：`BanditRecorder`（stash/settle）只在测试中使用，无生产调用方；`OutcomeRewardHook` 是 `reward.py` 的 **Protocol 桩**（"Batch 2: interface only, not implemented"）——奖励永远 counterfactual，真实结果无法影响分配。
2. **candidate → arm 归属无数据载体**：`ResearchStrategyCandidate`（每 passed hypothesis 一条）与 `ResearchDirective`（symbols/sources/contexts/budget/allowed_lineage/reference_cycle）均无 school / agent 归属字段；arms = 固定策略学派（`school_livermore` 等 4 个）。没有归属契约，"真实结果 → 哪个 arm 的权重"不可审计。
3. **B-E4 不可达**：bandit policy 状态 = 内存 `_A/_b` + `bandit_state` 增量快照，无按 trace 撤销 / 重放通道；"真实结果 → Bandit 权重回注可查询、可回滚"当前无实现路径。

## Current Architecture Findings

- **F1 — candidate/pool 层就绪但止于可查询**：`loop.py` `ResearchStrategyCandidate`（candidate_id / hypothesis_id / source / effective_regime / expected_direction / ic_mean / normalized_ic_mean / ic_ir / sample_n / validation_timestamp / verdict_status / judgment / reason_primary）+ `bandit_eligible_pool`（`verdict_status == passed` 才入池，门槛单源来自 Gate）+ `_assert_not_arms`（候选 id 永不与 `ARM_IDS` 碰撞）。`run_cycle_validation` 的 `check_exit_d` 已消费 pool（可查询性验收）。
- **F2 — Bandit 生产无调用方**：`BanditRecorder`（stash → `bandit_pending`；settle → `bandit_settled` + `bandit_state`）仅 `tests/test_bandit_recorder.py` 使用；`OutcomeRewardHook.reward_from_outcome(trace_id) -> float | None` 为接口桩。B5 的既定接缝就在此处。
- **F3 — 奖励唯一来源是 counterfactual**：`settle` 用 `(price_after - price_at_signal)/price_at_signal` + drawdown / volatility / execution_cost 经 `RewardConfig.lambda_*` 合成；`DiscountedLinUCB.update(arm, context, reward)` 更新内存态，`bandit_state` 快照写 EvaluationLedger。
- **F4 — 真实结果源存在且 append-only**：`EvaluationLedger`（`evaluation_entries`）已有 outcome 类 kind：`paper_alpha`（paper-trading UX 规范：FillIngest → `append(kind="paper_alpha")`）、`live_alpha`（metrics / restart drill 统计）、`forecast_outcome`（`ledger_sync`）、`alpha_validation`（A2 验证证据）。B5 只需**读**该 Ledger 派生奖励，无新存储。
- **F5 — 归属元数据缺口（B5 最大前置）**：`ResearchStrategyCandidate` 与 `ResearchDirective` 均无 school / arm 归属字段；arms = 固定学派（`bandit/arms.py` `ARM_IDS`）。candidate→arm 映射无数据来源——必须先冻结归属契约，否则回注目标不明。
- **F6 — 回滚 / 可查询缺位**：policy 状态 = 内存 `_A/_b` + `bandit_state` 快照（增量，无重放语义）；B-E4 要求"可查询、可回滚"，当前无按 trace 撤销或 checkpoint 重放通道。

## Architectural Decisions

- **BC-1 — 结果真相源 = EvaluationLedger（只读派生，不新建存储）**：真实结果 = 已记录的 outcome 类事件（v0.1 冻结 `paper_alpha` 通道；`live_alpha` / `forecast_outcome` 作为观测数据源，不阻塞 v0.1），以 `trace_id` 关联。B5 写路径 = `EvaluationLedger.append`（新 kind `bandit_outcome_reward`）+ 既有 `bandit_settled` / `bandit_state` 通道，遵守 append-only；不引入平行 outcome DB（双路径原则）。
- **BC-2 — `OutcomeRewardHook` 实现契约**：`reward_from_outcome(trace_id) -> float | None`——输入 outcome 记录 → 复用 `RewardConfig`（lambda_return / drawdown / volatility / cost 为默认校准，hook 只换 ret / drawdown / vol / cost 的输入来源）；**无对应 outcome → `None`（不伪造奖励，settle 保持 counterfactual 兜底）**；每次 hook 结果落 `bandit_outcome_reward`（append-only 可审计）。
- **BC-3 — Candidate→Arm 归属契约（Strategy Implementation 最小评估层）**：新增 `attributed_arm` 到 candidate 派生视图——来源优先级 = ①生成 directive 的可选 `school` 字段（B1 生成侧可选提供）→ ②无归属则 **None，不进回注池**（不猜测、不伪造）；延续 `_assert_not_arms`（候选永不直接成 arm）。B5 v0.1 **只冻结归属 + 评估** Strategy Implementation / Execution Policy 层边界（entry/exit/sizing 信号规格、执行策略落地明确不做）。
- **BC-4 — 回注路径**：归属 arm 的 `policy.update(attributed_arm, context, reward)` + scorecard 更新；`bandit_settled` 记录携带 `trace_id` / `hypothesis_id` / `arm` / `reward` / context 快照；context 复用 `ContextV1Provider`（regime v2 + orderbook + vol/liq/bias，缺元数据降级零向量，永不 raise）。
- **BC-5 — 可查询 + 可回滚（B-E4）**：查询 = by trace / by hypothesis / by arm；回滚 = **append-only 补偿式重投影**（B4 `restore_from_ledger` 同型）：写入 void 标记事件 + 从 `bandit_state` checkpoint 重放有效回注，**零删除**。
- **BC-6 — 执行层隔离**：不自动交易、不读取实盘 fills 作为唯一来源（live_alpha 只读统计可作观测）、Reward 默认 counterfactual（hook 仅在 outcome 存在时覆盖）——蓝图"B5 之前不触碰执行层"延续为"B5 也不触碰执行层"。
- **BC-7 — 范围边界**：v0.1 不做——完整 Strategy Implementation（可交易信号规格 / Execution Policy 落地，仅评估边界）、实盘执行、自动交易、B4.1 token 成本调度 / priority planner、并发周期隔离（>1）。

## Alternatives Considered

- **A — passed hypothesis 直接成为 bandit arm**：拒绝——`loop.py` 硬分层（Hypothesis ≠ Strategy ≠ Bandit Arm）+ B2/B3/B4 冻结延续；会污染策略学派（arm）语义并破坏 `_assert_not_arms`。
- **B — 只实现 hook、跳过归属契约**：拒绝——无归属则回注目标 arm 不明，权重回注不可审计（B-E4 不满足）；归属是回注的前置契约。
- **C — 新建独立 outcome DB**：拒绝——双路径原则"不引入平行存储"；EvaluationLedger 已是结果真相源，只读派生足够。
- **D — 仅内存回注不落账**：拒绝——进程重启丢失 + 不可查询 / 回滚（B-E4 硬要求）；与 A2 起"Ledger 是真相、投影可重建"的哲学矛盾。
- **E — 实盘 fills 直接回注**：拒绝——不自动交易 / 执行层隔离（BC-6）；Reward 保持 counterfactual 为默认（A2 M3 约束），paper / live 记录经既有通道进入 EvaluationLedger 后再派生。

## Consequences

- **正面**：研究 → 验证 → 记忆 → 分配回注闭环补上分配侧（B-E1"无人干预 cycle"完整化）；真实结果影响 bandit 权重可查询、可回滚（B-E4）；无新存储、无执行层风险；hook 契约与 counterfactual 兜底兼容（既有 `test_bandit_recorder.py` 等零改动）。
- **代价**：candidate 需要归属数据（directive 侧可选 `school` 字段或回注池降级为 None）；回滚是补偿式重放（非即时撤销）；live 结果质量依赖 EvaluationLedger 既有 kind 的记录完备性。
- **风险**：归属错误污染权重 → BC-3 冻结（缺归属不入池）+ 回注前校验；outcome 与验证证据时间窗错配 → trace_id 关联 + `bandit_outcome_reward` 审计字段；v0.1 范围膨胀 → BC-7 显式边界。

## Migration Boundary

- **B5 范围内**：`OutcomeRewardHook` 实现（`reward_from_outcome`）+ `bandit_outcome_reward` kind + candidate `attributed_arm` 派生 + 回注 / 查询 / 回滚视图 + CLI（`sf alpha outcome ...`）+ B5 退出门脚本。
- **明确不做**：执行层 / 自动交易 / 实盘 fills 直连；完整 Strategy Implementation 与 Execution Policy（仅评估边界）；B4.1 cost 调度；并发周期隔离（>1）。
- **零改动**：A2 M1 验证引擎、B1 草拟管线、B2 图谱、B3 experiment、B4 cycle——五退出门 subprocess 回归；`loop.py` 分层约束（`_assert_not_arms`）不变。

## B5 验收标准（草案，待冻结）

1. **B5-E1 hook 可用**：EvaluationLedger 存在 outcome 记录 → `reward_from_outcome(trace_id)` 返回校准奖励并落 `bandit_outcome_reward`；无 outcome → `None` 且 settle 走 counterfactual 兜底（不阻断、不伪造）。
2. **B5-E2 归属链**：candidate → `attributed_arm` 可查询；无归属 candidate 不进回注池；候选 id 永不与 `ARM_IDS` 碰撞（`_assert_not_arms` 延续）。
3. **B5-E3 回注可查询**：按 trace_id / hypothesis_id / arm 查回注记录与累计权重变化（`bandit_state` 重放一致）。
4. **B5-E4 可回滚**：void 某 trace 回注 → 重投影后 policy 状态与"从未回注"一致（append-only 零删除）。
5. **B5-E5 零改动边界**：A2/B1/B2/B3/B4 五退出门 subprocess 全绿；既有 bandit 测试（`test_bandit_recorder.py` 等）零改动全绿。

## Approval Record

- **Status:** Approved for Issue Breakdown — v0.1（四项决议已确认，待 Issue Breakdown 评审）
- **自审（2026-08-04）：** 逐条评审见 `docs/audit/B5_adr_self_review.md`。
- **待评审问题：** ①"真实结果"范围——v0.1 只冻结 `paper_alpha` 通道，`live_alpha` / `forecast_outcome` 仅作观测，是否认可？②candidate→arm 归属来源——directive 可选 `school` 字段 + 无归属不入池（不猜测），是否冻结？③回滚语义——void 标记 + checkpoint 重放（B4 同型）冻结为唯一语义？④hook 覆盖策略——outcome 存在时完全覆盖 counterfactual（counterfactual 仅兜底），是否认可？
- **决议（2026-08-04，四项全确认）：** ① v0.1 仅将 `paper_alpha` 作为真实 Outcome 回注通道（`live_alpha` / `forecast_outcome` 仅观测）；② `ResearchDirective.school` 为可选归属字段，candidate 无明确 school/arm 映射时禁止进入 Bandit 回注池；③ Outcome 撤销采用 append-only void 标记 + checkpoint replay，不删除或覆盖历史记录；④ 真实 Outcome 存在时完全覆盖 counterfactual，仅在真实 Outcome 缺失时使用 counterfactual 兜底。见 `docs/implementation/B5_Issue_Breakdown.md`。
- **实施结论（2026-08-04）：** Implementation Complete (I1–I9)，见 `docs/implementation/B5_Implementation_Log.md`；B5 退出门 7/7 PASS（`scripts/b5_exit_gate.py`，报告 `docs/audit/B5_exit_gate_report.md`）；B5 定向 73 passed；A2/B1/B2/B3/B4 五退出门 subprocess 全绿。合入前 Code Review 已关闭（见 `docs/audit/B5_code_review_closure.md`，必须 2 / 应该 3 已修复）。