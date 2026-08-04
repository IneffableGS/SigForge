# EP1 Phase 10 Issue Breakdown — Real Factor Panel Measurement Acceptance

> **Status: Approved — v0.2（评审修订已并入；**I1–I7 已完成，R0/R1/R2 PASS，2026-08-04**）**
> **Date: 2026-08-04**
> **Basis:** `docs/adr/0513-real-factor-panel-measurement-acceptance.md` v0.2 Approved（D1..D11；HR-1..HR-8；R0/R1/R2 三层 Gate）
> **Scope:** 真实 factor panel 数据准备（离线 backfill）+ R0/R1/R2 三层验收；本阶段仅定义 Issue（Plan 未创建）。

## Objective

用**真实市场数据**（whitelist symbol × 4h 历史 OHLCV）构造真实 factor panel（factor + forward_returns），经 `run_validation(ics=None)` 真实 `_measure` 链路完成 R0 → R1 → R2 三层验收，证明"真实市场数据能够经过既有 measurement → validation → evidence 链路"（HR-8：不宣称 Alpha Validity）。

## 评审修订（2026-08-04，审查批准，已并入 v0.2）

1. **I2/I3 分离契约（B-1）**：I2 输出 = 原始 OHLCV 落盘契约（明确新表 schema 或文件格式 + 只读接口）；I3 依赖该契约独立消费。消除隐含耦合。
2. **testnet/market_type 硬门（B-2）**：backfill 必须显式 `testnet=False` + 明确 `market_type`；未显式指定 → 报错拒绝，绝不静默用默认值。
3. **门槛计算口径不可绕过（B-3）**：`有效 ts = 该 ts 截面 n≥3 且 len(forward)≥3（IC 可算）`；`IC points = factor_ic_series_with_returns 对验收因子产出的 IcPoint 数`；**R0 与 R1 必须复用同一函数/同一条件**。
4. **R0/R1 边界（B-4）**：R0 = **零写入**（无 evidence/lifecycle/draft，仅 readiness 统计）；R1 = **独立执行 `run_validation(ics=None)`** 并断言真实 evidence 写入 EvaluationLedger + lifecycle 迁移发生。
5. **R2 判定口径（B-5）**：R2 只能读取**真实 measurement 产生的 ValidationEvidence** 判定（`sample_n`/`measurement_source` 来自 evidence，非 R0 预检数）；禁止退化为"有 IC 就算验收"。
6. **新增断言**：`BAR-1`（已收盘 bar）/ `R0-5`（whitelist 可获取性校验）/ `REPLAY-1`（backfill 重跑内容一致性）/ `MEASURE-5`（R1 真实 evidence 写入 + lifecycle 迁移）/ `ALIGN-1`（4h bar 时间戳语义统一）。
7. **强化**：`R0-1`（+ 可获取性）/ `R0-3`/`R0-4`（口径同源）/ `MEASURE-1/2/4`（无注入 + measured + 全链落库）/ `PARITY-1`（保护性回归，非验收依据）/ `SCOPE-2`（scheduler/realtime/新引擎诉求直接拒绝）。

## Current Code Facts（只读，2026-08-04）

