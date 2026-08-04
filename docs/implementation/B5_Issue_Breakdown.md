# B5 Issue Breakdown — Outcome Wiring

> **Status: Approved for Planning — v0.2（颗粒度评审通过）**
> **Freeze:** ADR-0505 v0.1（四项决议已确认：paper_alpha 唯一回注通道 / school 可选归属 + 无归属禁入回注池 / void+checkpoint replay 撤销 / 真实 Outcome 完全覆盖 counterfactual）· Issue Breakdown v0.2（8 issues, approved；四项颗粒度决议已确认，见 §0）
> **前置材料:** `docs/B_Autonomous_Alpha_Operating_System.md`（§4 B5 / §5 双路径 / §6 B-E4）、`docs/adr/0505-outcome-wiring.md`（v0.1）、`docs/audit/B5_adr_self_review.md`
> **范围:** 仅 B5 v0.1（Outcome Wiring：`OutcomeRewardHook` 实现 + `ResearchDirective.school` 归属 + candidate `attributed_arm` + 回注/查询/回滚 + CLI `sf alpha outcome` + B5 退出门）。完整 Strategy Implementation / Execution Policy 仅评估边界；实盘执行 / 自动交易 / B4.1 cost 调度明确不在本 breakdown 内。
> **契约来源:** ADR-0505 BC-1 ~ BC-7 + B5-E1 ~ E5 验收。

## 0. 已冻结决议（承接 ADR Approval Record + 颗粒度评审）

- **BC-1** 结果真相源 = EvaluationLedger（只读派生，**不新增真相源 / 持久化存储**）；B5 写路径 = `EvaluationLedger.append`（新 kind `bandit_outcome_reward` / `bandit_reward_void`）+ 既有 `bandit_settled` / `bandit_state`。
- **BC-2** `OutcomeRewardHook.reward_from_outcome(trace_id) -> float | None`：paper_alpha 解析 → RewardConfig 校准；无 outcome → `None`（不伪造，settle 走 counterfactual 兜底）；每次结果落 `bandit_outcome_reward`。
- **BC-3** `ResearchDirective.school` 可选字段；candidate 无明确 school/arm 映射（`attributed_arm = None`）→ 禁止进入 Bandit 回注池；`_assert_not_arms` 延续（候选永不直接成 arm）。
- **BC-4** 回注 = 归属 arm 的 `policy.update(arm, context, reward)` + scorecard + `bandit_settled`（携带 trace_id / hypothesis_id / arm / reward / context 快照）；context 复用 `ContextV1Provider`。
- **BC-5** 可查询（by trace / by hypothesis / by arm）+ 可回滚（append-only void 标记 + checkpoint replay，零删除）。
- **BC-6** 执行层隔离：不自动交易、不读实盘 fills 作唯一来源；Reward 默认 counterfactual（hook 仅在 outcome 存在时覆盖）。
- **BC-7** 范围边界：完整 Strategy Implementation / Execution Policy 仅评估；实盘 / 自动交易 / B4.1 / 并发周期隔离不做。
- **颗粒度决议（2026-08-04 确认）：**
  - **G-1** `attributed_arm`：`ResearchStrategyCandidate` 新增字段，由既有 creation evidence 派生；**不新增真相源 / 持久化存储**；无法映射 → `None`，`None` 不得进入 feedback pool。
  - **G-2** feedback gate：`bandit_eligible_pool` **保持零改动**；新增 B5 专用 `feedback_eligible` 守门，**仅**负责判断 candidate 是否允许产生 Outcome feedback。
  - **G-3** void：同 trace 重复 void = **幂等 no-op**；已 void 的 trace 再回注 = **写前拒绝**；历史记录 append-only 保留，**禁止删除/覆盖**。
  - **G-4** CLI 冻结：`sf alpha outcome settle | reward | rollback | query`；**settle 与 reward 分层，不合并职责**（reward = 计算 + 落账，不动 policy；settle = 完整回注，含 policy 更新）。

## 1. 目标

把 ADR-0505 的 7 项冻结决策 + 四项颗粒度决议拆成可执行 issue。每个 issue 含：关联契约、范围（引用文件）、验收标准（可测）、新增/受影响测试、依赖。硬约束：**不新增存储文件 / 真相源**（EvaluationLedger 只读派生 + append 新 kind）；**`loop.py` 分层约束零改动**（`_assert_not_arms` / `bandit_eligible_pool` 语义不变）；**B5-E5 五退出门零改动回归**；**不触碰执行层**。

