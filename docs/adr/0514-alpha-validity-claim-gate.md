# ADR-0514: Alpha Validity Definition & Auditable Claim Gate（v0.3）

> **Status: Approved – v0.3（Final Review PASS；Required Decision Closure 完成）**
> **v0.2 修订（2026-08-05）：** 架构方向 APPROVED；六项冻结裁决见 Frozen Decisions。
> **v0.3 修订（2026-08-05）：** Final Review APPROVED；7 项 Open Decisions 全部 CLOSED / DEFERRED（见 Decision Closure Record）；可进入 Issue Breakdown。
> **v0.3 实施状态（2026-08-05）：** Implemented（EP1 Phase 11 Claim Gate；退出门 14/14 PASS；Alpha Validity 仍 NOT CLAIMED；Phase 10 dry-run 保持 INSUFFICIENT）。
> **Architecture Freeze: A2 v0.1 · EP1 v0.2（既有冻结不动；本 ADR 为新增主张层）**
> **Date: 2026-08-05**
> **Related:** `docs/adr/0513-real-factor-panel-measurement-acceptance.md`（HR-8 否定式边界）· `docs/adr/0509-regime-sliced-validation.md`（HR-1/HR-2/HR-3、all baseline）· `docs/adr/0510-pit-regime-label-pipeline.md`（AD-4 news PIT 后置）· `docs/adr/0511-injected-measurement-evidence.md`（measurement_source 系统派生）· `docs/adr/0512-cycle2-provenance-contract.md` · `docs/adr/0507-ep1-round-validation-hook.md`（AD-3 scheduler defer）· `docs/adr/0502-alpha-knowledge-graph.md`（B2 关联投影）· `docs/audit/phase10-real-factor-panel-measurement-acceptance.md`

## Context

当前全仓只有 **HR-8 的否定式边界**：Real-Market Measurement Acceptance PASS ≠ Alpha Validity，且"不得宣称 factor 有效、IC 为正、策略盈利、Alpha 成立或具有交易价值"（ADR-0513 §3/§4/§8）。除此之外，**不存在任何 Alpha Validity 的正向操作性定义**：没有统计门槛、没有 OOS 语义、没有 regime 要求、没有持久性要求、没有 claim 证据契约。

代码事实（master@4d9a542 只读核验）：

- 测量链已验证：`run_validation(ics=None)` → `_measure` → `factor_ic_series_with_returns` → `build_scorecard` → `evaluate_hypothesis_gate` → `record_validation_evidence` → lifecycle（`validation_runner.py` / `measure.py`）。
- `measurement_source` 由系统按 `ics is None` 派生为 `"measured"`，注入路径不可冒充（ADR-0511 / Phase 9）。
- `ValidationEvidence` 携带 `ic_mean / ic_ir / sample_n / normalized_ic_mean / falsifiable_ic_range / declared_regime / measured_regime / measurement_source / ic_series`（`memory.py`）——足以支撑 claim 审计的字段已存在。
- 判定语义集中在 `ValidationPolicy`（`computation_min_samples=3`、`judgment_min_samples=200`、`ic_mean_min=0.02`、`ic_ir_min=0.3`、`sharpe_min=1.0`、`max_dd_max=0.20`、`calmar_min=0.5`）；`evaluate_hypothesis_gate` 在方向归一化域判定（noise band + 阈值），stability/decay 在 scorecard 中计算但**不进 verdict**（decay monitor 归属）。
- `is_oos` 目前仅是 scorecard/evidence 上的**标签**（`run_validation` 默认 `is_oos="OOS"`）；alpha 主张层**无任何 OOS 时序切分实现**（walk-forward 设施存在于 forecast 训练子系统，不属于 alpha claim plane）。
- Phase 10 真实验收：3 个真实 factor（ret_4h / ret_24h / vol_24h）`measured`、`sample_n=210`、`measured_regime="all"`、verdict 全为 `killed/falsified`；无 passed 真实假设。
- regime 标签管线已实现（OHLCV+fg），但 `label_regime_from_bars` 明确 "fg/news are intentionally absent"；`NewsArchive` 只有 `store/recent/count`，**无 `before(symbol, published_at)`**（news PIT 未实现，ADR-0510 AD-4 后置）。
- B2 Knowledge Graph 为只读关联投影（deaths/trace/exhausted/neighbors/collisions），**无跨 regime IC 聚合**；ADR-0509 HR-1 冻结 "all" = 不过滤 baseline，禁止把 "all" 当作跨 regime 聚合。
- scheduler / realtime / 新 Factor Engine 不存在（alpha 验证触发仍为 CLI 手动 + 轮起始 hook，ADR-0507 AD-3 defer）。