- `CcxtOHLCVSource`（`layer1_data/sources/ohlcv.py:23`）：`fetch_ohlcv(symbol, timeframe, query.since, query.limit)`——Phase 8 已支持 `DataQuery.since`；**默认 `testnet=True`、`default_type="spot"`**（真实回填必须显式覆盖，B-2 硬门）。
- `DataQuery`（`layer1_data/models.py:23`）：symbol/kind/timeframe/limit/since（since: int ms | None）。
- `FactorPanelStore`（`layer2_factor/store.py`）：`upsert_factors(ts, exchange, symbol, factors, tier)` / `upsert_forward_returns(ts, exchange, symbol, returns)`——**ON CONFLICT DO UPDATE（幂等）**；`list_timestamps(limit=max(window_days,10))` / `load_panel` / `load_forward_returns`。
- `factor_values` / `forward_returns` / `factor_ic` schema：见 ADR-0513 §2.2（真实 db 仅 1 ts / 1 symbol / 9 factors / 0 IC；symbol 为 futures 格式 `SOL/USDT:USDT`）。
- `factor_ic_series_with_returns`（`measure.py:72`）：`list_timestamps` → 每 ts `load_panel` + `load_forward_returns` → `len(forward)>=3` → `cross_sectional_ic_at_ts`（`pearson` n≥3）→ IcPoint。
- `_measure` / `run_validation`（`validation_runner.py`）：`ics=None` → `_measure` 真实测量 → `measurement_source="measured"`（系统派生）；`ics` 非 None → injected。
- factor 生产写入：`layer2_factor/engine.py`（实时快照，单 ts）+ `mining/ingest.py`（GP 写回）；**无历史回填能力**。
- CLI：`cli/factor.py`（compute/daily/ic/report/...，**无 backfill**）；`cli/alpha.py`（`sf alpha validate` / `experiment run --factor-db` 消费 panel）。
- 现有测试/门：panel fixture（synthetic）、B3/B4 门（injected）、ep1 exit gates（synthetic panel）；**无真实数据测试**。

## Scope / Non-Scope

**Scope（本阶段）**
- I1 可复现 whitelist + universe 版本契约（D3 / R0-1 / R0-5）。
- I2 4h OHLCV 离线 backfill（D1/D4/D6 数据获取层；BAR-1 / REPLAY-1 / B-2 硬门）。
- I3 最小 OHLCV factor + PIT forward panel 构造（D5/D6 计算层；ALIGN-1 / PIT-1/2/3）。
- I4 R0 Data Readiness Gate（D11；零写入；口径与 R1 一致；DATA-1 BLOCK）。
- I5 R1 Measurement Integrity（D7；MEASURE-1/2/4/5）。
- I6 R2 Real-Market Measurement Acceptance（D7/D8；只读真实 evidence；CLAIM-1）。
- I7 验收报告、回归、退出门、文档（PARITY-1 保护性回归 / SCOPE-1/2）。

**Non-Scope（明确不做）**
- 不修改 scorecard / governance / policy / lifecycle 判定（SCOPE-1）。
- 不引入 scheduler / realtime service / 新 Factor Engine / 生产数据平台（SCOPE-2 / D10；实施中出现此类诉求 → 直接拒绝）。
- 不降低任何已批准门槛（judgment_min_samples 等，HR-2）。
- 不把 synthetic/injected 混入 Real-Market Measurement Acceptance（D8 / HR-6；PARITY-1 仅保护性回归）。
- 不宣称 Alpha 有效 / IC 为正 / 策略盈利 / 交易价值（HR-8 / CLAIM-1）。
- 不做性能优化 / store 批量查询 / factor_window_returns 清理（HR-3）。

## Issue Dependency Graph

```
I1 whitelist+版本契约 ─→ I2 4h OHLCV backfill ─→ I3 factor+forward panel ─→ I4 R0 Readiness
                                                                                  │
                                          I7 报告/回归/文档 ←── I6 R2 Acceptance ←── I5 R1 Integrity
```

- 串行主链：I1 → I2 → I3 → I4 → I5 → I6 → I7。
- I5 依赖 R0（I4）通过；I6 依赖 R1（I5）通过；I7 依赖全部。

## Issues

### I1 — 可复现 whitelist + 数据版本/审计契约（D3 / R0-1 / R0-5）

- **Goal**：固定、可审计、可复现、版本化的 symbol whitelist + universe 版本契约（数据源、market_type、粒度、时间范围）。
- **Files / modules**：新增 `data/universe/` 或 `layer2_factor/universe.py`（版本化 JSON/常量）；文档记录。
- **Implementation boundary**：仅定义列表与元数据；不拉数据、不计算 factor。
- **Dependencies**：无（先行）。
- **DoD**
  - whitelist 固定且版本化（universe_version 记录 symbol 集 + market_type + 数据源 + 粒度）。
  - 可复现：同版本 → 同列表（确定性，无"主要 10–20 个"模糊语义）。
  - **R0-5 可获取性校验**：whitelist 经数据源可获取性预检（如 ccxt load_markets）；不可获取 symbol 在版本记录中标记/排除，**禁止静默吞掉**。
  - 白名单 symbol 格式与 market_type 明确（spot `BTC/USDT` 或 futures `BTC/USDT:USDT`，与数据源一致）。
