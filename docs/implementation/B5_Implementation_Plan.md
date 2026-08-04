# B5 Implementation Plan

> **Status: Draft for Review — v0.1**
> **Freeze:** ADR-0505 v0.1（BC-1..BC-7，四项决议）· Issue Breakdown v0.2（8 issues, approved；四项颗粒度决议 G-1..G-4）
> **范围:** B5 v0.1（Outcome Wiring：`OutcomeRewardHook` 实现 + `ResearchDirective.school` 归属 + candidate `attributed_arm` + `feedback_eligible` 守门 + 回注/查询/回滚 + CLI `sf alpha outcome settle|reward|rollback|query` + B5 退出门）。完整 Strategy Implementation / Execution Policy 仅评估边界；实盘执行 / 自动交易 / B4.1 cost 调度 / 并发周期隔离明确不在本计划内。
> **评审点（本计划冻结四项实现决策 + 三项分层）：** ① `attributed_arm` 派生放 `loop.py`（candidate 字段 + `build_strategy_candidates` 从 creation evidence 读取，零新存储）；② `feedback_eligible` 是 B5 专用过滤（`bandit_eligible_pool` / `check_exit_d` 零改动）；③ settle / reward 分层——reward = `reward_from_outcome`（计算 + `bandit_outcome_reward` 落账，不动 policy）；settle = `settle_from_outcome`（hook → 覆盖/兜底 → `feedback_eligible` 守门 → `policy.update` + scorecard + `bandit_settled`）；④ 回滚 = `bandit_reward_void`（幂等 no-op + 写前拒绝）+ `bandit_state` checkpoint replay（B4 同型）；⑤ 唯一写通道 = `EvaluationLedger.append`（新 kind 行，无新存储文件）。

## 1. 实施总则

- **TDD**：每个 issue 先写失败测试，再实现，再绿（延续仓库强测试文化）。
- **Parity-first**：counterfactual 兜底路径直接复用既有 `BanditRecorder.settle`（零复制）；既有 `test_bandit_recorder.py` 用例零改动锁定；`bandit_eligible_pool` / `check_exit_d` / `_assert_not_arms` 语义零变化（B5-E5）。
- **零复制 / 零新真相源**：`attributed_arm` 从既有 creation evidence 派生（不新增字段进 LifecycleLedger schema）；`feedback_eligible` 是 `loop.py` 的纯函数过滤；不复制 A2/B1-B4 逻辑。
- **唯一写通道**：`EvaluationLedger.append`（新 kind `bandit_outcome_reward` / `bandit_reward_void` + 既有 `bandit_settled` / `bandit_state`）；**无新存储文件 / 无新表**（沿用 `evaluation_entries`）。
- **dry-run 零写入**：CLI `settle --dry-run` 不产生任何新行（hook 只读 + 计算，不落账不更新 policy）；`reward` 无 outcome → 零写入。
- **确定性**：固定 fixture + seed；退出门报告归一化（去 pytest 耗时，仿 B4 退出门）。
- **范围纪律**：不碰 A2 M1 验证引擎 / B1 草拟 / B2 图谱 / B3 experiment / B4 cycle / `loop.py` 分层约束；不触碰执行层；不引入实盘 fills。
- 测试命令统一定向文件 + 独立进程退出脚本；**不跑完整 pytest**（网络 / LLM / ccxt 挂起约束）。

## 2. 里程碑与相位

| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认（a2/b1/b2/b3/b4 五退出门全绿 + 既有 bandit 测试基线） | — | S | 五门仍绿；`test_bandit_recorder.py` 基线全绿 |
| P1 | 归属契约 + hook/reward 层 | I1, I2, I3 | M | 归属全链路测试绿；hook 落账 + policy 不动断言；无新存储文件 |
| P2 | 回注编排 settle 层 | I4 | M | 覆盖/兜底/守门三路径绿；counterfactual 兜底 parity；既有 recorder 测试零改动 |
| P3 | 查询 + 回滚 | I5, I6 | M | 三键查询绿；void/replay/幂等/写前拒绝绿；append-only 断言 |
| P4 | CLI + 退出门 + 文档 | I7, I8, I9 | M | `b5_exit_gate.py` 全绿 + 报告落盘 |

## 3. 相位实施明细

### P0 — 基线确认（不新建基线文件）

- **动作:** 跑 `scripts/a2_exit_gate.py` / `b1_exit_gate.py` / `b2_exit_gate.py` / `b3_exit_gate.py` / `b4_exit_gate.py` 确认全绿；`tests/test_bandit_recorder.py`（既有 bandit 测试）基线。
- **验收:** 五门绿；fixture 固定（paper_alpha outcome 记录 + 带 school 的 passed candidate 装配族）。

### P1 — 归属契约 + hook/reward 层（I1 → I2 · I3）

