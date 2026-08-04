# B2 Implementation Plan

> **Status: Draft for Review — v0.2（自审修订）**
> **Freeze:** B v0.1 · ADR-B2 v0.2（自审修订）· Issue Breakdown v0.1（11 issues, approved for planning）
> **范围:** B2（Alpha Knowledge Graph 投影 + 查询面 + CLI + B-E2 退出门）。Validation 引擎零改动；V1.1 contexts / B3 / B4 / B5 / embedding 模型与向量存储明确不在本计划内。
> **评审点（本计划冻结两项待评审问题）：** ① 语义 matcher v0.1 = 确定性 Jaccard（见 P2-I6，含 matcher_version 落点冻结）；② `min_deaths` 默认 2（可配）。`docs/audit/B2_impl_plan_review.md` 为自审记录。

## 1. 实施总则

- **TDD**：每个 issue 先写失败测试，再实现，再绿（延续仓库强测试文化）。
- **Parity-first**：B2 是纯投影层——所有查询基元必须与既有投影（`death_ledger_by_*` / `check_exit_a` / `split_cycles`）逐条一致，parity 断言先行。
- **零写入**：图投影/查询不写任何 Ledger / Registry / 新存储；DB 以只读方式使用或内存装配传入；测试断言运行前后行数不变。
- **零复制（BD-9）**：复用 `build_memory_view` 装配 + `death_ledger_by_*` + `known_sources/contexts` + `cycle._lineage_from_evidence` 同族；新建 `knowledge_graph.py` 承载查询面，**禁止复制粘贴实现**。
- **确定性**：semantic matcher v0.1 = 确定性算法（无外部模型、无随机）；**`matcher_version` 落点冻结 = `semantic_neighbors` 查询结果元数据**（B2 零写入，不写任何持久化记录 / GateVerdict / provenance——provenance 是生成期字段，B2 无生成路径；生成期记录归未来集成，不在 B2）；向量为查询期派生，不存储。
- **范围纪律**：不升级 V1 契约；不引入 embedding / 向量存储；不建时间点快照（沿用 cycle 级引用）；不触碰 M1 引擎；M5 断言语义零变化。
- 测试命令统一定向文件 + 独立进程退出脚本；**不跑完整 pytest**（网络 / LLM / ccxt 挂起约束）。

## 2. 里程碑与相位

| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认（复用 A2/B1 fixture，不新建合成数据） | — | S | `a2_exit_gate.py` + `b1_exit_gate.py` 仍绿；图 fixture 状态固定 |
| P1 | 图投影核心（模块骨架 + 节点/边） | I1, I2 | M | 新测试绿；存量 alpha 测试零改动仍绿；零写入断言 |
| P2 | 查询基元（5 个） | I3, I4, I5, I6, I7 | L | 各基元测试 + parity 断言全绿 |
| P3 | CLI + B-E2 退出门 + 测试贯穿 + 文档 | I8, I9, I10, I11 | M | `b2_exit_gate.py` 全绿 + 报告落盘 |

## 3. 相位实施明细

### P0 — 基线确认（不新建基线文件）

- **动作:** 复用 `a2_exit_gate` 模块常量与 fixture（H01–H05 builtin + H06/H07 approved lineage 假设 + `RETURNS` / `_ics` 固定 IC 种子）作为 B2 图测试的确定性输入；确认 `a2_exit_gate.py` 与 `b1_exit_gate.py` 仍 PASS（B2 不回归前置）。**fixture 装配冻结**：B2 测试在代码内重放 `a2_exit_gate` 的 approve 序列（H06/H07 固定输入）构造图状态；不读持久化 DB 文件、不手工造数据。
- **产物:** 无新基线文件；B2 fixture 从既有模块常量派生（与 `b1_p0_baseline.py` 同源）。
- **验收:** 退出门绿；fixture 固定（假设集 + IC 种子 + 时序断言）。
- **风险:** fixture 漂移——只读既有常量，不复制数据。

### P1 — 图投影核心（I1 → I2）

- **I1 (S):** 新模块 `src/sigforge/layer7_evolution/alpha/knowledge_graph.py`——纯函数、无状态、零写路径。装配 = `build_memory_view`（registry + LifecycleLedger + EvaluationLedger）+ creation evidence lineage 重建（复用 `cycle._lineage_from_evidence` 同族）。入口只读；同输入两次装配输出一致。
  - 测试: `test_knowledge_graph_module`（零写入：装配/查询前后 ledger 行数不变；确定性）。