## Problem

1. **无正向定义**：Alpha Validity 无法被审计，因为没有任何关于"什么证据、多少样本、什么统计显著性、什么 OOS、什么 regime、多久不衰减"的判定标准。
2. **无 claim 边界**：目前 `passed/validated`（gate 层）是"单次测量通过既有门槛"，与"可主张有效"之间没有显式桥接；存在把 gate PASS 或 acceptance PASS 误读为 Alpha Validity 的风险（HR-8 只堵住了 acceptance，未堵住 gate 误读）。
3. **无证据契约**：claim 需要的是"跨 run、跨窗口、跨周期"的聚合证据，现有 Evidence 是逐次 append 的；没有定义 claim 的输入聚合规则与可追溯性要求。
4. **无 OOS 语义**：没有真实时序切分，任何"IC 显著"的判定都无法排除选择效应（selection bias）与数据窥探（data snooping）。
5. **regime / 数据源缺口未定位**：News PIT、真实切片测量、跨 regime 聚合、真实 signal 验收四者当前都未实现，哪些是某类 claim 的硬前置、哪些不是，没有任何裁决。

## Definition

**Alpha Validity（本 ADR 的操作性定义）**：对某一 `AlphaHypothesis`，其**真实市场**、**非注入**、**时序 OOS 不相交**的测量证据，在**独立 claim plane 的统计门槛**下支持"方向归一化后的 IC 在期望方向上显著非零、且跨至少 3 个独立真实 OOS 周期未衰减"的可审计结论。

Alpha Validity 是**主张层（claim plane）**概念，不是运行层判定：

- 与 `evaluate_hypothesis_gate` 的 `passed/validated`（单次测量可行性与门槛通过）不同；
- 与 Real-Market Measurement Acceptance（测量链完整性）不同；
- 与 Profitability / Trading Value（经济价值）不同。
- "all" claim 允许作为 **Global Baseline Claim**，但明确不是 Cross-Regime Robustness（冻结，见 Regime Semantics）；
- FALSIFIED 为 Claim Gate 的正式输出状态（与 CLAIMED / NOT_CLAIMED / INSUFFICIENT 同级）。

本 ADR 只定义 **Gross IC Validity**（统计预测力）。Economic Validity / Profitability / Trading Value 留待后续成本与执行模型 ADR。

## Acceptance vs Validity 边界

| 概念 | 证明对象 | 证据 | 结论 |
|---|---|---|---|
| R0 Data Readiness | 数据覆盖 + PIT | 真实 panel 统计 | PASS / BLOCK |
| R1 Measurement Integrity | 真实 `_measure` 全链 | measured evidence 落库 + lifecycle 迁移 | PASS / FAIL |
| R2 Real-Market Measurement Acceptance | 测量链在真实数据上成立 | measured + sample_n + 可追溯 | PASS / FAIL |
| Gate `passed/validated` | 单次测量通过既有门槛 | 单次 ValidationEvidence | 运行层状态 |
| **Alpha Validity（本 ADR）** | 统计显著 + OOS + regime + 持久性 | 跨 run / 跨窗口 / 跨周期的真实 claim 证据 | CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED |

硬边界：

