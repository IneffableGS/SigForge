# EP1 Phase 5 Implementation Log — round validation hook + 连续验证触发

> **Status:** Implemented（定向验证通过，待合入评审）
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0507-ep1-round-validation-hook.md` v0.2 Approved（AD-1..AD-7）· `docs/implementation/EP1_Phase5_Issue_Breakdown.md` v0.2（5 issues；7 条边界断言 B1..B7）· `docs/implementation/EP1_Phase5_Implementation_Plan.md` v0.1（4 处评审修订已并入）
> **Related:** `docs/audit/migration-impact-ep1-production-wiring.md`（开放问题 2/4 已决议）

## 范围
run_round / run_experiment 轮起始冻结候选快照自动验证（validate_hook 注入生产 harness）+ source 三态解析 + CLI `experiment run` store 装配与报告 + 测试矩阵（B1..B7）。`validate_step` 保留 deprecated（零删除）；scorecard/governance/memory/lifecycle/registry/measure 零改动；不动 B4 cursor；不引入调度器；signal 自动验证 defer。

## 评审修订（4 处，已并入实施）
1. 快照候选稳定排序（hypothesis_id）——相同输入下候选顺序/统计/验证顺序确定性一致。
2. hook_error 禁状态迁移——不写 EvaluationLedger/LifecycleLedger、不改 status、不生成 passed/killed、继续下一候选。
3. B6 terminal 守恒公式冻结：`terminal_events_created == number_of_candidates_for_which_run_validation_actually_executed`（= 产出 verdict 的非 skip 候选数）；guardrail_skipped/deferred/unsupported/hook_error 均不贡献 terminal event。
4. P0 范围基线：`git diff --name-only` + `git status --short` 记录并冻结变更面。

## 实现项
- **P5-I1** `validation_runner.py` 新增 `resolve_auto_validation_source(hypothesis) -> (SourceSpec | None, str)`（三态纯函数，B3 优先级：`signal:` → 未知前缀 → factor 默认）与 `make_validate_hook(registry, evaluation, factor_store, *, exchange) -> Callable[[AlphaHypothesis], ValidationRun]`（canonical hook，内部 run_validation，真相写入唯一来源）。
- **P5-I1** `experiment.py`：`_SnapshotPlan` + `_snapshot_plan(registry)`（轮起始冻结快照：backlog + guardrail 过 + factor source，稳定排序）；`run_round`/`run_experiment` 新增 `validate_hook`；快照候选逐一带异常隔离调用 hook（B1）；`RoundResult` 新增 snapshot_total / auto_validated / deferred / unsupported / guardrail_skipped / hook_errors / per_candidate（带默认值向后兼容）；`auto_validated`/`validated_ids` 只计产出 verdict 的非 skip 候选（skip 仅显示在 per_candidate）。
- **P5-I2** source 三态分流：deferred / unsupported / guardrail_skipped 均显式 skip + reason、零写入、status 不变、不毁轮（B4）。
- **P5-I3** `cli/alpha.py`：`experiment run` 新增 `--factor-db`；非 dry-run 经 `_validate_store_paths` + `make_validate_hook` 装配并注入 `run_experiment`；报告扩展快照统计 + 每候选 gate/skip + hook_error；dry-run 快照计划模式（B5：simulate 不调 hook、零写）。
- **P5-I4** `tests/test_round_validation_hook.py`（9 用例）：B1..B7 + 写入归属 + 确定性全覆盖。
- **P5-I5** 文档：Implementation Log；迁移分析 开放问题 2/4 标记决议。

## 边界断言落地（B1..B7）
- **B1** hook 异常按候选隔离为 hook_error（不写、不改状态、不 killed、round 继续）——`test_hook_error_isolated_no_state_transition`。
- **B2** 快照冻结只读 + 每轮每候选至多一次——`test_snapshot_frozen_and_at_most_once`（中途注册的 H-LATE 不进本轮）。
- **B3** 三态优先级 + 确定性排序——`test_resolve_auto_validation_source_tri_state` / `test_snapshot_plan_categorization_and_determinism`。
- **B4** skip 零写入（deferred/unsupported/guardrail/no_ic_points/no_window_returns/hook_error）——`test_skips_write_nothing_without_hook` + hook_error 测试。
- **B5** dry-run 不执行验证（计划模式）——`test_dry_run_plan_mode_zero_write`。
- **B6** terminal 守恒（显式 wr fixture 下 2 候选 → 2 terminal）——`test_terminal_event_conservation`。
- **B7** validate_hook=None 旧路径逐位一致——`test_none_hook_full_legacy_compat` + B3 退出门 deprecated 路径全绿 + 既有测试零改动。

## 测试
- `tests/test_round_validation_hook.py`：**9 passed**。
- 实验/CLI 定向（test_experiment_config / validate_parity / experimenter_round / round_digest / replay / schedule_gates / cli_experiment / cli_alpha_validate / validation_runner）：**全绿**（52 + 13 + 40 等组合）。
- B3 退出门（deprecated 参数路径）：**PASS**（E1-E5、determinism、M1/B3 targeted、b1/b2 门）。
- A2 / B1 / B4 门：PASS（P0 基线）；B5 门合入前复跑。

## 已知语义（记录）
- `auto_validated` / `validated_ids` 计"产出 verdict 的非 skip 候选"：hook 已执行但 skip（no_ic_points / no_window_returns）的候选仅出现在 per_candidate（gate=skipped + reason），不写入 validated_ids——B6 守恒在"全部执行候选产出 verdict"的 fixture 下严格成立（B3 gate 式显式 wr）。
- CLI 冒烟：fresh dir 内置 5 假设（3 个 regime skip + 2 个 no_ic_points skip），快照报告正常输出，退出码 0。
- B1 flake 观察：P0 首跑 B1 门一次 FAIL 后连续复跑 PASS（瞬时抖动，非代码回归）；以复跑为准。

## 遗留（Phase 5 之后 / 独立工作项）
- 定时/调度连续验证（AD-3 defer）。
- signal-source 自动验证（V1 source-type 标记，独立 ADR）。
- regime 切片（ADR-B）后 guardrail 语义更新。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。
