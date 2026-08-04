# ADR Review: Generic Hypothesis Validation

> **ADR-EP1: Generic Hypothesis Validation Migration Decision Record（评审版，已批准修订）**
> **Status: Approved (with amendments) — v0.2**
> **Architecture Freeze: A2 v0.1**
> **Date: 2026-08-03**
> **Related:** `docs/A2_Alpha_Research_Infrastructure.md`（M0/M1）、`docs/audit/migration-impact-factor-evaluator-generic-hypothesis-validation.md`

## Context

A2 的核心原则：**AlphaHypothesis 是 Research → Validation 的统一契约（Hypothesis is Data）**。EP1 是这一原则的落地第一步：把"factor evaluator → generic hypothesis validation"迁移为契约驱动。

本 ADR 的目的：**冻结 EP1 实施前必须明确的架构契约**。只冻结架构决策，不描述代码实现；基于亲自核实的代码事实，引用具体文件。

## Current Architecture Findings

### F1. Validation 的最小输入单元是 IC 序列，不是 hypothesis

- `evaluate_gate(card: AlphaScorecard, ...)`（`src/sigforge/layer7_evolution/alpha/governance.py`）只读聚合后的 scorecard；`build_scorecard(hypothesis_id, ics, window_returns, ...)`（`scorecard.py`）中 `hypothesis_id` 仅是标签。
- `OrderbookAlphaEvaluator.evaluate(ics: list[float], ...)`（`layer7_evolution/alpha/orderbook_alpha.py`）直接消费手工构造的裸 IC 序列。
- factor / signal 是**上游生产者**：`build_factor_report`（`layer2_factor/research.py`）按 `factor_id` 从 `FactorPanelStore` 计算截面 IC；`SignalStore` 经 `decay.information_coefficient` 产出方向 IC。
- **结论**：当前设计**不支持 Hypothesis is Data**。`AlphaHypothesis` 的 5 要素（`expected_direction`、`falsifiable_ic_range`、`invalidation_condition`、`effective_regime`、`source`）从不进入判决计算，只在 registry 中作为元数据。
- **缺失抽象**：一个携带假设语义进入 Gate 的验证视图（下称 ValidationSpec）。

### F2. Gate 不理解 AlphaHypothesis——它判断"IC 数值是否足够"，且是方向盲的单边正阈值

- `evaluate_gate` 的检查表（`governance.py`）：`ic_mean > 0.02`、`ic_ir > 0.3`、`sharpe > 1.0`、`max_dd < 0.2`、`calmar > 0.5`。**全部为方向无关的正向阈值**。
- 负向假设（`expected_direction=short`，IC=-0.03 恰是强证据）会被判 `killed`；`falsifiable_ic_range` 完全未被消费。
- 存在**路径矛盾**：L3 `evaluate_hypothesis` 用 `abs(ic_mean) >= min_ic`（`layer3_research/hypothesis.py`，方向无关），Gate 用 `ic_mean > 0.02`（只认正）——同一假设走两条路径结论相反。
- 注意：`evaluate_gate` 未消费 scorecard 已算出的 `stability`/`decay`/`execution_quality`（`scorecard.py`），这些维度由他处处理。
- 系统存在**两个 Gate**，本 ADR 只冻结前者：`evaluate_gate`（假设治理）vs `AlphaGate.allow`（实时准入，`layer7_evolution/alpha/gate.py`，消费 `expected_edge_bps`/`regime`/`symbol`，不在 EP1 范围）。
- **结论**：Gate 当前判定"正向 IC 数值是否足够"，**不是**"假设是否被证伪/验证"。

### F3. IC 测量语义不统一，method 必须显式化

- factor panel IC（`layer2_factor/ic.py`）：`cross_sectional_ic_at_ts` 每时点跨 symbol 计算因子值 vs forward 收益的 Pearson——**截面 IC**。
- signal-store IC（`layer7_evolution/alpha/decay.py`）：`information_coefficient` 用 bias 符号（+1/-1）与 return 做 Pearson——**方向 IC**。
- 两者量纲不同，`IC_MEAN_MIN=0.02` 不可跨路径共用；`hit_rate` 语义也不同（正 IC 占比 vs 多数方向占比）。
- **结论**：IC method（`cross_sectional_pearson | directional_pearson`）必须成为 SourceSpec/ValidationSpec 的显式字段，阈值按 method 命名空间隔离。

