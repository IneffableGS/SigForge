# ADR-0509: Regime-Sliced Validation（regime 切片验证）

> **Status: Approved — v0.2**
> **Architecture Freeze: A2 v0.1 · EP1 v0.2**
> **Date: 2026-08-04**
> **Related:** `docs/adr/0507-ep1-round-validation-hook.md`（AD-5 guardrail regime skip）· `docs/adr/0508-ep1-signal-source-auto-validation.md`（V1 source-type）· `docs/adr/0401-generic-hypothesis-validation.md`（ValidationPolicy / ValidationEvidence）· `docs/adr/0302-regime-convergence-before-v2.md`

## Context

自动验证闭环（EP1 Phase 5/6）已覆盖 factor + signal 源，但 **regime 特定假设被 guardrail 永久拦截**：`can_auto_validate` 对 `effective_regime != "all"` 一律 skip（`regime_slicing_not_supported_phase1`）。内置假设 H03（trending）/H04（high_volatility）/H05（event_risk）**3/5 永远无法自动验证**——"验证引擎覆盖全部研究空间"未达成。

多阶段 ADR（0507 AD-5 / 0508 遗留）已明确 regime 切片为独立阶段（ADR-B）。本 ADR 冻结：regime label 来源与 look-ahead 约束、factor/signal 切片语义、all baseline、样本门槛、证据契约升级、触碰范围。

## Approval Record（v0.1 → v0.2）

**D1–D7 全部 Approved（A 方案）。**

> **Regime Slicing v0.1 只改变验证样本集合，不改变 scorecard、governance、Gate threshold 和 terminal verdict 语义。**

### 硬规则 HR-1 — all 永远是 baseline，不是一个 regime
- `effective_regime == "all"`：**不过滤 timestamp，保持现有验证结果**（零行为变化，parity 基线不破）。
- `effective_regime == "trending"`：只使用 point-in-time `label(ts) == "trending"` 的 timestamp。
- **禁止**把 all 做成跨 regime 聚合——否则破坏已建立的 parity 基线（ADR-EP1 parity / B3-E5）。

### 硬规则 HR-2 — declared_regime ≠ measured_regime 必须正式区分
- **declared_regime** = 研究者声称的假设有效 regime（`AlphaHypothesis.effective_regime`，研究契约）。
- **measured_regime** = 系统实际切片验证的 regime（`ValidationEvidence.measured_regime`，实证记录）。
- 完整证据必须同时携带两者，例如：declared=trending / measured=trending / sample_n=237。
- 若声明 trending 但实测只有 `measured_regime=trending / sample_n=83`：`insufficient_evidence` → backlog → **不 kill、不产生 terminal verdict**。
- 目的：Alpha Memory 必须能区分"研究者声称在哪个 regime 有效"与"系统实际在哪个 regime 测过"，禁止混淆。

### 硬规则 HR-3 — Point-in-time 是硬安全边界
- 冻结：`label(ts) = f(data[:ts])`（只使用截至 ts 的数据）；**禁止** `label(ts) = f(data[:end])`。
- 即使全量标注在研究环境中预测效果更好，**`detect_training_regime`（全量 bars 标注）不得进入生产验证链**。
- 生产切片 label 只来自 point-in-time 标注管线（AD-2）。

## Current Architecture Findings

### F1. RegimeEngineV2 是同步快照评估，本身无 look-ahead，偏置在数据喂入
- `RegimeEngineV2.assess(snapshot)`（`src/sigforge/layer2_forecast/regime_engine_v2.py`）：输入 `MarketSnapshot`（ohlcv 窗口 + fear_greed_index + metadata.news_intelligence.urgency），输出 4 类软概率 + dominant_regime + confidence。特征：volatility / MA20-MA50 gap / fg 极值 / news urgency。
- **look-ahead 风险点**：`compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))` 基于传入的 ohlcv 全量计算 MA/vol——point-in-time 必须喂"截至评估 ts"的窗口；`fear_greed_index` / `news.urgency` 必须为该 ts 时点快照。`detect_training_regime(bars)` 用全量 bars（训练用途），**禁止用于生产切片（HR-3）**。

### F2. factor 路径无 regime 标注，且 factor_store 无 OHLCV
- factor panel schema（`layer2_factor/schema.py`）：`FactorRow` 仅 symbol + factors dict + composite_score；无 regime 列。
- `factor_ic_series_with_returns`（`measure.py:72`）：逐 ts `load_panel` → 截面 IC → IcPoint。切片 = 过滤 ts 集合（只对 label 匹配的 ts 计算），测量结构零改动。
- `FactorPanelStore` 接口（`layer2_factor/store.py`）：list_timestamps / load_panel / load_forward_returns / save_ic；**无 OHLCV**。per-ts regime label 需要新数据设施（point-in-time 标注 + 存储），这是本 ADR 最大工程面。

