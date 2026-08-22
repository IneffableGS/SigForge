# LIVE_EXECUTION_PILOT — P2 Demo 人工单次 Runbook

- 日期：2026-08-22
- 基线：HEAD `1e91420`（Blocker Clearance Wave 期间不 push）
- 状态：**人工启动、人工停止、单次执行**；本 Wave 不执行任何 Demo 订单。

## 0. 目的

P2 阶段用 Binance Demo（`demo-fapi.binance.com`，`BINANCE_DEMO_API_KEY/SECRET`）验证
`PilotHarness → TradeIntent(HUMAN) → ExecutionPipeline → HITL → OMS → Demo venue` 全链，
产出 pilot evidence（`pilot_data/pilot/evidence/`），不触碰 certification/promotion。

## 1. 前置条件（全部为人工/环境动作，不由代码替代）

1. 在仓库**之外**配置环境变量（不写入仓库、不打印）：
   `BINANCE_DEMO_API_KEY`、`BINANCE_DEMO_API_SECRET`。
2. 人工批准 `PILOT_REAL_EXECUTION_ENABLED=True`（独立 Enablement Wave 代码变更）。
3. `sig-forge pilot readiness --phase demo --config-dir config/pilot --data-dir pilot_data`
   必须 `passed=true`（含 credential presence、runtime_truth evidence 注入）。
4. Demo runtime truth 单次执行（人工启动/停止）：
   - `build_demo_app(config_dir="config/pilot", data_dir="pilot_data")`
   - `run_trading_startup_recovery(sf, venue_connected=True)`（truth/reconciliation）
   - `run_ledger_recovery(sf)`（in-flight ledger 对账）
   - 结果作为 `runtime_truth` evidence 提供给 readiness/enablement。

## 2. 单次执行流程（每步人工触发，禁止自动发单）

```text
1. sig-forge pilot plan     --phase demo --side long --notional 10 --equity 5000
   # sizing 钳制到 1% 下限；真实名义 = demo equity x 1% <= 60 USDT (P2 cap)
2. sig-forge pilot request  --phase demo --notional 10 --equity 5000 --consent-real
   # 创建 PendingApproval（不成交）
3. 人工核对 approval 与资金/仓位后：
   sig-forge pilot confirm  --phase demo --approval-id <id>   # 唯一真实下单入口
4. 观察 fill truth / protection（stop/take）：
   sig-forge pilot status   --phase demo
5. 人工决定平仓：
   sig-forge pilot exit     --phase demo --symbol SOL/USDT    # ExitController/PositionManager
6. 对账与证据：
   run_ledger_recovery(sf) -> reconciliation evidence
   pilot evidence 自动包含 TCA（spread=UNKNOWN，net=None，不伪造）
7. 停止：
   sig-forge pilot stop     --phase demo --reason "P2 session complete"
```

## 3. 硬性规则

- 每次 OPEN 必须人工 `pilot confirm`；`auto_confirm_modes=[]`。
- 无 `--auto-confirm / --force / --skip-risk / --skip-hitl / --bypass-readiness`。
- kill switch / emergency flatten / reconciliation SEV-1 / truth 未验证 → NO_NEW_ORDER。
- fill truth 缺失 → 不伪造，走 fill recovery。
- pilot evidence 仅写入 `pilot/` 命名空间；cert 字段恒 None；不写 promotion registry。
- 停止条件：日亏上限（risk yaml 3%）/ kill / SEV-1 / 人工停止。

## 4. 退出标准

- Demo 单笔 open+exit 完成；reconciliation 无 SEV-1；TCA evidence 独立保存；
- `PILOT_REAL_EXECUTION_ENABLED` 保持人工批准语义；P3 需独立人工批准。
