# B5 Implementation Log — Outcome Wiring

> **Status:** Implementation Complete (I1–I9) — 合入前 Code Review 已关闭（见 `docs/audit/B5_code_review_closure.md`）
> **Basis:** ADR-0505 v0.1（BC-1..BC-7 + 四项决议）· `docs/implementation/B5_Issue_Breakdown.md` v0.2（9 issues + 颗粒度决议 G-1..G-4）· `docs/implementation/B5_Implementation_Plan.md`
> **Exit Gate:** `scripts/b5_exit_gate.py` 7/7 PASS（2026-08-04，确定性两次装配 checks 一致）— 报告 `docs/audit/B5_exit_gate_report.md`

## 1. 范围与边界（冻结）

- **B5 = Outcome Wiring（结果真相 → Bandit 权重回注）**，不是新分配引擎：真实结果 = `paper_alpha`（v0.1 唯一回注通道，决议①）；`live_alpha` / `forecast_outcome` 仅观测。
- **结果真相源 = EvaluationLedger（BC-1）**：只读派生 + `append` 新 kind（`bandit_outcome_reward` / `bandit_reward_void`），**无新存储文件 / 无新表**；写路径复用既有 `bandit_settled` / `bandit_state`。
- **G-1 归属派生（决议②）**：`ResearchStrategyCandidate.attributed_arm` 由既有 creation evidence 的 `school` 字段只读派生；不新增真相源；无法映射 → `None`，`None` 不得进入 feedback pool。
- **G-2 feedback 守门**：`bandit_eligible_pool` 零改动；新增 B5 专用 `feedback_eligible` 仅判断 candidate 是否允许产生 Outcome feedback（`attributed_arm ∈ ARM_IDS` 才合法）。
- **G-3 void（决议③）**：append-only void 标记 + checkpoint replay；同 trace 重复 void = 幂等 no-op；已 void trace 再回注 = 写前拒绝（任何写之前）；历史记录禁止删除/覆盖。
- **G-4 CLI 分层（决议④）**：`sf alpha outcome settle | reward | rollback | query`；**reward = 计算 + 落账、不动 policy；settle = 完整回注（含 policy 更新）**；`--dry-run` 零写入。
- **BC-6 执行层隔离**：不自动交易、不读实盘 fills 作唯一来源；Reward 默认 counterfactual，hook 仅在 outcome 存在时覆盖（决议④）。
- **零改动边界（B5-E5）**：A2/B1/B2/B3/B4 五退出门 subprocess 全绿；`loop.py` 分层约束（`_assert_not_arms` / `bandit_eligible_pool` 语义）零改动；既有 `BanditRecorder.settle`（counterfactual 路径）零改动。

## 2. 交付物（文件地图）

