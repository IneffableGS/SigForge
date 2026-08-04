# EP1 Phase 5 Issue Breakdown — round validation hook + 连续验证触发

> **Status: Draft for Granularity Review**
> **Freeze:** `docs/adr/0507-ep1-round-validation-hook.md` v0.2 Approved（AD-1..AD-7）
> **前置材料:** `docs/audit/migration-impact-ep1-production-wiring.md`（开放问题 2/4、D-4 defer）、`docs/adr/0503-automated-experimentation.md`（BE-1/BE-2/BE-6）、`docs/implementation/EP1_Phase3_Implementation_Log.md`（D-1 冻结）
> **范围:** `run_round` / `run_experiment` 轮起始候选快照自动验证（validate_hook）+ CLI `experiment run` store 装配与报告 + 测试/文档。`experiment.validate_step` 保留 deprecated（零删除）；scorecard/governance/memory/lifecycle/registry/measure 零改动；不动 B4 cursor；不引入调度器；signal 自动验证 defer。

## 0. 已冻结决策（ADR-0507 v0.2，全部 A/已确认）
- **AD-1**：`run_validation` 是生产验证唯一入口；`validate_step` 废弃但保留为 legacy/reference（B3 退出门 + parity 测试引用）。
- **AD-2**：轮内验证 = 注入式 `validate_hook: Callable[[AlphaHypothesis], ValidationRun] | None`；真相写入链路冻结 `validate_hook → run_validation → EvaluationLedger / LifecycleLedger`；**run_round 不重复写 verdict / lifecycle event**（可审计：轮内 ledger 事件数 == 各候选 run_validation 事件数之和）。
- **AD-3**：连续验证 v0.1 = **轮起始一次性冻结 candidate snapshot**；快照冻结后**每个 candidate 本轮最多验证一次**；source 不支持（signal → deferred / 未知 → unsupported_source）与 guardrail skip（terminal / regime）均显式 skip + reason，不写证据、不判 killed、不毁轮。
- **AD-4**：source 三态——`factor:xxx`（默认裸 id，`for_factor`）→ 自动验证；`signal:xxx` → deferred（`signal_auto_validation_deferred`）；未知前缀 → `unsupported_source`；skip ≠ killed；坏 source 不毁轮。signal 自动验证整体 defer（V1 契约不升级）。
- **AD-5**：guardrail 不变（`can_auto_validate`：terminal / regime skip）。
- **AD-6**：轮级共享 `window_returns` 退役（生产路径每假设派生；参数 deprecated 兼容）。
- **AD-7**：D-1 细化——不新增 `--production` 旗标；轮即生产验证驱动器。

## 1. 目标
把"实验轮 → 人类批准 → 手动验证"断链改为"轮起始快照自动验证"：`run_round` 经 validate_hook 走生产 harness `run_validation`，闭环不引入调度器；同时保持 B3 退出门双路径全绿、零引擎改动、W2 不变（draft 队列永不被自动验证）。

## 2. Issue 列表

### P5-I1: validate_hook 契约 + run_round/run_experiment 轮起始冻结快照
- **契约:** ADR-0507 AD-2 / AD-3。
- **范围:**
  - `run_round` / `run_experiment` 新增 `validate_hook: Callable[[AlphaHypothesis], ValidationRun] | None`；
  - 轮起始（`_generate_batch` 前）建立**冻结快照**：`status == "backlog"` 且 `can_auto_validate` 通过且 source 受支持的假设，一次性纳入只读候选 tuple；本轮固定，中途新批准不进入；
  - 每个候选最多调用一次 hook；结果聚合进 `RoundResult`（新增 snapshot_total / auto_validated / deferred / unsupported / guardrail_skipped 统计 + 每候选 gate_status/skipped_reason）；
  - run_round 自身零 verdict/lifecycle 写入（唯一来源 = hook 内 run_validation）；
  - `validation_runner` 新增 `make_validate_hook(registry, evaluation, factor_store, *, exchange) -> Callable[[AlphaHypothesis], ValidationRun]` 工厂（canonical hook 实现，仿 `provider_for` 风格，内含 source 三态解析）；
  - 旧 `approval_callback` + `ics_provider` + `window_returns` deprecated：validate_hook 为 None 时走原 legacy 路径（B3 退出门兼容）；validate_hook 存在时不再调用 validate_step。
