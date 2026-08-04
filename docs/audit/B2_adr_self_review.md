# B2 ADR 自审（逐条评审）记录

> **评审对象:** `docs/adr/0502-alpha-knowledge-graph.md`（v0.1 → 修订后 v0.2）
> **评审日期:** 2026-08-04
> **评审方式:** 逐条核对（Context / F1–F8 / BD-1–9 / Alternatives / Consequences / 验收 / Trigger）+ 代码事实复核
> **结论:** 建议放行进入 Issue Breakdown（必须修复 3、应该修复 5 已并入 v0.2；记录 5 不阻塞）

## 1. 结构与房规

| 检查项 | 结果 | 说明 |
|---|---|---|
| 编号 / 命名 | OK | `0502-alpha-knowledge-graph.md`（Phase 5 = 0501+，0501 已占用） |
| 必含章节（README） | OK | Context / Decision / Consequences / Alternatives / Review Trigger 齐备；Phase Applicability 由 Migration Boundary 承担（与 0401/0501 先例一致，记录） |
| 用户要求的 ADR 输出结构 | OK | Context / Current Architecture Findings / Architectural Decisions / Alternatives Considered / Consequences / Migration Boundary 全齐 |
| 只冻结架构决策 | OK | 无代码实现描述；查询基元为 contract-level |

## 2. Current Architecture Findings（逐条复核代码）

| # | 结论 | 核验证据 |
|---|---|---|
| F1 | 属实 | `memory.py` `HypothesisMemory`（213-267）聚合 hypothesis + status + lifecycle + validation + gate_snapshots + pruning + decay + death_cause；`build_memory_view`（306-350） |
| F2 | 属实 + 补充 | `death_ledger` 族（353-378）、`known_sources/contexts`（382-403）。**补充发现**：creation evidence 构造（`draft.py:411 _approval_evidence`）与解析（`cycle.py:112 _approval_evidence`）已是双实现（同名不同签名）——B2 收敛对象，已并入 F2 |
| F3 | 属实 | `draft.py:411-443` 序列化 lineage/context/extends_prior/human_override；`cycle.py:126-140 _lineage_from_evidence` 重建 + A2-era flat 回退 |
| F4 | 属实 | LifecycleLedger append-only（lifecycle.py）；`memory.py:41 VALIDATION_KIND` + `load_validation_evidence`（145）；Registry 运行时投影 |
| F5 | 属实 | `REASON_PRIMARY_CODES` 9 码；`RegimeLabel` 5 值（hypothesis_registry.py:28）；`known_contexts` getattr 预留 |
| F6 | 属实 | `cycle.py:143-206 check_exit_a` 按 (source, regime) + lineage justification |
| F7 | 属实 | `AlphaHypothesis` dataclass（hypothesis_registry.py:32-52）无 lineage/context 字段 |
| F8 | 属实 | `cli/alpha.py` 子命令：draft/list/approve/reject/agent/cycle，无 graph |

## 3. Architectural Decisions（逐条评审）

