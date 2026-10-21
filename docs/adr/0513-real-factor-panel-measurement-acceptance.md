# ADR-0513: Real Factor Panel Measurement Acceptance（真实 factor panel 测量验收）

> **Status: Approved — v0.2**
> **Architecture Freeze: A2 v0.1 · EP1 v0.2**
> **Date: 2026-08-04**
> **Related:** `docs/audit/a2-first-execution-acceptance.md`（B 修复验收 PASS / real_market_measurement NOT CLAIMED）· `docs/adr/0511-injected-measurement-evidence.md`（injected 边界）· `docs/adr/0512-cycle2-provenance-contract.md` · `docs/adr/0509-regime-sliced-validation.md`

## §0 Status / Context

A2 首次执行验收已达成 Research / Memory / Allocation 真实闭环（injected evidence），但 **Real-Market Measurement Acceptance 未声明**——验证测量链路（真实 factor panel → `run_validation` 真实 `_measure`）尚未用真实数据证明。

本 ADR 目标：**定义并验证真实市场测量链路**：真实 factor panel 数据 → `run_validation` → `_measure` → `factor_ic_series_with_returns` → IC/returns → scorecard → governance → evidence → lifecycle → Memory → Allocation。**不是升级验证引擎**，而是证明现有语义在真实数据下成立。

## §1 Problem Definition

当前 `real_market_measurement` 处于 NOT CLAIMED：真实 `data/factor_panel.db` 数据不足（见 §2），无法产出真实 IC points，无法走真实 `_measure` 路径完成 measured acceptance。本 ADR 冻结：数据充分性标准、数据来源、PIT 防护、三层 acceptance Gate（R0/R1/R2）、injected 边界、数据不足时的处理。

## §2 Current Code Facts（只读审计，12 问）

### 2.1 factor panel 数据来源
- **生产写入方**：`layer2_factor/engine.py`（factor_lab 引擎：实时快照驱动，每 ts 从行情/orderbook/derivatives 计算 factor + `compute_forward_returns` 写 panel，`upsert_factors` / `upsert_forward_returns`）；`layer2_factor/daily.py`；`layer2_factor/mining/ingest.py`（GP 挖掘因子写回，基于已有 panel）。
- **性质**：实时累积（快照序列），**无历史回填能力**。
- **scripts 写入**：`bench_measure_ic_series.py` / `ep1_capture_baseline.py` / `ep1_production_wiring_exit_gate.py` 全部为 **synthetic** 数据。

### 2.2 真实 factor_panel.db 统计（实测）
- `factor_values`：1 ts（2026-07-12T15:00）、1 symbol（SOL/USDT:USDT）、9 factor_id、9 行，tier=fast。
- `forward_returns`：1 ts、1 symbol、2 horizon（4h/1d）、2 行。
- `factor_ic`：0 行。

### 2.3 数据不足原因
- 单 ts 单 symbol：`cross_sectional_ic_at_ts` 需同 ts 多 symbol 且 `pearson` **n≥3** 才产出 IC；`len(forward) >= 3`（同 ts ≥3 symbol）才计算。真实数据 → 0 IC points。
- `judgment_min_samples = 200`（`ValidationPolicy`）→ 需 ≥200 个 IC points（≥200 ts，每 ts 1 点）才可能通过判决门槛。

### 2.4 factor_ic_series_with_returns 生产调用路径
- `run_validation`（`ics=None`）→ `_measure` → `factor_ic_series_with_returns`（`measure.py:72`）：`list_timestamps(limit=max(window_days,10))` → 每 ts `load_panel` + `load_forward_returns` → `len(forward)>=3` → `cross_sectional_ic_at_ts` → IcPoint。
- 生产入口：`sf alpha validate`（factor 源）；轮起始自动验证（`experiment run` + `validate_hook` + `make_validate_hook`）。

### 2.5 run_validation 真实 factor measurement 完整路径
`can_auto_validate`（guardrail）→ `_measure`（`ics is None` 分支，真实测量）→ `factor_ic_series_with_returns` → IC 序列 + window_returns（`equal_weight_cross_sectional_v0.1`）→ `build_scorecard`（sample_n=len(ics)）→ `evaluate_hypothesis_gate` → `ValidationEvidence.from_validation` → `record_validation_evidence`（`measurement_source="measured"`）→ lifecycle 迁移（validating → passed/killed/backlog）。

### 2.6 measurement_source 如何成为 "measured"
- ADR-0511 系统派生：`"injected" if ics is not None else "measured"`（`run_validation` 内 `injected = ics is not None`）。真实测量（不传 ics）→ `measured`。

