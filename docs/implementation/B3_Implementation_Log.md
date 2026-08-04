# B3 Implementation Log — Automated Experimentation

> **Status:** Implementation Complete (I1–I10) — 合入前 Code Review 已关闭（见 `docs/audit/B3_code_review_closure.md`）
> **Basis:** ADR-0503 v0.3（BF-1 方案 A）· `docs/audit/B3_adr_self_review.md` · `docs/implementation/B3_Issue_Breakdown.md` v0.1 · `docs/implementation/B3_Implementation_Plan.md` v0.1
> **Exit Gate:** `scripts/b3_exit_gate.py` 9/9 PASS（2026-08-04，确定性两次运行 checks 一致）— 报告 `docs/audit/B3_exit_gate_report.md`

## 1. 范围与边界（冻结）

- B3 = **编排内核，不是新引擎**：`experimenter` 只组合既有原语——`generate_drafts → process_batch →（人工）approve → validate（M1 路径）→ record_validation_evidence → update_status → cycle digest`（BE-1）。不新增 Gate、不新增验证语义、不复制 M1 实现。
- **W2 不取消（ADR-0501）**：机器路径零 `approve_draft` 调用/导入（`test_experimenter_round.py` 静态守卫 + `test_cli_experiment.py` 对 `cmd_alpha_experiment` 函数体守卫）；循环停在"草拟 → 队列"，审批走既有人类通道 `sf alpha approve`；测试/退出门以 `approve_draft(author_of_record="reviewer")` 注入模拟人类。
- **BF-1 方案 A（cycle identity）**：cycle id `B3C-<n>` 格式**始终强制**（`validate_cycle_id` 硬校验，任何写入前拒绝）；跨 run 单调 = **advisory warning**（`check_cycle_monotonic`，不硬阻断）；**全局 cycle cursor 归 B4**。`cycle_start` 从 Ledger 最后终端事件时间戳派生（无终端事件 → 全部视为当前 cycle，与 M5 单周期退化一致）。
- **零新存储（BE-7）**：唯一写入 = 既有 `approve_draft` / `record_validation_evidence` / `update_status` / DraftStore；不新增表 / Ledger / 状态位；schedule/limits 是代码级 frozen `ExperimentConfig`，不是持久化对象。
- **`--dry-run` = 只读推演（BE-6）**：不打开 EvaluationLedger（`evaluation=None`）、不写 DraftStore、无 Ledger 状态迁移（line counts 前后不变，含 CLI 子进程断言）。
- **Hypothesis ≠ Strategy ≠ Bandit Arm**（B2 边界延续）：通过 Gate 的假设只进入 Research Strategy Candidate 池，不直接成为 bandit arm（B5 归位）。

## 2. 交付物（文件地图）

| Issue | 实现 | 测试 |
|---|---|---|
| I1 ExperimentConfig（BE-2/3/8 冻结） | `src/sigforge/layer7_evolution/alpha/experiment.py`（frozen dataclass + 构造即拒绝） | `tests/test_experiment_config.py` |
| I2/I3 单轮编排 + round 摘要（BE-1/5） | 同上 `run_round` / `RoundResult` / `_generate_batch` / `_contract_exists` | `tests/test_experimenter_round.py` · `tests/test_experiment_round_digest.py` |
| I4 幂等/重放/续跑（BE-6） | 同上 `resume_state` | `tests/test_experiment_replay.py` |
| I5 validate 封装 + parity（BE-1/F2） | 同上 `validate_step`（复用 scorecard/spec/gate/evidence/lifecycle） | `tests/test_experiment_validate_parity.py` |
| I6 三门 + cycle id（BE-3/4） | 同上 `evaluate_schedule` / `validate_cycle_id` / `check_cycle_monotonic` / `run_experiment` | `tests/test_experiment_schedule_gates.py` |
| I7 CLI `sf alpha experiment run` + `--dry-run` | `src/sigforge/cli/alpha.py`（`cmd_alpha_experiment` + parser + dispatch） | `tests/test_cli_experiment.py`（8 例：零写入×2 / 冒烟 / max-rounds / advisory / 退出码 / W2 守卫） |
| I8 退出门 + 报告 | `scripts/b3_exit_gate.py` | 自检 9 项 + `docs/audit/B3_exit_gate_report.md` |
| I9 测试贯穿 | 零写入 / parity / 幂等 / 双路径断言（见 §4） | 见上 |
| I10 文档 | 本记录 + ADR-0503 Approval Record 补实施结论 | — |

## 3. 关键实现事实

