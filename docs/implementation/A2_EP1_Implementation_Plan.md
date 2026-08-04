# A2 EP1 Implementation Plan

> **Status: Draft for Review**
> **Freeze:** A2 v0.1 · ADR-EP1 v0.2 · Issue Breakdown（10 issues, approved）
> **范围:** EP1（Generic Hypothesis Validation Migration）。不含 M3/M4/M5、`research_alpha` 退役、L3 降级。

## 1. 实施总则

- **TDD**：每个 issue 先写失败测试，再实现，再绿（仓库既有强测试文化，延续）。
- **Parity-first**：迁移前基线（I10a）必须先于任何行为变更落地；任何判决翻转必须进入 parity 报告并解释。
- **范围纪律**：`stability/decay` 不进 Gate 判决；不改 `AlphaGate.allow`；不做 M4 草拟管线。
- **复用不新增存储**：Lifecycle Ledger 与 `EvaluationLedger` 同级 SQLite 设施，不引入事件溯源框架。
- 测试命令统一 `rtk pytest <target>`。

## 2. 里程碑与相位

| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 迁移前基线快照 | I10a | S | 基线数据落盘（H01/H02 + 代表性 factor 假设） |
| P1 | M0: Lifecycle Ledger | I1, I2, I3 | L | alpha 测试套全绿；Ledger 回放 == Registry 状态 |
| P2 | 契约层（纯增量） | I4, I8 | M | 新测试绿；存量测试零改动仍绿（无行为变化） |
| P3 | 测量与归一 | I5, I7, I9 | L | 泛化路径与旧 factor 路径 parity |
| P4 | Gate 语义切换 | I6 | M | 新 Gate 测试绿；H01/H02 翻转已入 parity 报告 |
| P5 | 集成与退出 | I10b | S | 全测试绿；`validation_migration_parity_report.md` 完整 |

## 3. 相位实施明细

### P0 — 迁移前基线快照（I10a）

- **动作:** 用现路径（`build_factor_report` + `evaluate_gate`）对 H01/H02 与 3-5 个代表性 factor 假设取判决基线（verdict + 各指标 + IC 序列）。基线数据存 `docs/audit/parity_baseline/`。
- **验收:** 基线含原始 IC 序列（供 canonical 前后对照），非仅 verdict。
- **风险点:** 基线必须是"当前系统真实输出"，不得手工修正。

### P1 — M0: Lifecycle Ledger（I1 → I2 → I3）

- **I1 (S/M):** `HypothesisTransitionEvent` schema + append-only Lifecycle Ledger（SQLite）。
  - 测试: `test_transition_event`、`test_lifecycle_ledger`（append-only、回放顺序、schema 校验）。
- **I2 (S):** `reason.primary` 词表 + 写边界校验。
  - 测试: `test_reason_vocabulary`。
- **I3 (L):** Registry `update_status` → append event → 更新缓存；启动回放重建；迁移 13+ callers。
  - 测试: 新增 registry ↔ ledger 一致性测试；更新 `test_alpha_*`、`test_module_wiring`。
- **退出 Gate:** `rtk pytest tests/test_alpha_governance.py tests/test_alpha_scorecard.py tests/test_alpha_pruning.py tests/test_module_wiring.py tests/test_transition_event.py tests/test_lifecycle_ledger.py tests/test_reason_vocabulary.py` 全绿。

### P2 — 契约层（I4 → I8，纯增量，禁止行为变化）

- **I4 (M):** `ValidationSpec` / `SourceSpec`（`layer7_evolution/alpha/spec.py`）；从 `AlphaHypothesis` 构造；`ic_method` 必填。
  - 测试: `test_validation_spec`。
- **I8 (M):** `ValidationPolicy` 数据对象；`governance.py` 常量迁入；gate/scorecard/decay monitor 消费同一 policy（P2 阶段只引入定义与读取，不改变判决结果）。
  - 测试: `test_validation_policy`。
- **退出 Gate:** 新增测试绿；**存量测试文件零改动且全绿**（证明纯增量）。

### P3 — 测量与归一（I5 / I7 / I9 平行）

- **I5 (M):** canonical 归一层（`normalized_IC` 按 `expected_direction` 符号变换；原始 IC 原样保留并随证据记录）。
  - 测试: `test_canonical_normalization`（SHORT/-0.03 → +0.03、原始保留、neutral 不变换）。
