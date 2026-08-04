# B4 Implementation Plan

> **Status: Draft for Review — v0.1**
> **Freeze:** B v0.1 · ADR-0504 v0.1（四项决议）· Issue Breakdown v0.1（7 issues, approved；四项颗粒度决议）
> **范围:** B4（Cycle Ledger `alpha_cycle.db` + `sf alpha cycle advance` + 相关性护栏 / 暂停 gate + B4 退出门）。M5 A/C/D 断言零改动（B 仅空 cycle1 豁免）；B3 `experiment run` / B3 零写入语义零改动；B5 Outcome Wiring / Bandit 回注、B4.1（token 成本 / priority planner）、自动定时推进、并发周期隔离（>1）明确不在本计划内。
> **评审点（本计划冻结四项颗粒度决议 + 两项实现决策）：** ① `advance_cycle` 落点 `cycle.py`（与 `run_cycle_validation` 同域，`AdvanceOutcome` 同文件）；② BLOCKED 重跑不限制次数；③ 空周期 vacuous pass → ADVANCED（无"必须有新活动"门槛，boundary 不变）；④ CLI `--eval-db` 与 `cycle check` 同型（默认 `data/sigforge_evaluation.db`）；⑤ CycleLedger **懒加载零副作用**（构造只持路径，读空返回空，append 才建文件——dry-run 保证无 `alpha_cycle.db`）；⑥ `advance_cycle` 写路径**只有 `cycle_ledger.append`**（A 判定 BLOCKED/ADVANCED；B/C/D 只写 violations 不阻断）。

## 1. 实施总则

- **TDD**：每个 issue 先写失败测试，再实现，再绿（延续仓库强测试文化）。
- **Parity-first**：A/C/D 断言直接复用 `run_cycle_validation`（`cycle.py:315`），退出门对比语义零变化；B 豁免 = 一行守卫，既有 5 个 `TestExitB` 用例全绿锁定。
- **零复制**：`advance_cycle` 复用 `validate_cycle_id` / `check_cycle_monotonic` 语义（硬门版）/ `run_cycle_validation` / `cycle_start_from_memories`（提升后），不复制任何 M5 / B3 逻辑。
- **唯一新存储**：`alpha_cycle.db`（append-only，无 UPDATE / DELETE 通道）；其余写入仍走既有通道。
- **dry-run 零写入**：`--dry-run` 不产生 `alpha_cycle.db` 文件（懒加载 store）、LifecycleLedger / EvaluationLedger / DraftStore 零增量（行数断言）。
- **确定性**：固定 fixture + seed；advance 报告归一化（去 pytest 耗时，仿 B3 退出门）。
- **范围纪律**：不碰 M5 A/C/D / B3 `experiment run` / Gate 语义；不引入周期字段进 LifecycleLedger。
- 测试命令统一定向文件 + 独立进程退出脚本；**不跑完整 pytest**（网络 / LLM / ccxt 挂起约束）。

## 2. 里程碑与相位

| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认（a2 / b1 / b2 / b3 四退出门全绿） | — | S | 四门仍绿；fixture 固定 |
| P1 | B 豁免 + helper 提升 + CycleLedger store | I1, I2 | M | B3 退出门复验 9/9；新基元测试绿；无新写路径（除 cycle_ledger.append） |
| P2 | advance 编排 + CLI | I3, I4 | M | 编排 / CLI 测试绿；dry-run 零写入断言 |
| P3 | 退出门 + 测试贯穿 + 文档 | I5, I6, I7 | M | `b4_exit_gate.py` 全绿 + 报告落盘 |

## 3. 相位实施明细

### P0 — 基线确认（不新建基线文件）

- **动作:** 跑 `scripts/a2_exit_gate.py` / `b1_exit_gate.py` / `b2_exit_gate.py` / `b3_exit_gate.py` 确认全绿；B4 fixture 从既有派生（B3 风格 `open_interest` 全周期 + M5 `test_cycle_correlation` 的 cycle-1 seeded 装配族），不新建合成数据。
- **产物:** 无新基线文件。
- **验收:** 四退出门绿；fixture 固定（假设集 + IC 种子 + 时序断言）。

### P1 — 基元（I1 → I2）

- **I1 (S):** 
  - `cycle.py` `check_exit_b`：空 `cycle1_verdict_ids` 时提前 `return ExitCheck(name="b_provenance_reference", ok=True, detail={"cycle1_verdict_ids": []})`（空集无引用义务，BC-6）；既有 cycle-1 语义分支零改动；
  - `experiment.py._cycle_start_from_memories` 迁至 `memory.py` 为公共 `cycle_start_from_memories`（与 `cycle_digest` 同族）；`experiment.py` 改为引用（行为零变化）；
  - 受影响引用同步：`tests/test_experimenter_round.py`（`TestCycleStartDerivation` import）、`scripts/b3_exit_gate.py`（check_e4 import）→ 改后重跑 B3 定向（43）+ B3 退出门（9/9）。
  - 测试: `test_cycle_correlation.py` 新增空 cycle1 用例（fresh registry → B ok）。
