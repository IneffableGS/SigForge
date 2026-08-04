# EP1 Phase 10 Implementation Plan — Real Factor Panel Measurement Acceptance

> **Status: Completed（P0–P4 执行完毕，R0/R1/R2 PASS，2026-08-04）**
> **Freeze:** `docs/adr/0513-real-factor-panel-measurement-acceptance.md` v0.2 Approved（D1..D11；HR-1..HR-8）· `docs/implementation/EP1_Phase10_Issue_Breakdown.md` v0.2 Approved（I1..I7；R0/R1/R2；边界断言）
> **Scope:** 真实 factor panel 数据补足（离线 backfill）+ R0/R1/R2 三层验收。**本 Plan 不新增架构决策、不修改 ADR/Issue Breakdown。**

## §0 硬门冻结（直接执行，非说明）

### DATA / BACKFILL 硬门
- `testnet=False` 必须显式指定；`market_type` 必须显式指定；**任一未显式 → fail fast**（报错退出，拒绝默认值）。
- whitelist 必须先做数据源可获取性检查（R0-5）；whitelist 必须版本化（R0-1）。
- 只使用已收盘 4h bar（BAR-1）。
- backfill：offline / reproducible / idempotent；**重跑同版本必须得到一致 panel**（REPLAY-1）。
- 不得引入 scheduler / realtime service / production data platform / new Factor Engine（SCOPE-2）。

### PIT 硬门
- `factor(ts)` 只能使用 ts 及以前的信息（PIT-1）。
- `forward(ts)` 严格使用 `(ts, ts+4h]`（PIT-2）。
- 禁止未来数据补齐（PIT-3）。
- bar timestamp 统一为 **bar-start semantics**（ALIGN-1）。
- factor / forward / symbol / timestamp 必须严格对齐（ALIGN-1）。

### R0 硬门
- ≥10 symbols；≥210 valid 4h timestamps；≥200 valid IC points。
- valid timestamp 口径 = 截面 n≥3 且 forward 数量满足要求（`len(forward)>=3`）。
- IC points 口径 = 与 R1 相同：`factor_ic_series_with_returns` 的 IcPoint 数（同函数同条件，canonical helper）。
- R0 **只读、零 evidence/lifecycle 写入**。
- 不足直接 **BLOCK**（DATA-1；不降门槛、不伪造、不部分验收）。

### R1 硬门
- 必须执行 `run_validation(ics=None)`；**不得使用 injected evidence**。
- `measurement_source == "measured"`。
- 必须真实执行 `_measure`，完成：`_measure → scorecard → gate → evidence → lifecycle`。
- 必须产生真实 EvaluationLedger evidence（MEASURE-5）；必须发生预期 lifecycle migration。
- **不能仅调用函数后宣称 R1 PASS**（独立执行 + 落库断言）。

### R2 硬门
- 只能读取真实 measurement 产生的 ValidationEvidence。
- `sample_n >= 200` 必须来自 `evidence.sample_n`（非 R0 预检数）。
- `measurement_source == "measured"`；injected/synthetic 不得作为 R2 成功证据。
- evidence 必须可追溯到真实 panel。
- **不允许用 R0 预检数字替代 R2**。
- R2 PASS 才能声明 Real-Market Measurement Acceptance。

### CLAIM 硬门
- 无论 R0/R1/R2 结果如何，**不得宣称**：Alpha Validity / IC 为正即 Alpha 有效 / 策略盈利 / 交易价值 / Production readiness。
- 最终报告必须明确：**Real-Market Measurement Acceptance ≠ Alpha Validity**。

### 口径 / Parity 硬门
- **R0 与 R1 共享同一口径**：同一 canonical helper（`factor_ic_series_with_returns` 同条件），避免 readiness 与实际 measurement 统计标准不同。
- **PARITY-1 = 保护性回归**：既有 injected/synthetic 行为零变化；**禁止把 parity 测试结果写进 Real-Market Measurement Acceptance 证据**。