### F4. 样本门槛多重且语义不同

- `evaluate_hypothesis`: `sample_n >= 5`；`evaluate_gate`: `min_sample_n=200`（默认）；`AlphaDecayMonitor`: `min_samples=10`（默认）；`pearson`: n<3 返回 None；`information_coefficient`: n<2 返回 None。
- 三类语义：**计算下限**（数学可行性）vs **判决门槛**（统计置信）vs **窗口门槛**（衰减监控）。
- 同一假设换路径结论翻转。
- **结论**：应建立统一 ValidationPolicy（**数据而非框架**），单点定义三类字段，各模块消费同一 policy；不做插件/DSL（避免过度抽象），只在边界校验。

### F5. 状态迁移应事件化；Registry / Ledger / Memory 职责分离

- `hypothesis_registry.py`（165 行）无任何持久化原语，registry 为纯内存态。
- **职责边界**：
  - **Registry** = 命令 API（register/transition）+ 运行态缓存；不持久化。
  - **Lifecycle Ledger** = append-only 事件真相源（`HypothesisTransitionEvent`: `hypothesis_id / from / to / reason{primary,evidence} / timestamp`），可回放。
  - **Alpha Memory Projection** = 只读投影（证据链、死因账本、cycle digest）；除 ledger append 外无写入。
- 事件类型预留：`approve / reject / expire / merge / supersede / archive`；`reason.primary` 受控词表（`IC_BELOW_RANGE / KILL_RATIO / SAMPLE_INSUFFICIENT / REGIME_MISMATCH / DECAY / DATA_UNAVAILABLE / HUMAN_OVERRIDE / EXTENDS_PRIOR / GATE_PASSED`；`GATE_PASSED` 为 P1 构建期新增，覆盖判决驱动的正向迁移，词表终版仍为开放参数）。

## Architectural Decisions

- **AD-1 — Validation 边界输入单元 = ValidationSpec**：`AlphaHypothesis` 是契约载体，ValidationSpec 是其验证视图（假设 5 要素 + IC method + policy 引用）。Gate 不再接收裸 IC 序列。
- **AD-2 — Gate 判决语义 = 假设是否被证伪/验证**：判决空间为 `falsified / validated / insufficient_evidence`（映射 `killed / passed / backlog`），由 `expected_direction` + `falsifiable_ic_range` + `invalidation_condition` 驱动，而非单向正阈值。
  - **方向归一的定义（canonical evaluation layer）**：方向归一**不是修改原始 IC**，而是在 Gate 前增加一层 canonical 归一——按 `expected_direction` 对 IC 证据做符号变换（例：原始 IC=-0.03、`expected_direction=SHORT` → canonical `normalized_IC=+0.03`），Gate 统一在 canonical 域判决。
  - **原始 IC 证据原样保留**：原始 IC 序列与 `normalized_IC` 同时写入 Lifecycle Ledger / Alpha Memory，防止未来 Memory 丢信息（死因账本必须能回答"原始证据是什么"）。
- **AD-3 — IC method 显式化**：`cross_sectional_pearson | directional_pearson`（初版枚举）成为 SourceSpec/ValidationSpec 字段；IC 阈值按 method 隔离，各自默认值。
- **AD-4 — 统一 ValidationPolicy（数据对象）**：聚合计算下限 / 判决门槛 / 窗口门槛三类字段，单点定义 + 边界校验；不引入插件或 DSL；阈值版本化延续现有 ADR 文化（`governance.py` 注释 "Changing these requires a new ADR"）。
- **AD-5 — 状态迁移事件化**：`HypothesisTransitionEvent` append-only Lifecycle Ledger 为真相；Registry 降为运行态投影；Alpha Memory 为只读投影（M0 落地，EP1 硬前置）。
- **AD-6 — 双 Gate 职责固化**：`evaluate_gate` 系列 = 假设治理（本 ADR 范围）；`AlphaGate.allow` = 实时准入（不在 EP1 范围，保持现状）。

## Alternatives Considered