- **Boundary assertions**
  - R0-1：whitelist 固定、版本化、可复现 + 可获取性（R0-5）。

### I2 — 4h OHLCV PIT backfill 数据获取（D1/D4/D6 / B-2 / BAR-1 / REPLAY-1）

- **Goal**：离线拉取 whitelist × 4h 历史 OHLCV（原始行情），窗口覆盖 ≥210 有效 ts + factor lookback + forward 窗口；PIT 合规（仅取"截至该时点"的已收盘 bar）。
- **Files / modules**：新增 backfill 脚本/CLI（`scripts/` 或 `cli/factor.py` 子命令）；复用 `CcxtOHLCVSource` + `DataQuery.since`；**新增原始 OHLCV 落盘契约**（新表 schema 或文件格式 + 只读接口，I3 消费）。
- **Implementation boundary**：仅数据获取与落盘（原始 OHLCV）；不计算 factor/forward（I3）。
- **Dependencies**：I1（whitelist）。
- **DoD**
  - **B-2 硬门**：`testnet=False` + 明确 `market_type` 必须显式指定；未显式 → 报错拒绝（禁止静默默认）。
  - 离线（网络仅拉取时）、可复现（同 since/limit/whitelist/market_type → 同窗口）、幂等（重复拉取不重复落盘）。
  - **BAR-1 已收盘 bar**：只用已收盘 bar（排除窗口尾部未完成 bar），防止"最后 bar"混入不完整/未来数据。
  - 4h 粒度（D4）；窗口 = 最早 ts - lookback - forward_horizon → 最新已收盘 ts。
  - **原始 OHLCV 落盘契约**：明确存储（新增表/文件）+ 只读接口；缺失 ts 如实跳过，**不插值/不回填**（PIT-3）。
  - **REPLAY-1 重跑一致性**：同版本重跑 → 相同原始 OHLCV 内容（无重复、无覆盖漂移）。
- **Boundary assertions**
  - B-2（testnet/market_type 硬门）、BAR-1（已收盘）、REPLAY-1（重跑一致）、PIT-1（bar 窗口边界）、PIT-3（禁未来补齐）。
  - R0-3（数据前提）：≥210 有效 4h timestamp 可得。

### I3 — 最小 OHLCV factor + forward PIT panel 构造（D5/D6 / ALIGN-1 / PIT-1/2/3）

- **Goal**：用原始 OHLCV（I2 契约）计算 1–3 个可复现 factor（纯 OHLCV）+ PIT 合规 forward（`(ts, ts+4h]`），写入 `FactorPanelStore`（幂等 upsert）。
- **Files / modules**：新增 `layer2_factor/backfill.py`（或 `scripts/`）；复用 `FactorPanelStore.upsert_factors/upsert_forward_returns`；消费 I2 原始 OHLCV 只读接口。
- **Implementation boundary**：纯计算 + 落库；不引入新 Factor Engine（SCOPE-2）。
- **Dependencies**：I2（原始 OHLCV 契约）。
- **DoD**
  - **ALIGN-1 时间戳语义统一**：4h bar 时间戳语义明确（ts = bar 起始时刻；forward 用 `(ts, ts+4h]` 收盘价对齐）；factor/forward 时间轴一致。
  - factor(ts) 只用 `<= ts` 的 bar（PIT-1）；forward(ts) 只用 `(ts, ts+4h]` 的 bar（PIT-2）。
  - 每 ts：同 symbol 集 factor 值 + forward（4h）；写入幂等（重复构造零重复行；REPLAY-1 覆盖 panel 层）。
  - 至少覆盖 R0 数据量（≥10 symbols × ≥210 有效 ts）。
- **Boundary assertions**
  - ALIGN-1、PIT-1、PIT-2、PIT-3、REPLAY-1（panel 层一致）。
  - R0-2（≥10 symbols）、R0-3（≥210 有效 4h ts）计算前提。