## 2. Issue 列表

### Track A — 归属契约（Attribution Contract）

#### B5-I1: `ResearchDirective.school` + 草稿/证据全链路携带
- **契约:** BC-3（决议②）/ G-1 / B5-E2
- **范围:**
  - `research_directive.py`：`ResearchDirective` 增加 `school: str | None = None`（可选，不破坏既有构造）；`canonical()` / `directive_hash()` / `to_dict()` / `from_dict()` 同步（无 school → 哈希不变）；
  - `draft.py`：`DraftHypothesis` 增加 `school: str | None = None`（可选元数据，与 author/symbol/context 同型）；`to_dict` / `from_dict` 同步；
  - `draft.py _approval_evidence`：creation evidence JSON 增加 `"school"`（生成侧 → 草稿 → creation evidence 全链路）；
  - `research_agent.py`：generator 生成草稿时透传 directive.school（缺省 None）。
- **验收:** 无 school 的既有 directive / draft 构造与哈希零变化（向后兼容）；带 school 的 directive → 草稿 → creation evidence 全链路可查；`test_research_directive.py` / `test_draft_*` 既有用例全绿。
- **测试:** `test_research_directive.py`（school 字段 + 哈希稳定性）；`test_draft_pipeline.py` 回归 + school 透传用例。
- **依赖:** 无（P1 先行）。
- **风险:** 低（可选字段，向后兼容）。

#### B5-I2: candidate `attributed_arm` 派生 + `feedback_eligible` 守门
- **契约:** BC-3（决议②）/ G-1 / G-2 / B5-E2
- **范围:**
  - `loop.py`：`ResearchStrategyCandidate` 增加 `attributed_arm: str | None = None`；`build_strategy_candidates` 从 memory 的 creation evidence（`memory.lifecycle[0].reason.evidence` 的 `school` 字段）派生；无法映射 → `None`（**G-1：不新增真相源，派生只读**）；
  - **`bandit_eligible_pool` 语义零改动**（B5-E5：`check_exit_d` 不变）；新增 B5 专用 `feedback_eligible(candidates) -> list`——**仅**判断 candidate 是否允许产生 Outcome feedback（`attributed_arm` 非 None 且合法；`None` 一律排除）；`_assert_not_arms` 延续；
  - school 值 ∈ `ARM_IDS` 才合法（回注前校验）；未知 school → 不入池，不猜测。
- **验收:** 带 school 的 passed hypothesis → candidate.attributed_arm 正确派生；无 school → `None`；`feedback_eligible` 只含明确归属 candidate（`None` 排除）；候选 id 永不与 `ARM_IDS` 碰撞；`test_loop_wiring.py` / `test_cycle_correlation.py` 既有用例全绿（pool 语义不变）。
- **测试:** `test_loop_wiring.py` 新增 attributed_arm / feedback_eligible 用例。
- **依赖:** I1。
- **风险:** 低（派生只读，不改 pool 语义）。

### Track B — Outcome Hook（Reward 回注）

#### B5-I3: `OutcomeRewardHook` 实现（paper_alpha → 校准奖励 → 落账；reward 层）
- **契约:** BC-1 / BC-2（决议①④）/ G-4（reward 层）/ B5-E1 / S2
- **范围:**
  - `bandit/reward.py`：实现 `reward_from_outcome(trace_id) -> float | None`——读 EvaluationLedger `kind="paper_alpha"` 的 outcome 记录（payload 解析契约：return_pct / excess_alpha_bps / price 轨迹字段，缺字段 → `None`）；经 `RewardConfig`（lambda_* 默认校准）合成标量；每次调用结果写 `kind="bandit_outcome_reward"`（payload：trace_id / symbol / reward / source_kind / outcome_ref / created_at，append-only）；
  - **reward 层 = 只计算 + 落账，不更新 policy**（G-4 分层）；
  - 无 outcome / 解析失败 → `None`（不伪造奖励，零写入）。
- **验收:** 有 paper_alpha 记录 → 返回校准奖励 + `bandit_outcome_reward` 落账（行数 +1）且 **policy 状态零变化**；无记录 / 缺字段 → `None` 且零写入；payload 含 trace_id / source_kind 审计字段。
- **测试:** `test_bandit_outcome_hook.py`（解析 / 校准 / 落账 / 缺字段降级 / 零写入 / policy 不动）。
- **依赖:** 无（可与 I1 并行）。
- **风险:** 低（只读 + append）。