- **I2 (M):** 新模块 `src/sigforge/layer7_evolution/alpha/cycle_ledger.py`——`CycleLedger`（SQLite append-only）：
  - schema：`cycle_events(id INTEGER PK AUTOINCREMENT, cycle_id TEXT NOT NULL, cycle_start TEXT, boundary TEXT, status TEXT NOT NULL, assertions TEXT NOT NULL DEFAULT '{}', advanced_at TEXT NOT NULL)` + `idx_cycle_id`；
  - `status ∈ {ADVANCED, BLOCKED}`（受控词表常量）；`cycle_id` 写入前校验 `B3C-<n>`（复用 `validate_cycle_id`）；`assertions` 为 JSON 文本（A–D 摘要 + violations）；
  - API：`append(event) -> int`（唯一写通道）/ `cursor() -> str | None`（最新 ADVANCED 的 cycle_id；无 → None）/ `latest_advanced() -> dict | None`（含 boundary）/ `events(cycle_id=None) -> list` / `count()`；
  - **懒加载**（DraftStore 同型）：`__init__` 只持路径；`_connect` 惰性建库；读不存在文件返回空；`append` 才 `mkdir + CREATE TABLE`；
  - 无 UPDATE / DELETE 公开通道。
  - 测试: `test_cycle_ledger.py`（append-only / cursor 派生 / 懒加载零副作用 / 词表与格式校验 / BLOCKED 不推进 cursor）。
- **退出 Gate:** B3 退出门复验 9/9；`test_cycle_correlation` + `test_cycle_ledger` 绿；M1 定向零 diff。

### P2 — 编排 + CLI（I3 → I4）

- **I3 (M):** `cycle.py` 新增 `AdvanceOutcome`（frozen dataclass：`cycle_id / cursor_before / cursor_after / cycle_start / report / status(ADVANCED|BLOCKED|REJECTED) / assertions / appended(bool)`）+ `advance_cycle(*, registry, cycle_ledger, evaluation, lifecycle_ledger=None, cycle_id, dry_run=False) -> AdvanceOutcome`：
  - ① 格式校验：`validate_cycle_id(cycle_id)`（非法 → REJECTED，写前）；
  - ② 单调硬门：`cursor() is None` → 要求 `cycle_id == "B3C-1"`；否则要求 `n == cursor_n + 1`（`<= cursor` / `> cursor+1` → REJECTED，写前零副作用）；
  - ③ `cycle_start = latest_advanced()["boundary"]`（无 ADVANCED → None）；`report = run_cycle_validation(registry, lifecycle_ledger=..., evaluation_ledger=evaluation, cycle_start=cycle_start)`（A–D 全跑，直接复用）；
  - ④ A ok → `status=ADVANCED`，append（`boundary = cycle_start_from_memories(report 所用 memory view)`，空周期 → None 不变）；A fail → `status=BLOCKED`，append（`boundary` 空）；B/C/D fail → `assertions` 写入 violations（不阻断）；
  - `dry_run=True`：①②③④ 全算，`appended=False`，零 append（懒加载读）；
  - 重跑：BLOCKED 后同 cycle（`n == cursor+1` 仍成立）可重跑，不限制次数。
  - 测试: `test_cycle_advance.py`（首次推进 / 顺序硬门写前拒绝 / 无解释重复 → BLOCKED + 暂停 / EXTENDS 解释 → ADVANCED / 重跑解决 / B·C·D 只告警 / dry-run 零 append / 空周期 vacuous pass）。
- **I4 (S):** `cli/alpha.py` 既有 `cycle` parser 新增 `advance` 子命令——`--cycle`（必填，`B3C-<n>`）/ `--dry-run` / `--json` / `--data-dir` / `--eval-db`（默认 `data/sigforge_evaluation.db`，与 `cycle check` 同型）；`cmd_alpha_cycle_advance`（薄层：`_load_registry` → 装配 CycleLedger + EvaluationLedger → `advance_cycle` → 输出；退出码 0 成功 / 1 REJECTED 或 BLOCKED）；dispatch 分支。
  - 测试: `test_cli_cycle_advance.py`（dry-run 零写入——无 `alpha_cycle.db` + Ledger/EvaluationLedger 行数不变；冒烟；退出码语义；`--json`）。
- **退出 Gate:** `test_cycle_advance` + `test_cli_cycle_advance` 绿；dry-run 零写入断言；M5 A/C/D parity 对比绿。

### P3 — 退出门 + 测试贯穿 + 文档（I5 → I6 → I7）