### I4 — R0 Data Readiness Gate（D11 / DATA-1 / B-3 / B-4 零写入）

- **Goal**：独立 readiness gate——**零写入**检查 panel 数据覆盖（≥10 symbols、≥210 有效 4h ts、≥200 有效 IC points）、PIT 合规（数据溯源可审计）；未过 → **BLOCK**。
- **Files / modules**：新增 gate 脚本（`scripts/` 或 `cli/alpha.py` 子命令）；复用 `FactorPanelStore` + `factor_ic_series_with_returns` 只读预检。
- **Implementation boundary**：**R0 = 零写入**（不产生 evidence / lifecycle / draft；仅 readiness 统计与报告）；R1 才是正式测量落库。
- **Dependencies**：I3（panel 就绪）。
- **DoD**
  - 输出检查报告：symbols / 有效 ts / 潜在 IC points / PIT 溯源（含 whitelist 可获取性、market_type、已收盘 bar 数）。
  - **口径不可绕过（B-3）**：`有效 ts` 与 `IC points` 使用与 R1 **完全一致**的计算（同函数 `factor_ic_series_with_returns`、同条件 `len(forward)>=3` + `pearson n≥3`）；禁止 R0 宽松口径。
  - 任一门槛未过 → 非零退出码 + 明确 BLOCK 原因（DATA-1）。
  - 不降低门槛（HR-2）。
- **Boundary assertions**
  - R0-1..R0-5（含可获取性）；PIT-1..PIT-3；DATA-1；**R0 零写入（无 evidence/lifecycle 新增）**。

### I5 — R1 Measurement Integrity（D7 / MEASURE-1/2/4/5 / B-4）

- **Goal**：**独立执行** `run_validation(ics=None)` 对真实 factor 假设走真实 `_measure` 全链（`factor_ic_series_with_returns` → scorecard → governance → evidence → lifecycle）；PIT 一致性（panel 数据属性 → evidence 可追溯）。
- **Files / modules**：`validation_runner.py`（不改判定，仅调用）+ 验收脚本；复用 `sf alpha validate`（factor 源）。
- **Implementation boundary**：只走既有生产入口；不改 scorecard/governance/policy/lifecycle（SCOPE-1）；**不依赖 R0 预检结果（独立执行）**。
- **Dependencies**：I4（R0 通过，仅作为前置门槛）。
- **DoD**
  - `run_validation(ics=None)` 真实测量执行（**无注入**，MEASURE-1）；IC 序列来自真实 panel。
  - `measurement_source == "measured"`（MEASURE-2）。
  - 全链（`_measure` → scorecard → governance → evidence → lifecycle）成功（MEASURE-4）。
  - **MEASURE-5 落库断言**：EvaluationLedger 出现该假设的真实 evidence 行；lifecycle 状态实际迁移（backlog → validating → passed/killed/backlog）。
  - PIT 一致性：IC/returns 与 panel 的 PIT 属性一致（无未来数据混入；ALIGN-1）。
- **Boundary assertions**
  - MEASURE-1 / MEASURE-2 / MEASURE-3（无 injected）/ MEASURE-4 / MEASURE-5；PIT-1..3 + ALIGN-1 一致性。

### I6 — R2 Real-Market Measurement Acceptance（D7/D8 / B-5 / CLAIM-1）

- **Goal**：验收判定——**只读取真实 measurement 产生的 ValidationEvidence**（`measurement_source=measured`、`sample_n >= 200`、全程无 injected、evidence 可追溯），Memory + Allocation 基于真实 evidence 成立；报告严格标注 **Acceptance ≠ Alpha Validity**（HR-8）。
- **Files / modules**：验收脚本/报告（`docs/audit/`）；复用 `build_memory_view` / `build_strategy_candidates` / `bandit_eligible_pool`。
- **Implementation boundary**：只读验收 + 报告；不改判定；**不引用 R0 预检数据作为判定依据**。
- **Dependencies**：I5（R1 通过）。
- **DoD**
  - **B-5 判定口径**：`sample_n` 与 `measurement_source` 来自该假设的 `ValidationEvidence`（非 R0 预检数）；sample_n ≥ 200 为真实测量结果。
  - 全程无 injected（MEASURE-3 / D8）；evidence 可追溯（trace → 真实 panel）。
  - Memory（证据链）+ Allocation（candidates/pool）基于真实 evidence 成立。
  - 报告双结果：`real_market_measurement`（PASS/FAIL/BLOCK）+ `b_fix_acceptance`（维持 PASS，不混同）。
  - 报告含 HR-8 声明（不宣称 Alpha 有效）。