### 2.7 sample_n / horizon / window / minimum sample 约束
- `window_days` 默认 210（SourceSpec）→ `list_timestamps(limit=210)`。
- 每 ts `len(forward) >= 3`（计算下限）；`pearson` n≥3；`computation_min_samples=3`（policy）。
- `judgment_min_samples=200`（判决门槛；`sample_n=len(ics)`，`<200` → `insufficient_evidence`/backlog，不 kill）。
- horizon 默认 4h（SourceSpec.for_factor）。

### 2.8 PIT / look-ahead 风险
- 当前实时引擎写入：每 ts 的 factor + `compute_forward_returns`（窗口内 `last vs steps-before`）——**实时运行时是"ts 时刻已实现收益"**，回测视角 PIT 合规。
- **无历史回填能力** → 当前无回填引入的 look-ahead；但**无 PIT 校验机制**（数据写入不验证）。
- 本 ADR 回填（D6）强制 PIT：forward 只用 `(ts, ts+horizon]`；factor(ts) 只用 ts 前已知；禁止未来数据回填。

### 2.9 当前真实数据能否产生足够 IC points
- **不能**：1 ts / 1 symbol → 0 IC points（`len(forward)>=3` 与 `pearson n>=3` 均不满足）。

### 2.10 测试数据分类
- **synthetic / fixture**：绝大多数（panel fixture、`bench_measure_ic_series`、`ep1_capture_baseline`、round_validation_hook 等）。
- **injected**：B3/B4 退出门、parity 测试、A2 首次验收（ADR-0511 注入通道）。
- **真实数据**：**无**（真实 db 数据不足，无真实测量测试）。

### 2.11 真实 panel 生成 / 导入 / 回放 / CLI 能力
- **无回填脚本、无回放 CLI**。
- 现有复用候选：`CcxtOHLCVSource`（Phase 8 已支持 `since` 历史拉取）；`FactorPanelStore`（upsert 接口）；无 factor 历史计算管线。
- factor_lab 引擎无直接 CLI 驱动（由 application 层调用）。

### 2.12 完成 acceptance 最小需补（D 决策后）
- 真实多 symbol × 多 ts factor panel：离线回填（CcxtOHLCVSource.since + 最小 OHLCV factor + PIT 合规 forward）。
- 数据充分性达到 R0 门槛；`run_validation(ics=None)` 真实测量 → measured evidence → 全链验证（R1/R2）。

## §3 Real-Market Measurement Acceptance Definition（三层 Gate）

本 ADR 的验收按 **R0 → R1 → R2 三层 Gate** 执行，每层独立判定、顺序通过。

### R0 — Data Readiness Gate（D11）
- 真实数据覆盖满足最低门槛（D2）：≥10 symbols、≥210 个有效 timestamp、≥200 个有效 IC points。
- PIT 合规（D6）：forward 严格 `(ts, ts+horizon]`；factor(ts) 只用 ts 前已知；无未来数据回填。
- symbol whitelist 固定、可审计、可复现，按数据源能力确定并记录版本（D3）。
- **未过 R0 → BLOCK**（HR-7 / D9：不实施验收，先补数据；不降低门槛、不伪造）。

### R1 — Measurement Integrity Gate（D7）
- `run_validation(ics=None)` → `_measure` → `factor_ic_series_with_returns` → IC/returns → scorecard → governance → evidence → lifecycle **全链真实执行**（真实数据、真实测量、无注入）。

### R2 — Real-Market Measurement Acceptance（D7）
- `measurement_source == "measured"`（HR-5）；
- `sample_n >= 200`（有效 IC points ≥ judgment_min_samples）；
- **无任何 injected**（D8 / HR-6：injected 结果不得作为成功证据）；
- evidence 可追溯（IC / sample_n / reason / verdict / evidence / Memory 状态一致）；
- 完整链路成功（R1 的判定语义成立，verdict 由数据决定，如实记录）。

**注意（HR-8）**：通过 R2 只证明"真实市场数据能够经过既有 measurement → validation → evidence 链路"；**不得据此宣称 factor 有效、IC 为正、策略盈利、Alpha 成立或具有交易价值**。

## §4 Hard Rules

