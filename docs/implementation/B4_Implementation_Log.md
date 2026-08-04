# B4 Implementation Log — Continuous Learning Loop

> **Status:** Implementation Complete (I1–I7) — 合入前 Code Review 已关闭（见 `docs/audit/B4_code_review_closure.md`）
> **Basis:** ADR-0504 v0.1（BC-1..BC-7，四项决议）· `docs/implementation/B4_Issue_Breakdown.md` v0.1（7 issues, approved；四项颗粒度决议）· `docs/implementation/B4_Implementation_Plan.md` v0.1
> **Exit Gate:** `scripts/b4_exit_gate.py` 9/9 PASS（2026-08-04，确定性两次运行 checks 一致）— 报告 `docs/audit/B4_exit_gate_report.md`

## 1. 范围与边界（冻结）

- B4 = **周期治理真相源 + 显式推进闸门**，不是新验证引擎：`advance_cycle` 只组合既有原语——`validate_cycle_id`（格式）→ 单调硬门（`n == cursor+1`）→ `run_cycle_validation`（M5 A–D 零复制复用）→ A 判定 append（BC-2）。
- **Cycle Ledger 独立 DB（BC-1）**：`alpha_cycle.db` append-only（无 UPDATE / DELETE 通道）；`status ∈ {ADVANCED, BLOCKED}`；cursor = 最新 ADVANCED 事件（派生）；BLOCKED 重跑不限制次数（每次留痕）。
- **暂停仅 A 触发（BC-3）**：A 断言 FAIL → BLOCKED + cursor 不动 + 后续 advance 被拒（B-E3 零容忍）；B/C/D FAIL 只记 violations 告警，不阻断。
- **persisted boundary 优先（BC-5）**：cycle_start = 前次 ADVANCED 的 boundary（首周期无 cursor → None 单周期退化）；boundary = 循环结束后 `cycle_start_from_memories` 派生；空周期 vacuous pass → ADVANCED、boundary 不变（BC-6 空 cycle1 豁免 + 颗粒度决议③）。
- **唯一新存储** = `alpha_cycle.db`；M5 A/C/D 断言零改动（parity）；B3 `experiment run` / 零写入语义零改动；`--dry-run` 零写入（懒加载 store，不产生 `alpha_cycle.db`）。
- **Hypothesis ≠ Strategy ≠ Bandit Arm**（B2/B3 边界延续）：advance 不触碰 Bandit；B5 Outcome Wiring / 回注、自动定时推进、并发周期隔离（>1）、token 成本调度（B4.1）明确不在 B4 内。

## 2. 交付物（文件地图）

| Issue | 实现 | 测试 |
|---|---|---|
| I1 B 豁免 + helper 提升（BC-6/S1） | `cycle.py` `check_exit_b` 空 `cycle1_verdict_ids` 提前返回 ok（一行守卫）；`cycle_start_from_memories` 从 `experiment.py` 提升至 `memory.py`（公共，`experiment.py` 2 处改引用） | `tests/test_cycle_correlation.py`（TestExitBVacuousEmptyCycle1 2 例）+ B3 定向复验 |
| I2 CycleLedger store（BC-1/S2） | `src/sigforge/layer7_evolution/alpha/cycle_ledger.py`（懒加载零副作用 + cursor 派生 + 词表 + 写入复用 `validate_cycle_id`） | `tests/test_cycle_ledger.py`（18 例） |
| I3 advance 编排（BC-2/3/5） | `cycle.py` `AdvanceOutcome`（frozen dataclass）+ `advance_cycle`（顺序硬门 → 前次 ADVANCED.boundary → `run_cycle_validation` → A 判定 append；B·C·D 只告警；dry-run 零 append） | `tests/test_cycle_advance.py`（14 例） |
| I4 CLI `sf alpha cycle advance` | `src/sigforge/cli/alpha.py`（`cmd_alpha_cycle_advance` + parser + dispatch；`--cycle` 必填 / `--dry-run` / `--json` / `--data-dir` / `--eval-db` 与 `cycle check` 同型） | `tests/test_cli_cycle_advance.py`（6 例） |
| I5 退出门 + 报告 | `scripts/b4_exit_gate.py` | 自检 9 项 + `docs/audit/B4_exit_gate_report.md` |
| I6 测试贯穿 | 零写入 / parity / 双路径断言（见 §4） | 见上 |
| I7 文档 | 本记录 + ADR-0504 Approval Record 补实施结论 + CLI `cycle advance --help` | — |

## 3. 关键实现事实

