# B4 ADR Self-Review — Continuous Learning Loop（逐条评审）

> **Review:** 2026-08-04 · 对象 `docs/adr/0504-continuous-learning-loop.md` v0.1 · 基准 = 代码事实核验 + B3 遗留（BF-1 方案 A / B3 R3）
> **处置:** 必须修复（并入 ADR 才能冻结）/ 应该修复（计划阶段落实）/ 记录即可（不改）

## 逐条核验（F1–F6 / BC1–BC7）

| 条目 | 结论 | 证据 |
|---|---|---|
| F1 cycle identity 只有格式 + advisory | 属实 | `experiment.py` `validate_cycle_id`（`^B3C-(\d+)$` 硬校验）/ `check_cycle_monotonic`（floor 以上 warning 永不阻断）；`reference_cycle` 不在 `_approval_evidence`（B3 BF-1 已实证） |
| F2 M5 断言 A–D 已打包 | 属实 | `cycle.py` `run_cycle_validation`（digest + check A/B/C/D + `CycleValidationReport`）；`cli/alpha.py` `cmd_alpha_cycle_check`（`--cycle-start` 可注入边界）；B2 `knowledge_graph.collision_view` / `deaths` 就绪 |
| F3 cycle_start 派生先例 | 属实 | `experiment.py._cycle_start_from_memories`（pre-round 最后终端事件；无 → None）；`cycle.py split_cycles` at/after 包含式 |
| F4 Ledger 无 cycle 维度 | 属实 | `lifecycle.py:44-52` schema `hypothesis_id TEXT NOT NULL`；`_STATUS_VALUES` 冻结词表 |
| F5 相关性监控数据源 | 属实 | `check_exit_a`（碰撞 + justification：EXTENDS_PRIOR / COUNTER_HYPOTHESIS / OVERRIDE_PRIOR+evidence）；`check_exit_b`（provenance ∩ cycle-1 verdicts） |
| F6 空周期-1 B 断言缺陷 | **实证属实（本自审新增代码核验）** | fresh ledger `run_cycle_validation(cycle_start=None)` → A/C/D PASS、**B FAIL（H01–H05 全违规）**——`check_exit_b` 空 `verdict_ids` 对全部 cycle2 判违规；首次 advance 必然失败，B4 不可落地。既有 `test_cycle_correlation` 全部基于 cycle-1 seeded fixture，**无测试锁定 FAIL**（BC-6 豁免安全） |
| BC-1 Cycle Ledger 独立 DB | 合理（推荐冻结） | 事实域正交（周期治理 ≠ 假设生命周期）；BF-1 授权 B4 自有持久化形态；非蓝图禁止的"平行存储"（无现有投影副本） |
| BC-2 advance 命令序 | 合理 | ①格式 ②单调硬门 ③`run_cycle_validation` ④A 判定 append；`--dry-run` 零写入与 B3 E3 同型 |
| BC-3 暂停策略（A 硬门 / B/C/D 告警） | 合理 | B-E3 只冻结 A 为零容忍；B/C/D 是证据质量/分配可查询性，留痕告警符合"回归监控"措辞 |
| BC-5 persisted boundary 优先 | 合理 | 消除 B3 Code Review R3 的包含式单条重叠；B3 run 内派生保留为快照语义，两套并存不冲突 |
| BC-6 B 断言空 cycle1 豁免 | 必须纳入冻结 | 一行守卫（空 `verdict_ids` → ok）；新测试钉扎 + 既有 5 个 B 断言用例（`TestExitB`，均带 cycle-1）证明零回归 |
| BC-7 范围边界 | 合理 | token 成本/priority 挂账 B4.1；不自动定时；不改 experiment run——与 B3 冻结一致 |

## 必须修复（1 项，已并入 ADR v0.1）

| # | 发现 | 处置 |
|---|---|---|
| M1 | F6 空周期-1 缺陷是 **B4 落地的硬阻断**——首次 advance（无 cursor → boundary=None）必被 B 断言卡死；ADR 必须显式冻结 BC-6（空 cycle1 豁免），且 B4-E4 必须把"B 断言豁免 + 既有 parity 全绿"列为验收 | 已并入 ADR v0.1：F6 / BC-6 / B4-E4；实现 = 一行守卫 + 新测试 + `test_cycle_correlation` 与 B2 collision parity 全绿证明 |

## 应该修复（3 项，计划阶段落实）

| # | 发现 | 处置 |
|---|---|---|
| S1 | BC-2 的 boundary 派生"复用 `_cycle_start_from_memories`"——该函数是 `experiment.py` **私有** helper（B3 编排内核）；B4 advance 跨模块引用私有函数违反零复制/薄层纪律 | B4 issue 内把该 helper 提升到 `memory.py`（与 `cycle_digest` 同族）为公共函数，`experiment.py` 改为引用（行为零变化，parity 锁定） |
| S2 | BC-1 表字段未记录 advance 的**输入边界**（`cycle_start`）——审计需要"本次用哪个边界 split"+"推进后新边界"双值 | 计划阶段 schema 冻结为 `id / cycle_id / cycle_start(输入) / boundary(输出) / status / assertions / advanced_at` |
| S3 | B4-E1 的 `--dry-run` 零写入断言应明确"不产生 `alpha_cycle.db` 文件"（与 B3 dry-run 断言 `sigforge_evaluation.db` 不产生同型） | 验收措辞补充到 B4-E1 |

## 记录即可（5 项，不改代码）

| # | 发现 | 说明 |
|---|---|---|
| R1 | 严格顺序推进（`n == cursor+1`）禁止跳空周期 | 空周期需显式 advance（A/C/D vacuous、B 豁免后自然 PASS）；B4.1 可放宽 skip-gap；冻结理由 = 暂停策略无歧义 |
| R2 | `cycle_events` 与 hypothesis 事件无外键关联 | violations 以 JSON 内嵌 `hypothesis_id`，可查询；两账本一致性由 advance 原子顺序（先校验后 append）保证 |
| R3 | B4 不改 `experiment run`——暂停期间 run 仍可执行 | 特性非缺陷：pause 是周期边界 gate；暂停期间 run 用于收集证据/解决碰撞（reject / override） |
| R4 | F6 顺带改变 `sf alpha cycle check` fresh-ledger 行为（FAIL → PASS） | 语义更正确（空集无引用义务）；无既有测试锁定 FAIL；B2/B3 退出门不触碰该路径 |
| R5 | persisted boundary 与 B3 run 内派生的包含式单条重叠同源（B3 R3） | BC-5 已把 persisted 优先冻结；B3 digest 快照语义保留；彻底收敛（"周期首个事件"）留 B4.1 |