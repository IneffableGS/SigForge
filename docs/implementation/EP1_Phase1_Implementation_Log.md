# EP1 Phase 1 Implementation Log — factor 路径生产接线 harness

> **Status:** Implemented (定向验证通过，待合入评审)
> **Date:** 2026-08-04
> **Basis:** `docs/audit/migration-impact-ep1-production-wiring.md` §4 Phase 1（D2 决策 B）
> **Related:** `docs/architecture/2026-08-04-alpha-infrastructure-architecture-review.md` §6 G1

## 范围

把通用 IC 测量桥（`measure_ic_series`，factor 分支）接入验证链：

```
SourceSpec -> measure (factor panel) -> scorecard -> spec gate -> evidence
-> lifecycle transition
```

验证引擎组件（`build_scorecard` / `evaluate_hypothesis_gate` / `record_validation_evidence` / registry 状态迁移）**零改动复用**（ADR-EP1 + B1–B5 冻结延续）。

## 实现项

- **新增 `src/sigforge/layer7_evolution/alpha/validation_runner.py`**
  - `build_ics(source_spec, factor_store, exchange)`：`measure_ic_series` → IC 序列；无数据返回 `[]`。
  - `can_auto_validate(effective_regime, current_status, allow_terminal_revalidation)`：Phase-1 守卫（regime≠all 跳过；terminal 默认跳过）。
  - `run_validation(registry, evaluation, ...) -> ValidationRun`：测量 → scorecard → spec gate → evidence → 状态迁移。backlog 只写证据并迁移到 validating（无 terminal 事件）；passed/killed 追加 terminal 事件，reason 映射与 `experiment.validate_step` 一致（`GATE_PASSED` / `SAMPLE_INSUFFICIENT` / `IC_BELOW_RANGE`）。skipped 时零写入（含 `skipped_reason`）。
  - `provider_for(registry, factor_store, exchange)`：**纯测量** `ics_provider`，满足 `experiment.run_round` 的 `Callable[[str], list[float]]` 契约（run_round 拥有验证步骤，provider 永不写）。
- **新增 `tests/test_validation_runner.py`**（10 用例）：passed 路径 / 噪声带 killed / 方向归一 killed / regime 守卫 / terminal 守卫（含 allow 重验证）/ no_ic_points 跳过 / build_ics 契约 / provider 纯测量（零写断言）/ provider 未知假设报错。

## Phase-1 守卫（冻结）

1. `effective_regime != "all"` 的 factor 假设不自动验证（面板无 regime 切分，Phase 2 引入）——跳过且零写入。
2. 已 terminal（passed/killed）假设默认不重验证（防连续验证状态翻转）；`allow_terminal_revalidation=True` 可显式开启。
3. 无 IC 点（数据不足）→ 跳过且零写入（backlog 保护）。

## 验证

- `tests/test_validation_runner.py`：**10 passed**（19.4s，种子 panel 220 ts × 10 sym，SEED=42 与 `ep1_capture_baseline` 同构）。
- 判决事实（种子 panel）：funding_rate long → `passed/validated`（IC≈+0.185）；noise_factor long → `killed/falsified`（IC 落噪声带 (-0.02,0.02)）；funding_rate short → `killed`（raw +0.185 → normalized -0.185，方向错误侧）。
- M1 零改动回归：`test_generic_ic_measurement.py` + `test_experiment_validate_parity.py` + `test_alpha_memory_view.py` + `test_loop_wiring.py` → **32 passed**。

## 遗留（Phase 2 / 记录）

- **性能债**：`measure_ic_series` factor 分支复用 `build_factor_report`（连带计算 quintile/decay），单假设验证约 2–3s（220 ts × 面板查询）。Phase 2 可优化为仅 IC 序列测量路径。
- **`window_returns` 语义**：生产 harness 当前由调用方提供（或空列表）；factor 路径无 canonical window_returns（ep1 用固定常量）——开放问题 3 待决议。
- **signal 路径**：IC 序列化（per-bucket 聚合）+ sample_n 语义（决策点 D1）留 Phase 2。
- **CLI / 调度入口**：`sf alpha validate` 或 `experiment run --production` 挂载留 Phase 3。