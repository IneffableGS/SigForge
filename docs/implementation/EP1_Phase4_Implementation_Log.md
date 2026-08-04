# EP1 Phase 4 Implementation Log — measure_ic_series 性能优化（factor 单遍测量）

> **Status:** Implemented（定向验证通过，待合入评审）
> **Date:** 2026-08-04
> **Basis:** `docs/audit/migration-impact-measure-ic-series-performance.md`（D1..D4 全部 A，已确认）· `docs/implementation/EP1_Phase4_Issue_Breakdown.md` v0.1（5 issues, approved）· `docs/implementation/EP1_Phase4_Implementation_Plan.md` v0.1（评审建议 3 条已冻结）
> **Related:** `docs/implementation/EP1_Phase2_Implementation_Log.md`（遗留 S3，本期落地完成）

## 范围
factor 测量路径单遍化：`measure.py` 新增 `factor_ic_series_with_returns`，`measure_ic_series` factor 分支与 `validation_runner._measure` factor 分支改用；保留 save_ic（D2/D5）；`build_factor_report` / `layer2_factor/ic.py` / `layer2_factor/store.py` / signal 路径 / 引擎判定（scorecard/governance/memory/lifecycle/experiment）零改动。

## 评审决策（Implementation Plan 冻结的三项实现决策）
1. **oracle-first（评审建议 1）**：I1 先锁定旧实现输出（parity 测试先落、先绿），I2/I3 调用路径切换在 oracle 锁定完成后才启动。
2. **正确性优先（评审建议 2）**：parity 零 diff + 判定不变 + save_ic 语义不变是成功首要标准；计时 ≥3x 是必要性能门（bench 退出码门禁），不是唯一标准。
3. **oracle 保留（评审建议 3）**：`factor_window_returns` 保留为 legacy/reference implementation 兼 P4 parity oracle，本阶段仅解除 `_measure` 对它的生产调用；不删不改语义。

## 实现项
- **P4-I1** `measure.py` 新增 `factor_ic_series_with_returns(factor_store, *, exchange, factor_id, horizon, window_days) -> (list[IcPoint], list[float])`：单遍 panel+forward → IC 点 + 对齐 wr；跳过规则与 `_ic_series` 逐点一致（`len(forward)<3`、pearson None）；聚合（ic_mean/ic_ir/hit_rate/sample_n）由序列重算，非空时 `save_ic`（D2）；空序列 `([], [])` 零写；复用 `layer2_factor.ic.cross_sectional_ic_at_ts` + `information_ratio`（零公式复制）。
- **P4-I2** `measure_ic_series` factor 分支改用 lean，只返回 points；`build_factor_report` import 移除（仅 docstring 提及 parity 来源）。
- **P4-I3** `validation_runner._measure` factor 分支改用 `factor_ic_series_with_returns` 同遍取 wr；`factor_window_returns` 保留为 legacy/reference implementation + parity oracle（docstring 标注），不再被生产调用；`build_ics` / `provider_for` 经 `measure_ic_series` 自动获益。
- **P4-I4** 新增 `scripts/bench_measure_ic_series.py`（固定 seed=42 面板 220ts×10sym；legacy = `build_factor_report(include_ic_series=True)` + wr 派生 vs lean 单遍；`--threshold 3.0` / `--repeats` 可调；含 parity sanity 断言；低于门禁退出码 1）。
- **P4-I5** `docs/implementation/EP1_Phase4_Implementation_Log.md`；`docs/audit/migration-impact-measure-ic-series-performance.md` 标记实施状态（§4 决策点改为已确认，全部 A）。

## 测试
- `tests/test_factor_ic_series_with_returns.py`（新增，5 passed）：I1 oracle 锁定（IC 点 == `build_factor_report.ic_series`；wr == `factor_window_returns` oracle，含 ics_ts 对齐）+ 空序列零写 + save_ic 行与 `compute_ic_from_store` 同源一致 + I4 parity 补强（`measure_ic_series` factor 分支 == lean == `build_factor_report.ic_series`）。
- `tests/test_generic_ic_measurement.py`：**零 diff**，5 passed（`test_matches_build_factor_report_series` parity 自动断言）。
- `tests/test_validation_runner.py`：21 passed（判定不变，含 `test_provider_is_pure_measurement`）。
- `tests/test_cli_alpha_validate.py`：13 passed。
- `tests/test_factor_research.py`：6 passed（`build_factor_report` 消费方零改动）。
- **bench**：legacy 894.7ms → lean 181.4ms = **4.93x**（≥3x 门禁，exit 0）；parity sanity 210 IC 点 + wr 相等。

## 验证
- P0 基线（实施前）：39 passed（generic_ic_measurement / validation_runner / cli_alpha_validate）+ 6 passed（factor_research），parity 零 diff 记录。
- P1 全量（oracle 5 + generic_ic_measurement 5 + validation_runner 21 + cli_alpha_validate 13）：44 passed；最终统计以合入前回归为准。
- 合入前定向回归（+ factor_research / experiment_validate_parity）：56 passed；A2/B1 退出门全绿。
- A2/B1 退出门（合入前）：全绿。
- `git diff --name-only`：仅 `measure.py` / `validation_runner.py` / 新测试 / 新脚本 / 文档。

## 已知语义（记录）
- `factor_window_returns` 现为 reference implementation：语义不变，仅不再被 `_measure` 生产调用；测试作为 oracle 引用即保护。
- bench 的临时 SQLite 连接存在循环引用延迟释放问题（Windows 文件锁），脚本内 `gc.collect()` 释放后再清理临时目录。
- save_ic 写行数：每次测量新增一行（computed_at 微秒级 upsert 键），行为与 `compute_ic_from_store` 一致，消费方无感知。

## 遗留（Phase 4 之后 / 独立工作项）
- store 批量查询优化（选项 C）：若 bench 达 3x 仍不够，下一步降低 per-ts SQLite 连接开销。
- 信号路径性能对标：`signal_ic_series_with_returns` 已单遍，无需同优化。
- legacy adapter 清理评估：`build_factor_report` 内部 4 遍扫描的其余消费方（quintile/decay）是否移除，EP1 之外独立评审。