- **Phase 10 acceptance PASS 不能自动转化为 Alpha Validity PASS**（HR-8 延续）。
- **gate `passed` 不能自动等于 Alpha Validity CLAIMED**：gate 只证明单次测量过门槛，不证明统计显著、OOS 不相交、跨周期不衰减。
- **injected / synthetic / fixture 证据永远不能进入 claim 证据集**（HR-6 延续，claim 层升级为硬规则）。
- Phase 10 的 3 个 `killed/falsified` 是**反证证据**：它们证明"测量链能把无 alpha 的因子判死"，不构成任何正向有效性主张。

## Claim Gate

Claim Gate 是**只读审计评估器**（未来实现边界，本 ADR 只冻结设计）：

1. **输入**：一个 `hypothesis_id` + claim 类型（`per_regime` / `all` / `cross_regime` / `falsified`）+ 审计期定义（OOS 窗口、周期边界）。
2. **聚合**：从 EvaluationLedger 读取该 hypothesis 的全部真实 `ValidationEvidence`（`measurement_source == "measured"`），过滤出 OOS 窗口内、regime 语义匹配的子集。
3. **统计判定**：在 claim plane 门槛（见 Statistical Requirements）上判定。
4. **regime 判定**：per-regime 要求 `declared == measured`；`all` 要求 `measured_regime == "all"`；cross-regime 要求跨 regime 聚合证据（未来 ADR）。
5. **持久性判定**：跨真实周期存活且无 DECAY terminal（见 Persistence / Decay Requirements）。
6. **输出**：`ClaimVerdict`（只读报告）：
   - `CLAIMED`：全部条件满足；
   - `NOT_CLAIMED`：证据不足/未达到 claim 门槛；
   - `INSUFFICIENT`：数据或依赖前置缺失（event_risk：News PIT 完成前一律 INSUFFICIENT，不判 NOT_CLAIMED / FALSIFIED）；
   - `FALSIFIED`：真实证据方向归一化后 IC 显著为负或落入 noise band（可审计的反证结论）。

- **AND hard gates（冻结）**：所有正向条件（统计 / OOS / regime / persistence / 可追溯）为与门，任一不满足即不 CLAIMED；无部分通过、无加权/评分替代。
- **FALSIFIED 为正式输出状态（冻结）**：与 CLAIMED / NOT_CLAIMED / INSUFFICIENT 同级，可独立生成可审计反证报告。

**Claim Gate 零写入纪律**：不写 EvaluationLedger / LifecycleLedger / Registry / CycleLedger；不改变任何 hypothesis 状态；不产生 verdict 事件。ClaimVerdict 是独立报告产物。

## Evidence Contract

一条可审计 claim 必须附带（全部可追溯）：

| 字段 | 来源 | 必需 |
|---|---|---|
| `hypothesis_id` + 5 要素契约 | Registry / creation evidence | 是 |
| claim 类型 + OOS 窗口定义（`data_cutoff` / `window_start` / `window_end`） | claim 提交物 | 是 |
| 证据集：`ValidationEvidence[]`（`measurement_source="measured"`） | EvaluationLedger（trace_id 可解析） | 是 |
| 原始 `ic_series` + `window_returns_source` | evidence payload | 是 |
| universe 版本 + panel fingerprint | `data/universe/` + panel | 是 |
| regime 标签版本（`label_version="pit_v1"` 或更高）与标签覆盖统计 | `RegimeLabelStore` | regime/cross-regime claim 是 |
| persistence / decay 快照（≥3 独立真实 OOS 周期或跨窗口稳定性） | `AlphaDecayMonitor` snapshot / 跨窗口 IC 稳定性 | 是 |
| 选择历史（IS 窗口内对该假设的创建/精炼/重跑记录） | LifecycleLedger + draft provenance（ADR-0512） | 是（OOS 不相交审计用） |

附加纪律（v0.3 冻结）：

- claim 报告必须**可审计、可追溯**；具体产物格式（JSON/Markdown、落盘位置）由 Issue Breakdown 决定（DEFERRED）。
- 不要求证据集包含其他 hypothesis 的 passed 状态；claim 为 hypothesis-level（CLOSED）。

禁止项：

