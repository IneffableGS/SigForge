# ADR Review: B4 Continuous Learning Loop（评审版）

> **Status: Approved for Issue Breakdown — v0.1（四项待评审问题已决议）**
> **Architecture Freeze:** B4 v0.1（待外部评审）
> **前置:** B3 合入（`docs/adr/0503-automated-experimentation.md` v0.3，BF-1 方案 A：全局 cycle cursor 归 B4）；B2 Knowledge Graph（`docs/adr/0502-alpha-knowledge-graph.md`）；B1 Draft Approval Model（`docs/adr/0501-research-generator-draft-approval.md`）；A2 Validation 契约（`docs/adr/0401-generic-hypothesis-validation.md`）
> **关联:** `docs/B_Autonomous_Alpha_Operating_System.md` §4 B4 / §6 B-E3；`docs/A2_Alpha_Research_Infrastructure.md` #7 退出标准 A–D

## Context

B4 = **Continuous Learning Loop**：周期自动推进 + 相关性护栏（复用 M5 断言 A/B/C/D 做回归监控，相关性退化即告警/暂停）。产物 = `sf alpha cycle advance` + 监控钩子。

B4 **不是**：新验证引擎、自动审批、无人定时器、并发周期隔离（>1）、Outcome Wiring / Bandit 回注（B5）、token 成本调度 / priority planner（挂账，见 BC-7）。

B4 解决的三个现状缺口（B3 遗留）：

1. **周期身份无真相源**：cycle id 只有格式校验（`validate_cycle_id`）+ 跨 run 单调 advisory warning（`check_cycle_monotonic`）；全局 cursor 无持久化——BF-1 方案 A 明确"全局 cycle cursor 归 B4（B4 自有 ADR 定义其持久化形态，不受 B3 零新存储约束）"。
2. **相关性护栏只有人工命令**：M5 断言 A–D 已打包（`run_cycle_validation`）且 `sf alpha cycle check` 可人工触发，但没有"推进闸门"——无解释重复（B-E3 零容忍）无法阻止下一周期启动。
3. **B3 advisory 无执行锚点**：B3 单调 advisory 是 operator 治理项；B4 的 cursor 提供 operator 治理所依据的持久事实。

## Current Architecture Findings

- **F1 — cycle identity 只有格式 + advisory**：`experiment.py` `validate_cycle_id`（`B3C-\d+` 硬校验）、`check_cycle_monotonic`（floor 以上给 warning，永不阻断）；`reference_cycle` 不在 Lifecycle Ledger creation evidence（B3 BF-1 已确认）；B3 `run_experiment` 每轮由 operator 声明 cycle id，无推进。
- **F2 — M5 断言 A–D 已打包可复用**：`cycle.py` `run_cycle_validation`（cycle digest + check_exit_a/b/c/d + `CycleValidationReport`）；CLI `sf alpha cycle check`（`cli/alpha.py` `cmd_alpha_cycle_check`，人工触发、`--cycle-start` 可注入边界）；B2 `collision_view` / `deaths` 可作注入源。
- **F3 — cycle_start 派生先例**：B3 `experiment.py._cycle_start_from_memories`（round 开始前的最后终端事件时间戳；无 → None = M5 单周期退化）；M5 `split_cycles` 以 terminal 事件时间戳分周期（at/after = cycle 2，包含式）。
- **F4 — B3 运行态无周期边界事实**：Ledger schema 无 cycle 维度——`lifecycle_events` 的 `hypothesis_id NOT NULL`（`lifecycle.py:44-52`），状态词表冻结（backlog…killed）；周期推进这一研究治理事实没有落盘通道。
- **F5 — 相关性监控数据源就绪**：`check_exit_a`（cycle-2 (source, regime) 碰撞 vs cycle-1 已杀 + justification：EXTENDS_PRIOR / COUNTER_HYPOTHESIS / OVERRIDE_PRIOR + evidence）；`check_exit_b`（provenance 引用 ≥1 条 cycle-1 判决）；`cycle_digest`（passed/killed/backlog/death_reasons）。
- **F6 — 空周期-1 断言缺陷（实证）**：fresh ledger（无 cycle_start）跑 `run_cycle_validation` → A/C/D PASS，但 **B FAIL（H01–H05 全部判 violation）**——`check_exit_b` 在 `cycle1_verdict_ids=∅` 时对所有 cycle2 假设判违规。首次 advance（无 cursor → boundary=None）必然失败，B4 不可落地；既有 `test_cycle_correlation` 全部基于 cycle-1 seeded fixture，无测试锁定该 FAIL 行为（修复安全）。

