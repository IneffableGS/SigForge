# B3 Code Review 处置记录（合入前）

> **Review:** 2026-08-04（工作区 B3 变更集，无固定点 commit；两轴并行评审——Standards / Spec，B3 变更 = `experiment.py` 编排内核 + CLI `experiment run` + 退出门 + 7 个测试文件）
> **处置:** 三层 —— 必须修复（block merge）/ 应该修复（低风险改进）/ 记录即可（不改代码）
> **复验:** 修复后 B3 定向 43 passed（7 文件）+ M1/B1 定向回归 188 passed + `b3_exit_gate.py` 9/9 PASS（含 B1/B2 退出门 subprocess + M1/B3 定向 + A2 parity）。

## 必须修复（1 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| M1 | Spec：I6 冻结验收 "`cycle_start` 派生正确（无终端事件 → 全部视为当前 cycle）" 未实现——ADR-B3 v0.3 BE-4 / Breakdown I6 / Plan I6 三处均要求从 Ledger 最后终端事件时间戳派生，但 `experiment.py` 的 digest 始终 `cycle_start=None`（永远退化为单周期视图，多周期 Ledger 上 cycle 摘要会跨周期重复计数） | 新增 `_cycle_start_from_memories`（pre-round memory view 的最后终端事件时间戳；无终端事件 → None = M5 单周期退化），`run_round` / `simulate_experiment` 的 digest 均以该边界调用 `cycle_digest`。边界取 **round 开始前** 的快照（取 round 后会把自己的末位假设切掉——首版实现即踩此坑）。新增 2 个单测（无终端事件 → None；全周期后边界 = 末位 passed 时间戳 + 包含式边界钉扎）+ 退出门 E4 增 `cycle_start_derivation` 断言 | `src/sigforge/layer7_evolution/alpha/experiment.py`；`tests/test_experimenter_round.py::TestCycleStartDerivation`；`scripts/b3_exit_gate.py` check_e4 |

## 应该修复（1 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| S1 | Standards：`b3_exit_gate.py` 的 pytest 子进程 summary 含耗时（`56 passed in 3.14s`），导致两次运行 JSON checks 字节级不一致（B3-I8 验收"脚本确定性（两次运行输出一致）"） | `_run_pytest` 用正则剥掉 ` in \d+\.\d+s`；重跑验证 run3 == run4（checks 完全一致，仅 `run_at` 不同） | `scripts/b3_exit_gate.py` `_run_pytest` |

## 记录即可（6 项，不改代码）

| # | 发现 | 处置 | 说明 |
|---|---|---|---|
| R1 | Spec：CLI `--dry-run` 仍会创建 `alpha_lifecycle.db`（`_load_registry` 打开 SQLite 的读取路径产物） | 记录 | 冻结验收以"前后 Ledger / DraftStore / EvaluationLedger **行数不变**"为准（已满足：5 条 builtin creation，零迁移）；BE-6"零写入"= 无状态迁移 / 无 EvaluationLedger / 无 DraftStore 写入，读取路径的文件物化不在冻结语义内（B2 R1 同型先例） |
| R2 | Spec：CLI 无法直接触发频率/并发门（无 `--active-runs` / `--last-run-at` 旗标；`run_experiment` 参数已支持） | 记录 | CLI 是薄层，停靠在队列；三门契约在库层由 `evaluate_schedule` / `run_experiment` 参数注入实现，编排方（B4 / operator）负责传状态；BE-7 零新存储决定了 last_run_at 不可能自持久化 |
| R3 | Spec：cycle_start 包含式边界（`cycle_digest`：terminal at/after 计数）导致"最后终端事件"恰好落在边界上的前周期假设进入本周期 digest（单条重叠） | 记录 | 这是 ADR-B3 v0.3 BE-4 冻结措辞（"最后终端事件时间戳派生"）的固有行为；已被 `test_boundary_derived_from_last_terminal_event` 显式钉扎（passed == [H07]）；要彻底消除需改为"本周期首个事件时间戳"（b2 fixture 的做法），属 B4 周期身份统一时的事后收敛 |
| R4 | Standards：`_generate_batch` 返回 6 元组，`run_round` 只消费 5 个（`memories` 未用） | 记录 | simulate 路径需要完整 6 元组；run_round 的 `_memories` 现用于 cycle_start 派生（M1 修复后已消费），无死代码 |
| R5 | Standards：`check_e3` 内部 `assert`（审批数 / store 数）失败会中止脚本而非产出 FAIL 报告 | 记录 | 与 b2_exit_gate fixture 装配同型（`assert decision.action == "approved"`）；fixture 前提由单测覆盖，中止即失败信号 |
| R6 | Standards：`python -m sigforge.cli.main` 出现 runpy RuntimeWarning（`sigforge.cli.main` found in sys.modules） | 记录 | 既有包导入形态所致；入口 `sf` / `sig-forge`（console script）无此现象；退出门 CLI 子进程 rc=0 正常 |

## 双路径审查清单（I9/I10 显式产物）

- [x] **无新存储文件**：唯一写入 = 既有 `approve_draft` / `record_validation_evidence` / `update_status` / DraftStore；退出门 E1 `no_new_storage`（data dir 仅 3 个既有文件）+ E3 dry-run（无 `sigforge_evaluation.db` / `alpha_drafts.json`，Ledger 计数不变，含 CLI 子进程）。
- [x] **无复制实现**：`validate_step` 复用 `build_scorecard` / `evaluate_hypothesis_gate` / `ValidationSpec` / `record_validation_evidence`（F2 组装，不拷 `a2_exit_gate.validate()`）；parity 由 `test_experiment_validate_parity.py` + 退出门 E5 字段级/迁移形态/ reason 三锁；静态守卫断言 `experiment.py` 无 `approve_draft(` 调用/导入、`cmd_alpha_experiment` 函数体无 `approve_draft` / `approval_callback`。
- [x] **无新增平行权威**：run/round 状态全部从 Ledger + DraftStore 派生（`resume_state`）；round 摘要 / batch 状态为派生视图不落盘；schedule/limits 为 frozen `ExperimentConfig` 代码级对象（BE-7）；机器零 `approve_draft`（W2 / ADR-0501 不取消）。

## 复验结果

- B3 定向测试：**43 passed**（7 文件，含 M1 修复新增 `TestCycleStartDerivation` 2 例 + I7 CLI 8 例）。
- M1 + B1 定向回归：**188 passed**（19 文件，零回归；`experiment.py` digest 语义变更不影响 A2/B1 投影）。
- `scripts/b3_exit_gate.py`：**9/9 PASS**。
  - E1 编排全链路（审批注入 + 迁移形态 + 零新存储）/ E2 budget 截断 + 三字段摘要 / E3 重放 + 续跑不重复写 + dry-run 零写入（含 CLI 子进程）/ E4 三门零副作用 + `cycle_start_derivation` / E5 A2 parity（H01/H02）/ 确定性（两次运行 checks 完全一致）。
  - 7 M1 定向 56 passed / 8 B3 定向 43 passed / 9 B1+B2 退出门 subprocess 全绿。
- 中文编码复验：`b3_exit_gate.py` / `B3_exit_gate_report.md` / `B3_Implementation_Log.md` / `docs/adr/0503-*` 四文件 CJK 完整、`??` 序列为 0。