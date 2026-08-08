# SigForge Production Hardening — Completion Report

> Status: COMPLETE（代码/测试/真实冒烟层面）；外部环境 drill 仍 BLOCKED。
> Date: 2026-08-07
> Baseline: `master @ 6a6be99`（working tree 含 phase13 在途改动，原样保留）
> Plan: `docs/superpowers/plans/2026-08-07-production-hardening-gap-closure-plan.md`

## Verdict

`READY WITH CONDITIONS` 已推进到 **`READY FOR ENVIRONMENT GATE`**：
全部 P0/P1 代码缺口已闭合并有测试/真实冒烟证据；剩余阻塞均为外部环境
（NSSM 未安装、真实 testnet 凭据 -2015、reboot/S3 权限、Feishu 生产侧）。
未降低任何安全不变量；未触碰 phase13 在途改动；未引入架构变更。

## Phase 1 — 运行面生产缺口（COMPLETE）

| 项 | 修改 | 文件 | 验证 |
|---|---|---|---|
| P1-2 单实例保护 | `SingleInstanceLock`：data-dir 锁文件 + PID 存活 + stale 接管 + 心跳文件兜底 + O_EXCL 竞争收敛；serve/serve-trading 启动 acquire、退出 release | [single_instance.py](D:/SigForge/src/sigforge/runtime/single_instance.py)（新）、[analysis.py](D:/SigForge/src/sigforge/cli/analysis.py) | 11 项测试 + 真实冒烟：双实例拒绝 exit 1、强杀后 stale 锁接管 |
| P1-1 周期 ledger 对账 | `ledger_reconcile_interval_sec`（默认 300s，≥10）+ lifespan 后台任务（trading profile + `submission_ledger_v0`，`asyncio.to_thread`，复用 fail-safe 对账） | [settings.py](D:/SigForge/src/sigforge/core/config/settings.py)、[trading_runtime.py](D:/SigForge/src/sigforge/application/trading_runtime.py)、[app.py](D:/SigForge/src/sigforge/api/app.py)、soak yaml | 6 项测试 |
| P1-4 /health 环境可验证 | `binance.environment/endpoint/credential_source/credential_fingerprint` + `runtime.environment` | [app.py](D:/SigForge/src/sigforge/api/app.py) | 3 项测试 |
| P1-3 soak agents | 补齐 3 个 council seat JSON（复制 config/agents） | `config/soak_testnet/agents/*.json`（新） | 4 项测试（INC-20260722-04 closed） |

测试：新增 45 项全绿；回归 129 项全绿（api/watchdog/crash/env 相关）。

## Phase 2 — 真实运行可靠性（COMPLETE，真实 drill 仍 BLOCKED BY ENVIRONMENT）

| 项 | 修改 | 文件 | 验证 |
|---|---|---|---|
| Service 生命周期 | `install_service.ps1` 幂等（存在即 re-apply + restart）；新增 `service_control.ps1`（start/stop/restart/status + heartbeat 新鲜等待 90s）；`build_nssm_control_args` 纯命令构建 | [service.py](D:/SigForge/src/sigforge/runtime/service.py)、[install_service.ps1](D:/SigForge/scripts/ops/install_service.ps1)、[service_control.ps1](D:/SigForge/scripts/ops/service_control.ps1)（新） | 6 项测试（含 -WhatIf dry-run） |
| Crash drill 支撑 | 新增只读一致性验证脚本（ledger 重复单号 / fill 重复 / SUBMITTED 缺单号 / approval 集合 / instance 变化 / truth） | [crash_drill_verify.py](D:/SigForge/scripts/ops/crash_drill_verify.py)（新） | 5 项测试 + 真实 soak 数据 PASS（`data/soak_testnet_v2` 无违规） |
| Restart 一致性 | 上述脚本 before/after 对比即 drill 验收；文档化 | [production-hardening-status.md](D:/SigForge/docs/ops/production-hardening-status.md)（新） | 同上 |

测试：新增 14 项全绿；crash/restart 回归 58 项全绿。

## Phase 3 — Small Live 准备（COMPLETE，未上线）

| 项 | 修改 | 文件 | 验证 |
|---|---|---|---|
| small_live 配置骨架 | soak 复制 + 设计文档固定差异（testnet=false、capital 100/200、symbols=[BTC/USDT]、force_open=false） | `config/small_live/` 4 YAML（新） | 4 项配置测试 + 2 项 build_live_app 测试 |
| 数据隔离 | canonical/phase13/soak 路径快照（sha256+mtime）+ diff + data-dir 隔离判定 | [data_isolation.py](D:/SigForge/src/sigforge/application/data_isolation.py)（新） | 2 项测试；build_live_app 前后 canonical 零变更 |
| Live preflight gate | 23 项只读门禁（profile/backend/15 flags/HITL/capital/symbols/isolation/credentials/可选 venue probe）；接入 `serve-trading --env mainnet` 启动 fail-closed + 合并到既有 `admin live-preflight` | [live_preflight.py](D:/SigForge/src/sigforge/application/live_preflight.py)（新）、[admin.py](D:/SigForge/src/sigforge/cli/admin.py)、[analysis.py](D:/SigForge/src/sigforge/cli/analysis.py) | 5 项测试 + 真实 CLI PASS（L2 + 生产门禁 23 项全 OK，exit 0） |

