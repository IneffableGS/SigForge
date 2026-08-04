# EP1 Phase 7 Issue Breakdown — regime-sliced validation

> **Status: Draft for Review — v0.1**
> **Date: 2026-08-04**
> **Basis:** `docs/adr/0509-regime-sliced-validation.md` v0.2 Approved（AD-1..AD-8；HR-1/HR-2/HR-3；D1..D7 全部 A）
> **Scope:** regime label 存储 + point-in-time 标注 + factor/signal 切片 + guardrail 更新 + measured_regime 证据升级 + parity

## 目标
regime 特定假设（H03/H04/H05）进入自动验证；验证样本集合按 point-in-time regime label 切片；all 保持 baseline 零变化；declared/measured regime 正式区分。

## 代码事实（评审依据）

- `can_auto_validate`（`validation_runner.py`）：`effective_regime != "all"` → skip（`regime_slicing_not_supported_phase1`）；调用点：`run_validation` + `experiment._snapshot_plan`。
- `factor_ic_series_with_returns`（`measure.py:72`）：`list_timestamps` → 逐 ts `load_panel` + `load_forward_returns` → `cross_sectional_ic_at_ts`。切片 = 过滤 ts 集合。
- `_measure` signal 路径（`validation_runner.py`）：`evaluated_in_window(symbol, since_iso)` 当前**不传 regime**；`evaluated_in_window` 已支持 `regime` 参数（`persistence/signal_store.py:214`）。
- `record_validation_evidence`（`memory.py`）：ledger 行顶层 `regime` 当前传 `hypothesis.effective_regime`（declared）；`ValidationEvidence` 无 regime 字段。
- `ValidationPolicy.judgment_min_samples = 200`；`evaluate_hypothesis_gate` 默认 `min_sample_n = policy.judgment_min_samples`；`sample_n < 200` → `insufficient_evidence`（backlog，不 kill）。
- factor panel schema 无 regime 列；`FactorPanelStore` 无 OHLCV（`layer2_factor/store.py`）；RegimeEngineV2 输入 = MarketSnapshot（ohlcv + fg + news）。
- `detect_training_regime`（全量 bars）存在，**禁止用于生产切片（HR-3）**。
- signal `analysis_signals.regime` 列：信号产生时标注，降级为观测 context，不用于测量过滤（AD-1）。

## Issue 拆分（5 issues）

### I1 — regime label 存储 + point-in-time 标注管线（新设施）
- 新增 regime label 存储（D7=A 独立表）：`regime_label(ts, symbol, label, label_version, source)`，point-in-time 标注。
- 新增标注管线：按 ts 构造 MarketSnapshot（ohlcv 窗口截至 ts + fg/news 该 ts 快照）→ RegimeEngineV2.assess → dominant_regime 落表；**`label(ts) = f(data[:ts])`，禁止 `data[:end]`（HR-3）**。
- 历史数据可得性收缩规则：无标注的 ts 不进任何 regime 切片（all 仍全量）。
- **验收:** 标注管线 point-in-time 断言（label 不使用未来数据）；表结构可版本化（label_version）。

### I2 — measure 层切片（factor ts 过滤 + signal 传 regime）
- `factor_ic_series_with_returns`：增加 regime 过滤（`effective_regime != "all"` 时只对 `label(ts) == effective_regime` 的 ts 计算截面 IC）；`"all"` 不过滤（HR-1，零行为变化）。
- `_measure` signal 路径：`evaluated_in_window(..., regime=effective_regime)`（非 all 时）；all 不传（保持现状）。
- **验收:** all 假设 IC 序列零 diff（parity）；regime 假设只含匹配 ts。

### I3 — validation_runner 接线 + guardrail 更新
- `run_validation` / `_measure` 增加 regime 参数（来自 `hypothesis.effective_regime`）。
- `can_auto_validate` 移除 regime skip（regime 特定假设进入自动验证）；terminal 不重验保持。
- factor 路径需要 regime label 访问（I1 存储注入 factor_store 或独立 provider）；signal 路径经 `evaluated_in_window` 过滤。
- **验收:** H03/H04/H05 进入快照候选；`snapshot_plan` 分类更新（regime 不再 guardrail_skipped）。

### I4 — 证据契约升级（measured_regime）
- `ValidationEvidence` 增加 `measured_regime: str`（该次验证实际切片的 regime，等于 effective_regime 的切片值；all → "all"）。
- `record_validation_evidence`：ledger 行顶层 regime 改传 measured_regime（HR-2）。
- Alpha Memory：death ledger 保留按 declared regime 分组，新增按 measured_regime 分组。
- **验收:** 声明 trending + 实测 sample_n=83 → `insufficient_evidence`（backlog，不 kill、无 terminal verdict）；evidence payload 含 measured_regime。

### I5 — 测试矩阵 + 退出门 + 文档
- parity：all 假设零 diff（HR-1）；regime 假设端到端（label 过滤 → IC → gate → evidence → lifecycle）。
- point-in-time 断言（HR-3）：label 只用截至 ts 数据；`detect_training_regime` 不进入生产路径。
- 样本不足断言（HR-2）：declared ≠ 实测、sample_n < 200 → backlog 无 terminal。
- B3 退出门 + EP1 生产接线门；Implementation Log + ADR-0509 标记 Implemented。

## 边界断言（R1..R7）

- **R1** all = baseline：`effective_regime == "all"` 不过滤 ts，IC 序列与现状零 diff（HR-1）。
- **R2** regime 切片：`effective_regime == "trending"` 只含 `label(ts) == "trending"` 的 ts。
- **R3** point-in-time：`label(ts) = f(data[:ts])`；`detect_training_regime` 禁止进入生产验证链（HR-3）。
- **R4** declared ≠ measured：evidence 同时携带两者；样本不足 → `insufficient_evidence` → backlog、不 kill、无 terminal verdict（HR-2）。
- **R5** 无该 regime ts → `no_ic_points`（数据不足，不 kill）；不新增 reason_code（AD-7）。
- **R6** judgment_min_samples=200 保持；无 regime 特定阈值（AD-5）。
- **R7** 判定语义零改动：scorecard / governance / Gate threshold / terminal verdict 不变（Approval Record）；factor/signal 继续共享 run_validation（AD-8）。

## 验收门

- 定向测试全绿：新增 regime 切片 + parity + point-in-time + 样本不足断言；既有 round_validation_hook / cli_experiment / validation_runner / generic_ic_measurement 回归。
- B3 退出门 + EP1 生产接线门全绿。
- 变更面冻结：新增 regime label 模块 + `measure.py` / `validation_runner.py` / `memory.py` / `hypothesis_registry.py`（如涉及）/ `cli/alpha.py`（如涉及）/ 测试 / 文档。
- 零引擎判定改动：scorecard / governance / policy / lifecycle 事件类型不变。

## 明确不做
- 跨 regime 聚合（B2 KG context 维度）。
- regime 特定 judgment 阈值。
- 新 reason_code。
- signal.regime 列用于测量过滤（降级为观测 context）。
- 定时/调度连续验证。