- **HR-1 真实测量优先**：验收必须走 `run_validation` 真实 `_measure`；**禁止用 `ics=` 注入冒充 Real-Market Measurement Acceptance**。
- **HR-2 数据不足不得伪造**：禁止复制/填充/伪造 timestamp/symbol/factor/IC；禁止未来数据补历史样本；**禁止降低 judgment_min_samples 等 threshold 仅为了通过验收**。
- **HR-3 Acceptance ≠ Performance**：不纳入 store 批量查询优化、性能、`factor_window_returns` 清理等。
- **HR-4 判定语义零改动**：不修改 scorecard / governance / policy / Gate threshold / lifecycle verdict semantics；真实数据验收证明现有语义成立。
- **HR-5 Evidence 必须真实**：`measurement_source=measured`；IC/sample_n/reason/verdict/evidence/Memory 可追溯。
- **HR-6 injected 与 measured 严格分离**：injected 保持用于 deterministic tests / exit gates；**不作为 Real-Market Measurement Acceptance 的成功证据**。
- **HR-7 数据不足 → 不强行实施**：区分 `Real-Market Measurement Acceptance = NOT READY` 与 `数据补足前置工作 = READY TO PLAN`；数据不足 = **BLOCK**（D9），不部分验收。
- **HR-8 Acceptance ≠ Alpha Validity**：通过本 ADR 只证明真实市场数据能够经过既有 measurement → validation → evidence 链路；**不得据此宣称 factor 有效、IC 为正、策略盈利、Alpha 成立或具有交易价值**。

## §5 Candidate Designs（数据来源，D1 已定）

- **C-A（Approved，D1=A）**：复用 `CcxtOHLCVSource`（since 已支持）做**离线历史回填**——拉 whitelist symbol × 4h 历史 → 最小 OHLCV factor 计算 → `FactorPanelStore.upsert_factors` + PIT 合规 `upsert_forward_returns`（`(ts, ts+horizon]` 收益）。
- C-B factor_lab 引擎实时累积：拒绝（慢、依赖实时环境、非确定性）。
- C-C 复用 `mining/ingest`：拒绝（依赖既有 panel，不产生新历史）。

## §6 Decision Record（D1–D11，全部 Approved）

- **D1 真实数据来源**：**A=复用 `CcxtOHLCVSource.since` 离线历史回填（Approved）**。
- **D2 最低数据充分性门槛**：**A=≥10 symbols、≥210 个有效 timestamp、≥200 个有效 IC points（Approved；最低门槛，非固定数据集，实际数据可超）**。
- **D3 symbol 宇宙**：**C=固定可审计可复现 symbol whitelist（Approved）**——不使用模糊"主要 10–20 个"；universe 按现有数据源能力确定并记录版本。
- **D4 timestamp 粒度**：**B=4h 粒度（Approved）**——与当前 `horizon=4h` 的 forward-return 语义一致；不引入 1d factor / 4h return 的额外时间语义转换。
- **D5 factor 集**：**A=1–3 个可复现 OHLCV factor（Approved）**——目标是验证真实 measurement pipeline，不是证明 Alpha 有效。
- **D6 PIT 防护**：**A=PIT 硬约束（Approved）**——forward 严格 `(ts, ts+horizon]`；禁止未来信息生成 factor(ts)；禁止未来数据回填历史 label/factor。
- **D7 measured acceptance 判定**：**A=拆三 Gate：R0 Data Readiness / R1 Measurement Integrity / R2 Real-Market Measurement Acceptance（Approved）**。
- **D8 injected 边界**：**A=严格分离（Approved）**——任何 injected 结果不得作为 Real-Market Measurement Acceptance 成功证据。
- **D9 数据不足**：**A=BLOCK（Approved，HR-7）**——不得降低门槛、伪造/复制数据、未来数据补齐、或 partial acceptance。
- **D10 新增能力**：**A=最小离线 backfill CLI/脚本（Approved）**——严格限定：offline、reproducible、idempotent、PIT compliant、仅用于研究/验收数据准备；**不得扩张为实时数据服务、调度器、生产数据平台或新的 Factor Engine**。
- **D11 数据 readiness gate**：**A=独立 Data Readiness Gate（Approved）**——在 Real-Market Measurement Acceptance 前执行（R0）。

## §7 Acceptance / Exit Criteria

1. **R0**：真实数据满足 D2 门槛（≥10 symbols、≥210 ts、≥200 IC points）+ PIT 合规（D6）+ whitelist 版本化（D3）；未满足 → BLOCK（D9）。
2. **R1**：`run_validation(ics=None)` 对真实 factor 假设走真实 `_measure` 全链（scorecard/gate/evidence/lifecycle），无注入。
3. **R2**：`measurement_source == "measured"`、sample_n ≥ 200、无 injected、evidence 可追溯、完整链路成功；Memory + Allocation（candidates/pool）基于真实 evidence 成立。
4. 验收报告双结果：`real_market_measurement`（PASS / FAIL / BLOCK）+ `b_fix_acceptance`（维持 PASS，不混同）。
5. 报告明确标注：**通过验收 ≠ Alpha Validity（HR-8）**。

