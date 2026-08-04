# B3 Implementation Plan

> **Status: Draft for Review — v0.1**
> **Freeze:** B v0.1 · ADR-B3 v0.3（BF-1 决议）· Issue Breakdown v0.1（10 issues, approved for planning）
> **范围:** B3（`experimenter` 编排模块 + `sf alpha experiment run` + `ExperimentConfig` + 幂等/预算/频率断言 + B3 退出门）。Validation 引擎零改动；B4 周期自动推进 / 相关性护栏 / 成本调度 / priority planner、B5 Outcome Wiring / Bandit 回注、并发周期隔离（>1）明确不在本计划内。
> **评审点（本计划冻结四项待评审问题）：** ① validate reason 语义映射（passed→GATE_PASSED；killed→sample 类失败 SAMPLE_INSUFFICIENT、否则 IC_BELOW_RANGE，与 `orderbook_alpha.py:154-155` 先例一致）；② parity 范围精确化（gate_status / judgment / 迁移形状 / Ledger 行数全等；reason 仅在语义一致用例比对——`a2_exit_gate` 的 CYCLE1_CASES reason 映射是夹具特化，不作为语义来源）；③ `min_interval_seconds` 默认 0（无间隔门，部署配置覆盖）、`max_rounds` 默认 1（单轮默认）；④ `sf alpha experiment run` 要求 `--cycle B3C-<n>`（格式始终强制；跨 run 单调 = advisory，BF-1 方案 A）。

## 1. 实施总则

- **TDD**：每个 issue 先写失败测试，再实现，再绿（延续仓库强测试文化）。
- **Parity-first**：`validate_step` 与 `scripts/a2_exit_gate.py:63 validate()` 固定种子 parity（gate_status / judgment / ic_mean / normalized_ic_mean / sample_n / 迁移形状 / Ledger 行数全等；reason 语义映射见评审点①）。
- **零新存储 / 零复制**：唯一写入 = 既有 `approve_draft` / `record_validation_evidence` / `update_status` / DraftStore；`a2_exit_gate` 逻辑**不得**拷入库代码；复用组件（scorecard / governance / spec / memory / registry / batch / research_agent / cycle_digest / loop 分配尾）。
- **W2 不取消**：机器路径零 `approve_draft` 调用；审批仅经外部注入（`approve_draft(author_of_record=...)`）。
- **确定性**：`min_interval` 测试注入 fake clock；相同 directive + seed → 相同 batch（B1 Q6 契约）。
- **范围纪律**：不碰 M1 引擎 / M5 断言语义 / Gate；不引入 cycle 持久化字段或表；B4 / B5 不做。
- 测试命令统一定向文件 + 独立进程退出脚本；**不跑完整 pytest**（网络 / LLM / ccxt 挂起约束）。

## 2. 里程碑与相位

| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认（a2 / b1 / b2 退出门全绿） | — | S | 三退出门仍绿；fixture 固定 |
| P1 | 配置 + validate 封装（最大风险点先行） | I1, I5 | M | parity 全绿 + M1 定向零 diff |
| P2 | 单轮编排 + round 摘要 | I2, I3 | M | 编排链路测试绿 + 零写入断言 |
| P3 | 幂等 + 调度门 + cycle id | I4, I6 | M | 幂等 / 三门断言绿（fake clock） |
| P4 | CLI + 退出门 + 测试贯穿 + 文档 | I7, I8, I9, I10 | M | `b3_exit_gate.py` 全绿 + 报告落盘 |

## 3. 相位实施明细

### P0 — 基线确认（不新建基线文件）

- **动作:** 跑 `scripts/a2_exit_gate.py` / `scripts/b1_exit_gate.py` / `scripts/b2_exit_gate.py` 确认全绿；B3 测试 fixture 从既有常量派生（a2 模块 `RETURNS` / `_ics` 固定种子 / CYCLE1_CASES 的 H01/H02、b1 的 directive + seed 组合），不新建合成数据。
- **产物:** 无新基线文件。
- **验收:** 三退出门绿；fixture 固定（假设集 + IC 种子 + 时序断言）。
- **风险:** fixture 漂移——只读既有常量，不复制数据。

### P1 — 配置与验证封装（I1 → I5）

- **I1 (S):** 新模块 `src/sigforge/layer7_evolution/alpha/experiment.py`——`@dataclass(frozen=True) ExperimentConfig`：`min_interval_seconds: float = 0.0` / `max_concurrent_cycles: int = 1` / `max_rounds: int = 1`；校验：非负、并发恒 1、max_rounds ≥ 1，非法配置构造即 `ValueError`；budget 沿用 `research_directive.py:34` 既有字段（每轮条数上限），不新增。
  - 测试: `test_experiment_config`（边界 + 不变性）。