- **I1 (S)：** `ResearchDirective.school: str | None = None`（canonical / directive_hash / to_dict / from_dict 同步，无 school 哈希不变）；`DraftHypothesis.school: str | None = None`（to_dict / from_dict 同步）；`_approval_evidence` 增加 `"school"` 字段（creation evidence 全链路）；`research_agent.py` 生成草稿透传 directive.school。测试：`test_research_directive.py`（school + 哈希稳定性）+ `test_draft_pipeline.py`（透传回归）。
- **I2 (M)：** `ResearchStrategyCandidate.attributed_arm: str | None = None`；`build_strategy_candidates` 从 `memory.lifecycle[0].reason.evidence` 的 `school` 派生（**G-1：只读派生，零新存储**）；新增 `feedback_eligible(candidates) -> list[ResearchStrategyCandidate]`（纯函数过滤：`attributed_arm` 非 None 且 ∈ `ARM_IDS`；**`bandit_eligible_pool` 零改动**；`_assert_not_arms` 延续）。测试：`test_loop_wiring.py` 新增 attributed_arm / feedback_eligible / None 排除用例。
- **I3 (M)：** `bandit/reward.py` 实现 `reward_from_outcome(trace_id) -> float | None`——读 `kind="paper_alpha"`（payload 解析：return_pct / excess_alpha_bps / price 轨迹，缺字段 → None）→ `RewardConfig` 校准 → 写 `kind="bandit_outcome_reward"`（payload：trace_id / symbol / reward / source_kind / outcome_ref / created_at）；**reward 层不动 policy**（G-4）。测试：`test_bandit_outcome_hook.py`（解析 / 校准 / 落账 / 缺字段降级 / 零写入 / policy 不动）。
- **退出 Gate（P1）：** I1/I2/I3 测试绿；hook 落账后 policy 状态零变化断言；无新存储文件。

### P2 — 回注编排 settle 层（I4）

- **I4 (M)：** `bandit/recorder.py` 新增 `settle_from_outcome(trace_id, *, context, symbol, ...)`——① hook 取奖励（outcome 存在 → 完全覆盖 counterfactual，决议④；缺失 → 既有 `settle` 兜底零改动）；② `feedback_eligible` 守门（`attributed_arm` None/非法 → 不更新 policy/scorecard，只落观测记录）；③ 合法 → `policy.update(arm, context, reward)` + scorecard + `bandit_settled`（payload 携带 trace_id / hypothesis_id / arm / reward / **context 快照含 dim 序** / return 来源）。测试：`test_bandit_recorder.py` 扩展（覆盖 / 兜底 / 守门三路径 + 既有用例零改动）。
- **退出 Gate（P2）：** 三路径绿；兜底 parity（与既有 `settle` 行为一致）；`test_bandit_recorder.py` 既有用例零改动全绿。

### P3 — 查询 + 回滚（I5 → I6）

- **I5 (S)：** 新增 `bandit/outcome_query.py`——读 `bandit_outcome_reward` / `bandit_settled` / `bandit_reward_void` / `bandit_state`，by trace / by hypothesis / by arm 汇总（次数 / 累计奖励 / 累计权重变化）；只读零写入。测试：`test_bandit_outcome_query.py`。
- **I6 (M)：** `bandit_reward_void` kind（payload：trace_id / reason / created_at，零删除）；checkpoint replay（从最近 `bandit_state` 重放未 void 回注 → 重建 policy，B4 `restore_from_ledger` 同型）；幂等（同 trace 重复 void → no-op 零写入；已 void 再回注 → **写前拒绝**，发生在任何写之前）。测试：`test_bandit_rollback.py`。
- **退出 Gate（P3）：** 三键查询绿；void/replay 后 policy 状态一致；幂等 + 写前拒绝零副作用；append-only（历史字节不变）。

### P4 — CLI + 退出门 + 文档（I7 → I8 → I9）

- **I7 (M)：** `cli/alpha.py` 新增 `outcome` 子命令族（G-4 冻结）：`settle --trace <id> [--dry-run]` / `reward --trace <id>` / `rollback --trace <id> [--reason]` / `query --by arm|hypothesis|trace [--value <id>]`；`--json` / `--data-dir` / `--eval-db` 同型；薄层（装配 → 调用 → 输出）；settle 与 reward 分层（reward 后 policy 不变）。测试：`test_cli_alpha_outcome.py`（dry-run 零写入 / 冒烟 / 退出码 / 分层断言）。
- **I8 (M)：** `scripts/b5_exit_gate.py` + `docs/audit/B5_exit_gate_report.md`——E1（hook 可用 + 落账 + reward/settle 分层）/ E2（归属链 + feedback_eligible 守门）/ E3（三键查询）/ E4（void + replay + 幂等 + 写前拒绝）/ E5（A2/B1/B2/B3/B4 五退出门 subprocess + 既有 bandit 测试回归 + 确定性两次运行 checks 一致）。
- **I9 (S)：** 测试贯穿（零写入 / 守门 / parity / 双路径审查清单——无新存储文件、写路径仅 `EvaluationLedger.append`）；`docs/implementation/B5_Implementation_Log.md`（仿 B4 风格）；ADR-0505 Approval Record 补实施结论；CLI 帮助。
- **退出 Gate（B5 DoD）：** 见 §6；`b5_exit_gate.py` 全绿。

