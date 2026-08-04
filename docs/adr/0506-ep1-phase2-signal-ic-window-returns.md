# ADR Review: EP1 Phase 2 — Signal IC Serialization (D1) + window_returns Semantics

> **ADR-EP1-P2: Signal IC Serialization & window_returns Semantics（评审版）**
> **Status: Approved — v0.2**（四项待评审问题已决议）
> **Architecture Freeze: A2 v0.1 · EP1 v0.2（Phase 2 扩展）**
> **Date: 2026-08-04**
> **Related:** `docs/audit/migration-impact-ep1-production-wiring.md`（决策点 D1、开放问题 3）、`docs/audit/EP1_Phase1_review.md`（S1/S2）、`docs/adr/0401-generic-hypothesis-validation.md`（IC method / ValidationPolicy）、`docs/adr/0503-automated-experimentation.md`（validate_step parity）

## Context

EP1 Phase 1 已把 factor 路径接入生产（`validation_runner.py`，aca64b7）。Phase 2 处理 G1 剩余两个硬差距与一个评审项：

1. **signal 路径无 IC 序列（D1）**：`decay.information_coefficient` 对一批 signal 只输出 batch 级单点 IC（`measure_ic_series` signal 分支 `IcPoint(ts="batch", ...)`）。`scorecard.sample_n = len(ics) = 1` → `judgment_min_samples=200` 永远达不到 → signal 假设永久 `backlog`。
2. **window_returns 语义（开放问题 3）**：`evaluate_hypothesis_gate` 的 missing 检查包含 `sharpe / max_dd / calmar`（`governance.py`）；`window_returns` 为空 → 三者 None → `insufficient_evidence` → 全 backlog。Phase 1 测试用固定常量规避；生产 harness 需要真实来源或显式跳过语义。
3. **评审 S1（trace_id 唯一化）**：`run_validation` 默认 `trace_id=f"val-{hypothesis_id}"`，多轮验证不可区分。

本 ADR 冻结：D1 的 sample_n 语义、window_returns 的来源与对齐、trace_id 唯一化。只冻结架构决策，不描述代码实现。

## Current Architecture Findings

- **F1. signal 测量现状**：`decay.information_coefficient(signals)`（`decay.py`）bias 符号 × return_pct 的 Pearson，n<2 返回 None；`measure_ic_series` signal 分支（`measure.py`）输出单点 `IcPoint(ts="batch", ic=...)`。
- **F2. sample_n 语义**：`build_scorecard` `sample_n = len(ics)`（`scorecard.py`）；`evaluate_hypothesis_gate` `sample_n < judgment_min_samples(200)` → `insufficient_evidence` → `backlog`（`governance.py`，`policy.py` 默认）。
- **F3. signal 数据源**：`SignalStore.evaluated_in_window(symbol, regime, since_iso, limit)` 返回 `StoredSignal`（bias / return_pct / regime / created_at / horizon_bars）（`persistence/signal_store.py`）；regime 维度可用。
- **F4. window_returns 消费点**：仅 `build_scorecard`（sharpe / max_dd / calmar，`scorecard.py`）；IC 是主判据（`falsifiable_ic_range` + `ic_mean/ic_ir` 阈值）。
- **F5. factor 面板提供派生源**：`forward_returns` 表按 (ts, exchange, symbol, horizon) 存 forward return（`layer2_factor/store.py`）；`build_factor_report.ic_series` 已带 ts——window_returns 可与 IC 序列 ts 对齐派生。
- **F6. signal outcome 结算已知近似**：`SignalOutcomeService.evaluate_pending` 用 `ohlcv[-1].close`（latest-close 近似），`horizon_bars` 只决定取数上限（`layer7_evolution/signal_outcome.py`）。
- **F7. 评审 S1 事实**：`run_validation` 默认 trace_id 复用（`validation_runner.py`）。

## Architectural Decisions

- **AD-1（D1 冻结，选项 A）— signal 路径 per-bucket IC 序列化**：按时间桶对 signal 分组，每桶 `information_coefficient` 产出**一个 IC 点**，桶序列（时间升序）即 IC 序列。`scorecard.sample_n` = IC 序列长度（桶数），与 factor 路径**同构**（都是"IC 序列长度"语义）。
  - 桶宽默认 `1d`（按 `created_at` 日期分组），可配置（`bucket_width`）。
  - 桶内有效信号数 < 2（Pearson 下限）→ 跳过该桶（桶 IC 语义 = 无信息）。
  - v0.1 仅**单 symbol 时序 IC**（`SourceSpec.signal_spec` 定位单 symbol signal 流）；多 symbol 截面语义由 factor 路径（cross_sectional）覆盖，不在 Phase 2 引入。
- **AD-2（window_returns 派生语义，不自由输入）**：`window_returns` 从**测量同源数据**派生，与 IC 序列对齐：
  - factor 路径：面板 `forward_returns` 按 ts 的跨 symbol 均值（等权组合收益）序列，取与 IC 序列相同 ts 集合。
  - signal 路径：每桶 signal `return_pct` 均值序列，与桶 IC 序列同序对齐。
  - **派生无数据 → 该轮跳过（与 `no_ic_points` 同级的 `no_window_returns` skip），禁止静默全 backlog**。