- 任何 `measurement_source != "measured"` 的 evidence；
- 无法解析到真实 panel / universe 版本的 evidence；
- OOS 窗口内混入 IS 窗口数据的 evidence；
- 以"手工输入 IC"（`ics=` 注入）代替测量；
- 以 `semantic_neighbors` / B2 advisory 输出作为有效性证据（advisory 不是 claim）。

## Statistical Requirements

Claim plane 使用**独立门槛（ClaimPolicy）**，不复用、不修改 `ValidationPolicy`（AD-EP1/0509 冻结的 `judgment_min_samples=200` 等保持原样，仅作为单次证据的基础门槛）。

已冻结（v0.3，见 Decision Closure Record）：

1. **证据量（CLOSED）**：claim 证据集包含 **≥ 3 个独立真实测量 run**（分别来自 ≥ 3 个独立真实 OOS 周期），每个 run `sample_n ≥ 200`（沿用 judgment_min_samples 作为单次下限）。
2. **显著性（CLOSED）**：方向归一化后的 IC 序列，**单侧 95% CI 下界 > 0**，并做 **HAC/自相关修正**（"必须修正"冻结；修正的具体实现方式转 Issue Breakdown）。
3. **IR（CLOSED）**：`ic_ir ≥ 0.30`（与现有 policy IR 下限一致）。
4. **hit_rate（CLOSED）**：`hit_rate > 0.52`（由证据 `ic_series` 可审计重算）。
5. **稳定性（CLOSED）**：`rolling_ic_stability ≥ 0.60`（scorecard 已计算该指标，claim 层复用其语义，不重算公式）。
6. **falsifiable range（CLOSED）**：归一化 IC 必须位于 `falsifiable_ic_range` 期望侧之外（与 gate 的 noise band 判定同构，但 claim 层要求显著、非边缘）。
7. **无 passed 假设前置（CLOSED）**：Claim Gate 是 hypothesis-level claim；不要求 evidence set 包含 ≥1 个 passed hypothesis，也不以同批其他 hypothesis 的 passed 状态作为前置。
8. **不分 ic_method 门槛（CLOSED）**：ClaimPolicy v1 不按 cross-sectional / directional 分设门槛；未来若需差异化，另立 ADR。

原则（冻结）：**ClaimPolicy v1 是独立 claim plane**——新数据对象（frozen dataclass，版本化），与 `ValidationPolicy` 并存；其门槛只作用于 claim 判定，不影响 gate / scorecard / policy / lifecycle / validation_runner / measure 语义；任何阈值变更走 ADR。

## OOS Semantics

1. **严格时序切分**：对每个 hypothesis，冻结一个 `data_cutoff`；IS = 用于创建/精炼/选择该假设的时间区间；OOS = `(data_cutoff, window_end]`。claim 只接受 OOS 区间内的真实测量证据。
2. **冻结纪律**：claim 一经提交，OOS 区间数据不得再被用于任何选择/精炼/阈值调优（防止 data snooping）；违反冻结的假设其 claim 自动 NOT_CLAIMED。
3. **冻结项（v0.2）**：OOS claim-plane 语义契约 = **时间不相交（time-disjoint）** + **research freeze**（claim 提交后 OOS 区间数据不得再用于任何选择/精炼/阈值调优）+ 可审计。**不冻结固定比例**：70/30 等比例/具体日期/窗口长度是实施细节，由后续 Issue Breakdown 按数据可得性决定，不得反向改写本语义契约。
4. **walk-forward 增强（DEFERRED）**：walk-forward 或多折叠 OOS 是否引入由 **Issue Breakdown** 决定（可复用 forecast 层 `walkforward_oos_indices` 的思想）；ADR 只冻结 research freeze + 时间不相交 + 可审计。
5. 现 alpha 层 `is_oos` 仅记录标签；claim 审计必须**独立核验** OOS 边界而非信任标签。

## Regime Semantics