- **I2 (M):** 节点/边构建（BD-4 全量）：节点 = hypothesis / source / context / reason；边 = `HAS_SOURCE` / `VALID_IN` / `DIED_WITH` / `EXTENDS` / `COUNTERS` / `CONDITIONS` / `OVERRIDES`。映射：NEW_SOURCE→HAS_SOURCE；NEW_CONTEXT / CONDITIONING→VALID_IN；EXTENDS_PRIOR / COUNTER_HYPOTHESIS / CONDITIONING / OVERRIDE_PRIOR→四类 lineage 边。显式 context 事实来源 = creation evidence `context` 字段（`AlphaHypothesis` 无此字段）。A2-era 无 lineage 回退 flat `extends_prior` / `human_override`（与 `check_exit_a` 语义一致）。边出处 = evidence JSON 为主 + ledger 行引用 / timestamp 为辅（不承诺 dataclass 级 event_id）。
  - 测试: `test_knowledge_graph_edges`（映射矩阵 / A2-era 回退 / 出处字段 / reason ∈ REASON_PRIMARY_CODES）。
- **退出 Gate:** 新测试绿；存量 alpha 测试零改动仍绿；零写入断言绿。

### P2 — 查询基元（I3 → I4 → I5；I6 与 I3–I5 并行；I7 依赖 I2/I4）

- **I3 (S):** `deaths(group_by=source|regime|reason)`——收敛 `death_ledger` / `death_ledger_by_source` / `death_ledger_by_regime` / `death_ledger_by_reason` 为同一实现，禁止复制。
  - 测试: `test_knowledge_graph_deaths`（三键 parity + 空集稳定）。
- **I4 (M):** `lineage_trace(hypothesis_id)`——upstream / downstream + 每边依据（basis + ref + 出处）；A2-era 无边节点标记 `provenance="unknown"`；**环检测**（lineage 引用循环 → 报告，不死循环）。
  - 测试: `test_knowledge_graph_trace`（单跳 / 多跳 / unknown / 环防护）。
- **I5 (S):** `sources_exhausted(min_deaths=2)`——BD-7 定义；查询派生、不持久化、不进 Ledger / Registry；G3 / G4 语义不变。
  - 测试: `test_knowledge_graph_exhausted`（阈值矩阵 / 存活豁免 / 零写入）。
- **I6 (M):** `semantic_neighbors(claim)`——**matcher v0.1 冻结**：特征 = 规范化 token 集（source + direction + context + name + description，小写、按非字母数字切分、去停用词）；相似度 = Jaccard（确定性、离线可复现）；`matcher_version = "semantic_matcher_v0.1"`（**只进查询结果元数据 envelope：`{matcher_version, neighbors:[...]}`，不写持久化记录 / GateVerdict / provenance**）；token 规范化与停用词表**冻结为模块常量**（确定性依赖）；返回 `[{hypothesis_id, score}]` 降序；**advisory only**——不写 GateVerdict、无消除性 verdict、不改变队列构成（G5 仍只做 L1/L2）。语义相近但 context 不同 = CONDITIONING 演化保护（不标记重复）。
  - 测试: `test_knowledge_graph_neighbors`（确定性 / 边界 / 不写 verdict / 演化保护）。
- **I7 (M):** `collision_view(cycle)`——(source, regime) 碰撞 + lineage justification 图谱化视图，供 M5 `check_exit_a` / `check_exit_c` 与 G4 复用；**断言语义零变化**（不改变 `check_exit_a` 签名与判定）。
  - 测试: `test_knowledge_graph_collisions`（与 `check_exit_a` parity / `split_cycles` 一致 / 空 cycle）。
- **退出 Gate:** 5 基元测试 + parity 断言全绿；无新存储文件。

### P3 — 界面与退出门（I8 → I9 → I10 → I11）