## §1 执行阶段（P0–P4）

```
P0 基线与现状 readiness
P1 I1 whitelist/version → I2 4h OHLCV backfill
P2 I3 factor+forward panel → I4 R0 Data Readiness
P3 I5 R1 Measurement Integrity → I6 R2 Acceptance
P4 I7 report / regression / documentation / acceptance report
```

**R0 → R1 → R2 严格顺序**（I4 → I5 → I6）：R0 FAIL ≠ R1 执行；R1 FAIL ≠ R2 PASS；任何 Gate 失败不得伪造或降级通过。

## §2 变更面（预计触碰 / 明确禁止）

### 预计触碰（新增为主，最小接线）
| 文件/模块 | 内容 |
|---|---|
| `data/universe/`（或 `layer2_factor/universe.py`） | whitelist + market_type + 数据源 + 粒度 + 版本（R0-1/R0-5） |
| `layer2_factor/backfill.py`（新增） | 原始 OHLCV 落盘 + factor/forward PIT 构造 + panel upsert（I2/I3） |
| 原始 OHLCV 落盘存储（新增表/文件） | I2 输出契约（见 §4） |
| `scripts/` backfill / readiness / acceptance | I2/I4/I5/I6 执行入口 |
| `cli/factor.py` 或 `cli/alpha.py`（最小接线） | backfill / readiness 子命令（D10；offline/reproducible/idempotent/PIT/仅研究数据准备） |
| 测试 + 文档 | 新测试 / 验收报告 / Log |

### 明确禁止触碰
- `scorecard.py` 判定逻辑 / `governance.py` 判定逻辑 / `policy.py` threshold / `lifecycle.py` event semantics（SCOPE-1 / HR-4）。
- `measure.py` / `validation_runner.py` 测量与判定语义（真实数据验收证明现有语义，不改）。
- 不引入 scheduler / realtime service / production data platform / new Factor Engine（SCOPE-2 / D10）。

**若实现发现必须突破 ADR-0513 或 Issue Breakdown 冻结边界**：不自行解决；标记 **ADR FOLLOW-UP / BLOCKER** 并停止该部分设计。

## §3 相位与 Issue 明细

### P0 — 基线与现状 readiness
- **Objective**：锁定基线（现有真实 db 现状、既有测试/门基线、whitelist 候选数据源能力）。
- **Preconditions**：无（起始）。
- **Implementation steps**
  1. 记录现状：`data/factor_panel.db`（1 ts / 1 symbol / 0 IC）、无 backfill、无真实数据测试。
  2. 跑既有基线：B1/B3/B4/EP1 门 + 定向测试（PARITY-1 基线）。
  3. 探测数据源能力：ccxt binance 可获取 symbol 集（只读预检，不落库）；**显式指定 `market_type`（M2，与 D3 一致）**；若探测涉及任何 OHLCV 拉取 → 同样遵守 B-2（testnet=False + market_type 显式）。
- **Tests**：既有回归基线（记录数字）。
- **Boundary Assertions**：PARITY-1 基线；R0-5 探测记录。
- **DoD**：基线记录完成；数据源可获取性候选清单产出（供 I1）。
- **Failure handling**：数据源探测失败（网络）→ 记录 + BLOCK（数据补足前置不满足）。
- **Expected change surface**：仅文档（`data/universe/` 探测记录）。

### P1 — I1 whitelist/version → I2 4h OHLCV backfill
#### I1 — 可复现 whitelist + 版本契约
- **Objective**：固定、版本化、可获取性校验的 symbol whitelist + universe 版本。
- **Preconditions**：P0 数据源探测候选。
- **Implementation steps**：定义 universe 版本文件（symbols + market_type + 数据源 + 粒度 + 时间范围）；ccxt load_markets 预检；不可获取 symbol 标记/排除（禁静默）。
- **Tests**：版本确定性（同版本同列表）；可获取性预检单测（mock）。
- **Boundary Assertions**：R0-1、R0-5。
- **DoD**：universe 版本文件 + 可获取性校验通过。
- **Failure handling**：whitelist 可获取 symbol < 10 → **BLOCK**（DATA-1，后续 Issue 不执行）。
- **Expected change surface**：`data/universe/` + `layer2_factor/universe.py`（若新增）。