## Architectural Decisions

- **BC-1 — Cycle Ledger：周期治理事实的真相源**：新 append-only SQLite store `alpha_cycle.db` · 表 `cycle_events`（`id` / `cycle_id` / `boundary` / `status` / `assertions`(JSON) / `advanced_at`）；`status ∈ {ADVANCED, BLOCKED}`；**cursor = 最新 ADVANCED 事件的 `cycle_id`（派生，零 UPDATE）**。BF-1 授权 B4 自有持久化形态；它不是蓝图禁止的"平行存储"——Knowledge Graph/Memory 的禁令针对"复制 Ledger 可派生数据"，而周期推进历史是 B4 事实域的唯一真相源，无任何现有投影的副本。
- **BC-2 — `sf alpha cycle advance --cycle B3C-<n>`（显式推进命令）**：执行序 = ① 格式校验（复用 `validate_cycle_id`）→ ② 单调硬门（无 cursor 时接受 `B3C-1`；有 cursor 时要求 `n == cursor+1`，严格顺序）→ ③ 以 cursor 事件的 `boundary` 为 `cycle_start` 运行 `run_cycle_validation`（A–D 全跑；首次无 cursor → boundary=None 单周期退化）→ ④ A PASS：append `ADVANCED`（`boundary` = 复用 `_cycle_start_from_memories` 派生的本周期最后终端事件时间戳）；A FAIL：append `BLOCKED`（cursor 不前进，循环暂停）。`--dry-run` = 只读推演（①②③ 全跑，零写入：不建 `alpha_cycle.db`、Ledger/EvaluationLedger/DraftStore 零增量）。
- **BC-3 — 暂停策略（B-E3 零容忍）**：A FAIL → `BLOCKED` + 暂停：后续 `advance` 被拒（顺序强制：`n == cursor+1` 且 cursor 未前进）；operator 必须解决碰撞（`reject_draft` 违规假设 / 追加 `HUMAN_OVERRIDE` + evidence）后重跑同一 cycle 的 advance。**B/C/D FAIL → 记录 violations（回归告警），不单独阻断**——B-E3 只把 A（无解释重复）冻结为零容忍；B/C/D 是证据质量/分配可查询性问题，进入 advance 报告留痕。暂停在 advance 级：B3 `experiment run` 零改动（B4 不改 B3 冻结语义；pause 是周期边界 gate，不是运行禁令）。
- **BC-4 — 监控钩子**：advance 报告 = 派生视图（人读打印 + `--json`），断言摘要写入 `cycle_events.assertions`（事件留痕，可审计）；退化信号可查询（BLOCKED 记录 / `--dry-run` 的 A 结果）；`sf alpha cycle check` 保持人工触发不自动运行。
- **BC-5 — 与 B3 的边界**：B3 `check_cycle_monotonic` 保持 advisory（run 内 warning）；B4 advance 是 **HARD 单调的执行点**（cursor 持久化后 operator 治理有了依据）；advance 的 `cycle_start` 优先用 persisted boundary（可消除 B3 Code Review R3 记录的包含式单条重叠——B3 digest 的 run 内派生保留为快照语义）。
- **BC-6 — B 断言空周期-1 豁免（F6 修正）**：`check_exit_b` 在 cycle1 无判决时 **vacuous pass**（空集无引用义务）；实现 = 空 `cycle1_verdict_ids` 时提前返回 `ok`（一行守卫）；新增单测钉扎 + 既有 `test_cycle_correlation` / B2 collision parity 全绿证明零回归；顺带治愈 `sf alpha cycle check` 在 fresh/空 ledger 上的误报 FAIL。
- **BC-7 — 范围边界**：B4 v0.1 不做——token 成本调度 / priority planner（BE-8 挂账，依赖 provider 开放参数，留 B4.1 单独 ADR）；自动定时推进（无人周期，人类治理断点保留）；`experiment run` 级暂停联动；并发周期隔离（>1）；B5 Outcome Wiring / Bandit 回注。