### F3. signal 路径有 regime 列，但未用于测量
- `analysis_signals.regime`（`persistence/signal_store.py` schema）：信号产生时标注；`evaluated_in_window(symbol, since_iso, regime=...)` 支持 regime 过滤。
- 当前 `_measure` signal 路径**不传 regime**（全 regime 聚合）。信号产生时标注与"测量时点标注"语义不同（产生时点 vs 验证切片时点）。

### F4. guardrail 是唯一拦截点
- `can_auto_validate`（`validation_runner.py`）：terminal 不重验 + `effective_regime != "all"` → skip。regime 拦截移除后，H03/H04/H05 进入自动验证。

### F5. 判决门槛与样本语义
- `ValidationPolicy.judgment_min_samples = 200`；`evaluate_hypothesis_gate` 默认 `min_sample_n = policy.judgment_min_samples`（`governance.py`）。
- `build_scorecard`：`sample_n = len(ics)`——切片后 IC 序列变短，稀有 regime（event_risk / high_volatility）样本大概率 < 200。
- 现有语义：`sample_n < 200` → `insufficient_evidence`（backlog，不 kill）。

### F6. 证据结构无 measured_regime
- `ValidationEvidence`（`memory.py`）：无 regime 字段；`record_validation_evidence` 的 ledger 行有顶层 `regime` 列（当前传 `hypothesis.effective_regime`，即 **declared_regime**）。
- 切片后需区分：**declared_regime**（假设契约）vs **measured_regime**（该次验证实际切片的 regime，HR-2）——all 假设的测量跨多 regime，声明/实测不再等价。

### F7. reason 词表已有 REGIME_MISMATCH
- `lifecycle.py` REASON_PRIMARY_CODES 含 `REGIME_MISMATCH`；death ledger 按 declared regime 分组（`death_ledger_by_regime`）。

## Architectural Decisions（Approved）

### AD-1 — RegimeEngineV2 是唯一 regime 定义源
- 所有 regime label 语义由 `RegimeEngineV2` 定义；测量时点的 regime label 统一经 **point-in-time 标注设施**提供（按 ts+symbol 标注并持久化），factor 与 signal 共用。
- signal 现有 `analysis_signals.regime` 列**降级为观测 context**（信号产生时标注，B2 Knowledge Graph 消费），**不用于测量过滤**——避免双 source 语义分裂。
- 工程前提：新增 regime label 存储 + 标注管线（历史 ohlcv/fg/news 的 point-in-time 回放）。**若历史数据不可得，切片范围收缩为"有标注的 ts 子集"，样本不足由 AD-5 处理。**

### AD-2 — point-in-time 冻结（look-ahead 约束，HR-3）
- `label(ts) = f(data[:ts])`：regime label 计算只用"截至该 ts"的数据（ohlcv 窗口尾 = label ts；fg/news 为该 ts 快照）；`label_ts <= 测量 ts`。
- `detect_training_regime`（全量 bars）**禁止用于生产切片**；训练/回测标注单独走 label 管线。

### AD-3 — 切片语义（factor/signal 统一）
- factor：`factor_ic_series_with_returns` 只对 `label(ts) == effective_regime` 的 ts 计算截面 IC。
- signal：`_measure` 传 `regime=effective_regime` 给 `evaluated_in_window` 过滤。
- 切片是**测量层行为**：`run_validation` / `_measure` 增加 regime 参数（来自 hypothesis.effective_regime），scorecard / gate / evidence / lifecycle 判定语义不变（AD-8 / Approval Record）。

### AD-4 — "all" 的 baseline 语义 = 不过滤（HR-1）
- `effective_regime == "all"`：全 ts 面板 IC（现状语义，零行为变化）。"all" 是显式 baseline，**不是**一个 regime；不做跨 regime 聚合。
- 跨 regime 聚合留给未来 Context 维度（B2 KG），不在本 ADR。

### AD-5 — 样本不足：judgment_min_samples=200 保持（HR-2）
- `judgment_min_samples=200` **不变**；切片后样本不足 → `insufficient_evidence`（backlog，**不 kill、不产生 terminal verdict**、不 skip、不新阈值）。
- 不引入 regime 特定 policy（防过度抽象）；样本覆盖作为报告字段（measured_regime + sample_n 已可审计）。

### AD-6 — measured_regime 进入证据契约（必要升级，HR-2）
- `ValidationEvidence` 增加 `measured_regime: str`（该次验证实际切片的 regime）；ledger 行顶层 regime 改传 `measured_regime`。
- Alpha Memory：death ledger 保留按 declared regime 分组，新增按 measured_regime 分组（死因账本可回答"在哪个 regime 实测死亡"）。

### AD-7 — 不新增 reason_code
- 样本不足 → `insufficient_evidence`（judgment 三值，非 reason code）；无该 regime 的 ts → `no_ic_points`（数据不足，已有）；declared/measured 不一致不产生新 code。`REGIME_MISMATCH` 维持现状（B4 cycle 断言用）。