| Issue | 实现 | 测试 |
|---|---|---|
| I1 归属载体（全链路） | `research_directive.py` `ResearchDirective.school: str | None`（None 不参与 canonical 哈希，向后兼容）；`draft.py` `DraftHypothesis.school` + `_approval_evidence` 写入 creation evidence；`research_agent.py` rule / LLM 两路径透传 | `test_research_directive.py` + `test_research_agent.py` + `test_draft_pipeline.py`（57 passed） |
| I2 attributed_arm 派生 + feedback_eligible | `loop.py` `ResearchStrategyCandidate.attributed_arm` + `_school_from_creation`（creation event evidence JSON 取 school）；`feedback_eligible` 纯函数（`attributed_arm in ARM_IDS`）；`bandit_eligible_pool` / `check_exit_d` / `_assert_not_arms` 零改动 | `test_loop_wiring.py` + `test_cycle_correlation.py`（37 passed） |
| I3 OutcomeRewardHook 实现 | `bandit/reward.py` `EvaluationLedgerRewardHook.reward_from_outcome`（paper_alpha → return_pct / excess_alpha_bps/10000 退化 → `RewardConfig` 线性校准 → `bandit_outcome_reward` 落账；缺字段/无记录 → None 零写入）+ 只读 `peek_reward`（dry-run） | `test_bandit_outcome_hook.py`（6 passed，含 policy 零变化验收） |
| I4 settle 回注编排 | `bandit/recorder.py` `settle_from_outcome`（void 写前拒绝 → hook 取奖励：outcome 存在完全覆盖 counterfactual；缺失 → 既有 `settle` 兜底零改动；attributed_arm None/非法 → 只落观测记录、权重零变化；合法 → policy.update + scorecard + `bandit_settled`（trace_id / hypothesis_id / arm / reward / context 快照含 dim / return_source / applied））；新增只读 `policy` 属性 | `test_bandit_recorder.py`（12 passed：覆盖 / 兜底 / 守门三路径） |
| I5 回注查询视图 | `bandit/outcome_query.py` `OutcomeQuery`（by trace / hypothesis / arm；void 过滤；applied 聚合；只读零写入）；`ledger.py` 新增只读 `by_kind`（含行 id，不新增存储） | `test_bandit_outcome_query.py`（3 passed） |
| I6 回滚（void + checkpoint replay） | `bandit/outcome_replay.py` `void_reward`（幂等）/ `is_voided` / `rebuild_policy_from_ledger`（最近干净 checkpoint 为基 + 未 void 回注增量重放；无干净 checkpoint → fresh 零态，Ledger-as-truth；`from_state` 是 classmethod，不原地改入参，返回重建 state dict）；`settle_from_outcome` 写前拒绝（void 检查先于任何写） | `test_bandit_rollback.py`（6 passed：重放 = 从未回注 / 无 void 重放 = live / 空库 reset / 幂等 / 写前拒绝 / append-only） |
| I7 CLI `sf alpha outcome` | `cli/alpha.py` 四子命令（G-4 冻结命名）+ `--dry-run` / `--json` / `--data-dir` / `--eval-db`；settle 缺 arm 时回退到上次 settled arm；context 缺省零向量（CONTEXT_DIM） | `test_cli_alpha_outcome.py`（11 passed：冒烟 / 退出码 / dry-run 零写入 / 分层可区分 / 三键一致） |
| I8 退出门 + 报告 | `scripts/b5_exit_gate.py`（E1-E5 + 确定性 + 定向回归 + 五门 subprocess） | 自检 7 项 + `docs/audit/B5_exit_gate_report.md` |
| I9 文档 | 本记录 + ADR-0505 Approval Record 补实施结论 + 退出门报告 | — |

## 3. 关键实现事实

- **归属载体向后兼容**：`ResearchDirective.school` 仅当非 None 时参与 `canonical()` 哈希与 `to_dict`——无 school 的历史 directive 哈希不变；creation evidence 的 `school` 由 `approve_draft` 的 `_approval_evidence` 写入，`_school_from_creation` 只读派生（解析失败 / 非 str / 空 → None，不猜测）。
- **reward 层严格不动 policy**：`EvaluationLedgerRewardHook` 只读 EvaluationLedger + append `bandit_outcome_reward`；不持有 policy / scorecard 引用；`peek_reward` 为 dry-run 提供零写入计算（与 `reward_from_outcome` 共享 `_parse_outcome`）。
- **settle 层写前拒绝**：`settle_from_outcome` 入口先查 `is_voided`（读操作），再调用 hook（写）——已 void 的 trace 在**任何写之前**抛 `ValueError`（G-3）。
- **checkpoint replay 语义**：基态 = 早于最早 voided applied settlement 的最近 `bandit_state`（无 void → 最新 checkpoint）；无干净 checkpoint → fresh 零态（Ledger-as-truth）；增量重放只针对携带 context 快照的 outcome 路径回注（counterfactual 路径无 context，靠 checkpoint 承载）。`DiscountedLinUCB.from_state` 是 classmethod（返回新实例），故 `rebuild_policy_from_ledger` 返回重建的 state dict、不改入参（调用方 `from_state` 应用）。
- **查询视图统一过滤**：`OutcomeQuery._applied_settlements` 排除 `applied != True` 与已 void trace；by trace / hypothesis / arm 三键同一底层聚合，与 `bandit_state` 重放一致。
- **CLI 薄层**：settle 先 `rebuild_policy_from_ledger` 恢复当前 policy 再增量更新（回注可累加）；`--dry-run` 全部走只读路径（`peek_reward` / 模拟 update / 不 append void）；退出码 0 成功 / 1 拒绝；`--json` 结构化输出。
- **既有脚本缺陷修复（B5-E5 暴露）**：`b2_exit_gate.py` 在 `--skip-pytest` 模式下报告行访问 `checks["10_a2_b1_gates"]["gates"]` 但该键不存在 → KeyError 崩溃（报告已写、rc=1）。最小修复：改为 `.get("gates")`（一行守卫），b2 skip 模式 rc=0。非 B5 行为改动。

