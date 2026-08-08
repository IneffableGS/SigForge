# WP-08F F-5 Soak Design（14 天 Demo）

> Status: **DESIGN + READINESS ONLY — soak NOT started**
> Date: 2026-08-07
> Baseline: `94d295a`（F-1/F-2 已封存）

## 1. Executive Summary

F-1/F-2 已在真实 Binance Demo 验证完整 execution spine。F-5 的目标是把该
spine 持续运行 14 天，验证长期稳定性：restart/recovery、reconciliation、
watchdog alert/recovery、订单闭环一致性。采用独立 data 目录
`data/soak_testnet_v2`、Binance Demo only、显式 `/trade → /trade/confirm`
驱动，绝不接入策略自动交易或 watch/alert 作为订单生成器。

**本设计发现 1 个 P1 前置缺口（见 §10），需要修复后才能启动 soak。**

## 2. Soak 参数表

| 参数 | 值 |
| --- | --- |
| Environment | `demo`（`demo-fapi.binance.com`） |
| Data dir | `data/soak_testnet_v2`（独立，全新） |
| Duration | 14 天（最小 7 天，推荐 14 天） |
| Real execution samples | ≥20 笔显式 `/trade → /trade/confirm` 闭环 |
| Restart / recovery | ≥3 次 |
| Reconciliation | ≥5 次 |
| Watchdog alert/recovery | ≥2 次 |
| Failure criteria | 0（重复下单 / 盲重试 / 三方不一致 / Mainnet / secret） |
| 订单驱动 | 显式 API 调用，人工/定时触发；无自动 TradeIntent |
| 独立 `Native Outcome` 样本 | ≥50 为 live-alpha gate，非 F-5 硬约束 |

## 3. Soak 架构

```text
Windows runtime（本机进程）
  ├── sig-forge serve-trading --env demo --data-dir data/soak_testnet_v2
  │       ├── startup heartbeat -> recovery -> READY
  │       ├── /health / /trade / /trade/confirm（显式驱动）
  │       └── heartbeat 持续写入 data/soak_testnet_v2/health/
  ├── External watchdog（Task Scheduler，每分钟）
  │       └── 读 data/soak_testnet_v2/health/sigforge_heartbeat.json
  │           -> OBSERVE -> DETECT -> ALERT（Feishu）
  └── Soak driver（scripts/ops/soak_driver.py，新设计）
          └── 定时显式 POST /trade -> POST /trade/confirm -> 记录 -> cleanup
```

## 4. Soak 启动 / 停止 / 恢复

### 启动

```powershell
# 1. 确保 data/soak_testnet_v2 不存在或已归档（全新独立目录）
# 2. 启动 trading runtime
python -m sigforge.cli.main serve-trading --env demo `
  --config-dir config/soak_testnet --data-dir data/soak_testnet_v2 `
  --host 127.0.0.1 --port 8000
# 3. 验证 /health -> ready、truth_verified=true
# 4. 注册 watchdog 指向 v2 heartbeat
powershell -File scripts/ops/register_runtime_watchdog_task.ps1 `
  -DataDir data/soak_testnet_v2 -Verify
```

### 停止

```text
1. 完成/取消所有 pending approval
2. 确认无 open order / open position（/positions + venue query）
3. 停止 serve-trading 进程（SIGTERM/console Ctrl+C）
4. watchdog 将报告 heartbeat missing（预期，记录为 planned stop）
```

### 恢复（意外中断）

```text
1. 读取 data/soak_testnet_v2 的 truth snapshot + submission ledger
2. 重启 serve-trading（同命令）-> startup recovery -> READY | BLOCKED
3. BLOCKED：按 /health reason 分类处理（见 §8）
4. 恢复后先 reconcile ledger，再继续下一笔样本
```

## 5. `/trade → /trade/confirm` 20 笔样本产生

**⚠️ P1 前置缺口（§10）**：当前 `TradeRequest.mode` pattern 不含 `demo`，
`serve-trading --env demo` 下 `/trade` 无法通过校验。修复前不能启动。

修复后流程（每笔样本）：

```text
POST /trade {"symbol":"BTC/USDT","mode":"demo","auto_confirm":false}
  -> approval_id（HITL）
POST /trade/confirm {"approval_id": "..."}
  -> confirm_and_ensure_outcome -> OMS -> Binance Demo
  -> fill / position / ledger
