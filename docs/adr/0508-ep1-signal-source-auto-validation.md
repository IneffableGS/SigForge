# ADR-0508: Signal-Source Auto-Validation（V1 Source-Type Contract Extension）

> **Status: Approved — v0.2**
> **Implemented:** docs/implementation/EP1_Phase6_Implementation_Log.md（2026-08-04，已合入）
> **Architecture Freeze: A2 v0.1 · EP1**
> **Date: 2026-08-04**
> **Related:** `docs/adr/0507-ep1-round-validation-hook.md`（AD-4 signal defer）· `docs/adr/0506-ep1-phase2-signal-ic-window-returns.md`（signal IC 序列 + window_returns 语义）· `docs/adr/0401-generic-hypothesis-validation.md`（V1 契约 / IC method / SourceSpec）

## Context

EP1 Phase 5 已把 **factor 路径**接入轮起始自动验证（validate_hook）。`signal:` 源被 `resolve_auto_validation_source` 拦在 `signal_auto_validation_deferred`（ADR-0507 AD-4）。

ADR-0507 AD-4 明确 defer 条件：**signal 自动验证 = V1 source-type 标记，独立 ADR**。本 ADR 冻结该契约升级与接线决策。

代码事实：`run_validation` / `_measure` 已完整支持 signal 路径（`SourceSpec.signal_spec` → `signal_ic_series_with_returns` → `WINDOW_RETURNS_SIGNAL`，`src/sigforge/layer7_evolution/alpha/validation_runner.py`）；缺口不在测量引擎，而在 **契约声明（source-type）+ symbol 解析 + hook/CLI 装配**。

## Current Architecture Findings

### F1. V1 契约无 source-type 结构
- `AlphaHypothesis.source` 是自由字符串（`hypothesis_registry.py`："where the alpha comes from (factor, signal, model)"），无结构化类型字段，无 schema 校验。
- Phase 5 用 `signal:` 前缀临时路由（`resolve_auto_validation_source`），该前缀是**实现约定，不是 V1 契约**；真实 factor id 若含冒号会误判，草拟管线无法校验 source-type 合法性，contract hash 不稳定。

### F2. signal 测量缺 symbol 解析
- signal 路径必须按 symbol 查询：`SignalStore.evaluated_in_window(*, symbol, since_iso, ...)`（`src/sigforge/persistence/signal_store.py:214`）。
- `run_validation` 的 `symbol` 参数来源未定义；`AlphaHypothesis` 无 symbol 字段；内置 H01..H05 全为 factor 源，signal 假设目前只能经 M4 草拟管线以 source 字符串进入。

### F3. hook / CLI 装配只接 factor
- `make_validate_hook(registry, evaluation, factor_store, *, exchange)` 无 signal_store / symbol 参数；CLI `experiment run` 只有 `--factor-db`（`cli/alpha.py`），`--signal-db` 存在于 validate 命令但未接线到 run。

### F4. signal 测量语义已冻结，无新缺口
- `SourceSpec.for_signal` 默认 `directional_pearson`（ADR-EP1 AD-3）；window_returns = `signal_bucket_mean_v0.1`（ADR-0506 AD-2）；bucket <2 valid obs skip、数据不足 → no_ic_points skip（ADR-0506 AD-3）。全部沿用，本 ADR 不重开。

## Architectural Decisions（Approved）

### AD-1 — V1 source-type 契约（最小字段）
- `AlphaHypothesis` 增加 `source_type: Literal["factor", "signal", "model"]`；`source` 保留为具体标识（factor id / signal spec 名）。
- **不引入完整 SourceSpec**：ic_method/horizon/window_days/signal_spec 仍为运行时 validation view，按解析规则构造——维持 ADR-EP1 "假设是契约载体、SourceSpec 是验证视图" 的分层。
- `signal:` 前缀废弃；迁移期解析规则同时接受前缀与显式 source_type，contract hash 按显式字段归一。
- M4 草拟管线 / B1 生成器契约同步声明 source_type（草拟时即校验，非法类型拒绝）。

### AD-2 — symbol 解析（per-hypothesis 可选 + 实验级默认）
- `AlphaHypothesis` 增加 `symbol: str = ""`（可选）。
- 非空：signal 测量用该 symbol（per-hypothesis 覆盖）；空：用 validate_hook 装配时的默认 symbol（CLI `--symbol`，默认 `BTC/USDT`）。
- 不做 source 编码（`signal:name:SYMBOL`）——解析脆弱、multi-symbol 演进不可表达、契约污染。