- **Boundary assertions**
  - MEASURE-2 / MEASURE-3；B-5（判定只读真实 evidence）；CLAIM-1。

### I7 — 验收报告、回归、退出门、文档（PARITY-1 / SCOPE-1/2）

- **Goal**：落盘验收报告；回归既有测试与 exit gates（**PARITY-1 = 保护性回归**，确保既有 injected/synthetic 路径零行为变化；**不参与真实市场验收判定**）；文档（ADR-0513 标记 Implemented + Log）；合入。
- **Files / modules**：`docs/audit/` + Implementation Log + 测试。
- **Implementation boundary**：仅文档与回归；不引入新判定。
- **Dependencies**：I6。
- **DoD**
  - 既有 injected/synthetic 测试语义零变化（PARITY-1；并明确其定位：保护性回归，非验收证据）。
  - scorecard/governance/policy/lifecycle 未触碰（SCOPE-1）；无 scheduler/realtime/新引擎（SCOPE-2）。
  - 验收报告 + 双结果 + HR-8 声明。
- **Boundary assertions**
  - PARITY-1（定位：保护性回归）/ SCOPE-1 / SCOPE-2 / CLAIM-1（报告层面）。

## R0/R1/R2 Gate Matrix

| Gate | 入口条件 | 判定（口径不可绕过） | 未通过 |
|---|---|---|---|
| R0 Data Readiness | I1-I3 完成（whitelist + backfill + panel） | **零写入**统计：symbols ≥10；有效 4h ts ≥210（截面 n≥3 且 len(forward)≥3）；IC points ≥200（`factor_ic_series_with_returns` 同函数同条件）；PIT 合规（R0-1..R0-5） | **BLOCK**（DATA-1；不降门槛、不伪造、不部分验收） |
| R1 Measurement Integrity | R0 通过 | **独立执行** `run_validation(ics=None)` 真实 `_measure` 全链；evidence 写入 + lifecycle 迁移（MEASURE-5）；`measurement_source=measured`；无 injected（MEASURE-1/2/3/4） | FAIL（记录原因） |
| R2 Acceptance | R1 通过 | **只读真实 ValidationEvidence**：measured；sample_n≥200（evidence.sample_n，非 R0 预检）；无 injected；evidence 可追溯；Memory/Allocation 成立（B-5 / CLAIM-1） | FAIL（记录原因） |

## Data / PIT Failure Matrix

| 失败模式 | 检测点 | 处置 |
|---|---|---|
| symbols < 10 | R0 | BLOCK（DATA-1） |
| 有效 4h ts < 210（截面 n<3 或 forward 不足） | R0（B-3 口径） | BLOCK |
| 潜在 IC points < 200 | R0（B-3 口径） | BLOCK |
| whitelist symbol 数据源不可获取 | I1（R0-5） | 标记/排除，禁止静默 |
| 用默认 testnet/spot 回填 | I2（B-2 硬门） | 报错拒绝 |
| 拉取含未收盘 bar（未来/不完整） | I2（BAR-1） | 排除尾部未完成 bar |
| factor(ts) 用了 > ts 的 bar | I3（PIT-1）/ I5 一致性 | 构造失败 / FAIL |
| forward 用了 ≤ ts 或 > ts+4h 的 bar | I3（PIT-2 / ALIGN-1）/ I5 一致性 | 构造失败 / FAIL |
| 未来数据补齐缺失历史 | I2/I3（PIT-3） | 拒绝补齐 |
| backfill 重跑内容漂移/重复 | I2/I3（REPLAY-1） | 重跑一致性断言失败 |
| R0 通过但 R1 未真实测量 | I5（B-4：独立执行 + MEASURE-5 落库） | FAIL |
| R1 通过但 R2 用 R0 预检数判定 | I6（B-5：只读 evidence） | FAIL |
| injected 混入验收 | R2（MEASURE-3 / D8） | FAIL |
| 阈值被降 | 全程（HR-2） | 拒绝（验收代码不改阈值） |
| 真实测量被表述为 Alpha 有效 | I6/I7（CLAIM-1 / HR-8） | 报告声明强制 |