1. **per-regime claim**：要求证据集 `declared_regime == measured_regime` 且切片后 `sample_n ≥ 200`；不一致时 claim 降级为 `measured_regime` 声明或 NOT_CLAIMED（ADR-0509 HR-2 延续）。
2. **"all" claim = Global Baseline Claim（冻结）**：允许，只接受 `measured_regime == "all"` 的真实证据；"all" 是不过滤的 baseline（ADR-0509 HR-1）。**Global Baseline Claim 明确禁止解释为 Cross-Regime Robustness**（后者必须基于未来跨 regime 聚合证据，XREG ADR）。
3. **cross-regime robustness claim**：独立 claim 类型，**必须**基于跨 regime 只读聚合证据（XREG-1/2，未来 ADR）；禁止用 "all" baseline 或 per-regime 证据冒充。
4. 无真实 PIT 标签的 regime claim：`INSUFFICIENT`（label 覆盖不足），不降门槛、不 fallback（ADR-0510 D7 延续）。

## Persistence / Decay Requirements

Proposed：

1. **真实周期数（冻结：3）**：claim 需要 hypothesis 在 **≥ 3 个独立真实 OOS 周期（cycle）**内：每个周期有真实 measured evidence，且未发生 `DECAY` / `IC_BELOW_RANGE` terminal 事件（周期边界以 CycleLedger ADVANCED 边界或真实 terminal 事件时间戳为准；"独立" = 各周期 OOS 窗口不重叠）。
2. **跨周期一致性**：各周期归一化 IC 同号（期望方向），且各周期 IC 的 CI 均不跨 0。
3. **decay 快照**：claim 证据附 `AlphaDecayMonitor.snapshot`（signal 路径）或跨窗口 IC 稳定性序列（factor 路径）；近端窗口出现显著衰减（如最近 30 日 hit_rate 退化）→ NOT_CLAIMED 或降级。
4. （v0.2 已裁决）周期数冻结为 3；不再存在 2 vs 3 选项。

## News PIT Dependency

News PIT 是**条件性硬前置**，不是全局前置：

- **event_risk 类假设**（如 H05 news_sentiment/event_risk）：**硬前置**。RegimeEngineV2 的 `event_risk = max(fg_extreme, urgency_score)`（`regime_engine_v2.py`），而当前 PIT 标签管线不提供 news（`regime_label.py` docstring），`NewsArchive.before()` 未实现；News PIT 完成前，event_risk 类 claim **一律 `INSUFFICIENT`**（不判 NOT_CLAIMED / FALSIFIED；不降门槛放行）。
- **trending / ranging / high_volatility 假设**：非硬前置（OHLCV+fg 已可标注）。
- **"all" 假设**：非硬前置（不过滤，不依赖标签）。

因此依赖 DAG 中，News PIT 只阻塞 event_risk 类 claim，不阻塞其余 claim。

## Gross IC Validity vs Economic Validity

- 本 ADR 只允许主张 **Gross IC Validity**：方向归一化 IC 显著非零、OOS 不相交、regime 语义匹配、跨周期未衰减的统计预测力。
- **Economic Validity / Profitability / Trading Value** 明确留待后续成本与执行模型 ADR：需要交易成本、滑点、执行质量、仓位/资金约束与真实 outcome 回注（B5 `paper_alpha` → reward hook 已存在，但 `is_arms=False`，无真实分配路径）。
- 本 ADR 的 CLAIMED 结论不得被表述为"策略盈利""可交易""生产就绪"。

## Hard Rules