POST /trade（后续样本前先 reduce-only cleanup 或 CLOSE 归零）
```

驱动方式：`scripts/ops/soak_driver.py`（新）以固定间隔（如每 8 小时 1 笔，
14 天 ≈ 42 笔机会，≥20 达标）显式调用。**不使用 watch/alert/策略**。

## 6. 每笔订单审计记录（soak_driver 输出 + heartbeat）

每笔样本至少记录：

```text
environment=demo
endpoint=demo-fapi.binance.com
credential_source=BINANCE_DEMO_API_KEY
credential_fingerprint=...
symbol / side / order_type / client_order_id / exchange_order_id
approval_id / ack status / fill qty / fill price / fee
ledger state / internal position / exchange position
reconciliation result（三方一致）
cleanup（reduce-only close id / flat）
```

持久化为 `data/soak_testnet_v2/soak_samples.jsonl`（每次 append）。

## 7. restart / reconciliation / watchdog 触发与验收

### Restart / recovery（≥3 次）

- 触发：手动 kill serve-trading 进程（计划内）或由 soak 计划在 Day 1/7/13
  各执行一次
- 验收：重启后 startup recovery → READY；pending approval 保留且可确认；
  无重复执行；instance_id 变化（heartbeat）

### Reconciliation（≥5 次）

- 触发：soak_driver 每笔样本后 + 计划性 Day 3/7/10/13 手动
  `run_ledger_recovery`（admin 或 driver）
- 验收：UNKNOWN/SUBMITTING 条目经 venue query 后正确 resolve；三方一致

### Watchdog alert/recovery（≥2 次）

- 触发：计划性 kill serve（alert）→ 重启（recovery alert）
- 验收：alert dedup 生效（不洪泛）；recovery alert 恰一次；
  `data/soak_testnet_v2/health/watchdog_state.json` 状态跨重启保持

## 8. 异常处理矩阵（failure matrix）

| 异常 | 处理 | 判定 |
| --- | --- | --- |
| UNKNOWN（venue 查询失败/timeout） | 保持 UNKNOWN；禁 create_order；先 reconcile | 若 reconcile 成功 → 恢复；否则 BLOCKED |
| MISMATCH（三方不一致） | 停止后续样本；记录；PositionSync 已阻断开仓 | P0 → STOP |
| timeout / network error | 不自动 retry；读取 exchange state 后分析 | 分类外部/代码 |
| duplicate（同 cid 第二笔） | 立即 STOP | P0 |
| -1109 / -2015 / auth | FAIL CLOSED；记录 BLOCKED BY VENUE/凭据 | 外部 → 暂停 soak |
| position drift（cleanup 后非零） | 停止；人工核对 | P0 → STOP |
| baseline 非零（样本前） | 不自动清仓；人工 delta-close 流程 | 暂停样本 |
| watchdog 失联 | 检查 Task Scheduler / 手动运行 | 记录 |

**P0 定义**：重复下单、盲重试、三方不一致、Mainnet 接触、secret 泄漏、
cleanup 后非零漂移 → 立即 STOP，不 retry 绕过，不修改 frozen zone。

## 9. 独立 data 目录保证（data/soak_testnet_v2）

- 全新目录：启动前确认不存在或归档；serve-trading `--data-dir` 显式指定
- watchdog：Task Scheduler 指向 `data/soak_testnet_v2/health/` 心跳
- 与共享 `data/soak_testnet`（含 F-1 历史 fill + open position 残留）完全隔离
- F-2C 已验证独立目录模式（startup recovery → READY）
- 注意：当前共享目录的 1 条 open position 残留（`pos-btc_usdt`）保留为
  审计痕迹，不自动清理

## 10. 发现的前置缺口（P1，只报告不修改）

**缺口**：`src/sigforge/api/app.py` 的 `TradeRequest.mode` pattern 为
`^(paper|testnet|live)$`，而 `serve-trading --env demo` 设置
`_runtime_mode="demo"`。

- 影响：demo 环境下 `POST /trade {"mode":"demo"}` → 422（pattern 校验失败）；
  `{"mode":"testnet"}` → 400（runtime mode mismatch）。**F-5 的
  `/trade → /trade/confirm` 驱动无法使用**。
- 建议修复（待批准）：将 `TradeRequest.mode` pattern 扩展为
  `^(paper|testnet|live|demo)$`，并确认 `/trade` 内部按 demo 路由到
  testnet-mode pipeline（不触碰 OMS/Risk/Safety 语义，仅 API 层模式映射）。
- 未实施：按纪律只报告，不扩大范围。

## 11. Soak 完成 PASS/FAIL 判定

**PASS**（全部满足）：

```text
≥20 笔真实 Demo 样本闭环（submit→fill→ledger→reconcile→cleanup→flat）
≥3 次 restart/recovery 全部 READY
≥5 次 reconciliation 无未决 UNKNOWN
≥2 次 watchdog alert/recovery 恰一次 recovery alert
三方一致率 100%（每笔样本 after 均为 0==0==0）
重复下单 0 / 盲重试 0 / Mainnet 接触 0 / secret 泄漏 0
```

**FAIL / BLOCKED**：任一 P0 触发或 duration 内样本 <20 且原因未解决。

## 12. 最终报告格式

```text
# WP-08F F-5 Soak Report
## Soak 摘要（duration / samples / restarts / reconciliations / watchdog cycles）
## 样本明细（每笔 id / ack / fill / ledger / position / reconcile / cleanup）
## Restart / Recovery 记录
## Reconciliation 记录
## Watchdog Alert / Recovery 记录
## 异常与 incident 日志（含 BLOCKED BY VENUE / ENVIRONMENT）
## 三方一致性汇总
## 最终判定：PASS / FAIL / BLOCKED
```

## 13. 明确保持 BLOCKED（不伪装已验证）

- NSSM service install/start/stop/reboot recovery（NSSM 未安装）
- 真实 Windows reboot / S3 sleep-wake（环境不支持）
- 真实 partial fill（Demo 流动性不可稳定复现，unit 层已验证语义）
- Binance Mainnet 真实交易（安全边界外）
- 真实 Feishu AES encrypted body（无生产配置）

## 14. Acceptance Criteria（soak 启动前必须满足）

1. P1 缺口（TradeRequest.mode demo）已修复并测试（单独 commit，等你批准）
2. `data/soak_testnet_v2` 独立目录就绪
3. `serve-trading --env demo --data-dir data/soak_testnet_v2` → /health ready
4. 手动 1 笔 `/trade → /trade/confirm` 闭环验证（dry 预检）
5. watchdog 指向 v2 心跳并验证 alert/recovery
6. soak_driver 脚本 dry-run 通过
7. Frozen Zone 零修改确认

---

Status: **DESIGN + READINESS COMPLETE — soak NOT started**