## 4. 验证汇总（I9 测试贯穿）

- B5 定向 **69 passed**（7 文件：outcome_hook 6 / bandit_recorder 12 / outcome_query 3 / rollback 6 / cli_alpha_outcome 11 / loop_wiring + cycle_correlation 31），含：
  - 分层断言：reward 后 policy state 零变化（I3 验收）；settle 后 state 变化 + `bandit_state` 落账（I7 验收）；
  - 守门断言：`attributed_arm=None` / 未知 school → 观测记录、权重零变化；`feedback_eligible` 只含合法归属；
  - 零写入断言：`--dry-run` 字节级不变（无新 ledger 行）；void 后回注写前拒绝（字节级不变）；
  - append-only 断言：void 后历史记录前缀字节级未变，仅追加 void 行；
  - 重放断言：void 某 trace → 重建 policy 状态 == "从未回注"参考（fresh + 剩余回注）。
- 回归：A2/B1/B2/B3/B4 五退出门 subprocess 全绿（B5-E5）；既有 bandit / loop / cycle 测试零改动全绿。
- `scripts/b5_exit_gate.py` 7 项全绿：E1（hook 可用 + policy 不动 + 无 outcome 零写入 + counterfactual 兜底）/ E2（归属链 + feedback_eligible + 不碰撞）/ E3（三键查询 + 与 checkpoint 重放一致）/ E4（void + replay = 从未回注 + 幂等 + 写前拒绝 + append-only）/ E5（五门 subprocess）/ 确定性 / B5 定向 69 passed；报告 `docs/audit/B5_exit_gate_report.md`。

## 5. 合入前 Code Review 处置

- **合入前 Code Review（2026-08-04）：** 见 `docs/audit/B5_code_review_closure.md`。必须修复 2 项（M1/M2：`bandit_outcome_reward` / `bandit_reward_void` payload 缺冻结契约 `created_at`，已补齐）；应该修复 3 项（S1 CLI settle symbol 回退改用 `by_kind` / S2 非 void 重复 settle 写前拒绝（`has_applied_settlement`）+ CLI dry-run 同步 / S3 b2 gate `--skip-pytest` 报告行 `.get("gates")` 崩溃修复）；记录即可 5 项。复验：B5 定向 73 passed（7 文件）+ B5 退出门 7/7 PASS（含五门 subprocess）。
- 遗留观察（不阻塞 B5）：多 fill trace 的 paper_alpha 取末条语义与真实 producer `pnl_pct` 解析（R2，留待契约细化）；a2/b1 退出门共享无保护 `rmtree(data_dir)` 模式（B4 R1 延续，待统一治理）。

## 6. 范围纪律确认

- 未触碰 A2 M1 验证引擎 / B1 草拟管线 / B2 图谱 / B3 experiment / B4 cycle（五门 subprocess 回归全绿）；`loop.py` 分层约束零改动。
- 未引入自动批准 / 自动交易（W2 / BC-6 保持）；未新增真相源 / 存储文件；唯一写路径 = `EvaluationLedger.append`（新 kind `bandit_outcome_reward` / `bandit_reward_void`）+ 既有 `bandit_settled` / `bandit_state`。
- 已知边界（BC-7 延续）：完整 Strategy Implementation / Execution Policy 仅评估；实盘 / 自动交易 / B4.1 / 并发周期隔离（>1）不做；hook 解析契约冻结为 `return_pct` / `excess_alpha_bps`（真实 producer 的 `pnl_pct` 字段暂未接入——无 outcome 时降级 counterfactual，属 BC-6 默认行为，留待后续契约细化）。