- **I5 (M):** `validate_step(registry, evaluation, hypothesis_id, *, ics)`——组合 `build_scorecard`（`scorecard.py:30`）/ `ValidationSpec.from_hypothesis` + `SourceSpec.for_factor`（`spec.py`）/ `evaluate_hypothesis_gate`（`governance.py:75`）/ `record_validation_evidence`（`memory.py:124`）/ `registry.update_status`（`hypothesis_registry.py:171`）；迁移序列与 `a2_exit_gate.validate()` 逐条一致：validating（SAMPLE_INSUFFICIENT，"validation started"）→ passed（GATE_PASSED）/ killed（语义映射，评审点①）；parity 测试固定种子（H01 / H02 + 自造 killed 用例，避开 H05 的 REGIME_MISMATCH 夹具特化）断言全等字段（评审点②）。
  - 测试: `test_experiment_validate_parity`。
- **退出 Gate:** parity 全绿；M1 定向测试零改动仍绿；无新写入路径。

### P2 — 单轮编排 + round 摘要（I2 → I3）

- **I2 (M):** `run_round(directive, memories, config, *, seed, approval_callback=None)`——组合 `generate_drafts`（`research_agent.py:475`，rule 路径默认，LLM 关闭）/ `process_batch`（`batch.py:108`）/ `cycle_digest`（`memory.py:406`）；无审批注入时停靠在队列（不自动进入验证）；注入 `approve_draft(author_of_record=...)` 后对已批准假设执行 `validate_step` 并回写 Memory；机器路径零 `approve_draft`（代码审查断言）；`max_rounds` 控制轮次循环。
  - 测试: `test_experimenter_round`（停靠点 / 审批注入 / 全链路 / 零自动批准）。
- **I3 (S):** round 摘要 = 派生视图——generated = `len(drafts)`、filtered = `len(result.eliminated)`（按 `GateResult` / `DraftGateVerdict.reason_code` 聚合 G1–G5 过滤明细）、queued = `len(result.survivors)`；不落盘；budget=N 断言 queued ≤ N。
  - 测试: `test_experiment_round_digest`（计数 parity + 零写入）。
- **退出 Gate:** 编排链路测试绿；摘要零写入。

### P3 — 幂等 + 调度门 + cycle id（I4 → I6）

- **I4 (M):** 步骤拆分为可独立重放单元（generate / process / validate，输入输出可哈希）；续跑状态**只从 LifecycleLedger + DraftStore 派生**（已批准 / 已验证集合），不新增状态位、不引入运行态记忆；重复执行 Ledger 行数不变。
  - 测试: `test_experiment_replay`（确定性 / 幂等 / 断点续跑）。
- **I6 (M):** 频率 / 并发 / 轮次门——`min_interval_seconds`（相邻 run 时间门，fake clock 注入）/ `max_concurrent_cycles=1`（并发拒绝）/ `max_rounds`；超限请求在产生任何副作用前幂等拒绝；cycle id `B3C-<n>` 格式校验（`B3C-\d+` **始终强制**，非格式拒绝）+ 跨 run 单调 advisory（对低于会话内已见值 warning 不阻断，BF-1 方案 A）+ 注入 `reference_cycle`；`cycle_start` 从 Ledger 最后终端事件时间戳派生（无终端事件 → 全部视为当前 cycle，与 M5 单周期退化模式一致）。
  - 测试: `test_experiment_schedule_gates`（三门 / cycle id 边界 / fake clock / 超限零副作用拒绝）。
- **退出 Gate:** 幂等 / 三门断言绿；无新增字段 / 存储。

### P4 — CLI + 退出门 + 测试贯穿 + 文档（I7 → I8 → I9 → I10）

- **I7 (M):** `cli/alpha.py` 新增 `experiment` 子命令（`run`）——`--cycle B3C-<n>` 必填；directive 字段（symbols / sources / contexts / budget / allowed_lineage / seed）；`--max-rounds`；`--dry-run`（只读装配 + 查询 + 排程推演，断言零写入：Ledger / DraftStore / EvaluationLedger 行数不变）；复用 `_paths` / `_load_registry`（`cli/alpha.py:34/39`）；输出 round 摘要 + cycle digest；退出码 0 成功 / 非 0 拒绝；`main.py` dispatch 注册。
  - 测试: `test_cli_experiment_*`（dry-run 零写入 + 冒烟 + `--cycle` 校验）。
