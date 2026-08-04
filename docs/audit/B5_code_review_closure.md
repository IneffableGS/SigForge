# B5 Code Review 处置记录（合入前）

> **Review:** 2026-08-04（工作区 B5 变更集，无固定点 commit；两轴并行评审——Standards / Spec；B5 变更 = I1 归属载体（research_directive / draft / research_agent）+ `loop.py` attributed_arm / feedback_eligible + `bandit/reward.py` hook + `bandit/recorder.py` settle_from_outcome + `bandit/outcome_query.py` + `bandit/outcome_replay.py` + `ledger.py` by_kind + CLI `outcome` 四子命令 + `scripts/b5_exit_gate.py` + b2 gate 一行修复 + 5 个 B5 测试文件）
> **处置:** 三层 —— 必须修复（block merge）/ 应该修复（低风险改进）/ 记录即可（不改代码）
> **复验:** 修复后 B5 定向 **73 passed**（7 文件）+ `scripts/b5_exit_gate.py` **7/7 PASS**（含 A2/B1/B2/B3/B4 五退出门 subprocess + 确定性 + B5 定向 73）。

## 必须修复（2 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| M1 | Spec（BC-2 / I3）：`bandit_outcome_reward` payload 冻结契约 = `trace_id / symbol / reward / source_kind / outcome_ref / created_at`——实现缺 `created_at`（审计时间戳只在行级） | `reward.py` `reward_from_outcome` payload 补 `created_at`（`datetime.now(timezone.utc).isoformat()`） | `tests/test_bandit_outcome_hook.py` 新增断言 |
| M2 | Spec（I6）：`bandit_reward_void` payload 冻结契约 = `trace_id / reason / created_at`——实现缺 `created_at` | `outcome_replay.py` `void_reward` payload 补 `created_at` | `tests/test_bandit_rollback.py` 新增断言 |

## 应该修复（3 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| S1 | Standards：CLI settle 的 symbol 回退走 `by_trace`（不返回 symbol 列）且真实 `paper_alpha` payload 无 symbol → `bandit_settled.symbol=""`，审计数据缺失 | 改为 `ledger.by_kind("paper_alpha")` 查找（by_kind 含 symbol 列） | `test_cli_alpha_outcome.py` symbol 传播用例（ETH/USDT 列断言） |
| S2 | Standards：非 void trace 重复 settle 会把同一条 reward 两次计入 policy 权重（double-apply）——G-3"写前拒绝保护权重完整性"的空白 | `settle_from_outcome` 在 void 检查后新增 `has_applied_settlement` 写前拒绝（ValueError，先于任何写）；CLI dry-run 同步（`applied_count > 0` → exit 1） | `test_bandit_rollback.py` + `test_cli_alpha_outcome.py` double-settle 用例（真实 + dry-run，字节级零写入） |
| S3 | Standards：`b2_exit_gate.py` `--skip-pytest` 模式报告行访问 `checks["10_a2_b1_gates"]["gates"]`（该键不存在）→ KeyError 崩溃、rc=1（报告已写但全 OK）——B5-E5 五门 subprocess 回归暴露的既有缺陷 | 报告行改 `.get("gates")`（一行守卫） | b2 `--skip-pytest` 子进程 rc=0 复验；五门回归全绿 |

## 记录即可（5 项，不改代码）

| # | 发现 | 处置 | 说明 |
|---|---|---|---|
| R1 | Spec：`rebuild_policy_from_ledger` 对无 context 快照的回注（legacy counterfactual delta）跳过 → rebuilt 与 live 在崩溃窗口可能不一致 | 记录 | 正常路径 `bandit_state` 写在每次 settle 后，最近 checkpoint 承载 legacy 更新；仅"settle 写后、state 写前崩溃"可达；docstring 已注明 |
| R2 | Spec：`reward_from_outcome` 取 trace 最后一条 `paper_alpha`；真实 producer 的 `pnl_pct` 未解析（冻结契约 = `return_pct` / `excess_alpha_bps`） | 记录 | 多 fill trace 语义与 `pnl_pct` 解析留待契约细化；无 outcome → counterfactual 兜底（BC-6 默认行为，不伪造） |
| R3 | Standards：`settle_from_outcome` outcome 路径不清理同 trace 的 pending stash 条目 | 记录 | CLI / 退出门不 stash；内存级小项 |
| R4 | Standards：CLI settle 无 outcome 时 counterfactual 兜底暴露 KeyError 原文（"no pending bandit record..."） | 记录 | 退出码语义正确（1）；提示可读性后续优化 |
| R5 | Standards：`settle_from_outcome` 校验 `attributed_arm ∈ ARM_IDS` 但未同时校验 `policy.arms` 成员 | 记录 | 生产 policy 恒为 ARM_IDS（`_outcome_policy_template` / 既有构造）；防御性校验留待后续 |

## 双路径审查清单（I9 显式产物）

- [x] **唯一写路径**：B5 写路径 = `EvaluationLedger.append`（新 kind `bandit_outcome_reward` / `bandit_reward_void`）+ 既有 `bandit_settled` / `bandit_state`；无新存储 / 新表 / 新 DB 文件（`outcome_query` / `outcome_replay` 只读 + 工具）。
- [x] **分层不变**：reward 层不持有 policy / scorecard 引用（`reward_from_outcome` / `peek_reward` 只读 Ledger + append）；settle 层写前拒绝（void + double-apply）；`bandit_eligible_pool` / `check_exit_d` / `_assert_not_arms` 零改动；legacy `settle` 零改动。
- [x] **归属只读派生**：`attributed_arm` 由 creation evidence 的 `school` 派生，不新增真相源；None / 未知 school 不入 feedback pool、不猜测。
- [x] **W2 保持**：CLI / 退出门无 `approve_draft` 调用（研究治理归人）。
- [x] **冻结契约一致性**：payload `created_at` 补齐（M1/M2）；void 幂等 / 写前拒绝 / append-only 由测试锁定；`--dry-run` 零写入（字节级断言）。

## 复验结果

- B5 定向测试：**73 passed**（7 文件：outcome_hook 6 / bandit_recorder 6 / outcome_query 3 / bandit_rollback 7 / cli_alpha_outcome 14 / loop_wiring 11 / cycle_correlation 26）。
- `scripts/b5_exit_gate.py`：**7/7 PASS**（修复后完整重跑）。
  - E1 hook 可用（校准 + 落账 + policy 不动 + 无 outcome 零写入 + counterfactual 兜底）/ E2 归属链 / E3 三键查询 + checkpoint 重放一致 / E4 void + replay + 幂等 + 写前拒绝 + append-only / E5 A2·B1·B2·B3·B4 五退出门 subprocess 全绿 / 确定性（两次装配 checks 一致）/ B5 定向 73 passed。
- 中文编码复验：新写文档与 `b5_exit_gate.py` 报告 CJK 完整（UTF-8）；源文件无损坏占位符（`?` 扫描仅命中既有 `nargs="?"`）。