## §8 Non-Goals

- 不升级验证引擎、不改判定语义（HR-4）。
- 不做 store/性能优化（HR-3）。
- 不把 injected 当真实测量证据（HR-6）。
- 不降低阈值（HR-2）。
- 不伪造/填充数据（HR-2）。
- 不引入新验证入口。
- **不宣称 Alpha 有效 / IC 为正 / 策略盈利 / 交易价值（HR-8）**。
- backfill 不扩张为实时数据服务 / 调度器 / 生产数据平台 / 新 Factor Engine（D10）。

## §9 Risks

| 风险 | 等级 | 缓解 |
|---|---|---|
| 回填引入 look-ahead | 高 | D6 PIT 强制（forward 只用 `(ts, ts+horizon]`；factor 只用 ts 前已知）+ R0 校验 |
| 数据仍不足（symbol/ts/IC） | 高 | HR-7 BLOCK + R0 readiness gate；数据补足是前置，不强行验收（D9） |
| 真实数据 verdict 不通过（factor 无 alpha） | 中 | acceptance 证明"测量正确"而非"factor 赚钱"（HR-8）；verdict 由数据决定，如实记录 |
| 新 backfill CLI/脚本范围膨胀 | 高 | D10 硬限定（offline/reproducible/idempotent/PIT/仅研究数据准备），不做实时/调度/生产平台 |
| 4h 粒度数据量/历史长度不足 | 中 | D2 门槛按 4h 有效 ts 计算；whitelist 按数据源能力确定（D3） |
| symbol whitelist 不可复现 | 中 | D3 固定白名单 + universe 版本记录 |

## §10 Implementation Boundary

**范围内（数据补足前置，READY TO PLAN；待 Issue Breakdown / Plan）**
1. 离线 backfill 脚本/CLI（D1/D10）：CcxtOHLCVSource.since 拉 whitelist symbol × 4h 历史 → 最小 OHLCV factor → PIT 合规 forward → `FactorPanelStore` upsert；offline / reproducible / idempotent / PIT compliant / 仅研究验收数据准备。
2. symbol whitelist 定义 + universe 版本记录（D3）。
3. R0 Data Readiness Gate（D11）：数据覆盖 + PIT + IC points 检查。
4. R1/R2 验收脚本 + 报告（真实测量，双结果 + HR-8 标注）。

**范围外**
- 验证引擎改动、阈值改动、injected 混合、性能优化、factor_window_returns 清理。
- backfill 扩张为实时服务 / 调度器 / 生产数据平台 / 新 Factor Engine（D10）。

## §11 Follow-up / Deferred Items

- R0/R1/R2 执行（数据补足后，经 Issue Breakdown / Implementation Plan）。
- factor_lab 引擎实时累积作为长期数据源（D1 否决项，可后续评估）。
- 未来：真实 signal 测量验收（Phase 8 signal 路径，数据条件同此框架）。
- Real-Market Measurement Acceptance 最终确认（双结果合流）。

## Amendment 2026-10-22（CHG-2026-10-005）：实时引擎 forward 收益语义

§2.8 记载的"实时运行时是 ts 时刻已实现收益"是缺陷，不是可接受的语义：IC 读取方把 factor(ts) 与同一 ts 下的 `forward_returns` 配对，旧写法让因子与**过去** h 的收益相关（同期相关），组合回测因此带有前视偏差。

- 修正后：`layer2_factor/engine.py` 在桶 ts 调用 `registry.realized_forward_returns`，只用已收盘 bar，计算 close(收盘于 ts) / close(收盘于 ts−h) − 1，写到**起点桶 ts−h**；桶 ts 自身的前瞻收益此时尚未发生，不写。
- 由此实时引擎与本 ADR D6 的回填面板（`layer2_factor/panel.py`）语义一致：`forward_returns(ts)` 一律是 `(ts, ts+h]` 的收益。
- `registry.compute_forward_returns` 保留为回看收益函数，不再被引擎调用。
- 数据：`data/factor_panel.db` 中修正前写入的 2 行（2026-07-12T15:00、SOL/USDT:USDT、4h/1d）已删除，原文件备份为 `data/factor_panel.db.bak_20261022_pre_p0a`；其他面板库（phase10 / phase13）由 `panel.py` 写入，语义本来正确，未改动。
- 测试：`tests/test_factor_engine.py`（新增 3 条）、`tests/test_truncation_invariance.py::test_live_engine_forward_return_depends_on_the_future`。