## 4. 测试执行顺序

1. **P0 先跑五门基线**（a2 / b1 / b2 / b3 / b4 exit gate）——任何 B5 实现前的硬前置。
2. P1 定向（`test_research_directive` / `test_draft_pipeline` / `test_loop_wiring` / `test_bandit_outcome_hook`）+ B4/B3 定向复验（`test_cycle_*` / `test_experiment_*`）。
3. P2 跑 `test_bandit_recorder`（含新增三路径）。
4. P3 跑 `test_bandit_outcome_query` + `test_bandit_rollback`。
5. P4 收尾：`test_cli_alpha_outcome` → `b5_exit_gate.py` + 五退出门回归 + 既有 bandit 测试回归。
6. **不跑完整 pytest**（网络 / LLM / ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| paper_alpha payload 契约漂移（字段名 / 缺失） | 中 | 解析契约冻结在 I3（return_pct / excess_alpha_bps / price 轨迹，缺字段 → None 零写入）；退出门 fixture 固定 |
| 回滚重放正确性（checkpoint + 有效事件序） | 高 | void 事件显式参与重放（未 void 才计入）；B4 `restore_from_ledger` 同型重投影 + parity 断言（重放 == 从未回注） |
| school 归属缺失导致回注池空 | 中 | G-1 冻结（None 不入池，不猜测）；观测不阻塞；退出门 fixture 显式带 school；P1 透传测试钉扎 |
| counterfactual 兜底路径回归 | 高 | 既有 `settle` 零改动 + `test_bandit_recorder.py` 既有用例零改动 + 退出门 parity |
| `bandit_eligible_pool` / `check_exit_d` 语义漂移 | 高 | `feedback_eligible` 独立纯函数；B5-E5 五退出门 subprocess + `test_cycle_correlation` 回归 |
| 范围膨胀（Strategy Implementation / 实盘） | 高 | BC-7 显式边界 + Review Trigger 流程 |
| 双账本一致（outcome_reward / void / settled / state） | 中 | 全部经 `EvaluationLedger.append`；幂等规则（重复 void no-op / void 后拒绝）写前校验 |

## 6. 定义完成（B5 DoD）

- [ ] P0 基线确认（a2 / b1 / b2 / b3 / b4 五退出门仍绿；fixture 固定）
- [ ] `ResearchDirective.school` + 草稿/creation evidence 全链路（I1；哈希向后兼容）
- [ ] `attributed_arm` 派生 + `feedback_eligible` 守门（I2；`bandit_eligible_pool` 零改动；None 不入池）
- [ ] `OutcomeRewardHook.reward_from_outcome` + `bandit_outcome_reward` 落账（I3；reward 层不动 policy）
- [ ] `settle_from_outcome` 回注编排（I4；outcome 覆盖 / 兜底 / 守门三路径）
- [ ] 查询视图 by trace / hypothesis / arm（I5）
- [ ] 回滚：`bandit_reward_void` + checkpoint replay + 幂等 + 写前拒绝（I6；append-only 零删除）
- [ ] CLI `sf alpha outcome settle|reward|rollback|query`（I7；settle/reward 分层；dry-run 零写入）
- [ ] `scripts/b5_exit_gate.py` 全绿 + `docs/audit/B5_exit_gate_report.md` 完整（I8）
- [ ] 测试贯穿 + 文档（I9；零写入 / parity / 双路径清单；B5_Implementation_Log + ADR-0505 结论）
- [ ] 无新存储文件 / 无新表（写路径仅 `EvaluationLedger.append` 新 kind）；A2/B1-B4 五退出门零改动回归

## 7. B5 之后（衔接简表，不在本计划内）

- **B5.1**：Strategy Implementation / Execution Policy 落地（可交易信号规格 / entry-exit / sizing）；`live_alpha` / `forecast_outcome` 升级为回注通道；context 质量监控（全零降级告警）。
- **B6+**：实盘结果接入（需执行层 ADR + 自动交易边界评审）；B4.1 token 成本调度 / priority planner；并发周期隔离（>1）。
- **自动审批：** 永不。**自动交易：** 永不。**Reward 默认 counterfactual：** 保持（hook 仅在真实 Outcome 存在时覆盖）。