#### I2 — 4h OHLCV backfill（数据获取层）
- **Objective**：离线拉取 whitelist × 4h 历史 OHLCV（已收盘 bar）→ 原始 OHLCV 落盘（I3 契约）。
- **Preconditions**：I1 通过（whitelist 可获取）。
- **Implementation steps**
  1. `CcxtOHLCVSource`（**testnet=False + market_type 显式**；未显式 → fail fast）拉取历史。
  2. 窗口规划：since = 最早 ts - lookback - 4h；只用已收盘 bar（BAR-1）。
  3. 原始 OHLCV 落盘（schema 见 §4）；缺失 ts 如实跳过（PIT-3）。
  4. 幂等 + 重跑一致（REPLAY-1）。
- **Tests**：backfill 单元测试（mock ccxt；BAR-1 / PIT-3 / REPLAY-1 / 幂等 / fail-fast testnet）。
- **Boundary Assertions**：B-2（testnet/market_type 硬门）、BAR-1、REPLAY-1、PIT-1、PIT-3。
- **DoD**：原始 OHLCV 落盘完成；重跑一致；无未收盘 bar。
- **Failure handling**：OHLCV 历史不足 / symbol 拉取失败 → 记录 + 该 symbol 标记缺失（不伪造）；整体有效 ts < 210 → 后续 R0 BLOCK；网络不可用 → 记录 + 停止（不重试死循环）。
- **Expected change surface**：`layer2_factor/backfill.py` + 原始 OHLCV 落盘存储 + 脚本。

### P2 — I3 factor+forward panel → I4 R0 Data Readiness
#### I3 — 最小 OHLCV factor + forward PIT panel
- **Objective**：用原始 OHLCV（I2 契约）计算 1–3 个可复现 factor + `(ts, ts+4h]` forward → `FactorPanelStore` upsert。
- **Preconditions**：I2 通过（原始 OHLCV 就绪）。
- **Implementation steps**
  1. factor 计算（纯 OHLCV：如过去 N bar 收益 / 波动率）；`factor(ts)` 只用 `<= ts` bar（PIT-1）。
  2. forward 计算：`(ts, ts+4h]` 收盘价收益（PIT-2 / ALIGN-1）。
  3. 对齐：bar-start semantics；factor/forward/symbol/timestamp 严格对齐（ALIGN-1）。
  4. `FactorPanelStore.upsert_factors` / `upsert_forward_returns`（幂等）。
  5. **验收因子选定（M3）**：I3 结束时从 1–3 个候选选定验收因子（或全部候选各自满足 ≥200 IC points）；R0/R1/R2 针对选定因子同口径。
- **Tests**：factor/forward PIT 单测（PIT-1/2、ALIGN-1、幂等、REPLAY-1 panel 层）。
- **Boundary Assertions**：ALIGN-1、PIT-1、PIT-2、PIT-3、REPLAY-1、R0-2/R0-3 计算前提。
- **DoD**：panel 构造完成；每 ts 截面对齐；幂等一致。
- **Failure handling**：timestamp 对齐失败 / factor 数据不足 → 该 ts 跳过（如实）+ 记录；不影响其他 ts。
- **Expected change surface**：`layer2_factor/backfill.py`（panel 构造段）+ 测试。

#### I4 — R0 Data Readiness Gate
- **Objective**：零写入 readiness 检查（symbols / valid ts / IC points / PIT 溯源）；未过 → BLOCK。
- **Preconditions**：I3 通过（panel 就绪）。
- **Implementation steps**
  1. R0 统计（**零写入**：无 evidence/lifecycle/draft）：用 canonical helper（与 R1 同函数同条件）统计 valid ts（截面 n≥3 且 len(forward)≥3）与 IC points。
  2. PIT 溯源检查（whitelist / market_type / 已收盘 bar / ALIGN-1）。
  3. 输出 readiness 报告；门槛未过 → 非零退出码 + BLOCK 原因。