- **I5 (M):** `scripts/b4_exit_gate.py` + `docs/audit/B4_exit_gate_report.md`（仿 `b3_exit_gate.py` 结构）：
  - fixture：B3C-1 全周期（`open_interest` directive + `approve_draft(author_of_record="reviewer")` 注入 + `validate_step`）→ H06/H07 passed → `advance --cycle B3C-1` → ADVANCED（boundary 派生）；B3C-2 无解释重复（同 source+regime 无 lineage）→ advance → BLOCKED + 暂停（后续 B3C-3 advance 被拒）；解决（reject 违规 / 带 EXTENDS_PRIOR 重新生成）→ 重跑 B3C-2 → ADVANCED；
  - 断言 B4-E1~E5：E1 推进可用（含 CLI 子进程 dry-run 零写入：无 `alpha_cycle.db` + 行数不变）/ E2 单调硬门写前拒绝 / E3 护栏 + 暂停 + 重跑 / E4 零改动边界（A/C/D parity + B 豁免 + `a2/b1/b2/b3` 四退出门 subprocess + M1/B3 定向）/ E5 确定性（两次运行 checks 一致，报告归一化）；
  - 输出 `docs/audit/B4_exit_gate_report.md` + JSON；全 PASS 才退出码 0。
  - 测试: 脚本自检（固定 fixture）。
- **I6 (S):** 测试贯穿——各 issue 单测 + 零写入断言（dry-run 无 `alpha_cycle.db` / 超限拒绝零副作用）+ parity 断言（A/C/D ↔ `run_cycle_validation`；B 豁免 ↔ 既有 cycle 语义）+ 双路径审查清单（advance 写路径只有 `cycle_ledger.append`；无新持久化文件除 `alpha_cycle.db`）。
- **I7 (S):** 文档——`sf alpha cycle advance --help` 文案；ADR-0504 Approval Record 补实施结论（四项决议落地核对）；`docs/implementation/B4_Implementation_Log.md`（仿 B3 风格）。
- **退出 Gate（B4 DoD）:** 见 §6；`b4_exit_gate.py` 全绿。

## 4. 测试执行顺序

1. **P0 先跑四门基线**（a2 / b1 / b2 / b3 exit gate）——任何 B4 实现前的硬前置。
2. P1 定向（`test_cycle_correlation` + `test_cycle_ledger`）+ B3 定向复验（`test_experiment_*` / `test_cli_experiment`）+ B3 退出门 9/9。
3. P2 跑 `test_cycle_advance` + `test_cli_cycle_advance`。
4. P3 收尾：`test_cli_cycle_advance` → `b4_exit_gate.py` + 四退出门回归 + M1/B3 定向回归。
5. **不跑完整 pytest**（网络 / LLM / ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| M5 A/C/D 语义漂移（B4 最大风险点） | 高 | advance 直接复用 `run_cycle_validation`（零复制）；A/C/D parity 对比测试；B 豁免一行守卫 + 既有 5 用例全绿 |
| `cycle_events` 与 `lifecycle_events` 双账本一致性 | 中 | advance 原子顺序（先校验后 append）；cursor 只读派生；append-only 无 UPDATE |
| dry-run 零写入被破坏 | 高 | 懒加载 store（读空不建文件）+ 无 `alpha_cycle.db` 断言 + CLI 子进程验证 |
| 暂停 gate 被绕过（跳号 / 重复） | 中 | 单调硬门 `n == cursor+1` 写前拒绝（含 CLI 退出码） |
| boundary 语义混用（persisted vs run 内派生） | 中 | BC-5 冻结 persisted 优先；空周期 boundary 不变；parity 测试锁定 |
| helper 提升破坏 B3（import 漂移） | 中 | I1 同步更新 3 处引用 + B3 退出门复验 9/9 |
| 范围膨胀（B5 / B4.1 / experiment run 联动） | 高 | 范围纪律显式列出；Review Trigger 流程 |

## 6. 定义完成（B4 DoD）

- [ ] P0 基线确认（a2 / b1 / b2 / b3 退出门仍绿；fixture 固定）
- [ ] B 断言空 cycle1 豁免 + `cycle_start_from_memories` 提升（I1；B3 退出门复验 9/9）
- [ ] CycleLedger store（I2：懒加载零副作用 + cursor 派生 + append-only）
- [ ] `advance_cycle`（I3：顺序硬门 + A 判定 + B·C·D 只告警 + 重跑 + dry-run）
- [ ] `sf alpha cycle advance` CLI（I4：dry-run 零写入 + 退出码语义）
- [ ] `scripts/b4_exit_gate.py` 全绿 + `docs/audit/B4_exit_gate_report.md` 完整（I5）
- [ ] 零写入 / parity / 双路径断言全绿（I6）
- [ ] 文档与 CLI 帮助（I7）
- [ ] M5 A/C/D 断言零改动（parity）；B3 `experiment run` 零改动；唯一新存储 = `alpha_cycle.db`

## 7. B4 之后（衔接简表，不在本计划内）

- **B4.1**：token 成本调度 / priority planner（BE-8 挂账）；skip-gap 放宽（跳空周期）；`experiment run` 暂停联动（pause 传播到 run 级）。
- **B5 Outcome Wiring**：真实结果 → Bandit 回注；Strategy Implementation / Execution Policy（Hypothesis ≠ Strategy ≠ Bandit Arm）。
- **自动审批：** 永不。**自动交易：** 永不。**并发周期隔离（>1）：** 需 cycle 隔离 ADR。