# Wave E — T2 Frozen Invariant Enforcement（Completion Evidence）

> Date: 2026-09-02 · Wave C 收敛补丁独立 commit: `1e8bac2` · Wave E commit: `3e7fc96`
> （本文件随 Wave E commit `3e7fc96`）
> Baseline: ADR-0515（APPROVED）· Wave E Human Gate 已授权（scope：pipeline 两入口 +
> cross_state_invariant 真实数据源 + trading_runtime startup/periodic；禁改 live_preflight；
> 不新增 governance exception）

## 1. Runtime Enforcement（pipeline.py，Frozen，C1-FZ-002/003 覆盖，无新 exception）

- `propose()`：`run_protector` 之后、risk/approval/execution 之前，LIVE 下统一 I6 gate
  （覆盖 auto-execute 分支——同一入口拦截）
- `confirm_and_execute()`：`run_protector` 之后、approval confirm / OrderCommand / fill 之前，
  LIVE 下统一 I6 gate
- I6 复用 `application/cross_state_invariant.evaluate_live_execution_invariants`（单一 evaluator）
- 违反（I1–I4 任一）：reject（ProposalResult/OrderResult fail）+ `opens_blocked=True` +
  evaluation ledger kind=`cross_state_invariant_block`（`_record_invariant_block`）+ fail-closed
- close-only safety（protector/flatten/fallback）在 gate 之前执行，**不被 I6 阻断**

## 2. Real State Source（cross_state_invariant.py，非 Frozen）

- `snapshot_from_pipeline(pipeline)`：消费既有 authority——
  `submission_ledger.states()`（真实 UNKNOWN/SUBMITTING）、
  `position_sync.recovery_state`/`opens_blocked`、`trading_context.trading_state`、
  R7 `current_readiness_verdict`
- 规则冻结：UNKNOWN/SUBMITTING = violation；reconciliation-only；无 age/grace；
  数据缺失 fail-closed；无 bypass flag
- `evaluate_runtime_invariants_for(sf)`：集中 isinstance(ExecutionPipeline) 门（mock harness 不可强制）

## 3. Startup / Periodic（trading_runtime.py，非 Frozen）

- `ensure_live_startup_truth_and_risk`：truth/reconciliation/risk 之后加 invariant 检查，
  违反 → `LiveStartupTruthError`（fail-closed）
- `run_periodic_risk_halting`：循环内 periodic invariant 检查，违反 → warning（阻断由
  pipeline gate 权威执行）
- **未修改 `application/live_preflight.py`；未新增 T2-WE-001 exception**

## 4. Wave C 收敛补丁（独立 commit `1e8bac2`）

- `repository.recompute_position(symbol, *, protection=None)`：首次投影附加 OrderResult
  protection 元数据（stop/take ids+prices/leverage/liquidation）；existing 保留原值；
  Position truth 仍为 fill 投影（元数据非第二 authority）
- pipeline legacy 分支（REVERSE+default）传 `_protection_metadata(result)`；**flags-ON 路径未改**
- 修复：`test_execution_m1_integration`（stop_loss_order_id 持久化）+ protector 保护单管理依赖

## 5. 测试与证据

- Wave E 新测试 9 passed（propose/confirm gate、真实 authority 读取、missing-ledger fail-closed、
  gate ledger 记录、startup raise/skip、runtime helper）
- I1–I4 矩阵（Wave D 16）+ Wave E 9 = **25 passed**
- 回归：safety/execution 170 passed（OMS/protector×3/risk_state/sole_path/wp03/dry_run/
  algo_protection/approval_expired/flatten/kill/safety_state/trading_safety/risk_guard_kill/
  phase2b5/emergency_promote/m1）；pilot/integration/live-startup/readiness 118 passed
- governance：8/8 PASS（`new_violations=[]`、frozen violations=0、dead_code 18 未增）
- `git diff --check` pass；Frozen diff = 仅 pipeline.py（既有 exception 覆盖）+ repository.py（非 Frozen）
- P5 = 0 diff；USER WIP 未动

## 6. Known Limitations

- LIVE 下 readiness（R7 当前 NOT eligible）恒 fail-closed → LIVE 执行天然被 I4 阻断
  （与无 live 授权一致）
- flags-ON 路径 protection metadata 持久化未经证据确认（本轮未改；若需核对属后续）
- startup/periodic 对非 ExecutionPipeline harness 不强制（isinstance 门，生产恒为真实 pipeline）
