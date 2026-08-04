# B3 Issue Breakdown

> **Status: Approved for Planning — v0.1（颗粒度通过；BF-1 方案 A 已并入 I6，ADR v0.3）**
> **Freeze:** B v0.1 · ADR-B3 v0.3（BF-1 决议）· Issue Breakdown v0.1（10 issues, approved）
> **前置材料:** `docs/B_Autonomous_Alpha_Operating_System.md`（B3）、`docs/adr/0503-automated-experimentation.md`（v0.2）、`docs/audit/B3_adr_self_review.md`
> **范围:** 仅 B3（Automated Experimentation：`experimenter` 编排模块 + `sf alpha experiment run` + `ExperimentConfig` + 幂等/预算/频率断言 + B3 退出门）。验证引擎零改动；B4 周期自动推进 / 相关性护栏 / 成本调度 / priority planner、B5 Outcome Wiring / Bandit 回注、并发周期隔离（>1）明确不在本 breakdown 内。
> **契约来源:** ADR-B3 v0.2 的 BE-1 ~ BE-8（含自审修订 M1–M3 / S1–S4）+ B3-E1 ~ E5 验收。

## 0. 阻断性发现（BF-1，需在颗粒度评审时决议）

**BF-1 — BE-4 单调上限的数据源不成立。**

- **ADR v0.2 措辞:** "单调递增（上限从既有 Ledger 证据中的 `reference_cycle` 派生，无新存储）"。
- **代码事实:** `reference_cycle` **不在** Lifecycle Ledger 中：
  - 审批写入 Ledger 的 creation evidence = `_approval_evidence`（`draft.py:411-444`），字段为 event / author_of_record / symbol / rationale / provenance / extends_prior / human_override / lineage / context / reason_primary / contract——**无 `reference_cycle` / `memory_snapshot_ref`**。
  - `DraftHypothesis`（`draft.py:150-240`）无该字段；`memory_snapshot_ref` 只存在于 draft 级 `DraftGateVerdict`（`draft.py:94` / `gates.py:167`），且**审批后 draft 即从 DraftStore 移除**（`draft.py:622-635` docstring："once approved, the Lifecycle Ledger owns the truth and the draft is removed from this store"）。
  - `LifecycleLedger` schema（`lifecycle.py:44-52`）无 cycle 列；`ResearchDirective` 的 `reference_cycle` 不落盘。
- **影响:** 若按 v0.2 原文实现，I6 的跨 run 单调校验要么"发明新字段"（违反 BE-7 零新存储 / 零新字段），要么变成空校验（违反 BE-4 意图）。
- **建议方案 A（推荐）:** BE-4 修订为——格式校验 `B3C-\d+` 始终强制；跨 run 单调 = operator 治理项（`--cycle` 必填，experimenter 对低于会话内已见值给出 warning 而非硬阻断）；run 内单调仅适用于多 round 模式（串行冻结下自然退化为格式校验）；**全局 cycle cursor 归 B4**（B4 周期自动推进时自有 ADR 定义其持久化形态，不受 B3 零新存储约束）。
- **建议方案 B（保守）:** 删除 BE-4 单调校验，只保留格式校验，B3-E4 验收同步修订。风险：周期身份无演进护栏。
- **决议入口:** 用户选择 A / B（或其它）→ ADR v0.3 修订 → I6 范围冻结。

## 1. 目标

把 ADR-B3 v0.2 的 8 项冻结契约拆成可执行 issue。每个 issue 含：关联契约、范围（引用文件）、验收标准（可测）、新增/受影响测试、依赖。硬约束：**零新存储**（唯一写入 = 既有 `approve_draft` / `record_validation_evidence` / `update_status` / DraftStore）、**零复制**（M1 验证序列复用组件，不把 `a2_exit_gate.validate()` 逻辑拷贝进库）、**机器绝不自动批准**（W2 / ADR-0501 不取消）、**断言语义零变化**（M5 / Gate 不动）。

## 2. Issue 列表

### Track A — Experimenter Core（编排内核）