- **validate_step reason 映射**（评审点①）：passed→`GATE_PASSED`；killed→failed_checks 含 sample 类则 `SAMPLE_INSUFFICIENT`，否则 `IC_BELOW_RANGE`（对齐 `orderbook_alpha.py` 先例）；backlog→记录证据、留在 validating、无终态事件。Parity 与 A2 harness 由 `test_experiment_validate_parity.py` + 退出门 E5 双锁（字段级 + 迁移形态 + reason）。
- **生成是内存驱动**：审批后 source 进入 `known_sources`，重放时 `generated=0`（研究循环语义）；`_contract_exists`（Ledger 派生的 V1 contract 匹配）是 BE-6 防御性守卫——跳过已处理草稿，零新存储。
- **batch_id** = `B3-{cycle}-R{round}-{directive_hash[:8]}-{seed}`（确定性）；draft_id = `DR-{dh[:8]}-{seed}-{index:03d}`（确定性）→ 相同 directive + seed 重放产出相同 batch。
- **三门**：`min_interval_seconds`（时间门，fake clock 注入）/ `max_concurrent_cycles` 冻结为 1（串行，>1 归 B4 周期隔离）/ `max_rounds` 手动轮次上限；超限请求在产生任何副作用前幂等拒绝（退出门 E4 断言 Ledger/DraftStore/EvaluationLedger 零增量）。
- **CLI 语义**：`--dry-run` 只读（零写入）；`--cycle` 必填且格式硬校验（非法 → 打印 error、退出码 1，发生在任何 DB/Store 文件创建之前）；`--cycle-floor` 触发 advisory warning 不阻断；退出码 0=成功 / 1=拒绝。
- **确定性**：固定种子 fixture（builtins H01–H05 + NEW_SOURCE `open_interest`，budget=3 → long+short 两候选）；退出门报告归一化 pytest summary（去掉耗时）后两次运行 **checks 完全一致**。

## 4. 验证汇总（I9 测试贯穿）

- B3 定向测试 **43 passed**（7 文件：config 12 / parity+semantics / round / digest / replay / schedule_gates / CLI 8 / cycle_start 派生 2），含：
  - 零写入断言：CLI dry-run 前后 Ledger / DraftStore / EvaluationLedger 计数不变 + 无文件产生；schedule 拒绝零副作用；bad cycle 零副作用；
  - parity 断言：`validate_step` ↔ `a2_exit_gate.validate()`（字段级 + 迁移形态 + reason）；
  - 幂等断言：同 directive+seed 同 batch；续跑不重复写（Ledger 行数不变）；
  - 双路径断言：`experiment.py` 无 `approve_draft(` 调用/导入（静态守卫）；CLI 实验路径函数体无 `approve_draft` / `approval_callback`。
- 回归：M1 定向 7 文件 **56 passed**；M1+B1 定向 19 文件 **188 passed**；零回归。
- `scripts/b3_exit_gate.py` 9 项全绿：E1（单轮全链路 + 审批注入 + 零新存储）/ E2（budget 截断 + 三字段摘要）/ E3（重放 + 续跑 + dry-run 零写入，含 CLI 子进程）/ E4（三门零副作用）/ E5（M1+B3 定向 + B1/B2 退出门 subprocess + A2 parity）/ 确定性；报告 `docs/audit/B3_exit_gate_report.md`。

## 5. 合入前 Code Review 处置

- **合入前 Code Review（2026-08-04）：** 见 `docs/audit/B3_code_review_closure.md`。必须修复 1 项（M1：I6 冻结验收 `cycle_start` 派生未实现 → 新增 `_cycle_start_from_memories`，pre-round 边界 + 2 单测 + 退出门 E4 断言）；应该修复 1 项（S1：退出门 pytest summary 耗时归一化）；记录 6 项（R1–R6）。复验：B3 定向 43 passed + M1/B1 回归 188 passed + 退出门 9/9 PASS。
- 遗留观察（不阻塞 B3）：全局 cycle cursor / 自动周期推进归 B4；频率门默认值（`min_interval=0` = 无门）留部署配置；token 成本调度 / priority planner 归 B4；CLI 无报告文件落盘（round 摘要 = 派生视图，报告输出走 CLI 打印）。

## 6. 范围纪律确认

- 未触碰 A2 M1 验证引擎（parity 零 diff）；`a2_exit_gate.validate()` 逻辑未拷入库代码（`validate_step` 复用组件，语义由 parity 测试锁定）。
- 未新增存储 / 表 / 状态位；未引入自动批准（W2 保持）；未设计 B4 周期自动推进 / 相关性护栏 / 成本调度 / priority planner、B5 Outcome Wiring / Bandit 回注、并发周期隔离（>1）。