- **Tests**：R0 gate 测试（数据不足 → BLOCK；满足 → PASS；**零写入断言**）。
- **Boundary Assertions**：R0-1..R0-5、PIT-1..3、DATA-1、R0 零写入。
- **DoD**：R0 报告产出；门槛判定明确（同 R1 口径）。
- **Failure handling**：任一门槛未过 → **BLOCK**（I5/I6 不执行）；不得降门槛/伪造/部分验收。
- **Expected change surface**：readiness 脚本 + 测试。

### P3 — I5 R1 Measurement Integrity → I6 R2 Acceptance
#### I5 — R1 Measurement Integrity
- **Objective**：**独立执行** `run_validation(ics=None)` 真实 `_measure` 全链；evidence 落库 + lifecycle 迁移。
- **Preconditions**：R0（I4）通过。
- **Implementation steps**
  1. 对验收因子假设执行 `run_validation(ics=None)`（复用 `sf alpha validate` / 生产入口）。
  2. 断言：无注入（MEASURE-1/3）；`measurement_source=measured`（MEASURE-2）；全链（`_measure → scorecard → gate → evidence → lifecycle`，MEASURE-4）。
  3. 落库断言（MEASURE-5）：EvaluationLedger 出现 evidence 行；lifecycle 状态实际迁移。
  4. PIT 一致性：IC/returns 与 panel 属性一致。
- **Tests**：R1 测试（真实 panel；落库 + lifecycle + measured；不依赖网络——backfill 产物本地复用）。
- **Boundary Assertions**：MEASURE-1/2/3/4/5；PIT-1..3 + ALIGN-1 一致性。
- **DoD**：R1 全链真实执行且落库；无 injected。
- **Failure handling**：R1 无 evidence / 无 lifecycle 迁移 / 非 measured → **FAIL**（R2 不执行）；R0 通过但 R1 实测失败 → 记录（数据/测量问题分离：数据准备失败 ≠ 验证引擎失败）。
- **Expected change surface**：验收脚本 + 测试。

#### I6 — R2 Real-Market Measurement Acceptance
- **Objective**：**只读真实 ValidationEvidence** 判定（measured / sample_n≥200 / 无 injected / 可追溯）；Memory + Allocation 成立。
- **Preconditions**：R1（I5）通过。
- **Implementation steps**
  1. 从验收假设的 ValidationEvidence 读取 `measurement_source` 与 `sample_n`（**非 R0 预检数**）。
  2. 断言 sample_n ≥ 200、measured、无 injected；evidence trace 可回溯真实 panel。
  3. Memory（证据链）+ Allocation（candidates/pool）基于真实 evidence 成立。
  4. 产出双结果报告 + HR-8 声明。
- **Tests**：R2 判定测试（B-5：只读 evidence；禁止 R0 替代）。
- **Boundary Assertions**：MEASURE-2/3、B-5、CLAIM-1。
- **DoD**：R2 PASS 才声明 Real-Market Measurement Acceptance；报告含 CLAIM 声明。
- **Failure handling**：R2 evidence 非 measured / sample_n<200 → **FAIL**（不声明 acceptance；如实记录）。
- **Expected change surface**：验收脚本 + 报告。

### P4 — I7 report / regression / documentation
- **Objective**：落盘验收报告（双结果 + HR-8）；PARITY-1 保护性回归；全门回归；文档（ADR-0513 标记 Implemented + Log）。
- **Preconditions**：I6（R2 结果产出）。
- **Implementation steps**
  1. 验收报告：`real_market_measurement`（PASS/FAIL/BLOCK）+ `b_fix_acceptance`（维持 PASS）+ **Real-Market Measurement Acceptance ≠ Alpha Validity**。
  2. PARITY-1 回归（既有 injected/synthetic 零变化）；B1/B3/B4/EP1 门复跑。
  3. Implementation Log；ADR-0513 标记 Implemented。
