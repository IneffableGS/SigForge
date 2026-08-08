# SigForge Production Hardening — Gap Closure Plan

> Status: APPROVED FOR IMPLEMENTATION (2026-08-07)
> Baseline: `master @ 6a6be99`（Production Readiness Audit Report 同日产出）
> Method: evidence-first；不降低现有安全不变量（approval 原子迁移 / intent 单飞 /
> fail-closed / execution truth / credential isolation / kill switch / emergency flatten）。

## 排序原则

P0 = 上线阻塞（环境或运行面缺失）；P1 = 运行期可靠性/可观测缺口；
P2 = 硬化项（可安全延后，但本轮低成本顺手收敛）。

## P0

### P0-1 真实 testnet 凭据无效（-2015）
- 位置：`.env` `BINANCE_TESTNET_*` / legacy `BINANCE_API_*`；`docs/ops/native-soak-incident-log.md` INC-20260807-01。
- 方案：外部修复（测试网门户创建 key + IP 白名单 + futures 权限）。代码侧配套：
  新增 live preflight gate（Phase 3），使凭据/环境错误在启动前 fail-closed，而不是运行期才发现。
- 风险：无代码风险；外部依赖。
- 验证：`admin live-preflight`（mainnet 只读探测门）+ `serve-trading --env testnet` 启动探测。

### P0-2 无服务化自动恢复（NSSM 未安装、reboot/S3 未 drill）
- 位置：`scripts/ops/install_service.ps1`；`docs/ops/reboot-sleep-drill.md`（BLOCKED BY ENVIRONMENT）。
- 方案：Phase 2 完善 service 生命周期脚本（幂等安装/restart/status 控制），把单实例锁纳入
  服务启动语义；真实 drill 仍依赖管理员会话，代码/脚本侧全部就绪并测试。
- 风险：环境阻塞无法在本机真实执行；以脚本静态测试 + SIMULATED 状态层覆盖。
- 验证：`test_wp02_service_scripts.py` + 新增 service 控制测试 + crash drill verify 脚本。

### P0-3 small_live 实盘配置不存在
- 位置：`config/small_live/` 缺失（设计见 `docs/superpowers/specs/2026-08-05-small-capital-live-experiment-design.md` §4）。
- 方案：Phase 3 创建 4 个 YAML（soak 复制 + 4 处修改）+ 数据隔离验证 + live preflight gate。
- 风险：配置错误会直接触发 live 门禁；preflight 在真实下单前强制校验。
- 验证：`tests/test_small_live_config.py` + `admin live-preflight`。

## P1

### P1-1 运行期 ledger UNKNOWN/SUBMITTING 无自动收敛（仅启动对账）
- 位置：`src/sigforge/application/trading_runtime.py::run_ledger_recovery` 仅启动/CLI 调用；
  `src/sigforge/api/app.py` lifespan 无周期任务。
- 方案：`ExecutionSettings.ledger_reconcile_interval_sec`（默认 300s）+ lifespan 后台周期任务
  （trading profile 且 `submission_ledger_v0` 时启用；`asyncio.to_thread` 防阻塞；
  `LedgerRecoveryService` 已保证 venue 失败/歧义不落地、不重复下单）。
- 风险：venue 查询频率提升 → 受 `reconcile_all` 仅处理 UNKNOWN/SUBMITTING 且带错误记录限制；
  不改变任何解析语义。
- 验证：`tests/test_ledger_reconcile_loop.py`（周期调用、异常安全、analysis 不启用）。

### P1-2 多 serve-trading 进程并存同数据目录（当前实测 PID 67564+73320）
- 位置：`src/sigforge/cli/analysis.py::cmd_serve` / `cmd_serve_trading` 无单实例保护。
- 方案：新增 `src/sigforge/runtime/single_instance.py`（data_dir 内锁文件 + PID 存活探测 +
  stale 锁回收 + 原子 O_EXCL 竞争收敛），serve/serve-trading 启动即 acquire，退出 release。
- 风险：锁文件写入运行时数据目录（observability 类，非交易真相）；stale 判定严格依赖 PID。
- 验证：`tests/test_single_instance.py`（独占/拒绝/释放/stale 回收/不同目录互不影响）。

### P1-3 soak council agents 配置缺失（运行时席位失败告警）
- 位置：`config/soak_testnet/agents/` 缺失；`config/agents/*.json` 存在。
- 方案：复制 3 个 seat JSON 到 soak 配置目录（纯配置，无代码）。
- 风险：无（只消除 FileNotFoundError 告警路径）。
- 验证：`tests/test_soak_profile_agents.py`（三 seat 可加载）。

### P1-4 /health 无法验证运行环境与 credential source
- 位置：`src/sigforge/api/app.py::health`（heartbeat payload 已含字段，未暴露）。
- 方案：/health 增加 `binance.environment/endpoint/credential_source/credential_fingerprint`，
  runtime 增加 `environment`。
- 风险：无（只读观测）。
- 验证：`tests/test_health_env_meta.py`。

## P2

### P2-1 `_fill_seq` 进程内存态（重启后 fill_id 复用窗口）
- 位置：`src/sigforge/layer5_execution/pipeline.py::_next_fill_seq`。
- 方案：保持 DEFERRED（fill-id 设计评审结论不变）；Phase 2 的 restart 一致性 verify
  脚本对重复 fill_id 计数，先建立观测。
- 风险：本轮不修改 Frozen Zone 语义。

### P2-2 Feishu AES 加密体未支持
- 位置：`src/sigforge/api/app.py::/feishu/callback`。
- 方案：保持 SHOULD（生产配置依赖）；记录于 Completion Report。

### P2-3 默认 profile 安全 flag 弱于 soak
- 位置：`config/sigforge.yaml` execution 块。
- 方案：保持现状（analysis profile，`build_live_app` 已拒绝 live）；small_live 全开验证
  由 Phase 3 preflight 强制。

### P2-4 文档漂移（runtime-status.md 仍称 Startup Recovery 未接入）
- 位置：`docs/ops/runtime-status.md`。
- 方案：Completion Report 交付时更新文档状态（不顺手改历史审计结论）。

## 实施顺序

```text
Phase 1（本阶段）: P1-1/1-2/1-3/1-4
Phase 2:           P0-2（service 生命周期 + crash drill verify + restart 一致性）
Phase 3:           P0-1（preflight gate）/ P0-3（small_live 配置 + 隔离）
```

每阶段完成运行相关测试；不修改架构方向、不引入大规模重构；phase13 在途改动保持原样。