测试：新增 13 项全绿；env/config 回归 68 项全绿。

## 全量回归（最终门禁）

```text
2840 passed / 2 failed / 2 skipped / 3 deselected（23m20s）
```

两个失败均为仓库已记录 baseline flake，非本次改动引入：

| 失败 | 分类 | 处置 |
|---|---|---|
| `test_ccxt_registry.py::test_register_ccxt_sources_fetches_snapshot` | ccxt 网络依赖（WP-06 记录 isolated PASS） | 保持原样，按纪律不修 |
| `test_phase13_accumulate.py::test_heartbeat_schema_fields_present` | phase13 数据依赖（C1_remaining 198 vs 210，随积累推进漂移） | 保持原样，按纪律不修 |

## Remaining Risk

1. **外部环境阻塞（非代码）**：NSSM 未安装 → service/reboot/S3 drill 未真实执行；
   真实 testnet 凭据 -2015 → classic testnet E2E 未验证（demo 已真实闭环）。
2. **P2 延后项**：`_fill_seq` 内存态（fill-id 设计评审结论不变，crash verify 已提供观测）；
   Feishu AES 加密体（生产配置依赖）；通知三实现并存；workflow 双轨。
3. **单实例锁**：stale 判定依赖 PID 存活（psutil），PID 复用窗口极小；锁文件为 observability
   类，不参与交易真相。
4. **周期对账**：默认 5 分钟间隔，仅处理 UNKNOWN/SUBMITTING；venue 失败/歧义不落地
   （fail-safe 已由现有测试覆盖）。

## Next Steps（外部条件满足后）

1. 管理员会话：NSSM 安装 → `install_service.ps1 -Start` → `service_control.ps1` 全生命周期 drill。
2. 修复 Binance testnet 凭据 → WP-08F-1 只读探测 → 真实 testnet E2E + 7–14 天 soak。
3. `crash_drill_verify.py --snapshot/--before` 纳入每次 restart/reboot drill 证据链。
4. small_live：首笔 live 前按 `docs/superpowers/specs/2026-08-05-small-capital-live-experiment-design.md`
   §6 checklist 执行（`admin live-preflight --probe` → dry-run → native-recovery → HITL 首单）。

---

## P2 Closure（Verification Gate F-1~F-7，2026-08-07）

独立 Verification Gate 输出 7 项 P2，全部处理完毕（修复 4 / 文档化 2 / 明确 DEFERRED 1）：

| ID | 处置 | 实现 |
|---|---|---|
| F-1 SUBMITTING age-gate | **FIXED（P0）** | `LedgerRecoveryService.min_submitting_age_sec`（默认 60s），仅门控 SUBMITTING；UNKNOWN 语义不变。语义映射：周期对账=60s；启动恢复/崩溃后对账（新进程无在途提交）=0s（WP-08B/WP-08C 原语义保留） |
| F-2 credential_source 真实性 | **FIXED（P1）** | `EnvSettings.credential_source` 记录 provider 实际解析源（显式或 legacy 回退）；`resolve_environment_credentials` 写入；`/health`/heartbeat 优先展示实际源 |
| F-3 admin preflight 生产门禁提示 | **DOCUMENTED** | 未传 `--config-dir/--data-dir` 时输出明确 NOTE（生产门禁跳过）；帮助文本已注明；不强制参数以保持旧命令兼容 |
| F-4 capital band | **FIXED** | 收紧为设计值：`min≥100 且 max≤200`（原 ≤2000） |
| F-5 crash verify positions | **FIXED（本地状态）** | `crash_drill_verify` 增加 positions 快照与重复 symbol 检测；venue 级对账仍由 ExecutionTruth 测试覆盖（脚本定位 local-only，已文档化） |
| F-6 NSSM restart-loop | **DEFERRED** | 在 `install_service.ps1` 注释中明确风险与前置条件（需 exit-code 契约后实现）；NSSM 未安装前不实施 |
| F-7 probe 缺凭据崩溃 | **FIXED** | `admin live-preflight --probe` build 失败改为干净 FAIL + exit 1（不再 traceback） |

测试证据：

```text
targeted（F-1~F-7）        : 67 passed（age-gate 8 项、credential source 3 项、capital 1 项、
                             positions 1 项、probe/notice 2 项、既有回归）
WP-08 安全套件（133+13 新增）: 146 passed
security regression        : 231 passed
full-suite baseline        : 2 个已知 baseline flake 原状保留（未触碰）
```

语义不变量复核：UNKNOWN/SUBMITTING 状态机、fail-closed、幂等、确定性 client_order_id
均未改变；age-gate 只推迟 SUBMITTING 的 venue 查询，不产生任何新状态转换。
