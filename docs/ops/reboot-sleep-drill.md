# SigForge WP-08D — Windows Reboot / Sleep-Wake Drill Runbook

> **Status:** RUNBOOK — 真实环境 drill 待执行（当前环境 BLOCKED BY ENVIRONMENT）。
> **Date:** 2026-08-07
> **Baseline:** `master @ b34a65d`（WP-08E）+ WP-08D F1 启动心跳修复
> **Design:** `docs/superpowers/specs/2026-08-07-sigforge-wp08d-readiness-design.md`

每个 drill 记录：前置条件 / 操作步骤 / 观察指标 / 预期结果 / evidence /
REAL·SIMULATED·NOT VERIFIED 分类 / failure classification / rollback & cleanup。

**分类规则（严禁混淆）：**

```text
REAL VERIFIED       = 真实 Windows 环境执行并取得证据
SIMULATED           = 进程级/状态层模拟（subprocess、TestClient、dry-run、静态分析）
NOT VERIFIED        = 未执行或无法取证
BLOCKED BY ENVIRONMENT = 环境缺失（无 NSSM / 无管理员 / 不允许 reboot-S3）
```

---

## 前置条件（全部 drill 通用）

1. Administrator PowerShell。
2. NSSM 已安装（`nssm version` 可用）。
3. Task Scheduler watchdog 已真实注册（`register_runtime_watchdog_task.ps1`）。
4. 允许执行 reboot 与 S3 sleep/wake。
5. Binance Demo 凭据：classic testnet 已退役（fail-closed）；可验证“recovery 失败→BLOCKED”路径；
   有效时验证“recovery 成功→READY”路径。两者均为合法验收，不绕过鉴权。

---

## Drill 1 — NSSM install

- 操作：`powershell -File scripts/ops/install_service.ps1`（非 WhatIf）。
- 预期：`nssm status SigForgeService` 返回 SERVICE_RUNNING（若未 start 则 STOPPED）；
  `Start=SERVICE_AUTO_START`；`AppExit=Restart`；`AppRestartDelay=5000`；
  `AppStopMethodConsole=30000`；stdout/stderr 独立于 `data/logs/`。
- 观察：`nssm status`、`sc qc SigForgeService`、日志文件存在。
- 分类：REAL VERIFIED（执行后）/ BLOCKED BY ENVIRONMENT（当前：无 NSSM）。
- 失败分类：安装失败 → 检查管理员权限/路径；回滚 = `uninstall_service.ps1`。

## Drill 2 — service start

- 操作：`nssm start SigForgeService`。
- 预期：SCM 状态 Running；`serve-trading` 进程存在（`python -m sigforge.cli.main serve-trading`）。
- 观察：`Get-Process python*`、`nssm status`、service_stdout.log。
- 分类：REAL VERIFIED / BLOCKED。
- 失败分类：启动即退出 → 读 service_stderr.log；回滚 = stop + 修配置后重启。

## Drill 3 — service status + /health + heartbeat

- 操作：`scripts/ops/service_status.ps1`；`Invoke-WebRequest http://127.0.0.1:8000/health`。
- 预期：服务 RUNNING；`/health` 200；`runtime.phase` ∈ {ready, blocked}；
  `data/soak_testnet_v2/health/sigforge_heartbeat.json` 新鲜（age < 30s）。
- 分类：REAL VERIFIED / BLOCKED。
- 失败分类：/health 500 或心跳陈旧 → 查日志；心跳缺失 → 查 F1 启动心跳与 lifespan。

## Drill 4 — login-independent operation

- 操作：注销当前用户会话（不关机），等待 ≥5 分钟。
- 预期：服务仍 Running；心跳持续新鲜；/health 可达。
- 分类：REAL VERIFIED / BLOCKED（需真实注销会话）。
- 失败分类：服务停止 → 查 SCM 事件日志；回滚 = 重新登录后手动 start。

## Drill 5 — kill → SCM restart

- 操作：`Stop-Process -Name python`（kill serve-trading 进程）。
- 预期：SCM 在 ≤5s+启动时间内自动拉起；心跳文件 `service_instance_id` 变化；
  无重复订单；pending approval 保留（若存在）。
- 观察：`service_instance_id` 前后对比、`/health` 最终 healthy/blocked、日志。
- 分类：REAL VERIFIED / BLOCKED。
- 失败分类：未自动重启 → 查 AppExit/AppRestartDelay 配置与 SCM 事件；回滚 = 手动 start。

## Drill 6 — machine reboot → service recovery

- 操作：`Restart-Computer`；重启后等待服务自动启动。
- 预期：NSSM AUTO_START 拉起 serve-trading → 启动心跳（recovering）→
  Startup Recovery → READY 或 BLOCKED；/health 可观测；心跳 instance_id 为新值。
- 分类：REAL VERIFIED / BLOCKED（需允许 reboot）。
- 失败分类：服务未启动 → 查 SCM 启动记录；recovery 失败 → BLOCKED（预期内，见 Drill 9）。

## Drill 7 — startup recovery → READY / BLOCKED