- **I8 (M):** `sf alpha graph <query>` CLI——子命令名冻结：`deaths` / `trace` / `exhausted` / `neighbors` / `collisions`；只读；**输出形态冻结：`--json`（默认机器可读）或人读表格，与既有 alpha CLI 风格一致**；`trace` 对 unknown provenance 明示；`main.py` 注册。
  - 测试: `test_cli_graph_*`（5 命令冒烟 + 零写入）。
- **I9 (S):** `scripts/b2_exit_gate.py` + `docs/audit/B2_exit_gate_report.md`——固定 fixture（P0）→ 断言 ADR 验收 1–5（deaths 三键可用 / trace 可追溯 H06→H02 / exhausted 符合 BD-7 / neighbors 不写 verdict / 零写入 / M1 定向全绿 / collision_view↔check_exit_a parity）；确定性（两次运行输出一致）；输出报告 + JSON。
  - 测试: 脚本自检（固定 fixture）。
- **I10 (S):** 测试贯穿——各基元单测 + 零写入断言 + parity 断言 + 双路径审查清单（无新存储文件、无复制实现）。
- **I11 (S):** 文档——`sf alpha graph --help` 文案；ADR-B2 Approval Record 补评审结论；B2 实施记录。
- **退出 Gate（B2 DoD）:** 见 §6；`b2_exit_gate.py` 全绿。

## 4. 测试执行顺序

1. **P0 先跑基线确认**（`a2_exit_gate.py` + `b1_exit_gate.py`）——任何图实现前的硬前置。
2. P1 边界跑**定向测试**（新增 + 受影响存量 alpha 测试零改动仍绿）。
3. P2 每个基元跑**定向测试** + parity 断言（deaths ↔ `death_ledger_by_*`；collision_view ↔ `check_exit_a`）。
4. P3 收尾：`b2_exit_gate.py` + M1 定向回归 + 存量 25 文件 B1/A2 定向回归。
5. **不跑完整 pytest**（网络 / LLM / ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| semantic matcher 误报导致人工审阅被语义噪音淹没 | 高 | advisory 边界（不写 verdict / 不进队列构成）；matcher_version 可演进；校准留 P3 后专项 |
| lineage 环导致 trace 死循环 | 中 | 环检测报告（验收含） |
| collision_view 实现偏差改变 M5 断言语义 | 高 | parity 断言锁定（与 `check_exit_a` 逐条一致）；`a2_exit_gate.py` 回归 |
| BD-9 复制实现（death_ledger_by_* 被复制） | 中 | 双路径审查清单 + code review 检查点 |
| 零写入被破坏（图意外写库） | 高 | 零写入断言（运行前后行数不变）+ 只读装配 |
| 范围膨胀（V1.1 / embedding / 物化 / B3） | 高 | 范围纪律显式列出；Review Trigger 流程 |
| fixture 漂移致 B-E2 失真 | 中 | 复用既有模块常量，不新建合成数据 |

## 6. 定义完成（B2 DoD）

- [ ] P0 基线确认（`a2_exit_gate.py` + `b1_exit_gate.py` 仍绿；fixture 固定）
- [ ] `knowledge_graph` 只读投影模块（I1）+ 节点/边构建（I2，BD-4 全量）
- [ ] 5 查询基元：deaths / lineage_trace / sources_exhausted / semantic_neighbors / collision_view（I3–I7）
- [ ] `sf alpha graph` CLI 5 子命令（I8）
- [ ] `scripts/b2_exit_gate.py` 全绿 + `docs/audit/B2_exit_gate_report.md` 完整（I9）
- [ ] 零写入 / 零复制 / parity 断言全绿（I10）
- [ ] 文档与 CLI 帮助（I11）
- [ ] Validation 引擎零改动（M1 定向 + parity 无 diff）；M5 断言语义零变化

## 7. B2 之后（衔接简表，不在本计划内）

- **V1.1 contexts 契约升级**（多维 `contexts`）：单独 ADR；图仅扩展 context 节点来源（BD-6）。
- **B3 Automated Experimentation**：排程 / 预算执行语义 / 频率并发 / 成本调度。
- **B4 Continuous Learning Loop**：周期自动推进 + 相关性护栏（M5 A–D 回归监控）。
- **B5 Outcome Wiring**：真实结果 → Bandit 回注；Strategy Implementation / Execution Policy。
- **embedding 模型选择 / 向量存储 / 图谱物化**：Review Trigger 触发时单独 ADR。