#### B5-I4: 回注编排（settle 层：outcome 覆盖 counterfactual + 守门 + 状态更新）
- **契约:** BC-2 / BC-4 / BC-6（决议④）/ G-2 / G-4（settle 层）/ B5-E1 / S1
- **范围:**
  - `bandit/recorder.py`：`BanditRecorder` 增加 `settle_from_outcome(trace_id, *, context, symbol, ...)`——① hook 取奖励：outcome 存在 → **完全覆盖** counterfactual（决议④）；缺失 → 既有 counterfactual `settle` 兜底（语义零改动）；② **feedback_eligible 守门**：候选 `attributed_arm` 为 None 或非法 → **不更新 policy / scorecard**（只落观测记录，权重不动）；③ 合法 → `policy.update(attributed_arm, context, reward)` + scorecard 更新 + `bandit_settled`（payload 携带 trace_id / hypothesis_id / arm / reward / **context 快照（含 dim 序）** / return 来源）；
  - 既有 `settle`（counterfactual 路径）零改动。
- **验收:** 有 outcome → policy/scorecard 更新 + `bandit_settled` 含归属与 context 快照；无 outcome → counterfactual 兜底（与既有行为一致）；无归属 → 权重零变化 + 观测记录；`test_bandit_recorder.py` 既有用例全绿。
- **测试:** `test_bandit_recorder.py` 扩展（outcome 覆盖 / 兜底 / 守门三路径）。
- **依赖:** I2 / I3。
- **风险:** 中（回注路径正确性——parity 锁定兜底路径）。

### Track C — 查询与回滚（Query & Rollback）

#### B5-I5: 回注查询视图（by trace / by hypothesis / by arm）
- **契约:** BC-5（决议③）/ G-3 / B5-E3
- **范围:** 新增查询模块（如 `bandit/outcome_query.py`）：读 EvaluationLedger `bandit_outcome_reward` / `bandit_settled` / `bandit_reward_void` / `bandit_state`，支持按 trace_id / hypothesis_id / arm 汇总回注次数、累计奖励、累计权重变化（policy 状态重放一致）；只读，零写入。
- **验收:** 三键查询返回一致结果；空库返回空（不 raise）；与 `bandit_state` 重放结果一致。
- **测试:** `test_bandit_outcome_query.py`。
- **依赖:** I3 / I4 / I6（void 参与查询）。
- **风险:** 低。

#### B5-I6: 回滚（void 标记 + checkpoint replay + 幂等）
- **契约:** BC-5（决议③）/ G-3 / B5-E4 / S3
- **范围:**
  - 新 kind `bandit_reward_void`：void 事件 payload（trace_id / reason / created_at）；**零删除**（不 UPDATE / DELETE 既有事件）；
  - 重放：从最近 `bandit_state` checkpoint 重放全部**未 void** 的回注 → 重建 policy 状态（B4 `restore_from_ledger` 同型）；
  - 幂等（G-3）：同 trace 重复 void → **no-op（零写入）**；已 void 的 trace 再回注 → **写前拒绝**（发生在任何写之前）。
- **验收:** void 某 trace → 重放后 policy 状态与"从未回注"一致；重复 void 零副作用（无新行）；void 后回注被拒（写前零副作用）；历史事件字节级未变（append-only）。
- **测试:** `test_bandit_rollback.py`（void / replay / idempotent / append-only / 写前拒绝）。
- **依赖:** I4 / I5。
- **风险:** 中（重放正确性——checkpoint + 有效事件序）。

### Track D — 退出门与收尾（Gate & Docs）

#### B5-I7: CLI `sf alpha outcome`（settle / reward / rollback / query 四子命令，分层）
- **契约:** 全部 BC / G-4 / B5-E1 / B5-E3 / B5-E4
- **范围:** `cli/alpha.py` 新增 `outcome` 子命令族（G-4 冻结命名）：
  - `settle --trace <id>`：完整回注（reward 层 + policy 更新），含 `--dry-run`；
  - `reward --trace <id>`：只计算 + 落账（**不动 policy**）；
  - `rollback --trace <id> [--reason]`：void + 重放；
  - `query --by arm|hypothesis|trace [--value <id>]`：三键查询；
  - `--json` / `--data-dir` / `--eval-db` 与既有子命令同型；薄层（装配 → 调用 → 输出），dry-run 零写入。
