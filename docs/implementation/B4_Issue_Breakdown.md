# B4 Issue Breakdown

> **Status: Approved for Planning — v0.1（颗粒度评审）**
> **Freeze:** ADR-0504 v0.1（四项决议已确认：严格顺序推进 / B·C·D 只告警 / Cycle Ledger 独立 DB / persisted boundary 优先）· Issue Breakdown v0.1（7 issues, approved；四项颗粒度决议已确认）
> **前置材料:** `docs/B_Autonomous_Alpha_Operating_System.md`（B4）、`docs/adr/0504-continuous-learning-loop.md`（v0.1）、`docs/audit/B4_adr_self_review.md`
> **范围:** 仅 B4（Continuous Learning Loop：Cycle Ledger + `sf alpha cycle advance` + 相关性护栏 + 暂停 gate + B4 退出门）。M5 A/C/D 断言零改动；B3 `experiment run` 零改动；B5 Outcome Wiring / Bandit 回注、自动定时推进、并发周期隔离（>1）、token 成本调度 / priority planner（B4.1）明确不在本 breakdown 内。
> **契约来源:** ADR-0504 的 BC-1 ~ BC-7 + B4-E1 ~ E5 验收。

## 0. 已冻结决议（承接 ADR Approval Record）

- **BC-1** Cycle Ledger 独立 DB（`alpha_cycle.db`，append-only，cursor 派生）。
- **BC-2** `sf alpha cycle advance --cycle B3C-<n>`：格式校验 → 单调硬门（无 cursor 接受 `B3C-1`；有 cursor 要求 `n == cursor+1`）→ `run_cycle_validation(cycle_start=前次 ADVANCED.boundary)` → A PASS：append ADVANCED；A FAIL：append BLOCKED。
- **BC-3** 暂停仅由 A 断言触发（B-E3 零容忍）；B/C/D FAIL 只记录 violations（告警），不阻断。
- **BC-5** persisted boundary 优先；首次无 cursor → boundary=None 单周期退化。
- **BC-6** `check_exit_b` 空周期-1 豁免（vacuous pass）——F6 实证缺陷的修正。
- **S1** `_cycle_start_from_memories` 从 `experiment.py` 提升为 `memory.py` 公共函数（零复制）。

## 1. 目标

把 ADR-0504 的 7 项冻结决策拆成可执行 issue。每个 issue 含：关联契约、范围（引用文件）、验收标准（可测）、新增/受影响测试、依赖。硬约束：**Cycle Ledger 是唯一新存储**（append-only）；M5 A/C/D 断言零改动；B3 `experiment run` / B3 零写入语义零改动；advance 的写路径只有 `cycle_ledger.append`；`--dry-run` 零写入（不产生 `alpha_cycle.db` 文件）。

## 2. Issue 列表

### Track A — 基元（Primitives）

#### B4-I1: B 断言空周期-1 豁免 + cycle_start helper 提升
- **契约:** BC-6 / S1 / B4-E4（M5 A/C/D 零改动；B 豁免 parity 锁定）
- **范围:**
  - `cycle.py` `check_exit_b`：空 `cycle1_verdict_ids` 时提前返回 `ok`（一行守卫，空集无引用义务）；
  - `experiment.py._cycle_start_from_memories` 迁至 `memory.py` 为公共 `cycle_start_from_memories`（与 `cycle_digest` 同族）；`experiment.py` 改为引用（行为零变化）；
  - 受影响引用同步更新：`tests/test_experimenter_round.py`（import）、`scripts/b3_exit_gate.py`（check_e4 import），改后重跑 B3 定向 + 退出门。
- **验收:** 空 cycle1 → B ok；既有 5 个 `TestExitB` 用例全绿（带 cycle-1 语义不变）；`cycle_start_from_memories` 从 `memory.py` 导入，无跨模块私有引用；B3 退出门仍 9/9。
- **测试:** `test_cycle_correlation.py` 新增空 cycle1 用例；既有 + B3 定向全绿。
- **依赖:** 无（P1 先行）。
- **风险:** 低（一行守卫 + 移动；B3 退出门复验兜底）。

#### B4-I2: CycleLedger store（独立 DB）
- **契约:** BC-1 / S2（schema：`id / cycle_id / cycle_start(输入) / boundary(输出) / status / assertions(JSON) / advanced_at`）；dry-run 零写入前提
- **范围:** 新模块 `src/sigforge/layer7_evolution/alpha/cycle_ledger.py`：
  - `CycleLedger`（SQLite append-only，`alpha_cycle.db`）：`append(event)` / `cursor()`（最新 ADVANCED 的 cycle_id；无 → None）/ `events()` / `latest_by_status(status)`；
  - `status ∈ {ADVANCED, BLOCKED}`（受控词表，模块常量）；`cycle_id` 复用 `B3C-<n>` 格式（写入时校验）；
  - **懒加载零副作用**（DraftStore 同型）：构造只持有路径，读不存在文件返回空（不建文件），`append` 才建库——`--dry-run` 可保证无 `alpha_cycle.db` 文件产生（S3）。