- **边界断言:** B1（hook 异常隔离）/ B2（snapshot 不可变）/ B6（terminal-event 守恒）/ B7（validate_hook=None 完全兼容）——定义见 §6。
- **验收:** 快照语义单测（冻结、at-most-once）；hook 路径下 ledger 事件数 == 各候选 run_validation 事件数之和（写入归属）；B3 退出门 deprecated 路径仍全绿。
- **测试:** 新增（快照冻结 / at-most-once / 写入归属 / legacy 兼容 / make_validate_hook）。
- **依赖:** 无。**风险:** 中（run_round 语义变化，B3 门必须保持绿）。

### P5-I2: source 三态解析 + skip 语义
- **契约:** ADR-0507 AD-4 / AD-5。
- **范围:**
  - 新增 `resolve_auto_validation_source(hypothesis) -> tuple[SourceSpec | None, str]`：`signal:` 前缀 → `(None, "signal_auto_validation_deferred")`；未知 `x:` 前缀 → `(None, "unsupported_source")`；否则 factor 默认 → `(SourceSpec.for_factor(source), "")`；
  - 快照扫描按解析结果分流：factor → candidate（进 hook）；signal/未知 → deferred/unsupported 统计，不写证据、不 killed、status 保持 backlog；
  - guardrail skip（terminal / regime）经 `can_auto_validate` 先过滤，不进快照，计入 guardrail_skipped；
  - 单个坏 source 只影响自身候选，round 继续生成与其余验证（不 raise）。
- **边界断言:** B3（source 三态优先级）/ B4（skip 零写入）——定义见 §6。
- **验收:** 三态单测；skip 后 status 不变；含坏 source 的轮正常完成（退出码 0，报告含 skip 明细）。
- **测试:** 新增（三态矩阵 / skip 不毁轮 / status 不变）。**依赖:** P5-I1。

### P5-I3: CLI `sf alpha experiment run` store 装配 + 自动验证报告
- **契约:** ADR-0507 AD-7（轮 = 生产验证驱动器，无新旗标）。
- **范围:**
  - `experiment run` 装配 factor_store（复用 `_validate_store_paths` 路径解析）+ `make_validate_hook` → `run_experiment(validate_hook=...)`；
  - 输出扩展：快照统计（snapshot_total / auto_validated / deferred / unsupported / guardrail_skipped）+ 每候选 gate status + skipped_reason；
  - dry-run（`simulate_experiment`）快照**计划模式**：列出候选/解析结果/skip 理由，不执行测量、零写（与 BE-6 一致，evaluation=None 不建库）；
  - signal/未知 source 在报告中显示 deferred/unsupported 且不失败。
- **边界断言:** B5（dry-run 不执行验证）——定义见 §6。
- **验收:** CLI 端到端（backlog → 验证 → passed/killed/backlog）；dry-run 零写断言（db 字节级一致）；坏 source 轮退出码 0。
- **测试:** 新增 CLI 用例（端到端 / dry-run 零写 / 坏 source）。**依赖:** P5-I1 / I2。

### P5-I4: 测试矩阵 + B3 退出门双路径
- **契约:** AD-1 / AD-2（parity 与写入归属）。
- **范围:**
  - hook 纯写入：run_round + hook 后 EvaluationLedger / LifecycleLedger 事件数与各候选单独 run_validation 一致（无重复写）；
  - 快照：冻结、at-most-once、中途新批准不进本轮、重复轮次各自独立；
  - skip 矩阵：signal deferred / 未知 unsupported / regime / terminal / no_ic_points / no_window_returns——全部 skip + reason、不 killed、不毁轮；
  - dry-run 零写；`tests/test_experiment_validate_parity.py` 零改动全绿（validate_step 未动）；
  - B3 退出门：deprecated 路径 + hook 路径分别全绿。
- 边界断言 B1..B7 全覆盖测试（异常隔离 / 不可变 / 三态优先级 / 零写入 / dry-run 不执行 / terminal 守恒 / None 兼容）。
- **依赖:** P5-I1 ~ I3。