- 操作：观察 serve-trading 启动日志与 /health。
- 预期：先打印 `startup recovery: phase=...`；随后 /health `runtime.phase` 一致；
  `data/soak_testnet_v2/ops/recovery-report-*.json` 或 truth 快照更新。
- 分类：REAL VERIFIED（binance 凭据有效→READY；-2015→BLOCKED）/ BLOCKED。

## Drill 8 — BLOCKED 时 /trade 与 /trade/confirm 拒绝

- 操作：recovery 失败（如 -2015）后 `POST /trade`（mode=testnet）与
  `POST /trade/confirm`（任意 approval_id）。
- 预期：均 503 `runtime blocked`；/health `runtime.phase=blocked`；
  `truth_verified=false`；`opens_blocked=true`。
- 分类：REAL VERIFIED / BLOCKED。
- 失败分类：/trade 返回 200 → P0（门控失效），立即停止并上报。

## Drill 9 — S3 sleep → wake

- 操作：系统进入 S3（`powercfg /a` 确认支持；或手动睡眠）；唤醒后观察 ≥5 分钟。
- 预期：唤醒后进程恢复或由 SCM 安全重启；心跳重新新鲜；watchdog 不产生告警风暴
  （dedup/cooldown 生效）；若 recovery 执行则 recovered alert 恰一次。
- 分类：REAL VERIFIED / BLOCKED（需允许 S3）/ NOT VERIFIED。
- 失败分类：唤醒后心跳陈旧 → watchdog stale 告警（预期，人工确认）；持续不恢复 → 人工介入。

## Drill 10 — watchdog StartWhenAvailable

- 操作：检查任务属性：`Get-ScheduledTask -TaskName SigForge-Runtime-Watchdog`
  → `Settings.StartWhenAvailable == True`；`RestartCount == 3`；
  `MultipleInstances == IgnoreNew`；`ExecutionTimeLimit` ≤5min。
- 分类：REAL VERIFIED（注册后）/ BLOCKED（0x80070005 时）。

## Drill 11 — watchdog dedup / recovery alert 恰一次

- 操作：连续观察 watchdog 运行（任务日志 + `watchdog_state.json`）。
- 预期：同一故障只告警一次（cooldown 内）；服务恢复后 `service_recovered` 恰一次；
  再次健康无告警。
- 分类：REAL VERIFIED / SIMULATED（WP-08E/08D 已进程级验证）。

## Drill 12 — no duplicate order

- 操作：重启/reboot 前若存在 pending approval 或 in-flight ledger，重启后：
  confirm 恰一次；ledger 单飞阻断重放；无重复 exchange 订单。
- 预期：`approval_events` 单条；`intent_submissions` 状态正确；
  Binance 侧无重复 client_order_id 订单。
- 分类：REAL VERIFIED（真实 venue）/ SIMULATED（WP-08C 进程级）/ BLOCKED（-2015）。

## Drill 13 — instance_id restart behavior

- 操作：对比重启前后 `sigforge_heartbeat.json` 的 `service_instance_id`。
- 预期：每次进程/机器重启后变化；同一进程内稳定；watchdog fingerprint 随之切换。
- 分类：REAL VERIFIED / SIMULATED（WP-05/08D 状态层已验证）。

---

## Evidence 收集清单

```text
1. nssm status / sc qc SigForgeService 输出
2. /health JSON（phase、truth_verified、heartbeat_age）
3. heartbeat JSON（service_instance_id、process_status、last_heartbeat_at）
4. service_stdout.log / service_stderr.log
5. recovery-report-*.json（data/soak_testnet_v2/ops/）
6. watchdog_state.json + 任务 LastTaskResult
7. approval_events / intent_submissions 查询（无重复）
8. SCM 事件日志（reboot/kill 恢复）
```

## Rollback / Cleanup

```text
1. 服务：scripts/ops/uninstall_service.ps1（或 nssm stop/remove）
2. watchdog 任务：register_runtime_watchdog_task.ps1 -Unregister
3. 数据：不删除 sigforge.db / submission_ledger.db / approval_events（审计保留）
4. 配置回退：git 还原 WP-08D 改动（如有）；NSSM 参数重设
```

## 当前状态（2026-08-07）

```text
NSSM install/start/status/health/heartbeat    BLOCKED BY ENVIRONMENT（无 NSSM）
login-independent                             BLOCKED BY ENVIRONMENT
kill → SCM restart                            BLOCKED BY ENVIRONMENT
reboot → service recovery                     BLOCKED BY ENVIRONMENT
startup recovery READY/BLOCKED                SIMULATED（WP-08B）；REAL 待凭据/环境
BLOCKED 时 /trade 拒绝                        SIMULATED（WP-08B API 测试）；REAL 待环境
S3 sleep/wake                                 NOT VERIFIED
watchdog StartWhenAvailable                   BLOCKED BY ENVIRONMENT（任务注册 0x80070005）
watchdog dedup/recovery 恰一次                SIMULATED（WP-08E/08D 进程级）
no duplicate order                            SIMULATED（WP-08C）；REAL 待 -2015 修复
instance_id restart behavior                  SIMULATED（WP-05/08D）
```
