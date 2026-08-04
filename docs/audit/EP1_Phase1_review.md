# EP1 Phase 1 Review：Production Wiring Harness（评审版）

> **Status:** Reviewed — 合入追认 PASS（aca64b7 已合入）
> **Date:** 2026-08-04
> **Scope:** `src/sigforge/layer7_evolution/alpha/validation_runner.py` + `tests/test_validation_runner.py`（aca64b7）
> **Basis:** `docs/audit/migration-impact-ep1-production-wiring.md` §4 Phase 1、`docs/implementation/EP1_Phase1_Implementation_Log.md`

## Context

Phase 1 目标：把通用 IC 测量桥（`measure_ic_series`，factor 分支）接入验证链，形成 `SourceSpec → measure → scorecard → spec gate → evidence → lifecycle transition` 的生产 harness。硬约束 = 验证引擎（scorecard / governance / memory / lifecycle / registry / spec / policy）零改动（ADR-EP1 + B1–B5 冻结）。

## Findings（代码事实核验）

- **F1. 零改动边界成立**：`git show aca64b7 --stat` 仅 4 文件（validation_runner + 测试 + 实现日志 + 迁移文档状态行）；引擎相关模块零触碰。
- **F2. 转移语义 parity**：`run_validation` 与 `experiment.validate_step` 一致——backlog 只写证据并迁移 validating（无 terminal 事件）；passed/killed 追加 terminal 事件；killed reason 映射（`SAMPLE_INSUFFICIENT` / `IC_BELOW_RANGE`）同源。
- **F3. provider 纯测量契约成立**：`provider_for` 满足 `experiment.run_round` 的 `Callable[[str], list[float]]`；测试断言调用后 Lifecycle Ledger / EvaluationLedger 零增长（`test_provider_is_pure_measurement`）。
- **F4. 守卫零写入可测**：regime≠all / terminal / no_ic_points 三类跳过均返回 `skipped_reason` 且证据计数不变（测试锁定）。
- **F5. window_returns 是硬前提（Phase 2 关键输入）**：`evaluate_hypothesis_gate` 的 missing 检查包含 `sharpe / max_dd / calmar`（`governance.py`），`window_returns` 为空 → 三者 None → `insufficient_evidence` → 全 backlog。Phase 1 测试用固定常量 RETURNS 规避；**生产 harness 必须有真实 window_returns 来源**，否则连续验证静默全 backlog。
- **F6. trace_id 复用**：`run_validation` 默认 `trace_id=f"val-{hypothesis_id}"`；同一假设多轮验证共用同一 trace_id，`EvaluationLedger.by_trace` 无法区分轮次（评审 S1）。
- **F7. registry 空列表 falsy 陷阱（记录）**：`HypothesisRegistry(hypotheses=[], ...)` 走 `hypotheses or _BUILTIN_HYPOTHESES` → 注册 builtin H01–H05。测试用自定义 T 系列 ID 不受影响，但作为 API 陷阱记录。
- **F8. 性能债（记录）**：`measure_ic_series` factor 分支复用 `build_factor_report`（连带 quintile/decay 计算），单假设验证约 2–3s（220 ts 面板）。
- **F9. 类型融合（记录）**：`ValidationRun.gate_status` 融合 `"skipped"`（非 Gate 三态）；语义可接受，命名可后续调整为 `status`。

## 评审结论

**合入判定：PASS（追认 aca64b7）。** 架构合规（零改动）、接口职责清晰（一体化 `run_validation` vs 纯测量 `provider_for`）、守卫语义正确且零写入可测、测试覆盖（10 用例）覆盖 passed / killed / 方向归一 / 三类守卫 / provider 契约。

**应该修复（不阻塞，进 Phase 2 计划）**
- **S1 — trace_id 唯一化**：默认 trace_id 应区分验证轮次（如 `val-<hypothesis_id>-<seq|ts>`）或由调用方显式传入；否则多轮验证记录不可区分。
- **S2 — window_returns 生产来源**：见 `docs/adr/0506-ep1-phase2-signal-ic-window-returns.md`（AD-2 派生语义）。
- **S3 — 测量性能债**：factor 路径仅 IC 序列测量（跳过 quintile/decay）优化。

**记录**
- R1：registry 空列表 falsy 陷阱（HypothesisRegistry API 语义）。
- R2：`allow_terminal_revalidation=True` 时 terminal 假设重验证产生 `killed → validating → killed` 中间事件（状态翻转语义，显式开启时接受）。
- R3：`gate_status` 类型融合 skipped。
- R4：signal 路径 `IcPoint(ts="batch")` 单点语义（Phase 2 AD-1 解决）。

## 后续

Phase 2（signal IC 序列化 + window_returns 语义）已由 `docs/adr/0506-ep1-phase2-signal-ic-window-returns.md` 冻结；S1/S3 进 Phase 2 实施项。