### P5-I5: 文档 + 回归 + 合入
- **契约:** 全部。
- **范围:** `docs/implementation/EP1_Phase5_Implementation_Log.md`；迁移分析 开放问题 2/4 标记决议；ADR-0507 标记已实施（或记录）；定向回归（experiment / validation_runner / cli_alpha_validate / generic_ic_measurement）+ A2/B1/B2/B3/B4/B5 门。
- **验收:** `git diff --name-only` 仅 `experiment.py` / `validation_runner.py` / `cli/alpha.py` / 新测试 / 新脚本 / 文档；引擎零改动。
- **依赖:** P5-I1 ~ I4。

## 3. 依赖与执行顺序

    P1（I1 → I2 → I3）→ P2（I4 测试矩阵）→ P3（I5 文档 + 回归 + 合入）

## 4. 合入前验收
1. B3 退出门双路径全绿（deprecated + hook）。
2. 写入归属：快照轮内 ledger 事件数 == 各候选 run_validation 事件数之和。
3. skip 语义：deferred / unsupported / regime / terminal 均 skip + reason，不 killed、不毁轮。
4. `tests/test_experiment_validate_parity.py` 零 diff 全绿；A2/B1/B2/B3/B4/B5 门全绿。
5. 零引擎改动：scorecard / governance / memory / lifecycle / registry / measure 均未触碰。
6. B1 hook 异常隔离：单候选 hook 抛异常 → hook_error 计入报告，round 不失败。
7. B2 snapshot 不可变：快照为冻结只读 tuple，中途新增不进本轮。
8. B3 source 三态优先级：解析纯函数、顺序确定（signal: → 未知前缀 → factor 默认）。
9. B4 skip 零写入：全部 skip 类别不产生 ledger / DraftStore 记录。
10. B5 dry-run 不执行验证：simulate 零 hook 调用、零测量、零写。
11. B6 terminal-event 守恒：轮内新增 terminal event 数 == 各候选 run_validation 产出 terminal 数之和。
12. B7 None 兼容：validate_hook=None 时旧路径逐位一致（B3 门 deprecated 参数路径全绿、既有测试零改动全绿）。

## 5. 粒度决策（无新增决策点；ADR-0507 已冻结）
- dry-run = 快照计划模式（不执行测量；与 BE-6 零写一致）。
- signal 自动验证 defer；V1 契约不升级。
- 不新增 `--production` 旗标；不引入调度器；不动 B4 cursor。

## 6. 边界断言（7 条，跨 Issue 强制）
- **B1 hook 异常隔离 + 禁状态迁移**：单候选 hook 抛异常（任意 Exception）→ 该候选记为 hook_error（skip + reason + 异常消息进报告），不向 round 传播；**不写 EvaluationLedger、不写 LifecycleLedger、不修改 hypothesis.status、不生成 passed/killed**，继续处理下一个假设；**禁止把异常转译为 killed**；其余候选与生成照常，round 正常完成。
- **B2 snapshot 不可变**：轮起始快照为冻结只读 tuple；round 内不得修改/追加/删除；中途新批准/新注册假设不进本轮。
- **B3 source 三态优先级**：解析为纯函数，优先级确定——signal: 前缀 → 未知 x: 前缀 → factor 默认；同一 source 任意轮次解析一致。
- **B4 skip 零写入**：deferred / unsupported / guardrail_skipped / no_ic_points / no_window_returns / hook_error 均零写入（EvaluationLedger / LifecycleLedger / DraftStore 无新记录，status 保持 backlog）；skip 仅体现在派生报告。
- **B5 dry-run 不执行验证**：simulate_experiment（--dry-run）只做快照计划（候选 + 三态解析 + skip 理由预览），不调用 validate_hook、不执行测量；零写由构造保证（evaluation=None 不建库）。
- **B6 terminal-event 数量守恒（公式冻结）**：`terminal_events_created == number_of_candidates_for_which_run_validation_actually_executed`（= 实际执行 run_validation 的候选数）；guardrail_skipped / deferred / unsupported_source / hook_error 均不贡献 terminal event；run_round 自身不新增任何 terminal event（AD-2 事件守恒的 terminal 子集，保护"自动验证 ≠ 自动治理"边界）。
- **B7 validate_hook=None 旧路径完全兼容**：不传 validate_hook 时行为与现状逐位一致——B3 退出门 deprecated 参数路径全绿、simulate_experiment 与既有测试零改动全绿；无 hook 时轮内零自动验证（W2 队列停靠不变）。