- **Tests**：全门 + 定向回归。
- **Boundary Assertions**：PARITY-1（保护性回归，非验收证据）、SCOPE-1/2、CLAIM-1。
- **DoD**：报告 + 回归全绿 + 文档。
- **Failure handling**：回归失败 → 修复既有测试（不改判定）；若必须突破冻结边界 → ADR FOLLOW-UP / BLOCKER 停止。
- **Expected change surface**：文档 + 报告。

## §4 新增模块 / 数据契约（最小设计）

### 原始 OHLCV 落盘契约（I2 输出 / I3 输入）
- 表 `ohlcv_history`（或等价文件契约）：
  - `ts TEXT`（bar-start，ISO）、`symbol TEXT`、`market_type TEXT`（spot/future）、`timeframe TEXT`（"4h"）、`open/high/low/close REAL`、`volume REAL`、`source TEXT`（"binance_ccxt"）、`universe_version TEXT`。
  - `PRIMARY KEY (ts, symbol, market_type, timeframe)`。
- 只读接口 `load_ohlcv_window(symbol, start_ts, end_ts, market_type) -> list[OHLCVBar]`（I3 消费）。

### backfill 模块（`layer2_factor/backfill.py`）
- `fetch_ohlcv_history(whitelist, *, market_type, testnet=False, since_ms, limit)`：显式 market_type/testnet（未显式 → fail fast）；已收盘 bar 过滤（BAR-1）。
- `compute_factors(bars) -> dict[str, float]`：1–3 个 OHLCV factor（动量 / 波动率）。
- `compute_pit_forward(bars, ts, horizon="4h") -> float`：`(ts, ts+4h]` 收盘价收益（PIT-2 / ALIGN-1）。
- `build_panel(...) -> None`：`FactorPanelStore.upsert_factors` / `upsert_forward_returns`（幂等；REPLAY-1）。
- 复用：`CcxtOHLCVSource`（since）、`DataQuery.since`、`FactorPanelStore`、`factor_ic_series_with_returns`（R0/R1 共享口径）、`run_validation`、`ValidationEvidence` / `EvaluationLedger` / lifecycle。

### canonical helper（R0/R1 共享口径）
- **复用 `factor_ic_series_with_returns` 本身（或单一 helper 直接包装之，禁止第二套筛选条件）**——同一函数同一条件（截面 n≥3 + len(forward)≥3 + `factor_ic_series_with_returns`），供 R0 统计与 R1 验证同一口径（B-3 / M1）。

## §5 R0/R1/R2 Gate Matrix

| Gate | 入口 | 判定（口径不可绕过） | 未通过 |
|---|---|---|---|
| R0 | I1–I3 完成 | 零写入统计：symbols≥10；valid 4h ts≥210（截面 n≥3 + len(forward)≥3）；IC points≥200（canonical helper 同 R1）；PIT 合规 | **BLOCK**（DATA-1） |
| R1 | R0 通过 | 独立 `run_validation(ics=None)`；`_measure` 真实执行；全链（scorecard/gate/evidence/lifecycle）；evidence 落库 + lifecycle 迁移（MEASURE-5）；measured；无 injected | FAIL |
| R2 | R1 通过 | 只读真实 ValidationEvidence：measured；sample_n≥200（evidence.sample_n）；无 injected；可追溯；Memory/Allocation 成立 | FAIL |

## §6 Failure Matrix（fail-fast / BLOCK / skip / retry / no-write）