### AD-8 — guardrail 更新 + factor/signal 继续共享 run_validation
- `can_auto_validate` 移除 regime skip（regime 特定假设进入自动验证）；terminal 不重验保持。
- factor / signal 继续统一进 `run_validation`（切片在 `_measure` 层，判定语义零 diff）。

## Alternatives Considered

- **Alt-1 复用 signal.regime 列作为测量 regime source**：拒绝。覆盖只有有信号的 ts；产生时点 ≠ 测量时点；factor 无此列，双 source 分裂（F3）。
- **Alt-2 "all" = 跨 regime 聚合**：拒绝（HR-1）。改变 EP1 baseline 语义，破坏既有 parity；聚合口径未定义，过度工程。
- **Alt-3 regime 特定 judgment 阈值**（如稀有 regime 用 50）：拒绝。引入第二套统计门槛，样本不足本质是证据不足（backlog），不是"降低标准放行"。
- **Alt-4 样本不足 → skip（deferred）**：拒绝。regime 假设将永远无法验证（稀有 regime 永远样本不足），与切片目的矛盾。
- **Alt-5 新增 reason_code（REGIME_INSUFFICIENT_SAMPLES）**：拒绝。样本不足已有 `insufficient_evidence` 语义；词表膨胀无信息增益。
- **Alt-6 允许 `detect_training_regime`（全量标注）进入生产**：拒绝（HR-3）。研究环境预测效果更好不构成生产 look-ahead 的理由。

## Consequences

**正向**
- 验证引擎覆盖全部研究空间：H03/H04/H05 进入自动验证；regime 特定 Alpha 可被证伪。
- 唯一 regime source + point-in-time 约束（HR-3）：无 look-ahead、无双真相；signal/factor 测量语义统一。
- measured_regime 进证据（HR-2）：死因账本获得"声明 vs 实测"双层可审计性。
- all baseline 冻结（HR-1）：parity 基线零破坏。

**成本与风险**
- **最大工程面：per-ts regime label 管线**（历史 ohlcv/fg/news point-in-time 回放 + 存储）。历史数据可得性决定切片覆盖。
- `can_auto_validate` 移除 regime skip → 存量 regime 特定假设首次被自动验证，可能出现新的 killed（预期内，regime 语义本就应被检验）。
- memory.py ValidationEvidence 字段变更 → 序列化/投影测试同步。
- signal 路径行为变化：`_measure` 传 regime 后，signal 假设的 IC 从"全 regime 聚合"变为"切片"——现有 signal 验证结果可能变化（语义修正，非回归）。

**不扩大范围**
- 不做跨 regime 聚合（B2 KG context 维度）。
- 不引入 regime 特定 policy。
- 不新增 reason_code。
- 不改 scorecard / governance 判决逻辑 / policy 阈值 / lifecycle 事件类型。

## Migration Boundary

**范围内（批准后实施）**
1. regime label 存储 + point-in-time 标注管线（factor + signal 共用；范围按历史数据可得性收缩）。
2. `measure.py`：factor ts 过滤 + signal 传 regime。
3. `validation_runner.py`：run_validation / _measure 接 regime 参数；`can_auto_validate` 移除 regime skip。
4. `memory.py`：`ValidationEvidence.measured_regime` + ledger regime 列语义 + death ledger 双分组。
5. parity 测试：all 假设零 diff（HR-1）；regime 假设端到端。
6. 文档 + 退出门（B3 / EP1 生产接线）。

**范围外（明确不做）**
- 跨 regime 聚合（B2 KG context）。
- regime 特定 judgment 阈值。
- 新 reason_code。
- scorecard / governance / policy / lifecycle 判定改动。
- 定时/调度连续验证。

## Decision Record（v0.1 → v0.2）

- **D1** regime source：**A=RegimeEngineV2 唯一 + point-in-time 标注管线（Approved）**；B / C 拒绝。
- **D2** point-in-time 约束：**A=冻结（Approved，HR-3）**；B 拒绝。
- **D3** "all" baseline：**A=不过滤（Approved，HR-1）**；B 拒绝。
- **D4** 样本不足：**A=保持 judgment_min_samples=200 + insufficient_evidence（Approved，HR-2）**；B / C 拒绝。
- **D5** measured_regime：**A=ValidationEvidence 增加 measured_regime + death ledger 双分组（Approved，HR-2）**；B 拒绝。
- **D6** 新 reason_code：**A=不新增（Approved）**；B 拒绝。
- **D7** label 存储：**A=独立 regime_label 表（ts+symbol+label+version，Approved）**；B / C 拒绝。
- **Approval Record**：Regime Slicing v0.1 只改变验证样本集合，不改变 scorecard、governance、Gate threshold 和 terminal verdict 语义；硬规则 HR-1 / HR-2 / HR-3 冻结。