| # | 结论 | 发现与处置 |
|---|---|---|
| BD-1 | OK | 与 B 蓝图 §5（不平行存储）一致；冻结内存纯投影，物化仅走 Review Trigger |
| BD-2 | OK（应修 S3 并入 BD-9） | 四元组职责清晰；模块边界（新建模块 vs 扩展 memory.py）在 BD-9 明确 |
| BD-3 | OK | 与 ADR-0501 AD-1 一致（Draft 不入生命周期） |
| BD-4 | **必须修复 3 项** | (M1) lineage code→边映射缺 NEW_SOURCE / NEW_CONTEXT；(M2) VALID_IN 显式 context 事实来源未指明（= creation evidence，AlphaHypothesis 无 context 字段）；(M3) 边出处写 "event_id" 但 `HypothesisTransitionEvent` 无 DB 行 id 字段——精确为 evidence JSON 为主 + ledger 行引用/timestamp 为辅 |
| BD-5 | OK（应修 S4 并入 BD-8） | 与 AD-2 / AD-8 一致；claim 对象未定义 → 已补；分数与 GateVerdict 关系未冻结 → 已补（验收 4） |
| BD-6 | OK | 与 "V1.1 单独 ADR / B1 不升级 V1" 一致；图 context 集合语义兼容 |
| BD-7 | OK | 双路径一致（不新增状态位）；min_deaths 默认值留计划阶段（记录） |
| BD-8 | OK（应修 S2 并入） | G4 引用核实：`gates.py:157-176 _g4` 用 `check_draft_against_memory` ✓；CLI 子命令名未冻结 → 已补 deaths/trace/exhausted/neighbors/collisions |
| BD-9 | OK（应修 S3 并入） | "单一投影模块" 与 BD-2 "共享装配" 衔接已明确：只读投影模块承载查询面，内部复用装配/函数族，禁止复制 |

## 4. Alternatives / Consequences / 验收 / Trigger

| 检查项 | 结论 | 说明 |
|---|---|---|
| Alternatives A–E | OK | 与冻结约束一致；B 中边计数已与 BD-4 对齐（7 类） |
| Consequences | OK | 代价/风险与 BD 决策呼应；A2-era 无边缺 lineage 已提示 CLI 明示 |
| 验收 1 | 应修 S1 | 补 `sources_exhausted()` 符合 BD-7 定义（蓝图 §4 查询面含 "哪些 source 已耗尽"） |
| 验收 4 | 应修 S6 | 补 "不写入 GateVerdict（G5 仍只做 L1/L2）"，防未来误接 |
| 验收 2/3/5 | OK | 零写入 / parity / 双路径 与决策一致 |
| Review Trigger | OK | 物化阈值、V1.1 冲突、外部模型、B-E2 修订四项齐备 |

## 5. 三层汇总

**必须修复（3，已并入 v0.2）**
- M1: BD-4 lineage code→边映射补齐（NEW_SOURCE → HAS_SOURCE；NEW_CONTEXT / CONDITIONING → VALID_IN；EXTENDS_PRIOR / COUNTER_HYPOTHESIS / CONDITIONING / OVERRIDE_PRIOR → 四类 lineage 边）
- M2: BD-4 VALID_IN 显式 context 事实来源指明（creation evidence 的 `context` 字段）
- M3: BD-4 边出处精确化（不承诺 dataclass 级 event_id；evidence JSON 为主 + ledger 行引用/timestamp 为辅）

**应该修复（5，已并入 v0.2）**
- S1: 验收 1 补 sources_exhausted
- S2: BD-8 冻结 CLI 查询子命令名（deaths/trace/exhausted/neighbors/collisions）
- S3: BD-9 明确只读投影模块边界
- S4: BD-8 `semantic_neighbors(claim)` 的 claim 定义
- S6: 验收 4 补 "分数不写入 GateVerdict"

**记录即可（5，不阻塞）**
- R1: Phase Applicability 由 Migration Boundary 承担（与 0401/0501 先例一致）
- R2: BD-7 `min_deaths` 默认值 2 留计划阶段定
- R3: BD-5 语义 matcher 默认算法（确定性、离线可复现）留计划阶段定
- R4: 物化阈值（Review Trigger）留计划阶段定
- R5: `_approval_evidence` 双实现（draft.py 构造 / cycle.py 解析）列为 B2 收敛对象，本次不改

## 6. 复验

- ADR v0.2 修订后关键标记全部命中（BD-4 映射 / context 事实来源 / 边出处 / CLI 子命令名 / 验收 1/4 / 自审引用）。
- 修订仅涉及 ADR 文档；未改动任何代码；未触碰 A2 冻结验证引擎与 M5 断言语义。
- 下一步：B2 Issue Breakdown（基于 v0.2）。