## Alternatives Considered

- **A — 复用 LifecycleLedger 事件（synthetic hypothesis_id 记 cycle）**：拒绝——`lifecycle_events.hypothesis_id NOT NULL` + 状态词表冻结；cycle 是研究治理事实不是假设生命周期事实，塞入会污染 A2 冻结词表与"状态由事件重放派生"的纯语义。
- **B — 新表放进 LifecycleLedger DB**：拒绝——混合事实域，破坏单一职责（Ledger = hypothesis 生命周期真相）；B4 需要独立审计域。
- **C — 文件 / 环境变量 cursor**：拒绝——重启丢失、无审计、违反 append-only 纪律（Ledger 哲学）。
- **D — 自动定时器无人周期**：拒绝——B-E3 暂停策略要求人类治理断点；"自动推进"= operator 命令的显式化，不是无人定时器（B-E1"无人干预"指研究作者自动化，审批/治理仍是人）。
- **E — 首次 advance 跳过 A–D 全门**：拒绝——与蓝图"复用 M5 断言 A/B/C/D 做回归监控"矛盾；用 BC-6 空 cycle1 豁免（只豁免无引用义务的 B）替代，A/C/D 照常。

## Consequences

- **正面**：周期身份有持久真相源（cursor 可审计、可查询）；相关性退化有硬停点（BLOCKED 留痕 + 暂停）；B3 advisory 有了 B4 执行锚点；advance 全事件留痕（无 UPDATE）；F6 顺带修复 `cycle check` 空 ledger 误报。
- **代价**：新增一个 append-only 存储（B4 授权范围）；advance 同步门吞吐受人工解决碰撞节流；严格顺序推进（`n == cursor+1`）不允许跳空周期（空周期需显式 advance）。
- **风险**：boundary 语义混用改变 M5 断言语义 → B4-E4 parity 锁定；`cycle_events` 与 `lifecycle_events` 双账本一致性 → 由 advance 原子顺序（先校验后 append）保证，无需事务耦合；cursor 与 B3 advisory floor 两套数字并存 → BC-5 明确"advance 是 HARD 执行点、B3 warning 是 run 内提示"，不冲突。

## Migration Boundary

- **B4 范围内**：`cycle_events` store（`alpha_cycle.db`）+ `sf alpha cycle advance`（含 `--dry-run` / `--json`）+ 暂停 gate + B 断言空周期-1 豁免 + B4 退出门脚本（仿 `b3_exit_gate.py`）。
- **明确不做**：B5 Outcome Wiring / Bandit 回注；自动定时推进；`experiment run` 暂停联动；并发周期隔离（>1）；token 成本调度 / priority planner（B4.1）。
- **验证引擎零改动**（延续 A2/B3 冻结）；M5 A/C/D 断言零改动；B 断言仅加空 cycle1 豁免（一行守卫 + parity 测试锁定）。

## B4 验收标准（草案，待冻结）