- **验收:** 构造零副作用（无文件）；空库 `cursor() is None`；append ADVANCED 后 cursor 前进；append BLOCKED 不推进 cursor；无 UPDATE / DELETE 通道；非法 status / cycle_id 写入拒绝。
- **测试:** `test_cycle_ledger.py`（append-only / cursor 派生 / 懒加载 / 词表）。
- **依赖:** 无（可与 I1 并行）。
- **风险:** 低。

### Track B — 编排（Orchestration）

#### B4-I3: advance 编排（推进 + 护栏 + 暂停）
- **契约:** BC-2 / BC-3 / BC-5 / B4-E2 / B4-E3
- **范围:** `cycle.py` 新增 `advance_cycle(*, registry, cycle_ledger, evaluation, cycle_id, ..., dry_run=False) -> AdvanceOutcome`（与 `run_cycle_validation` 同域，不复制）：
  - ① 格式校验（复用 `validate_cycle_id`）；② 单调硬门（无 cursor → 接受 `B3C-1`；有 cursor → 要求 `n == cursor+1`，否则写前拒绝）；③ `cycle_start = 前次 ADVANCED.boundary`（无 → None），调用 `run_cycle_validation`（A–D 全跑）；④ A ok → append `ADVANCED`（`boundary = cycle_start_from_memories(validation memories)`）；A fail → append `BLOCKED`（cursor 不前进）；B/C/D fail → 仅写入 `assertions` violations（不阻断）；
  - `dry_run=True`：①②③ 全跑 + 返回 `AdvanceOutcome`，零 append。
- **验收:** 首次 B3C-1 → ADVANCED + boundary 派生；B3C-2 正常；重复 / 跳号（`<= cursor`、`> cursor+1`）→ 写前拒绝（零 append、非 0 结果）；无解释重复 → BLOCKED + cursor 不动 + 同 cycle 重跑（解决后）→ ADVANCED；EXTENDS_PRIOR 解释 → ADVANCED；B/C/D fail 场景 → ADVANCED 且 assertions 含 violations；`dry_run` 零 append。
- **测试:** `test_cycle_advance.py`（门 / 护栏 / 重跑 / dry-run / 确定性）。
- **依赖:** I1（B 豁免）、I2（CycleLedger）。
- **风险:** 中（boundary 语义 + M5 断言复用——parity 由既有 cycle 测试锁定）。

### Track C — 表面层（Surface）

#### B4-I4: `sf alpha cycle advance` CLI
- **契约:** BC-2 / S3 / B4-E1 / B4-E2（dry-run 零写入：无 `alpha_cycle.db`、LifecycleLedger / EvaluationLedger / DraftStore 零增量；退出码 0 成功 / 非 0 拒绝）
- **范围:** `cli/alpha.py`：既有 `cycle` parser 下新增 `advance` 子命令（`--cycle` 必填 / `--dry-run` / `--json` / `--data-dir` / `--eval-db`，与 `cycle check` 同型）；dispatch 分支；`cmd_alpha_cycle_advance`（薄层：装配 → `advance_cycle` → 输出；dry-run 不构造写路径）。
- **验收:** `advance --cycle B3C-1` → ADVANCED + 退出 0；`--dry-run` 前后行数不变 + 无 `alpha_cycle.db`；非法格式 / 跳号 / 重复 → 非 0 且写前拒绝；`--json` 输出 `AdvanceOutcome`。
- **测试:** `test_cli_cycle_advance.py`（dry-run 零写入 / 冒烟 / 退出码 / W2 无关守卫：advance 无 approve_draft）。
- **依赖:** I3。
- **风险:** 低（CLI 薄层）。

### Track D — 退出门与收尾（Gate & Docs）