- **HR-C1 真实测量唯一**：claim 证据只接受 `measurement_source == "measured"` 的真实数据；injected/synthetic/fixture 永远不能成为 Alpha Validity 证据。
- **HR-C2 无自动转化**：Phase 10 acceptance PASS、gate `passed/validated`、cycle check PASS 均不自动等于 Alpha Validity CLAIMED。
- **HR-C3 OOS 不相交 + 冻结**：claim 证据必须来自冻结的 OOS 窗口；IS 数据不得混入；违规即 NOT_CLAIMED。
- **HR-C4 regime 语义严格**：per-regime claim 必须 declared == measured；cross-regime claim 必须走跨 regime 聚合证据；"all" 不等于跨 regime 稳健性。
- **HR-C5 独立 claim plane**：claim 门槛由新 `ClaimPolicy` 定义，`ValidationPolicy` / scorecard / governance / lifecycle / validation_runner / measure 判定语义零修改。
- **HR-C6 经济主张禁止**：本 ADR 下不得主张 Profitability / Trading Value；Economic Validity 待成本与执行模型 ADR。
- **HR-C7 零写入**：Claim Gate 只读，不写任何 Ledger / Registry / lifecycle；不产生 verdict 事件。
- **HR-C8 可追溯**：claim 证据必须 trace_id 可解析到真实 panel + universe 版本 + 标签版本。
- **HR-C9 纪律延续**：不引入 scheduler / realtime / 新 Factor Engine；不执行 backfill；不降低任何已冻结门槛；不回改 Phase 10。

## Non-Goals

- 不修改 scorecard / governance / policy / lifecycle / validation_runner / measure 的任何判定语义（HR-4 延续）。
- 不修改 Phase 10 R0/R1/R2 与已落库真实证据。
- 不实现 News PIT、真实切片测量、跨 regime 聚合、真实 signal 验收、OOS 切分实现、scheduler——这些是后续 ADR/阶段的范围。
- 不宣称 Alpha Validity / Profitability / Trading Value（本 ADR 只冻结定义与门，不产生主张）。
- 不创建 Issue Breakdown / Implementation Plan。
- 不把 B2 Knowledge Graph 的 advisory 输出当作 claim 证据。

## Decision Record

（v0.3：批准项标注 Approved；其余见 Decision Closure Record）

- **D1（Approved）**：Alpha Validity = 独立 claim plane 的 Gross IC Validity，与 gate / acceptance / 经济价值三层严格分离。
- **D2（Approved）**：claim 门槛使用新数据对象 **`ClaimPolicy` v1（独立 claim plane）**；`ValidationPolicy` 原样保留；独立门槛 = CI 下界 > 0 + IR + hit_rate + stability + sample_n，全部为 AND hard gates（v0.3 默认值见 Statistical Requirements）。
- **D3（Approved）**：OOS = 时间不相交 + research freeze + 独立核验（不信任 `is_oos` 标签）；**不冻结固定比例**（实施细节）；walk-forward 为后续可选增强。
- **D4（Approved）**：per-regime / Global Baseline（all）/ cross-regime 为三种独立 claim 类型；"all" 允许作为 Global Baseline Claim，禁止解释为 Cross-Regime Robustness；cross-regime 必须依赖未来聚合证据（XREG ADR）。
- **D5（Approved）**：persistence 冻结为 **≥ 3 个独立真实 OOS 周期** + 跨周期 IC 同号 + 无 DECAY terminal；decay 快照入 claim 证据。
- **D6（Approved）**：News PIT 为 event_risk 类 claim 的硬前置，其余 claim 非硬前置（条件性依赖）。
- **D7（Approved）**：本 ADR 只允许 Gross IC Validity；Economic Validity 留待成本/执行 ADR。
- **D8（Approved）**：Claim Gate = 只读审计评估器（未来 `claim.py` + `sf alpha claim` CLI），零写入；claim 判定为 CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED；**所有正向条件为 AND hard gates；FALSIFIED 为正式输出状态**。
- **D9（Approved）**：Phase 10 三个 killed 假设可作 claim gate 的只读反证演示（FALSIFIED / NOT_CLAIMED），但不构成有效性证据。
- **v0.2 冻结基线**：D1–D9 批准项 + 六项冻结裁决（3 cycles / OOS 不冻结比例 / AND hard gates / all=Global Baseline Claim / FALSIFIED 正式 / ClaimPolicy v1 独立 claim plane）为批准版基线，后续不得回退。

## Frozen Decisions（v0.2 批准基线，v0.3 Final Review 复核无变化）

