# T3-B — Task / Lifecycle Governance（Evidence）

> Date: 2026-09-02 · HEAD: `8217fb5` → T3-B commit

## R1 — Task-level lifecycle observability（最小 task manifest）

- `application/task_registry.py`：TaskRegistry（started_at / last_tick / cadence /
  exception_count / status / last_error）；纯观测，无 scheduler/supervisor，
  不改任务语义/cadence/retry。
- api lifespan 接线：7 个 serve tasks 经 `_launch` 注册 + done-callback
  （CancelledError→stopped；异常→failed；creation 异常→failed_at_start）。
- 4 个 trading_runtime periodic loop（ledger recon / fill recovery / risk halting /
  truth healing）加可选 `registry/task_name` hook：成功 tick、异常计数；
  调用方不传则语义不变。
- inline heartbeat loop 加 registry tick/exception；alert watch / fill ingest 以
  done-callback 观测死亡（其 tick 由各自内部循环处理——tick 计数 PARTIAL，已记录）。

## R2 — fill recovery interval scope bug（修复）

- 修复前：`fill_recovery_task` 复用 ledger-recon 局部 `interval` 变量 → 两 gate
  独立时（recovery_v0 ON + submission_ledger_v0 OFF）lifespan 启动 NameError（latent）。
- 修复后：`fill_interval = max(60, 300)` 独立解析（函数默认 cadence）；
  两 gate 独立求值。4 组合测试锁定（ledger/fill ON-OFF × 4）。

## Shutdown evidence

- lifespan shutdown：cancel 前写 **stopping heartbeat**（`process_status="stopping"`）
  + registry.stop 全部任务；cancellation 语义不变。
- 测试锁定源码顺序（stopping-write 先于 task.cancel）。
- **PARTIAL（诚实记录）**：真实代码无显式 DB flush 步骤；崩溃一致性由 SQLite WAL
  保证，优雅“flush→cancel”语义未证明，不伪造。

## R3 — lifecycle exit checks 触发链（read-only tracing）

- `run_periodic_lifecycle_exit_checks`（trading_runtime:283）：仅 def + 单元测试，
  **serve（api lifespan）无 caller**（VERIFIED）。
- 退出触发另存在两条链：事件/bridge 驱动（protector.lifecycle_observer=bridge.notify、
  strategy_engine position_lifecycle / exit_triggers）与 watchdog 可选
  `exit_evaluator.run_exit_checks`（watchdog 部署 launcher NOT VERIFIED）。
- 结论：periodic exit-checks 循环未调度 → 周期退出评估缺口 **NOT VERIFIED**（事件链
  是否完整覆盖未证实）；**deferred，留待后续 Human Gate**；本 wave 不新增 scheduler。

## 验证

- 新测试 `tests/test_t3b_task_lifecycle.py` 5 passed；相关回归 96 passed
  （lifecycle_polling / risk_halting / live_startup / mode_runtime / pilot_cli /
  metrics / wp08b / wp02_health / risk_metrics）
- governance 8/8（`new_violations=[]`、dead_code 18）；Frozen/P5/live_preflight
  0 diff；`git diff --check` pass；USER WIP 未动