#### B3-I1: ExperimentConfig 与预算 / 频率契约
- **契约:** BE-2 / BE-3 / BE-8（`ExperimentConfig(min_interval_seconds, max_concurrent_cycles=1, max_rounds)` 冻结；budget 条数语义；token 成本归 B4）
- **范围:** 新模块 `src/sigforge/layer7_evolution/alpha/experiment.py`：frozen dataclass `ExperimentConfig`（字段冻结如上）+ 配置校验（正整数；`max_concurrent_cycles` 恒 1；`max_rounds ≥ 1`；非法配置在产生任何写之前拒绝）。budget 沿用 `research_directive.py:34` 既有字段（每轮机器草拟上限），不新增。
- **验收:** 非法配置（0 / 负 / 并发 > 1）构造即拒绝；配置 frozen 不可变；budget 不新增存储字段。
- **测试:** `test_experiment_config`（边界 + 不变性）。
- **依赖:** 无。
- **风险:** 低。

#### B3-I2: experimenter 单轮编排（停靠点 + 审批注入）
- **契约:** BE-1 / BE-5（组合 `generate_drafts → process_batch →（人工）approve → auto-validate → Memory 回写 → cycle digest`；不新增 Gate / 验证语义；循环停在"草拟 → 队列"）
- **范围:** `experiment.py` 编排函数：输入 = directive + memories + config + 可选审批注入回调；复用 `generate_drafts`（`research_agent.py:475`）、`process_batch`（`batch.py:108`）、`cycle_digest`（`memory.py:406`）、I5 的 validate 步骤。**机器路径零 `approve_draft` 调用**；审批只经外部注入（测试 / 退出门以 `approve_draft(author_of_record="reviewer")` 模拟人类，`draft.py:446` 签名确认）。`max_rounds` 控制轮次循环。
- **验收:** 无审批注入时循环停在队列（不自动进入验证）；注入审批后自动验证已批准假设并回写 Memory；单轮全链路状态迁移全部来自 Ledger append；机器路径无自动批准（代码审查断言）。
- **测试:** `test_experimenter_round`（停靠点 + 审批注入 + 全链路）。
- **依赖:** I1 / I5。
- **风险:** 编排序列与 M1 语义偏差——parity 断言锁定（I5）。

#### B3-I3: round 摘要与派生记账
- **契约:** BE-2（round 摘要三字段：生成数 / G1–G5 过滤数 / 入队数；预算计数器不持久化）
- **范围:** 摘要从 `BatchProcessingResult`（`batch.py:91-165`）派生：generated = `len(drafts)`、filtered = `len(result.eliminated)`（明细按 `GateResult` / `DraftGateVerdict.reason_code` 聚合，复用 B1 I8 既有 verdict 结构）、queued = `len(result.survivors)`。摘要为派生视图（不落盘）；超预算拒绝走 I6 门路径。
- **验收:** budget=N 的 round 入队数 ≤ N；三字段与 batch 结果逐条一致；摘要不产生任何写（Ledger / DraftStore 行数不变）。
- **测试:** `test_experiment_round_digest`（计数 parity + 零写入）。
- **依赖:** I2。
- **风险:** 低。

#### B3-I4: 幂等 / 重放 / 中断续跑
- **契约:** BE-6（相同 directive + seed → 相同 batch，B1 Q6；每步可重放；中断后从 Ledger 派生状态续跑，不重复写）
- **范围:** 实验步骤拆为可独立重放单元（generate / process / validate，输入输出可哈希）；续跑状态**只从 LifecycleLedger + DraftStore 派生**（哪些已批准 / 已验证），不新增状态位、不引入运行态记忆；重复执行断言（Ledger 行数不变）。
- **验收:** 相同 directive + seed 两次生成 batch 完全一致；中断后续跑不重复写（Ledger 行数断言）；已批准 / 已验证假设被跳过。
- **测试:** `test_experiment_replay`（确定性 + 幂等 + 断点续跑）。
- **依赖:** I2 / I3。
- **风险:** 续跑判定歧义——以 Ledger 事实为唯一依据，禁止运行态记忆。

### Track B — Validation 封装（M1 路径复用）