- **CycleLedger 懒加载零副作用**（颗粒度决议⑤）：构造只持有路径；读缺失文件返回空（不建库）；`append` 是唯一建库/写通道 → `--dry-run` 保证无 `alpha_cycle.db`。schema = `cycle_events(id PK, cycle_id, cycle_start, boundary, status, assertions JSON, advanced_at)` + `idx_cycle_events_status`。写入校验复用 `experiment.validate_cycle_id`（B3C-<n>，n ≥ 1）+ 受控词表。
- **advance 写前拒绝**：格式 / 单调（`n == cursor+1`，首周期必须 `B3C-1`）在产生任何副作用前完成（REJECTED）；超限/非法 → 退出码 1。最新 ADVANCED 事件只查询一次（`latest_by_status`），`cursor_before` 由其派生。
- **A 判定 append 原子顺序**：A PASS → `ADVANCED`（boundary = 派生的循环结束边界；空周期不变）；A FAIL → `BLOCKED`（cursor 不动）。B/C/D FAIL 写入 `assertions` violations（告警），永不阻断（BC-3）。
- **BLOCKED 解决路径（E3 实证）**：无解释重复 `H08` → BLOCKED；append 带 `timestamp < BOUNDARY` 的 killed 事件（"concluded"）→ `restore_from_ledger` 重投影 → 重跑同 cycle ADVANCED。B4 v0.1 无 delete/supersede 通道。
- **CLI 薄层**：`EvaluationLedger` 函数内导入且仅 `eval_path.exists()` 时构造（dry-run 零副作用）；退出码 0 成功 / 1 REJECTED 或 BLOCKED；`--json` 输出 `AdvanceOutcome.to_dict()`（含完整 A-D report）。
- **确定性**：固定种子 fixture（M5 seeded family + B3 风格 `open_interest` 全周期）；报告归一化 pytest summary（去耗时）后两次运行 checks 完全一致。

## 4. 验证汇总（I6 测试贯穿）

- B4 定向测试 **64 passed**（4 文件：cycle_correlation 26 / cycle_ledger 18 / cycle_advance 14 / cli_cycle_advance 6），含：
  - 零写入断言：`--dry-run` 无 `alpha_cycle.db` 文件（含 CLI 子进程）+ Ledger/EvaluationLedger/DraftStore 行数不变；超限拒绝零副作用；
  - parity 断言：A/C/D ↔ `run_cycle_validation` 直连对比（字段级 + check 名）；B 空 cycle1 豁免 ↔ 既有 cycle-1 语义（5 个 TestExitB 用例全绿）；
  - 双路径断言：advance 写路径只有 `cycle_ledger.append`；唯一新持久化文件 = `alpha_cycle.db`；
  - W2 守卫：advance / CLI 无 `approve_draft` 调用（研究治理归人，延续 B3）。
- 回归：M1 定向 7 文件 **56 passed**；B3 定向 7 文件 **43 passed**；A2/B1/B2/B3 四退出门 subprocess 全绿。
- `scripts/b4_exit_gate.py` 9 项全绿：E1（推进可用 + CLI dry-run 零写入）/ E2（单调硬门写前拒绝）/ E3（无解释重复 → BLOCKED + 暂停 + 解决重跑 + EXTENDS_PRIOR 放行）/ E4（A-D parity + B 豁免 + 四退出门回归）/ E5（确定性）/ M1·B3·B4 定向 + 四门 subprocess；报告 `docs/audit/B4_exit_gate_report.md`。

## 5. 合入前 Code Review 处置

- **合入前 Code Review（2026-08-04）：** 见 `docs/audit/B4_code_review_closure.md`。必须修复 2 项（M1 报告中文损坏 / M2 docstring 占位符损坏，均已修复）；应该修复 3 项（S1 cycle_id 校验复用 `validate_cycle_id` / S2 退出门 rmtree 路径守卫 / S3 advance 单次查询），均已修复并复验。复验：B4 定向 64 passed + B3 定向 43 passed + M1 定向 56 passed + 退出门 9/9 PASS。
- 遗留观察（不阻塞 B4）：a2/b1/b2/b3 四退出门共享无保护 `rmtree(data_dir)` 模式（R1，留待统一治理）；B5 Outcome Wiring / Bandit 回注；自动定时推进；`experiment run` 暂停联动；并发周期隔离（>1）；token 成本调度 / priority planner（B4.1）。

## 6. 范围纪律确认

- 未触碰 A2 M1 验证引擎（parity 零 diff）；M5 A/C/D 断言零改动；B 断言仅加空 cycle1 一行守卫（BC-6）。
- 未引入自动批准（W2 保持）；未设计 B5 / 自动推进 / 并发周期隔离；唯一新存储 = `alpha_cycle.db`。