1. **Persistence**：≥ 3 个独立真实 OOS cycles（各周期 OOS 窗口不重叠）。
2. **OOS**：冻结时间不相交 + research freeze；不冻结固定比例。
3. **Claim Gate**：所有正向条件为 AND hard gates。
4. **"all"**：允许作为 Global Baseline Claim；禁止解释为 Cross-Regime Robustness。
5. **FALSIFIED**：正式 Claim Gate 输出状态。
6. **ClaimPolicy v1**：独立 claim plane，与 ValidationPolicy 并存且互不影响。

（以上六项由批准方于 2026-08-05 指定冻结；不得扩大本 ADR 范围。）

## Exit Criteria

本 ADR 的验收（仅文档冻结，不实施）：

1. ADR-0514 状态 = **Approved（v0.3，Final Review PASS）**：六项冻结裁决（Frozen Decisions）+ 7 项 Decision Closure 全部生效；**可进入 Issue Breakdown**。
2. Claim 类型、ClaimPolicy 字段、Evidence Contract、OOS 语义、regime 语义、persistence 语义全部无歧义。
3. Boundary Assertions 归属清单冻结（见本 ADR "Boundary Assertions 归属"与审查结论）。
4. 只读核验（可选前置）：对 Phase 10 真实证据执行 `sf alpha cycle check`（真实数据路径验证 A2 A–D）——只读、不改 verdict/lifecycle/Memory/Allocation；其结果不得作为 Alpha Validity 证据。
5. 明确记录：Alpha Validity 仍为 NOT CLAIMED；本 ADR 不产生任何有效性主张。
6. 范围不扩大：News PIT / 真实切片测量 / XREG / Signal 验收 / Scheduler / Economic Validity 全部转后续 ADR/阶段（见 Non-Goals）。
7. Final Review 反向一致性检查通过：无 ≥2 cycles 残留、无冻结固定比例、无部分 gate/加权评分、无 all→cross-regime 混用、无 Acceptance→Validity 自动转化、无 injected/synthetic claim 证据、无 passed 假设前置、event_risk 一律 INSUFFICIENT、ClaimPolicy 不动 ValidationPolicy、无经济主张纳入本 ADR。

## Risks

| 风险 | 等级 | 缓解 |
|---|---|---|
| 选择偏差 / data snooping（OOS 语义未实现前被绕过） | 高 | HR-C3 冻结纪律 + OOS 独立核验 + 选择历史审计 |
| claim 门槛与 gate 门槛混淆，gate PASS 被误读为有效 | 高 | 三层边界表 + HR-C2 + ClaimVerdict 独立产物 |
| IC 序列自相关导致显著性虚高 | 高 | HAC/自相关修正（CLOSED：单侧 95% CI + 自相关修正；实现方式转 Issue Breakdown） |
| event_risk claim 在 News PIT 缺失下被"降门槛放行" | 高 | D6 硬前置 + INSUFFICIENT 语义 + 无 fallback |
| "all" claim 被当作跨 regime 稳健性 | 高 | HR-C4 + D4 三类 claim 分离 |
| 跨周期判定依赖注入/合成数据 | 中 | HR-C1：只有 measured 证据入 claim |
| 真实数据长期无 passed hypothesis，claim 无法正向触发 | 中 | 如实记录 NOT_CLAIMED；FALSIFIED 反证同样可审计 |
| 后续实现触碰既有判定语义 | 高 | HR-C5 + Non-Goals + 实施边界外清单 |

## Implementation Boundary

**范围内（后续阶段，不在本轮）**：

1. `ClaimPolicy` 数据对象（新，冻结默认值与版本化）。
2. 只读 `claim.py` 评估器 + `sf alpha claim` CLI（读取 ledger/panel/labels/decay，输出 ClaimVerdict 报告；零写入）。
3. OOS 切分实现（按本 ADR 语义契约；比例/日期/walk-forward 由 Issue Breakdown 决定）与 claim 证据聚合工具。
4. 依赖前置的独立 ADR/阶段：News PIT、真实 regime 切片测量、跨 regime 只读聚合、真实 signal 测量验收。

**范围外（明确不做）**：