- **I7 (M):** `ic_method` 枚举 + 阈值按 method 隔离（factor→`cross_sectional`、signal→`directional` 默认映射）。
  - 测试: `test_ic_method_isolation`。
- **I9 (L):** 通用 `SourceSpec → IC 序列` 路径；`build_factor_report` 降为 adapter（parity）；orderbook 测量段并入/覆盖。
  - 测试: `test_generic_ic_measurement`（参数化 + parity）；重构 `test_orderbook_alpha`。
- **退出 Gate:** `rtk pytest tests/test_generic_ic_measurement.py tests/test_canonical_normalization.py tests/test_ic_method_isolation.py tests/test_orderbook_alpha.py` 全绿；泛化路径与旧路径 IC 数值一致（parity 断言）。

### P4 — Gate 语义切换（I6）

- **I6 (M):** `evaluate_gate` 消费 ValidationSpec；canonical 域判决；三值 `falsified / validated / insufficient_evidence` → `killed / passed / backlog`；`invalidation_condition` 可执行化。
  - 测试: `test_alpha_gate_hypothesis_semantics`（负向假设通过、falsifiable range 外错误方向 → falsified、样本不足 → insufficient）；更新 `test_alpha_governance`、`test_alpha_scorecard`。
- **退出 Gate:** 新测试绿；**与 P0 基线对比，H01/H02 任何翻转已记录并解释**。

### P5 — 集成与退出（I10b）

- **动作:** 同输入过泛化路径；生成 `docs/audit/validation_migration_parity_report.md`（parity 结果 + 前后判决对比表 + canonical 归一前后证据对照）。
- **退出 Gate（EP1 DoD）:**
  - Track A 完成（Registry=投影 / Ledger=真相）。
  - Validation 边界输入 = ValidationSpec。
  - canonical 层 + Gate 三值判决。
  - IC method 隔离 + ValidationPolicy 单点。
  - 泛化测量桥 parity。
  - parity 报告完整、无未解释翻转。
  - **全量测试:** `rtk pytest` 全绿（或 EP1 相关面全绿 + 无新增失败）。

## 4. 测试执行顺序

1. **P0 先跑基线**（现路径快照）——任何 Gate 改动前的硬前置。
2. 每 phase 边界跑**定向测试**（该 phase 新增 + 受影响存量），phase 间跑**受影响面回归**。
3. P4 合入前，重跑 P0 基线同输入集，产出对比。
4. P5 收尾跑全量 `rtk pytest`。
5. 每个 issue 遵循红-绿-重构；I3（callers 迁移）分批合入，每批跑对应模块测试。

## 5. 风险与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| Gate 行为变化致 H01/H02 判决翻转 | 高 | P0 基线先行；翻转必须解释并记入 parity 报告；阈值属 ADR 管辖 |
| I3 callers 迁移（13+）遗漏 | 中 | 分批合入；每批跑模块测试；registry ↔ ledger 一致性测试兜底 |
| IC 语义映射默认值错误（factor/signal 映射） | 中 | P3 parity 测试锁定数值一致性；映射表在 ADR 契约 #3 下显式声明 |
| canonical 层丢失原始证据 | 中 | I5 验收强制"原始值保留"断言；ledger 证据含原始 IC 序列 |
| 范围膨胀（stability/decay 进 Gate、改 AlphaGate） | 高 | P4 明确排除；code review 检查点 |
| SQLite Ledger 写入成为热路径瓶颈 | 低 | 事件 append 与缓存更新解耦；写入异步/批量在实现期评估，不预优化 |

## 6. 定义完成（EP1 DoD）

- [ ] P0 基线快照落盘
- [ ] Lifecycle Ledger：append-only、可回放、reason 词表校验
- [ ] Registry = Ledger 投影（I3）
- [ ] ValidationSpec 契约生效，Validation 边界无裸 IC 列表
- [ ] canonical 层 + Gate 三值判决 + falsifiable range 消费
- [ ] IC method 隔离 + ValidationPolicy 单点
- [ ] 泛化测量桥 parity
- [ ] `validation_migration_parity_report.md` 完整产出
- [ ] EP1 相关测试全绿，无未解释行为变化

## 7. EP1 之后（衔接简表，不在本计划内）

- M3: Research Loop Wiring（Hypothesis → Research Strategy Candidate → Bandit eligible pool）。
- M4: Draft Pipeline（legacy adapter 保留 deprecated）。
- M5: Cycle Validation（周期 2 相关性断言工具化 `sf alpha cycle check`）。
*** End Patch