#### B3-I5: auto-validate 步骤封装 + parity（B3 最大风险点）
- **契约:** F2 / BE-1 / B3-E5（把 scorecard → spec → gate → evidence → 状态迁移封装为可调用步骤；**复用不复制**）
- **范围:** `experiment.py` 内 `validate_step(hypothesis_id, ics, registry, evaluation, ...)`——组合既有库组件：`build_scorecard`（`scorecard.py:30`）/ `ValidationSpec.from_hypothesis`（`spec.py`）/ `evaluate_hypothesis_gate`（`governance.py:75`）/ `record_validation_evidence`（`memory.py:124`）/ `registry.update_status`（`hypothesis_registry.py:171`）。状态迁移序列与 `scripts/a2_exit_gate.py:63 validate()` 逐条一致（validating → passed / killed，reason 语义同源）。**禁止把 `a2_exit_gate` 逻辑拷贝进库**；parity 测试以固定种子对比封装输出与 `a2_exit_gate.validate()` 全等（gate_status / judgment / 状态迁移 / Ledger 行数）。
- **验收:** 固定种子 3 组 ×（通过 / 击杀 / backlog）parity 全等；不新增验证语义（无新 Gate、无新 reason code）；M1 定向测试全绿（B3-E5 边界）。
- **测试:** `test_experiment_validate_parity`。
- **依赖:** I1。
- **风险:** 封装与 M1 语义漂移——parity 断言锁定；本 issue 是 B3 最大风险点（ADR Migration Boundary 已提示，实施前先做迁移影响分析）。

### Track C — 调度 / 周期 / CLI（Scheduling & Surface）

#### B3-I6: 频率 / 并发 / 轮次门 + cycle identity
- **契约:** BE-3 / BE-4（范围以 BF-1 决议为准）
- **范围:** `min_interval_seconds`（相邻 run 时间门）、`max_concurrent_cycles=1`（并发拒绝）、`max_rounds`（轮次上限）；cycle id `B3C-<n>` 格式校验（`B3C-\d+`，**始终强制**）+ 跨 run 单调 advisory（warning 不硬阻断；BF-1 方案 A）+ 注入 `reference_cycle`（沿用 directive 字段 / gate verdict `memory_snapshot_ref` 契约）；`cycle_start` 从 Ledger 最后终端事件时间戳派生（无终端事件 → 全部视为当前 cycle，与 M5 单周期退化模式一致）。超限请求在产生任何副作用前幂等拒绝。
- **验收:** 三门生效；超限拒绝且零副作用（Ledger / DraftStore 行数不变）；cycle id 格式校验（非 `B3C-\d+` 拒绝）；跨 run 递减声明给出 warning 且不阻断（无新增字段 / 存储）；`cycle_start` 派生正确。
- **测试:** `test_experiment_schedule_gates`（频率 / 并发 / 轮次 / cycle id 边界；时间门注入 fake clock 保证确定性）。
- **依赖:** I1（BF-1 方案 A 已并入本 issue 范围）。
- **风险:** 时间门依赖系统时钟——fake clock；advisory 语义被误用为硬门——验收锁定 warning 不阻断。

#### B3-I7: sf alpha experiment run CLI + --dry-run
- **契约:** BE-6 / B3-E1 / B3-E3（`--dry-run` = 只读推演零写入；`--max-rounds` 手动上限）
- **范围:** `cli/alpha.py` 新增 `experiment` 子命令（`run`）：组装 directive + config；`--dry-run` = 只读装配 + 查询 + 排程推演（不写 DraftStore / LifecycleLedger / EvaluationLedger，断言零写入）；输出 round 摘要 + cycle digest；复用既有 helpers（`_paths` / `_load_registry`）。
- **验收:** `sf alpha experiment run --dry-run` 前后 Ledger / DraftStore / EvaluationLedger 行数不变；正常模式单轮跑通；`--max-rounds` 生效；退出码语义（0 成功 / 非 0 拒绝）。
- **测试:** `test_cli_experiment_*`（dry-run 零写入 + 冒烟）。
- **依赖:** I2–I6。
- **风险:** 低（CLI 薄层）。

### Track D — 退出门与收尾（Gate & Docs）

#### B3-I8: B3 退出门脚本 + 报告
- **契约:** B3-E1 ~ E5（v0.2 验收全 5 条）
- **范围:** `scripts/b3_exit_gate.py`（仿 `scripts/b2_exit_gate.py` 结构）：固定种子 fixture（复用 a2/b1/b2 既有基线数据，不新建合成数据）→ 断言 B3-E1（单轮全链路 + `approve_draft(author_of_record=...)` 审批注入）、E2（budget 截断 + 三字段摘要）、E3（重放 + 中断续跑 + `--dry-run` 零写入）、E4（三门生效零副作用）、E5（M1 定向全绿 + B1/B2 退出门 subprocess 回归 + approve→validate 固定种子 parity 与 A2 一致）；输出 `docs/audit/B3_exit_gate_report.md` + JSON。
- **验收:** 脚本确定性（两次运行输出一致）；全部断言 PASS 才退出码 0。
- **测试:** 脚本自检（固定 seed）。
- **依赖:** I1–I7 / I9。
- **风险:** fixture 漂移——复用既有基线，不新建合成数据。