### AD-3 — hook / CLI 接线扩展
- `make_validate_hook` 增加 `signal_store` + `default_symbol` 参数；signal 候选经 `SourceSpec.for_signal(source)` → `run_validation(..., signal_store=..., symbol=...)`。
- CLI `experiment run` 增加 `--signal-db` + `--symbol`。

### AD-4 — source 三态解析更新
- `resolve_auto_validation_source` 改为消费 `source_type` 字段：factor → 可验证；signal → 可验证（不再 deferred）；未知/未声明类型 → `unsupported_source`（零写、不 kill、不毁轮）。
- `deferred` 计数语义保留给"数据不可得"（no_ic_points skip），不再表示"路径不支持"。

### AD-5 — 语义一致性
- signal 与 factor **统一进入同一 `run_validation`**：共享 scorecard / gate / evidence / lifecycle 全套语义，无 signal 专用判决路径。
- guardrail / skip / B6 terminal 守恒语义不变。

### AD-6 — 存量数据不强制迁移
- 存量 hypothesis 不强制改写：兼容解析规则默认映射 source_type（裸字符串按 factor 解析；`signal:` 前缀按 signal 解析）。
- 解析失败仅 `unsupported_source`（零写、不 kill、不毁轮），不阻塞轮执行。

## Alternatives Considered

- **Alt-1 完整 SourceSpec 内嵌 V1 契约**（ic_method/horizon/window_days/signal_spec 全字段进 AlphaHypothesis）：拒绝。契约膨胀，破坏 ADR-EP1 分层；且 B1 冻结的"不升级 V1 契约"边界会被撕开。
- **Alt-2 仅保留 `signal:` 前缀约定**（零契约改动）：拒绝。无 schema 校验、与真实 factor id 冲突风险、草拟管线无法前置校验、hash 不稳定。
- **Alt-3 symbol 编码进 source**：拒绝。见 AD-2 理由。
- **Alt-4 仅实验级全局 symbol**（不做 per-hypothesis 字段）：部分采纳为默认值（AD-2 实验级默认）；但阻止多 symbol 演进，长期不满足 B2 Knowledge Graph 的 context 维度。
- **Alt-5 signal 数据不足新增专用 reason code**：拒绝。沿用 no_ic_points skip（D3=A），不新增受控词表项。

## Consequences

**正向**
- 连续验证闭环覆盖 signal 源：signal 假设不再依赖人工 ics_provider，进入轮起始自动验证。
- V1 契约获得结构化 source-type：Knowledge Graph / Cycle Validation / 未来 Autonomous Researcher 共享同一研究演化契约。

**成本与风险**
- V1 契约字段变更：M4 草拟管线契约 + contract hash + 退出门 B3 三态测试同步更新。
- 存量 source 字符串迁移：兼容解析规则默认映射，不强制改写存量数据（解析失败仅 unsupported，不毁轮）。
- signal 数据可得性风险：evaluated_in_window 无 outcome_checked 数据 → no_ic_points skip（不 kill）；bucket <2 obs skip（已冻结）。

**不扩大范围**
- 不做定时/调度连续验证（ADR-0507 AD-3 defer 保持 v0.1）。
- 不做 regime 切片 guardrail 更新（ADR-B 独立阶段）。
- 不删除 validate_step / ics_provider / provider_for（零删除纪律退出条件未到）。

## Migration Boundary

**范围内（批准后实施）**
1. `source_type` + `symbol` 字段（AlphaHypothesis + M4 草拟契约 + contract hash）。
2. source 解析规则（前缀迁移兼容 + 显式字段归一）。
3. `make_validate_hook` / CLI 接线（--signal-db + --symbol）。
4. 三态解析更新 + 退出门 B3 测试同步。
5. signal 端到端 parity 测试（与 factor 路径同一 run_validation 语义）。

**范围外（明确不做）**
- 定时调度、regime 切片、legacy 删除、B2 Knowledge Graph。

## Decision Record（v0.1 → v0.2）

- **D1** source-type 契约形态：**B=最小 source_type 字段（Approved）**；A=完整 SourceSpec 内嵌 拒绝；C=仅前缀约定 拒绝。
- **D2** symbol 解析：**A=per-hypothesis 可选 + 实验级默认（Approved）**；B=source 编码 拒绝；C=仅实验级全局 拒绝。
- **D3** signal 数据不足语义：**A=沿用 no_ic_points skip（Approved）**；B=新增专用 reason code 拒绝。
- **D4** 存量 source 字符串：**A=兼容解析规则默认映射、不强制改存量（Approved）**；B=强制显式 source_type 拒绝。