1. **B4-E1 推进可用**：`sf alpha cycle advance` 单周期推进 → ADVANCED 事件 + cursor 前进；`--dry-run` 零写入（无 `alpha_cycle.db`、LifecycleLedger/EvaluationLedger/DraftStore 零增量）。
2. **B4-E2 单调硬门**：`advance --cycle` 非法格式拒绝；`<= cursor` 拒绝；`> cursor+1` 拒绝（顺序强制）；全部在产生任何写之前拒绝。
3. **B4-E3 相关性护栏**：跨周期无解释重复 → BLOCKED + cursor 不前进 + 后续 advance 被拒（暂停）；带 EXTENDS_PRIOR / HUMAN_OVERRIDE 解释 → ADVANCED；BLOCKED 后解决碰撞可重跑同 cycle advance 成功。
4. **B4-E4 零改动边界**：M5 A/C/D 断言语义零变化；B 断言空 cycle1 豁免由 parity 测试锁定（既有 cycle-1 seeded 用例全绿）；A2/B1/B2/B3 四退出门 subprocess 全绿。
5. **B4-E5 确定性**：固定 fixture + seed 下 advance 两次运行输出一致（报告归一化，仿 B3 退出门）。

## Approval Record

- **Status:** Approved for Issue Breakdown — v0.1（四项决议已确认，待 Issue Breakdown 评审）
- **自审（2026-08-04）：** 逐条评审见 `docs/audit/B4_adr_self_review.md`。
- **决议（2026-08-04，四项全确认）：** ① 严格顺序推进冻结（`n == cursor+1`，禁止跳空周期）；② B/C/D 只告警不暂停（暂停仅 A 断言 FAIL 触发，B-E3 零容忍）；③ Cycle Ledger 独立 DB（`alpha_cycle.db`）；④ persisted boundary 优先（B4 advance 用前次 ADVANCED 的 boundary 作 `cycle_start`，B3 run 内派生保留为快照语义）。见 `docs/implementation/B4_Issue_Breakdown.md`。
- **实施（2026-08-04, B4 Exit Gate PASS）：** I1–I7 全量落地。核心 = `cycle_ledger.py`（独立 append-only DB `alpha_cycle.db`，cursor 派生、懒加载零副作用，写入复用 `validate_cycle_id`）+ `cycle.py` `advance_cycle` / `AdvanceOutcome`（格式 → 单调硬门 `n == cursor+1` → `run_cycle_validation` 零复制复用 → A 判定 append；B/C/D 只告警；dry-run 零写入）+ `memory.py` `cycle_start_from_memories` 提升（S1）+ B 断言空 cycle1 豁免（BC-6）+ CLI `sf alpha cycle advance --dry-run/--json/--eval-db`。四项决议落地核对：① 严格顺序推进（`n == cursor+1` 写前拒绝，首周期 B3C-1）✓；② B/C/D 只告警（暂停仅 A FAIL 触发）✓；③ 独立 DB（append-only，无 UPDATE/DELETE）✓；④ persisted boundary 优先（cycle_start = 前次 ADVANCED.boundary；空周期 boundary 不变）✓。`scripts/b4_exit_gate.py` 9 项验收全绿——E1 推进可用 + CLI dry-run 零写入（无 `alpha_cycle.db`）/ E2 单调硬门写前零副作用 / E3 无解释重复 → BLOCKED + 暂停 + 解决重跑（append-only 无 delete/supersede）/ E4 A-D parity 直连 `run_cycle_validation` + B 豁免 + a2/b1/b2/b3 四退出门 subprocess 回归 / E5 确定性（两次运行 checks 一致）。B4 定向 64 passed（4 文件）；B3 定向 43 passed；M1 定向 56 passed。报告见 `docs/audit/B4_exit_gate_report.md`，实施记录见 `docs/implementation/B4_Implementation_Log.md`；合入前 Code Review 已关闭（必须修复 2 项：报告中文损坏 + docstring 占位符；应该修复 3 项：cycle_id 校验复用 / rmtree 守卫 / 单次查询；全部修复并复验），见 `docs/audit/B4_code_review_closure.md`。