## Test Strategy

- **I2/I3**：backfill/factor 构造单元测试（mock ccxt 拉取 + 断言 BAR-1 / PIT 窗口 / ALIGN-1 / 幂等 / REPLAY-1 / 缺失 ts 跳过）。
- **I4**：R0 gate 测试（数据不足 → BLOCK；满足 → PASS；**零写入断言**：无 evidence/lifecycle 新增）。
- **I5/I6**：真实 panel（I2/I3 产物）上 `run_validation(ics=None)` 全链测试（MEASURE-5 落库、measured、sample_n、无 injected、evidence 追溯、Memory/Allocation）；不依赖真实网络（backfill 产物本地复用）。
- **I7**：既有回归（PARITY-1：injected/synthetic 零变化）+ B3/B4/EP1/B1 门复跑。
- **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件；backfill 网络仅 I2 执行时）。

## Change-surface Freeze

- 允许：`layer2_factor/backfill.py`（或等价新模块）/ 原始 OHLCV 落盘存储（新表/文件，I2 契约）/ `scripts/` backfill 与 gate 脚本 / whitelist + universe 版本文件 / 验收脚本与报告 / 新测试 / 文档。
- 允许最小接线：`cli/factor.py` 或 `cli/alpha.py` 新增 backfill/readiness 子命令（D10：offline/reproducible/idempotent/PIT/仅研究数据准备）。
- **禁止**：`scorecard.py` / `governance.py` / `policy.py` / `lifecycle.py` 判定改动（SCOPE-1）；`measure.py` / `validation_runner.py` 测量/判定改动（真实数据验收证明现有语义，不改）；scheduler/realtime/新 Factor Engine（SCOPE-2；出现此类诉求 → 直接拒绝）。

## Risks

| 风险 | 等级 | 缓解 |
|---|---|---|
| ccxt 默认 testnet/spot 与真实数据预期不符 | 高 | B-2 硬门：testnet=False + market_type 显式，未指定报错 |
| 回填窗口不足（4h × 210 ts + lookback + forward 越界） | 高 | I2 窗口规划（since = 最早 ts - lookback - 4h）；R0 检查 |
| PIT 违规（factor/forward 越界 / 未收盘 bar） | 高 | I3 构造断言（PIT-1/2/ALIGN-1）+ BAR-1 + I5 一致性验证 |
| whitelist 与交易所可获取 symbol 不一致 | 中 | R0-5 预检；版本记录标记/排除 |
| 真实数据 verdict 不佳（factor 无 alpha） | 中 | HR-8：验收证明测量正确，非 Alpha 有效；verdict 如实记录 |
| R0 通过被误当真实测量 | 高 | B-4：R0 零写入；R1 独立执行 + MEASURE-5 落库断言 |
| R1 通过被简化成"有 IC 即过" | 高 | B-5：R2 只读真实 evidence.sample_n |
| backfill 范围膨胀（实时/调度/引擎） | 高 | SCOPE-2 / D10 硬限定；诉求直接拒绝 |
| 网络不可用（拉取阶段） | 中 | backfill 一次性；产物本地复用；测试不依赖网络 |

## Explicitly Deferred Items

- factor_lab 引擎实时累积作为长期数据源（D1 否决项，后续评估）。
- 真实 signal 测量验收（Phase 8 signal 路径，数据条件同此框架）。
- 性能优化 / store 批量查询 / factor_window_returns 清理（HR-3）。
- scheduler / realtime service / 生产数据平台 / 新 Factor Engine（SCOPE-2 / D10）。