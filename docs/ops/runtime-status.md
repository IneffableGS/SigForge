# SigForge Runtime Status & Profile Matrix（WP-06）

> 更新：2026-08-07。本文档如实记录 `sig-forge serve` 的真实职责与
> NOT VERIFIED 项，**不虚构任何真实运行验证**。

## `sig-forge serve` 实际职责（以 `api/app.py` 代码为准）

启动内容：

- FastAPI（`/health`、`/metrics`、`/ui`、`/docs` 等）
- 心跳文件写入（`data/health/sigforge_heartbeat.json`，约每 10s）
- 可选 alert watch loop（`alerts.enabled && run_on_serve`；信号扫描，只发分析/告警消息，**不产生订单**）
- freqtrade fill-ingest loop（仅当 `execution.backend == "freqtrade"` 且 profile 启用时）

**不包含**（明确定义）：

- ❌ trading loop / strategy scheduler：不存在
- ❌ 自动产生 TradeIntent：不存在
- ❌ 自动下单：不存在（交易触发只能通过显式 `POST /trade` 或显式 CLI）
- ❌ Startup Recovery / `ExecutionTruthStartup`：代码存在，**未接入 serve**

## Profile Matrix（以当前 config/code 为准）

| Capability | analysis（`config/`） | trading（`config/soak_testnet/`） |
| --- | --- | --- |
| `profile_role` | `analysis` | `trading` |
| live trading | BLOCKED（`build_live_app()` 拒绝，WP-01） | gate-controlled（testnet/live HITL 强制） |
| submission ledger | flag/profile dependent（默认 OFF） | explicit（soak profile `submission_ledger_v0` 启用） |
| watchdog | 默认 OFF（`observability.watchdog.enabled: false`） | 默认 OFF（显式开启后方启用） |
| serve 自动交易循环 | NO | NO |
| Startup Recovery | 不自动 | 当前不自动（未接入 serve） |
| Feishu callback | signature/token gated | signature/token gated |
| approval_timeout_sec | 600 | 600（WP-06 对齐 WP-03 决策） |

## Explicit NOT VERIFIED

```text
Windows Service install/start/stop            NOT VERIFIED（WP-08）
SCM crash restart                             NOT VERIFIED（WP-08）
Windows reboot recovery                       NOT VERIFIED（WP-08）
Sleep(S3)/wake 行为                           NOT VERIFIED（WP-08）
Task Scheduler 注册的 watchdog                NOT VERIFIED（WP-08）
Feishu 生产侧 E2E（真实 webhook/卡片回调）    NOT VERIFIED（需真实飞书配置）
Live trading                                  NOT VERIFIED
Startup Recovery 接入 serve                   NOT VERIFIED
```

## strategy_port_v0 定位

`StrategyPort`（`contracts/strategy_port.py`）为 **experimental / backtest track**：
唯一消费者 `BacktestSpineRunner`；`execution.strategy_port_v0` 默认 OFF。
Production execution **不经过** StrategyPort（生产路径：
`L4 DecisionOrchestrator → TradeIntent → pipeline.propose`）。
