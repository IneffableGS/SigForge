# B2 Implementation Log — Alpha Knowledge Graph

> **Status:** Implementation Complete (I1–I11) — 待合入前 Code Review
> **Basis:** ADR-0502 v0.2 · `docs/audit/B2_adr_self_review.md` · `docs/implementation/B2_Issue_Breakdown.md` v0.1 · `docs/implementation/B2_Implementation_Plan.md` v0.2 · `docs/audit/B2_impl_plan_review.md`
> **Exit Gate:** `scripts/b2_exit_gate.py` 10/10 PASS（2026-08-04）— 报告 `docs/audit/B2_exit_gate_report.md`

## 1. 范围与边界（冻结）

- B2 = **只读关联投影**：图从既有真相源（Registry 当前态 + LifecycleLedger 生命周期事实 + EvaluationLedger 验证证据）按需装配，零写路径、零新存储、无缓存；同输入两次装配输出一致（确定性）。
- **Hypothesis ≠ Draft**：Draft 是 pre-lifecycle 研究材料；只有 approved draft 成为 Hypothesis 生命周期实体（A2 W2 边界延续，不建 draft 节点 — review R3）。
- **Advisory 边界**：`semantic_neighbors` 只返回 `{matcher_version, neighbors}` envelope，不写 GateVerdict / 不产生消除性 verdict / 不改变 Human Review Queue 构成（G5 仍只做 L1/L2 结构去重）。
- **BD-9 复用纪律**：`deaths` 委托 `death_ledger_by_*`；`collision_view` 委托 `split_cycles + check_exit_a`；lineage 重建复用 `cycle._lineage_from_evidence / _approval_evidence`——同族投影，零复制实现。

## 2. 交付物（文件地图）

| Issue | 实现 | 测试 |
|---|---|---|
| I1/I2 只读装配 + 节点/边（BD-4 全量） | `src/sigforge/layer7_evolution/alpha/knowledge_graph.py` | `tests/test_knowledge_graph_module.py` · `tests/test_knowledge_graph_edges.py` |
| I3 deaths（B-E2） | 同上 `deaths()` | `tests/test_knowledge_graph_deaths.py` |
| I4 lineage_trace（环检测） | 同上 `lineage_trace()` | `tests/test_knowledge_graph_trace.py` |
| I5 sources_exhausted（BD-7） | 同上 `sources_exhausted()` | `tests/test_knowledge_graph_exhausted.py` |
| I6 semantic_neighbors（BD-5, matcher v0.1） | 同上 `semantic_neighbors()` | `tests/test_knowledge_graph_neighbors.py` |
| I7 collision_view（M5 parity） | 同上 `collision_view()` | `tests/test_knowledge_graph_collisions.py` |
| I8 `sf alpha graph` CLI 5 子命令 | `src/sigforge/cli/alpha.py`（register_parsers / dispatch；`main.py` 经 alpha 模块注册） | `tests/test_cli_graph.py` |
| I9 退出门 + 报告 | `scripts/b2_exit_gate.py` | 自检 9 项 + `docs/audit/B2_exit_gate_report.md` |
| I10 测试贯穿 | 零写入 / parity / 双路径审查清单（见 §4） | 见上 |
| I11 文档 | 本记录 + ADR-0502 Approval Record | — |

## 3. 关键实现事实

- **builtin H01–H05 自动注册**（H03 `ma_crossover/trending`、H05 `news_sentiment/event_risk`）。
- **边出处** `provenance["source"]` ∈ `contract` / `lifecycle` / `creation_evidence` / `flat_extends_prior` / `flat_human_override` / `lineage`。
- **context 事实来源** = creation evidence `context` 字段（`AlphaHypothesis` 无该字段）；context 节点集合语义 = `regime | explicit context`。
- **死因节点** reason ∈ `REASON_PRIMARY_CODES`（受控词表）。
- **lineage 边映射**：EXTENDS_PRIOR→EXTENDS、COUNTER_HYPOTHESIS→COUNTERS、CONDITIONING→CONDITIONS、OVERRIDE_PRIOR→OVERRIDES；NEW_SOURCE / NEW_CONTEXT 经 HAS_SOURCE / VALID_IN 属性边表达；**CONDITIONING / OVERRIDE_PRIOR 仅在带 `ref_hypothesis_id` 时建 hypothesis 边**（G3 不要求带 ref；合入前 code review 已与 ADR BD-4 对账）。A2-era 无 lineage 回退 flat `extends_prior` / `human_override`（与 `check_exit_a` 语义一致）。
- **lineage_trace**：upstream/downstream 多跳 BFS + 环检测报告（不死循环）；无边节点 `provenance="unknown"`。
- **semantic matcher v0.1**：token 规范化（小写、非字母数字切分、停用词表 `_STOPWORDS` 为模块常量）+ Jaccard；`matcher_version = "semantic_matcher_v0.1"`。
- **sources_exhausted**：查询派生 exhausted（killed ≥ min_deaths 且无 `_ALIVE_STATUSES` 存活）；`_ALIVE_STATUSES = {passed, shadow, small_capital, production}`（backlog 不算 survivor）；不持久化。
- **CLI 子命令冻结**：`deaths` / `trace` / `exhausted` / `neighbors` / `collisions`；`--json`（机器可读）或人读表格；`trace` 对 unknown provenance 明示。

## 4. 验证汇总（I10 测试贯穿）

- B2 定向测试 **57 passed**（8 文件：装配 2 + 基元 35 + CLI 10），含：
  - 零写入断言：`test_build_graph_zero_write` / `test_zero_write`（exhausted） / `test_cli_queries_zero_write`；
  - parity 断言：deaths ↔ `death_ledger_by_*`（三键）；collision_view ↔ `check_exit_a`（`test_parity_with_check_exit_a`）；
  - 双路径审查：knowledge_graph 无复制实现（全部委托既有投影 / 复用 cycle helpers）。
- A2/B1 定向回归（27 文件）**284 passed**（含 M1 定向 7 文件 + B1 时代 24 文件 + 存量 3 文件），零回归；2_exit_gate.py 另以 subprocess 断言完整 2_exit_gate.py / 1_exit_gate.py 仍绿（P0 基线前提）。
- `scripts/b2_exit_gate.py` 9 项全绿；两次独立运行输出一致（确定性）。

## 5. 合入前 Code Review 处置

- **BD-4 措辞对账**（本记录 §3）：ADR BD-4 文本已补充"CONDITIONING / OVERRIDE_PRIOR 仅在带 ref 时建 hypothesis 边"；实现与 `test_conditioning_edge_rule` 一致。
- **R2 专项（不阻塞，P3 后）**：semantic matcher 质量校准（阈值 / 误报观测）——按 Review Trigger 流程另行处理，不进 B2。
- **物化阈值**：纯投影查询延迟阈值未定（Review Trigger），假设规模增长时触发重新评估。

## 6. 范围纪律确认

- 未触碰 A2 M1 验证引擎（parity 零 diff）；M5 断言语义零变化。
- 未引入 V1.1 contexts 契约 / embedding / 向量存储 / 图物化（Review Trigger 触发时单独 ADR）。
- 未设计 B3（Automated Experimentation）/ B4（Continuous Learning Loop）/ B5（Outcome Wiring）。