- **验收:** 冒烟 + 退出码语义（0 成功 / 1 拒绝）+ `--dry-run` 零写入（无新 ledger 行）+ `--json` 结构化输出；`settle` / `reward` 行为可区分（reward 后 policy 状态不变）。
- **测试:** `test_cli_alpha_outcome.py`。
- **依赖:** I3–I6。
- **风险:** 低（CLI 薄层）。

#### B5-I8: B5 退出门 + 报告
- **契约:** B5-E1 ~ E5
- **范围:** `scripts/b5_exit_gate.py`（仿 b4_exit_gate.py 结构）：固定种子 fixture（paper_alpha outcome + 归属 candidate 全链路）→ 断言 B5-E1（hook 可用 + 落账 + reward/settle 分层）/ E2（归属链 + feedback_eligible 守门）/ E3（三键查询）/ E4（void + replay 回滚 + 幂等）/ E5（A2/B1/B2/B3/B4 五退出门 subprocess + 既有 bandit 测试回归）/ 确定性；输出 `docs/audit/B5_exit_gate_report.md` + JSON。
- **测试:** 脚本自检（固定 fixture）。
- **依赖:** I1–I7。
- **风险:** fixture 漂移（复用既有基线，不新建合成数据）。

#### B5-I9: 测试贯穿 + 文档
- **契约:** 全部
- **范围:** 零写入断言（dry-run / 无 outcome 零写入 / 重复 void no-op）+ 守门断言（无归属权重不动）+ parity（counterfactual 兜底 ↔ 既有 settle）+ 双路径审查清单（**无新存储文件**；写路径 = `EvaluationLedger.append` 仅）；`docs/implementation/B5_Implementation_Log.md`（仿 B4 风格）；ADR-0505 Approval Record 补实施结论；CLI 帮助。
- **测试:** 见上。
- **依赖:** I1–I8。
- **风险:** 低。

## 3. 依赖与执行顺序

```
P1（I1 归属载体 → I2 attributed_arm + feedback_eligible）· I3（hook/reward 层，可与 I1 并行）
  ↓
P2（I4 回注编排 settle 层：outcome 覆盖 / 兜底 / 守门）
  ↓
P3（I5 查询 → I6 回滚）
  ↓
P4（I7 CLI 四子命令 → I8 退出门 → I9 文档）
```

建议批次：**P1**（I1 + I2 + I3）→ **P2**（I4）→ **P3**（I5 + I6）→ **P4**（I7 + I8 + I9）→ B5 退出门。

## 4. B5-E 退出门判定（对齐 ADR 验收 1–5）

1. **B5-E1** hook 可用：有 paper_alpha 记录 → `reward_from_outcome` 返回校准奖励并落 `bandit_outcome_reward`（policy 不动）；无 outcome → `None` + counterfactual 兜底（不阻断、不伪造）。
2. **B5-E2** 归属链：candidate → `attributed_arm` 可查询；`feedback_eligible` 只含明确归属 candidate（`None` 排除）；候选 id 永不与 `ARM_IDS` 碰撞。
3. **B5-E3** 回注可查询：按 trace / hypothesis / arm 查回注记录与累计权重变化。
4. **B5-E4** 可回滚：void 某 trace → 重投影后 policy 状态与"从未回注"一致（append-only 零删除；重复 void no-op；void 后回注写前拒绝）。
5. **B5-E5** 零改动边界：A2/B1/B2/B3/B4 五退出门 subprocess 全绿；既有 bandit 测试（`test_bandit_recorder.py` 等）零改动全绿。

## 5. 颗粒度决议（2026-08-04 已确认，冻结）

- **① attributed_arm（确认）**：`ResearchStrategyCandidate` 新增 `attributed_arm: str | None`，由既有 creation evidence 派生；不新增真相源/持久化存储；无法映射 → `None`，`None` 不得进入 feedback pool。
- **② feedback gate（确认）**：`bandit_eligible_pool` 保持零改动；新增 B5 专用 `feedback_eligible` 守门，仅负责判断 candidate 是否允许产生 Outcome feedback。
- **③ void（确认）**：同 trace 重复 void = 幂等 no-op；已 void 的 trace 再回注 = 写前拒绝；历史记录 append-only 保留，禁止删除/覆盖。
- **④ CLI（确认）**：冻结为 `sf alpha outcome settle | reward | rollback | query`；settle 与 reward 分层，不合并职责（reward = 计算 + 落账，不动 policy；settle = 完整回注，含 policy 更新）。