- **I8 (S):** `scripts/b3_exit_gate.py` + `docs/audit/B3_exit_gate_report.md`——固定 fixture（P0）→ 断言 B3-E1~E5：E1 单轮全链路（`approve_draft(author_of_record="reviewer")` 注入，机器不自动批准）/ E2 budget 截断 + 三字段摘要 / E3 重放 + 中断续跑 + `--dry-run` 零写入 / E4 三门零副作用 / E5 M1 定向全绿 + B1/B2 退出门 subprocess 回归 + approve→validate 固定种子 parity 与 A2 一致；确定性（两次运行输出一致）；输出报告 + JSON。
  - 测试: 脚本自检（固定 fixture）。
- **I9 (S):** 测试贯穿——各 issue 单测 + 零写入断言 + parity 断言 + 幂等断言 + 双路径审查清单（无新存储文件产生、无复制实现——`a2_exit_gate` 逻辑不得拷入库）。
- **I10 (S):** 文档——`sf alpha experiment --help` 文案；ADR-0503 Approval Record 补评审结论（BF-1 方案 A + 实施结论）；B3 实施记录（对齐 B1/B2 风格）。
- **退出 Gate（B3 DoD）:** 见 §6；`b3_exit_gate.py` 全绿。

## 4. 测试执行顺序

1. **P0 先跑基线确认**（`a2_exit_gate.py` + `b1_exit_gate.py` + `b2_exit_gate.py`）——任何 B3 实现前的硬前置。
2. P1 边界跑**定向测试**（`test_experiment_config` + `test_experiment_validate_parity`）+ M1 定向零 diff。
3. P2 跑 `test_experimenter_round` + `test_experiment_round_digest`。
4. P3 跑 `test_experiment_replay` + `test_experiment_schedule_gates`（fake clock）。
5. P4 收尾：`test_cli_experiment_*` → `b3_exit_gate.py` + B1/B2 退出门回归 + M1 定向回归。
6. **不跑完整 pytest**（网络 / LLM / ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| validate_step 与 M1 语义漂移（B3 最大风险点） | 高 | parity 断言锁定（固定种子 + 迁移形状 + 行数）；`a2_exit_gate.py` 回归；实施前迁移影响分析 |
| 复制 M1 实现（`a2_exit_gate` 逻辑拷入库） | 中 | 双路径审查清单 + code review 检查点 |
| 机器路径误自动批准（W2 破坏） | 高 | 机器路径零 `approve_draft`（审查断言）+ 退出门 E1 注入语义 |
| 零写入被破坏（dry-run / 超限拒绝产生副作用） | 高 | 零写入断言（运行前后行数不变） |
| 时间门依赖系统时钟致测试不稳 | 中 | fake clock 注入（确定性） |
| 跨 run 单调 advisory 被误用为硬门 | 中 | 验收锁定 warning 不阻断（BF-1 方案 A） |
| 范围膨胀（B4 / B5 / cycle 持久化） | 高 | 范围纪律显式列出；Review Trigger 流程 |

## 6. 定义完成（B3 DoD）

- [ ] P0 基线确认（a2 / b1 / b2 退出门仍绿；fixture 固定）
- [ ] `ExperimentConfig`（I1）+ `validate_step` parity（I5）
- [ ] 单轮编排（I2，停靠点 + 审批注入）+ round 摘要（I3）
- [ ] 幂等 / 重放 / 续跑（I4）+ 三门与 cycle id（I6，BF-1 方案 A）
- [ ] `sf alpha experiment run` CLI + `--dry-run`（I7）
- [ ] `scripts/b3_exit_gate.py` 全绿 + `docs/audit/B3_exit_gate_report.md` 完整（I8）
- [ ] 零写入 / 零复制 / parity / 幂等断言全绿（I9）
- [ ] 文档与 CLI 帮助（I10）
- [ ] Validation 引擎零改动（M1 定向 + parity 无 diff）；M5 断言语义零变化；无新存储文件

## 7. B3 之后（衔接简表，不在本计划内）

- **B4 Continuous Learning Loop**：周期自动推进（含全局 cycle cursor 持久化形态，自有 ADR）+ 相关性护栏自动暂停（B-E3）+ 成本调度（token 上限 / priority planner）。
- **B5 Outcome Wiring**：真实结果 → Bandit 回注；Strategy Implementation / Execution Policy（Hypothesis ≠ Strategy ≠ Bandit Arm）。
- **并发周期隔离（>1）**：cycle 隔离语义（B4 前置 ADR）。
- **自动审批：** 永不。**自动交易：** 永不。