#### B4-I5: B4 退出门脚本 + 报告
- **契约:** B4-E1 ~ E5（v0.1 验收全 5 条）
- **范围:** `scripts/b4_exit_gate.py`（仿 `scripts/b3_exit_gate.py` 结构）：固定种子 fixture（复用既有 builtins + B3 风格 `open_interest` 全周期 + 跨周期碰撞双路径）→ 断言：
  - E1 推进可用：单周期 advance → ADVANCED + cursor 前进；`--dry-run` 零写入（无 `alpha_cycle.db`、Ledger 行数不变，含 CLI 子进程）；
  - E2 单调硬门：`<= cursor` / `> cursor+1` / 非法格式全拒且写前零副作用；
  - E3 相关性护栏：B3C-2 无解释重复（同 source+regime 无 lineage）→ BLOCKED + cursor 不动 + 后续 advance 被拒；带 EXTENDS_PRIOR 解释 → ADVANCED；BLOCKED 后解决可重跑同 cycle 成功；
  - E4 零改动边界：M5 A/C/D parity（与 `run_cycle_validation` 直接对比）+ B 豁免 + `a2 / b1 / b2 / b3` 四退出门 subprocess 全绿 + M1/B3 定向；
  - E5 确定性：两次运行 checks 完全一致（报告归一化）。
  - 输出 `docs/audit/B4_exit_gate_report.md` + JSON。
- **验收:** 脚本确定性（两次运行输出一致）；全部断言 PASS 才退出码 0。
- **依赖:** I1–I4 / I6。
- **风险:** fixture 漂移——复用既有基线，不新建合成数据。

#### B4-I6: 测试套件贯穿
- **契约:** 全部 BC；B4-E1 / E2 / E3 / E5
- **范围:** 各 issue 单测 + 零写入断言（dry-run 无 `alpha_cycle.db` / 超限拒绝零副作用）+ parity 断言（B 豁免 ↔ 既有 cycle 语义；A/C/D ↔ `run_cycle_validation`）+ 双路径断言（无新持久化文件；advance 写路径只有 `cycle_ledger.append`——静态审查清单）。
- **验收:** 定向测试全绿；无新增持久化文件（除 `alpha_cycle.db` 本身）。
- **依赖:** I1–I5。
- **风险:** 低。

#### B4-I7: 文档与 CLI 帮助
- **契约:** 全部
- **范围:** `sf alpha cycle advance --help` 文案（与子命令一致）；ADR-0504 Approval Record 补实施结论（含四项决议落地核对）；`docs/implementation/B4_Implementation_Log.md`（仿 B3 风格）。
- **验收:** 帮助文本与实际子命令一致；ADR 状态流转正确。
- **依赖:** I4。
- **风险:** 低。

## 3. 依赖与执行顺序

```
P0（基线：a2 / b1 / b2 / b3 退出门全绿，不新建）
  ↓
I1（B 豁免 + helper 提升）→ I2（CycleLedger store）
  ↓
I3（advance 编排）→ I4（CLI advance）
  ↓
I5（B4 退出门，依赖 I6 断言）· I6（测试贯穿）· I7（文档）
```

建议批次：**P1**（I1 + I2）→ **P2**（I3 + I4）→ **P3**（I5 + I6 + I7）→ B4 退出门。

## 4. B4-E 退出门判定（对齐 ADR 验收 1–5）

1. 推进可用（B4-E1）：`sf alpha cycle advance` 单周期 → ADVANCED 事件 + cursor 前进；`--dry-run` 零写入（无 `alpha_cycle.db`，Ledger / EvaluationLedger / DraftStore 行数不变）。
2. 单调硬门（B4-E2）：非法格式 / `<= cursor` / `> cursor+1` 全拒；写前零副作用。
3. 相关性护栏（B4-E3）：跨周期无解释重复 → BLOCKED + cursor 不前进 + 后续 advance 被拒；带解释（EXTENDS_PRIOR / HUMAN_OVERRIDE）→ ADVANCED；解决碰撞可重跑同 cycle 成功。
4. 零改动边界（B4-E4）：M5 A/C/D 语义零变化（parity）；B 断言空 cycle1 豁免由测试锁定；A2 / B1 / B2 / B3 四退出门 subprocess 全绿。
5. 确定性（B4-E5）：固定 fixture + seed 两次运行输出一致。

## 5. 颗粒度决议（2026-08-04 确认，已冻结）

- **① advance 落点（确认）**：`advance_cycle` 放 `cycle.py`（与 `run_cycle_validation` 同域，`AdvanceOutcome` 同文件）；`cycle_ledger.py` 只管存储。
- **② BLOCKED 重跑（确认）**：不限制次数（append-only 审计，每次重跑留痕；operator 治理）。
- **③ 空周期推进（确认）**：B3C-2 无任何新活动时 advance → A/C/D vacuous + B 豁免 → ADVANCED；**不设置"必须有新假设/新活动"门槛**（boundary 不变，可顺滑跳过空周期）。
- **④ `--eval-db`（确认）**：与 `cycle check` 同型，默认 `data/sigforge_evaluation.db`。