- **AD-3 — Gate 语义零改动**：不豁免 `sharpe / max_dd / calmar` 的 missing 检查（`governance.py` 不改）；由 harness 保证 `window_returns` 存在或显式跳过（AD-2）。延续 B1–B5 冻结。
- **AD-4 — trace_id 唯一化（评审 S1）**：`run_validation` 默认 trace_id 改为轮次可区分（如 `val-<hypothesis_id>-<seq|UTC ts>`）或由调用方显式传入；EvaluationLedger 按 trace 可重放单轮验证。

## Alternatives Considered

- **D1 选项 B（sample_n = signal 条数，单点 IC）**：拒绝——单点 IC 无法表达时序退化（decay/稳定性不可算），且 sample_n 语义与 factor 路径不同构，破坏 ValidationPolicy 统一门槛（ADR-0401 AD-4）。
- **D1 不序列化，只允许 cross_sectional**：拒绝——signal 路径（方向 IC）是既有生产语义（ADR-0401 Alt-5 已拒强制统一）；序列化保留 directional 语义。
- **window_returns 由调用方自由传入**：拒绝——生产 harness 无 canonical 来源时静默全 backlog（F4）；派生语义保证与测量同源、可对齐、可审计。
- **修改 gate 豁免 window_returns 缺失**：拒绝——违反零改动冻结；缺失是数据问题不是判据问题，由 harness skip 表达。

## Consequences

**正向**
- signal 假设首次可达判决门槛（200 桶 ≈ 200 天历史），与 factor 路径统一 `sample_n` 语义。
- window_returns 与 IC 同源对齐，scorecard 的 sharpe/max_dd/calmar 有真实输入，Alpha Memory 证据链完整。
- trace_id 轮次可区分 → 多轮验证可审计、可重放。
- 引擎零改动冻结延续。

**风险与代价**
- 桶宽 / 桶内信号数阈值影响判决（默认 1d / <2 跳过，参数化留实现层）。
- 单 symbol 时序 IC 的样本积累速度受信号产生频率限制（日桶 × 200 天）。
- signal outcome 的 latest-close 近似（F6）不因本 ADR 修复（horizon 对齐为独立工作项，沿用迁移影响分析 D3 决策 B）。
- 派生 window_returns 的等权均值是简化组合收益（非真实持仓收益）；记录为 v0.1 近似，避免与执行层收益混淆。

## Migration Boundary

**Phase 2 范围内（契约冻结后实施）**
1. `measure.py`：signal 路径 per-bucket IC 序列化（`signal_ic_series(signals, bucket_width)`）+ 桶收益派生（AD-2 signal 分支）。
2. `validation_runner.py`：window_returns 派生接入（factor 分支读 forward_returns；signal 分支用桶收益）；`no_window_returns` skip；trace_id 唯一化（AD-4）。
3. 测试：signal 序列化（桶数 = sample_n、桶内 <2 跳过、空数据 skip）+ window_returns 派生对齐 + trace_id 轮次可区分；M1 定向回归。

**明确不做**
- gate / scorecard / policy / lifecycle 改动（AD-3 冻结）。
- horizon bar 对齐重构（D3 决策 B，独立工作项）。
- 多 symbol 截面 signal IC（v0.1 单 symbol）。
- B 阶段 Autonomous Researcher。

## Review Trigger

- 需要多 symbol 截面 signal IC → 修订 AD-1（评估 SourceSpec 扩展）。
- 桶宽需要按 horizon 而非日历日 → 参数化扩展（实现层默认 1d）。
- signal outcome 结算需要严格 bar 对齐 → 单独 ADR（horizon 对齐）。

## 待评审问题
## 待评审问题决议（2026-08-04，四项已确认）
1. **桶宽默认 1d：认可。** 桶宽 = 每个 IC 观测的时间窗口；与 factor 路径 `window_days` 天级语义一致。按 `horizon_bars` 换算引入对 bar 规格的隐式耦合且结算时间本身漂移（F6），拒绝；未来按 horizon 分桶走参数化扩展（Review Trigger 已列）。
2. **桶内信号数 <2 跳过：认可。** 与 factor 路径同构（`_ic_series` 对 `len(forward) < 3` 的 ts 跳过）；惩罚 0 IC 注入伪样本、稀释均值，制造假证据。跳过阈值 = 计算下限（signal=2、factor=3）。
3. **window_returns 等权均值 v0.1：接受为显式近似。** factor 路径等权跨 symbol 均值，与 IC ts 对齐（有 IC 的 ts 必有 forward≥3，均值非空）；signal 路径用同 symbol 桶收益均值（真实结算序列）。要求证据记录 `window_returns_source`（如 `equal_weight_cross_sectional_v0.1` / `signal_bucket_mean_v0.1`），不与执行层收益混淆。
4. **trace_id：契约冻结"每轮唯一 + 轮次可区分"。** 实现默认 `val-<hypothesis_id>-<UTC 微秒 ts>`（无跨进程状态、可排序）。幂等不依赖 trace_id——由 terminal guardrail + draft 已注册 skip 保证（B3 BE-6 语义延续）。

1. 桶宽默认 `1d` 是否认可（vs 按 `horizon_bars` 换算）？
2. 桶内信号数 <2 跳过（而非惩罚该桶为 0 IC）是否认可？
3. window_returns 等权均值组合收益的 v0.1 近似是否接受（记录为近似，不混入执行层收益）？
4. trace_id 唯一化格式（seq vs UTC ts）由实现层定，契约只冻结"轮次可区分"？