- 修改 scorecard / governance / policy / lifecycle / validation_runner / measure 判定；
- 回改 Phase 10 证据或 R0/R1/R2；
- 引入 scheduler / realtime / 新 Factor Engine；
- Economic Validity / Profitability / Trading Value 定义与主张；
- 自动把任何 gate/acceptance/cycle 结果提升为 Alpha Validity。

## Decision Closure Record（v0.3）

（7 项全部 CLOSED / DEFERRED；Final Review APPROVED）

| # | 主题 | 状态 | 冻结结论 / 转交 |
|---|---|---|---|
| 1 | 显著性检验 | **CLOSED** | 单侧 95% CI + HAC/自相关修正（"必须修正"冻结；具体实现方式转 Issue Breakdown） |
| 2 | ClaimPolicy v1 默认值 | **CLOSED** | sample_n ≥ 200/cycle；IC-IR ≥ 0.30；hit_rate > 0.52；stability ≥ 0.60；normalized IC 单侧 95% CI lower bound > 0 |
| 3 | OOS 切分比例/日期/walk-forward | **DEFERRED** | 转交 Issue Breakdown；ADR 只冻结 research freeze + 时间不相交 + 可审计 |
| 4 | passed 假设前置 | **CLOSED** | 不要求；Claim Gate 为 hypothesis-level claim，不以同批其他 hypothesis 是否 passed 作为前置 |
| 5 | ic_method 分设门槛 | **CLOSED** | ClaimPolicy v1 不按 ic_method 分设；未来差异化另立 ADR |
| 6 | 报告产物格式 | **DEFERRED** | 转交 Issue Breakdown；ADR 只冻结"可审计、可追溯" |
| 7 | event_risk 过渡 | **CLOSED（实现 DEFERRED）** | News PIT 完成前一律 INSUFFICIENT（不判 NOT_CLAIMED / FALSIFIED）；News PIT 实现转后续独立 ADR |

**v0.2 已裁决（保持，不重开）**：真实周期数 = 3；OOS 比例不冻结；"all" = Global Baseline Claim；FALSIFIED 正式输出；ClaimPolicy v1 独立；AND hard gates。

## Boundary Assertions 归属（本 ADR 冻结）

**归属 ADR-0514（本 ADR 冻结）**：

- **CLAIM-2**：任何 Alpha Validity 主张必须通过本 ADR 定义的 Claim Gate；Phase 10 acceptance / gate PASS / cycle check PASS 单独不构成主张依据。
- **A2-REAL-1**：对真实证据执行 `sf alpha cycle check` 属只读核验，允许执行；不得改写任何 killed verdict，不得把 cycle check PASS 当作 Alpha Validity PASS。
- **NO-SCHED-1 / PARITY-2**：作为本 ADR 的纪律重申（Non-Goals + HR-C9），实施归属后续阶段通用纪律。

**必须留给后续 ADR（本 ADR 只声明依赖，不冻结其实现）**：

- **NEWS-PIT-1/2/3**：News PIT 查询与标签接入（后续 News PIT ADR）。
- **LABEL-REAL-1**：真实切片测量只能消费真实 PIT 标签（后续真实切片测量 ADR）。
- **SLICE-REAL-1/2**：切片样本不足走 backlog / declared≠measured 双保留（后续真实切片测量 ADR，延续 0509）。
- **XREG-1/2**：跨 regime 只读聚合及 "all" baseline 不变（后续跨 regime 聚合 ADR）。

## 结论（v0.3 状态声明）

- 本 ADR 只冻结 Alpha Validity 的定义、Claim Gate 设计、证据契约与依赖裁决；
- **不实施、不宣称、不自动转化**；
- ADR-0514 = **Approved（v0.3，Final Review PASS）**：六项冻结裁决 + 7 项 Decision Closure 全部生效；可进入 Issue Breakdown / Implementation Plan（本 ADR 本身不实施）。
- Alpha Validity 当前仍为 **NOT CLAIMED**；Profitability / Trading Value 仍为 **NOT CLAIMED**。
