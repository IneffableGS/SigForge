# EP1 Phase 5 Implementation Plan — round validation hook + 连续验证触发

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/adr/0507-ep1-round-validation-hook.md` v0.2 Approved（AD-1..AD-7）· `docs/implementation/EP1_Phase5_Issue_Breakdown.md` v0.2（5 issues approved；7 条边界断言 B1..B7）
> **评审点（本计划冻结六项实现决策）：**
> ① 快照在轮起始 `_generate_batch` 前构建，为冻结只读 tuple（B2）；
> ② hook 异常按候选隔离为 `hook_error`，round 不失败（B1）；
> ③ `make_validate_hook` 为 canonical hook 工厂（validation_runner 内，仿 `provider_for` 风格），CLI 只做装配；
> ④ dry-run = 快照计划模式：不调用 hook、不测量、零写（B5）；
> ⑤ validate_hook=None 默认零行为变化（B7），deprecated 参数路径仅 B3 退出门与 legacy 调用方使用；
> ⑥ 引擎零改动：scorecard / governance / memory / lifecycle / registry / measure 均未触碰。
> **范围:** `experiment.py`（run_round / run_experiment / simulate_experiment / RoundResult）+ `validation_runner.py`（make_validate_hook + resolve_auto_validation_source）+ `cli/alpha.py`（experiment run 装配与报告）+ 新测试 + 文档。

## 1. 实施总则
- **真相写入归属（AD-2）**：`validate_hook → run_validation → EvaluationLedger / LifecycleLedger`；run_round 只选候选 + 调 hook，零 verdict/lifecycle 写入；审计不变式 = 轮内 ledger 事件数 == 各候选 run_validation 事件数之和（B6 为 terminal 子集）。
- **快照语义（AD-3 / B2）**：轮起始一次性构建冻结候选 tuple（backlog + guardrail 过 + factor source）；本轮固定、每候选最多一次；中途新批准不进本轮。
- **skip ≠ killed，坏 source/hook 不毁轮（AD-4 / B1 / B4）**：deferred / unsupported / guardrail_skipped / no_ic_points / no_window_returns / hook_error 全部显式 skip + reason、零写入、status 不变、round 正常完成。
- **hook_error 禁状态迁移（B1）**：单候选 hook 异常 → 不写 EvaluationLedger、不写 LifecycleLedger、不修改 hypothesis.status、不生成 passed/killed；仅记录 hook_error（skip + reason + 异常消息进报告），继续处理下一个假设；**禁止把异常转译为 killed**。
- **deprecated 兼容（B7）**：validate_hook=None 时行为与现状逐位一致；`approval_callback` / `ics_provider` / `window_returns` 仅 B3 退出门与 legacy 调用方使用，validate_hook 存在时不再调用 validate_step。
- **零引擎改动**：scorecard / governance / memory / lifecycle / hypothesis_registry / measure 全部零改动；`validate_step` 不删不改（仅不再被 hook 路径调用）。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认：B3 门（deprecated 路径）+ A2/B1/B4 门 + 定向测试基线 | — | S | 基线全绿（validate_step 路径未动） |
| P1 | hook 契约 + 快照 + 三态解析 + CLI 装配 | I1, I2, I3 | M | 快照/三态/写入归属单测全绿；B3 门 deprecated 路径仍绿 |
| P2 | 测试矩阵（B1..B7 全覆盖）+ B3 门双路径 | I4 | M | B1..B7 断言全绿；B3 门 deprecated + hook 双路径全绿 |
| P3 | 文档 + 回归 + 合入 | I5 | S | 零引擎改动断言 + 六门全绿 + 定向回归全绿 |

## 3. 相位实施明细
### P0 — 基线确认
- **动作:** 跑 B3 退出门（deprecated 参数路径）+ A2 / B1 / B4 门 + 定向测试（test_experiment_validate_parity / test_experiment_round_digest / test_experiment_replay / test_experimenter_round / test_validation_runner / test_cli_alpha_validate）；记录基线；还原时间戳漂移产物。
- **范围基线:** 记录 `git diff --name-only` + `git status --short`，冻结：P1–P3 结束后变更文件必须仍限制在 `experiment.py` / `validation_runner.py` / `cli/alpha.py` / 新增测试 / 新增脚本 / 文档，不得触碰 engine 层（scorecard / governance / memory / lifecycle / registry / measure / layer2_factor）。
- **验收:** 基线全绿；`test_experiment_validate_parity.py` 零改动。

### P1 — 接线（I1 → I2 → I3）
- **I1 (M)：validate_hook 契约 + 轮起始冻结快照**
  - `run_round` / `run_experiment` 新增 `validate_hook: Callable[[AlphaHypothesis], ValidationRun] | None`（默认 None = B7 零变化）；
  - 新增 `_build_candidate_snapshot(registry) -> tuple[AlphaHypothesis, ...]`：纯函数，`status == "backlog"` 且 `can_auto_validate` 通过且 `resolve_auto_validation_source` 返回 `(spec, "")`；冻结只读 tuple（B2）；在 `_generate_batch` 前构建；**候选必须稳定排序（按 hypothesis_id），相同输入下候选顺序、统计结果与验证顺序确定性一致**（防 DB 返回顺序漂移导致测试/审计抖动）；
  - 验证循环：逐候选 `validate_hook(candidate)`，收集 ValidationRun；异常按候选捕获 → `hook_error`（skip + reason + 异常消息进报告，round 继续）（B1）；
  - `RoundResult` 新增（带默认值，向后兼容）：`snapshot_total` / `auto_validated` / `deferred` / `unsupported` / `guardrail_skipped` / `hook_errors: dict` / `per_candidate: tuple[dict, ...]`；
  - run_round 自身零 verdict/lifecycle 写入（B6 守恒由测试断言）；
  - `validation_runner.make_validate_hook(registry, evaluation, factor_store, *, exchange) -> Callable[[AlphaHypothesis], ValidationRun]`：内部 = `resolve_auto_validation_source` → `run_validation(...)`（factor 路径），canonical 实现；
  - 旧 `approval_callback` / `ics_provider` / `window_returns` deprecated：validate_hook 为 None 时原逻辑逐位保留（B7）；validate_hook 存在时不再调用 validate_step。
  - **验收:** 快照冻结 / at-most-once / 写入归属 / hook_error 隔离 / None 兼容单测全绿。
- **I2 (S)：source 三态解析 + skip 语义**
  - 新增 `resolve_auto_validation_source(hypothesis) -> tuple[SourceSpec | None, str]`（纯函数，B3 优先级确定）：`signal:` 前缀 → `(None, "signal_auto_validation_deferred")`；未知 `x:` 前缀 → `(None, "unsupported_source")`；否则 `(SourceSpec.for_factor(source), "")`；
  - 快照扫描分流：factor → candidate；signal / 未知 → deferred / unsupported 统计，零写入、status 不变（B4）；
  - guardrail skip（terminal / regime）经 `can_auto_validate` 先过滤，计入 guardrail_skipped；
  - **验收:** 三态矩阵单测；skip 零写入（ledger/draft 无新记录）；坏 source 轮正常完成。
- **I3 (S)：CLI `experiment run` 装配 + 报告**
  - `cmd_alpha_experiment`：factor_db 经 `_validate_store_paths` 解析 → `make_validate_hook(...)` → `run_experiment(validate_hook=...)`；
  - 输出扩展：snapshot_total / auto_validated / deferred / unsupported / guardrail_skipped + 每候选 gate status + skipped_reason；
  - dry-run：`simulate_experiment` 快照计划模式（B5）——构建计划（候选 + 三态解析 + skip 理由预览），不调用 hook、不测量、evaluation=None 零写；
  - **验收:** CLI 端到端（backlog → passed/killed/backlog）；dry-run 零写断言；signal/未知 source 显示 deferred/unsupported 且退出码 0。

### P2 — 测试矩阵（I4）
- **动作:** 新增 `tests/test_round_validation_hook.py`：
  - B1 hook 异常隔离（抛异常候选 → hook_error，其余正常，round 完成）；
  - B2 快照冻结 + at-most-once（中途注册/批准不进本轮；同轮不重复验证）；
  - B3 三态优先级（signal:/未知前缀/factor 默认；同 source 跨轮一致）；
  - B4 skip 零写入（deferred / unsupported / guardrail / no_ic_points / no_window_returns / hook_error 均无 ledger/draft 记录、status 不变）；
  - B5 dry-run 不执行验证（simulate 零 hook 调用、零测量、零写）；
  - B6 terminal-event 守恒（轮内新增 terminal 数 == 各候选 run_validation 产出 terminal 数之和）；
  - B7 None 兼容（validate_hook=None 与现状逐位一致；approval_callback deprecated 路径全绿）；
  - 写入归属：hook 路径下 EvaluationLedger / LifecycleLedger 事件数 == 各候选单独 run_validation 之和；
  - `tests/test_experiment_validate_parity.py` 零改动全绿；
  - B3 退出门：deprecated 路径 + hook 路径分别全绿。
- **验收:** B1..B7 全绿；B3 门双路径全绿。

### P3 — 文档 + 回归 + 合入（I5）
- **动作:** `docs/implementation/EP1_Phase5_Implementation_Log.md`；迁移分析 开放问题 2/4 标记决议；ADR-0507 状态行记录已实施；定向回归 + A2/B1/B2/B3/B4/B5 门。
- **验收:** `git diff --name-only` 仅 `experiment.py` / `validation_runner.py` / `cli/alpha.py` / 新测试 / 新脚本 / 文档；六门全绿。

## 4. 测试执行顺序
1. **P0 基线**（先于一切实现）：B3 门 deprecated 路径 + A2/B1/B4 门 + 定向测试基线。
2. **P1**：I1 快照/写入归属单测 → I2 三态单测 → I3 CLI 端到端 + dry-run 零写。
3. **P2**：B1..B7 矩阵 + B3 门双路径。
4. **P3**：六门回归 + 定向回归全绿 + 合入。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| run_round 语义变化破坏 B3 退出门（deprecated 参数路径） | 高 | B7 零变化 + P0 先锁定基线；I1 不改旧路径；P2 双路径全绿断言 |
| hook 路径与 validate_step 判定漂移 | 高 | 复用 run_validation（唯一入口，AD-1）；`test_experiment_validate_parity.py` 零改动；B6 事件守恒断言 |
| 快照把中途批准的假设漏掉/多验 | 中 | B2 冻结语义 + at-most-once 单测（中途新批准不进本轮） |
| 坏 source / hook 异常导致轮失败 | 高 | B1 / B4 隔离语义：逐候选 skip / hook_error，round 继续；CLI 退出码语义冻结 |
| dry-run 意外写库或执行测量 | 高 | B5：simulate 零 hook 调用、evaluation=None 不建库；测试断言 db 字节级一致 |
| 范围膨胀（signal 自动验证 / 调度器 / V1 契约升级被引入） | 高 | AD-4 / AD-3 defer 记录；DoD 零引擎改动断言 |

## 6. 定义完成（EP1 Phase 5 DoD）
- [ ] P0 基线确认：B3 门 deprecated 路径 + A2/B1/B4 门 + 定向基线全绿
- [ ] I1：validate_hook 契约 + 轮起始冻结快照 + make_validate_hook 工厂；写入归属/快照/异常隔离/None 兼容单测全绿
- [ ] I2：source 三态解析（B3 优先级）+ skip 零写入（B4）
- [ ] I3：CLI 装配 + 报告 + dry-run 计划模式（B5）
- [ ] I4：B1..B7 测试矩阵全绿；B3 门 deprecated + hook 双路径全绿
- [ ] B6 terminal 守恒公式冻结：`terminal_events_created == number_of_candidates_for_which_run_validation_actually_executed`（= 实际执行 run_validation 的候选数）；guardrail_skipped / deferred / unsupported_source / hook_error 均不贡献 terminal event（保护"自动验证 ≠ 自动治理"边界）
- [ ] I5：Implementation Log + 迁移分析开放问题 2/4 标记决议 + 六门全绿
- [ ] 零引擎改动：`git diff --name-only` 仅 experiment.py / validation_runner.py / cli/alpha.py / 新测试 / 新脚本 / 文档

## 7. EP1 Phase 5 之后（记录，不在本期）
- 定时/调度连续验证（AD-3 defer；需调度器 + operator 控制）。
- signal-source 自动验证（V1 source-type 标记，独立 ADR）。
- regime 切片（ADR-B）后 guardrail 语义更新。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。