| 失败模式 | 语义 |
|---|---|
| symbol 不可获取 | I1 标记/排除（禁静默）；不足 10 → BLOCK |
| OHLCV 历史不足 | I2 记录 + 该 symbol 缺失；整体不足 → R0 BLOCK |
| 未收盘 bar | I2 排除尾部（BAR-1）；不写入 |
| forward 不足 | I3 该 ts 跳过（如实）；不足 → R0 BLOCK |
| timestamp 对齐失败 | I3 该 ts 跳过 + 记录（ALIGN-1 断言失败） |
| factor 数据不足 | I3 该 ts 跳过；不足 → R0 BLOCK |
| IC points < 200 | R0 BLOCK（DATA-1） |
| PIT 校验失败 | I3 构造断言 / I5 一致性 → FAIL（不伪造） |
| backfill 重跑不一致 | REPLAY-1 断言失败 → 修复 backfill（fail-fast） |
| R0 通过但 R1 实测失败 | R1 FAIL；数据准备失败 ≠ 验证引擎失败；R2 不执行 |
| R1 无 evidence/lifecycle | MEASURE-5 FAIL；R2 不执行 |
| R2 evidence 非 measured | FAIL；不声明 acceptance |
| 网络/交易所不可用 | I2 记录 + 停止（不重试死循环）；不产生部分数据 |

**原则**：数据准备失败 ≠ 验证引擎失败；R0 FAIL ≠ R1 执行；R1 FAIL ≠ R2 PASS；任何 Gate 失败不得伪造或降级通过。

## §7 Rollback / Recovery

- **backfill**：幂等 upsert（ON CONFLICT DO UPDATE）→ 重跑即恢复；REPLAY-1 断言保证同版本一致。
- **原始 OHLCV / panel**：只追加/upsert；失败 ts 跳过（无部分写入）；重跑恢复。
- **R0/R1/R2**：只读/仅验收脚本；不产生不可逆数据（R1 的 evidence/lifecycle 是真实验证产物，若验收失败仅记录，不回滚验证语义）。
- **BLOCK 恢复**：数据补足（重跑 backfill / 扩展 whitelist）后重新执行 R0 → R1 → R2。

## §8 DoD（Phase 级）

- [ ] P0：基线 + 数据源可获取性候选记录。
- [ ] P1：I1（whitelist 版本化 + R0-5）+ I2（backfill 落盘 + B-2/BAR-1/REPLAY-1）。
- [ ] P2：I3（panel PIT 构造 + ALIGN-1）+ I4（R0 gate：零写入 + 口径同 R1；未过 → BLOCK）。
- [ ] P3：I5（R1：独立 run_validation(ics=None) + MEASURE-5 落库）+ I6（R2：只读真实 evidence）。
- [ ] P4：I7（双结果报告 + HR-8 + PARITY-1 回归 + 全门）。
- [ ] 全程：SCOPE-1/2 零违例；未降阈值；未混入 injected/synthetic 到 acceptance 证据。

## §9 Final Acceptance Procedure

1. R0 PASS（数据门槛 + PIT + 零写入）→ 进入 R1。
2. R1 PASS（真实测量全链 + 落库 + measured）→ 进入 R2。
3. R2 PASS（只读真实 evidence：measured + sample_n≥200 + 无 injected + 可追溯 + Memory/Allocation）→ 声明 **Real-Market Measurement Acceptance PASS**。
4. 报告双结果（real_market_measurement + b_fix_acceptance）+ **Real-Market Measurement Acceptance ≠ Alpha Validity**（HR-8 / CLAIM）。
5. 任一 Gate 未过 → 如实记录；**不声明 acceptance**；后续按 Failure Matrix 处理。

## §10 Git / Commit Boundary

- 分阶段 commit：P1（universe + backfill）→ P2（panel + R0 gate）→ P3（R1/R2 验收）→ P4（报告 + 文档 + 全门）。
- 验收报告为最后产物；合入前全门（B1/B3/B4/EP1 + PARITY-1）全绿。
- **本 Plan 阶段（创建期）**：不修改生产代码、不执行 backfill、不运行真实市场验收、不创建 branch、不 commit、不 push。