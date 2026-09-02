# T3-D — Restart / Recovery Drill（Verification Evidence）

> Date: 2026-09-02 · baseline HEAD: `7e9b82a`（T3-C）→ T3-D commit `4fb5dd0`
> （docs-only，验证既有覆盖）

## 结论：restart / recovery lifecycle = VERIFIED within covered scope

限定范围（诚实声明）：VERIFIED 仅指**本仓库既有测试与故障演练所实际覆盖的
机制层/故障路径**（下表各项），**不构成未经证明的完整生产进程 E2E**——完整
进程级 E2E（真实 venue、长时间、多进程编排）仍 NOT VERIFIED，留待真实部署验证。
无需重复造测试。

按指令，T3-C 已覆盖 storage/task/single-flight；restart 全链由既有套件覆盖，
本阶段只做证据批验证：

| 链节 | 覆盖证据（测试） | 结果 |
| --- | --- | --- |
| graceful shutdown / crash simulation | crash_drill_helpers、test_wp02_restart_safety、f2b restart drill（scripts/ops） | 通过 |
| startup recovery（truth/fill/position/ledger） | test_live_startup_truth_risk、run_trading_startup_recovery 套件 | 通过 |
| UNKNOWN/SUBMITTING convergence（F-1 60s 保护） | test_ledger_recovery_age_gate、test_ledger_reconcile_loop | 通过 |
| fill recovery（SUBMITTED→fill 收敛，idempotent） | test_fill_recovery、test_alpha_awaiting_fill_recovery | 通过 |
| position/truth reconciliation | test_execution_truth_reconciliation、test_position_sync_blocks_open、test_execution_io_integration（protection metadata） | 通过 |
| safety state preservation | WP-08B runtime API、live startup risk/truth 套件 | 通过 |
| duplicate side-effect prevention | submission single-flight（T3-C drill）、fill_immutable idempotent、position recompute determinism（T1） | 通过 |
| task restart（lifespan） | T3-B/T3-C registry liveness + dead 检测 | 通过 |

证据批合计：**55 passed / 0 failed**（wp02_restart_safety / crash_drill_helpers /
fill_recovery / ledger_recovery_age_gate / ledger_reconcile_loop /
execution_truth_reconciliation / intent_submission_ledger / live_startup_truth_risk /
position_sync_blocks_open / execution_io_integration）。

## 边界

Frozen/P5/live_preflight/config：0 diff；governance 8/8；USER WIP 未动；
未修改任何 production code（docs-only stage）。