#### B3-I9: 测试套件贯穿
- **契约:** 全部 BE；B3-E2 / E3 / E5
- **范围:** 各 issue 单测 + 零写入断言（dry-run / 超限拒绝 / 摘要）+ parity 断言（validate 封装 ↔ `a2_exit_gate`）+ 幂等断言 + 双路径断言（无新存储文件产生、无复制实现——代码审查清单：`a2_exit_gate` 逻辑不得拷入库代码）。
- **验收:** 定向测试全绿；无新增持久化文件。
- **依赖:** I1–I8。
- **风险:** 低。

#### B3-I10: 文档与 CLI 帮助
- **契约:** 全部
- **范围:** `sf alpha experiment --help` 文案；ADR-0503 Approval Record 补评审结论（含 BF-1 决议后的 v0.3 修订）；B3 实施记录（仿 B1/B2 风格）。
- **验收:** 帮助文本与实际子命令一致；ADR 状态流转正确。
- **依赖:** I7。
- **风险:** 低。

## 3. 依赖与执行顺序

```
P0（基线：a2 / b1 / b2 退出门全绿，不新建）
  ↓
I1（ExperimentConfig）→ I5（validate 封装 + parity）← B3 最大风险点先行
  ↓
I2（单轮编排）→ I3（round 摘要）
  ↓
I4（幂等 / 重放 / 续跑）· I6（三门 + cycle id，依赖 BF-1 决议）
  ↓
I7（CLI + --dry-run）· I8（B3 退出门，依赖 I9 断言）
  ↓
I9（测试贯穿）· I10（文档）
```

建议批次：**P1**（I1 + I5）→ **P2**（I2 + I3）→ **P3**（I4 + I6）→ **P4**（I7 + I8 + I9 + I10）→ B3 退出门。

## 4. B3-E 退出门判定（对齐 ADR 验收 1–5）

1. 编排可用（B3-E1）：单轮 directive → batch → queue → 审批注入 → auto-validate → Memory 回写 → cycle 摘要；全部状态迁移来自 Ledger append；无新存储文件。
2. 预算执行（B3-E2）：budget=N 产出 ≤ N 条入队；round 摘要三字段。
3. 幂等可重放（B3-E3）：相同 directive + seed 相同 batch；中断续跑不重复写（Ledger 行数断言）；`--dry-run` 零写入。
4. 频率 / 并发门（B3-E4）：`min_interval` / `max_concurrent_cycles` / `max_rounds` 生效；超限无副作用拒绝。
5. 零改动边界（B3-E5）：M1 定向全绿；B1/B2 退出门全绿；approve→validate 固定种子 parity 与 A2 一致。

## 5. 待评审问题（承接 ADR Approval Record）

- **cycle id 命名（`B3C-<n>`）：** 已决议——BF-1 方案 A（格式保留 + 跨 run advisory；全局 cursor 归 B4）。
- **round 摘要落盘形态：** 本 breakdown 冻结为派生视图（不落盘），报告输出走 CLI 打印；如需报告文件留 B4 决策。
- **频率默认值（`min_interval_seconds` 默认）：** 留 Implementation Plan 冻结（数值开放参数）。
- **`--dry-run` 语义边界：** 已冻结为只读推演（零写入断言），I7 直接执行。

## 6. B3 范围外（后续工作项）

- **B4 Continuous Learning Loop**：周期自动推进（含全局 cycle cursor 持久化形态，自有 ADR）+ 相关性护栏自动暂停（B-E3）+ 成本调度（token 上限 / priority planner）。
- **B5 Outcome Wiring**：真实结果 → Bandit 回注；Strategy Implementation / Execution Policy（Hypothesis ≠ Strategy ≠ Bandit Arm）。
- **并发周期隔离（>1）**：需 cycle 隔离语义（B4 前置 ADR）。
- **跨 run cycle 单调强校验 / 全局 cycle cursor**：归 B4（BF-1 方案 A）。
- **自动审批：** 永不。
- **自动交易：** 永不。