- **Alt-1 保留 IC 序列为最小输入（现状 + 仅加标签）**：拒绝。Gate 永远无法表达"假设被证伪"，契约缺失固化；负向假设系统性误杀。
- **Alt-2 Gate 直接读 HypothesisRegistry**：拒绝。registry 内存态、无事件、无历史，产生隐式运行时耦合，违背"Ledger 是真相"。
- **Alt-3 引入通用事件溯源框架**：拒绝。过度工程；A2 只需要 lifecycle 事件，与 `EvaluationLedger` 同级 SQLite 设施即可。
- **Alt-4 ValidationPolicy 做成插件 / 可配置 DSL**：拒绝。过度抽象；策略是数据。
- **Alt-5 强制统一 IC 语义（全部转截面 Pearson）**：拒绝。signal-store 方向 IC 是实盘在用语义，破坏性迁移；应显式声明而非强制统一。
- **Alt-6 仅给 Gate 加方向参数、保留五维阈值**：部分采纳。方向归一化保留，但 `falsifiable_ic_range` 必须进入判决（否则"证伪"仍不可表达）。
- **Alt-7 在 Gate 内直接改写 IC（方向归一即修改原始值）**：拒绝。原始证据不可逆，Memory 丢信息；归一必须以独立的 canonical 层实现，原始值原样保留。

## Consequences

**正向**
- 同一假设在任何路径结论一致（方向归一 + 统一门槛 + 统一语义）。
- Gate 真正消费假设语义；`falsifiable_ic_range` 第一次成为可执行判据。
- canonical 层保留原始证据，Alpha Memory 可同时回答"判决是什么"与"原始证据是什么"。
- Lifecycle Ledger 使 Alpha Memory 可生长（M2），且先于 M1 落地（M0 硬前置成立）。

**风险与成本**
- `evaluate_gate` 行为变化 → 现有 H01/H02 判决可能翻转 → EP1 须产**迁移前后判决对比表**（先快照后对比）。
- IC method 显式化 → 存量 factor 默认映射 `cross_sectional`，存量 signal 默认映射 `directional`（数据管线标注成本）。
- 事件化 → registry 13+ callers 写入路径变更，测试同步更新。
- 本 ADR 不扩大 Gate 判决维度：`stability`/`decay` 仍由 decay monitor 处理，不进 EP1（防范围膨胀）。
- 测试：Gate 新增方向性/证伪用例；**parity 测试 = EP1 验收门**，并产出固定退出产物 `validation_migration_parity_report.md`（parity 结果 + H01/H02 迁移前后判决对比表）。

## Migration Boundary

**EP1 范围内（契约冻结后实施）**
1. ValidationSpec 契约（假设语义入 Gate）。
2. Gate 方向归一（canonical evaluation layer）+ `falsifiable_ic_range` 消费，判决空间三值化。
3. IC method 显式化，阈值按 method 隔离。
4. ValidationPolicy 统一（三类门槛单点定义）。
5. Lifecycle Ledger + `HypothesisTransitionEvent`（M0，EP1 前置）。
6. signal→IC 泛化测量桥（方向 IC 路径泛化为通用 SourceSpec 路径）。
7. **EP1 Exit Artifact：`validation_migration_parity_report.md`**（parity 结果 + H01/H02 迁移前后判决对比表 + canonical 归一前后证据对照）。

**EP1 范围外（明确不做）**
- 草拟管线（M4）、Bandit 接入（M3）。
- `research_alpha` 退役 / L3 降级（M0 独立工作项，不阻塞本 ADR 契约）。
- `AlphaGate.allow` 实时准入的任何改动。
- B 阶段 Autonomous Researcher。
- UI/CLI 完整化。

**EP1 实施前必须冻结的契约清单**
1. ValidationSpec 字段集（假设 5 要素 + IC method + policy 引用）。
2. Gate 判决空间与状态映射（`falsified/validated/insufficient_evidence → killed/passed/backlog`）+ canonical 归一层（方向归一不改原始 IC，证据原样保留）。
3. IC method 枚举初版（`cross_sectional_pearson / directional_pearson`）。
4. ValidationPolicy 字段集与默认值（计算下限 / 判决门槛 / 窗口门槛）。
5. `HypothesisTransitionEvent` schema + `reason.primary` 词表。
6. 分层职责边界（Registry=投影 / Ledger=真相 / Memory=读投影）。
7. EP1 退出产物：`validation_migration_parity_report.md`。
*** End Patch

