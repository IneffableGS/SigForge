# Retire Classic Testnet Migration — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Binance Demo Trading the single official test/soak/recovery
environment for SigForge, and retire the Binance classic Futures Testnet
(`testnet.binancefuture.com`) so every legacy testnet path is fail-closed with
no implicit credential fallback.

**Architecture:** Keep the three-profile environment model (`binance_env.py`)
but flip classic-testnet to `deprecated` + fail-closed; remove the legacy
`EnvSettings` (`BINANCE_API_KEY`) → testnet-endpoint construction path; make
demo the default for all test/soak/recovery entry points (`build` factory,
`admin native-recovery --mode demo`, daily/drill jobs, watchdog lineage);
rename soak profile paths `config/soak_testnet` → `config/soak_demo` (and
`data/soak_testnet` → `data/soak_demo`) **only at a planned service restart
window** — the running v2 demo soak is never migrated mid-run.

**Tech Stack:** Python 3.11, argparse CLI, pydantic settings, ccxt native
Binance adapter, pytest, Windows Task Scheduler / NSSM.

**Baseline:** `master` @ `e8a2716` (clean). New branch:
`codex/retire-classic-testnet`.

**Status:** PLAN ONLY (Phase 1). No code/config/task/service/credential
changes are made by this document.

---

## 1. Executive Summary

P0-E1 diagnosis (2026-08-08) proved the recurring `-2015` comes from the
legacy classic-testnet path loading the Windows user-level `BINANCE_API_KEY`
(a mainnet key) against `testnet.binancefuture.com`. Binance has deprecated
classic testnet (2025-08-27 announcement); Demo Trading is the current official
test environment and already covers signed API / positionRisk / order
lifecycle / startup recovery — verified by the running WP-08F F-5 demo soak
(`serve-trading --env demo`, `phase=ready`, `truth_verified=true`).

This migration retires classic testnet as an environment while preserving a
**deprecated, fail-closed** profile so no caller can silently fall back to
mainnet/demo credentials. All active test/soak/recovery consumers move to demo.
The running v2 demo soak is **not** touched; the service is **not** restarted
by this plan except in an explicitly scheduled rollout window after the soak.

## 2. Current State

Verified 2026-08-08 (evidence-first; paths current on `master @ e8a2716`):

| Area | Current state |
|---|---|
| Environments | `binance_env.py` PROFILES: mainnet / demo / testnet (testnet `deprecated=True`), no cross-environment fallback in the provider |
| Legacy execution path | `build_testnet_app` → `env = load_env_settings()` (`env_prefix=BINANCE_`) → loads `BINANCE_API_KEY` (Windows user env, mainnet key `feb7613d…`) → `BinanceExchange(environment=None)` → ccxt classic-testnet sandbox URLs → **-2015** |
| Credentials | `.env`: `BINANCE_DEMO_*` configured; `BINANCE_TESTNET_*` absent everywhere; Windows user env: legacy `BINANCE_API_*` set; `BINANCE_TESTNET=true` present in `.env` |
| Runtime | `SigForgeService` (NSSM) running demo soak: `serve-trading --env demo --config-dir config/soak_testnet --data-dir data/soak_testnet_v2 --port 8000`; `/health` environment=demo, truth_verified=true |
| Daily jobs | `SigForge-NativeSoak-Daily` → `daily_check.py` → `admin native-recovery` (default `--mode testnet`, `data/soak_testnet`) → daily `-2015` (INC-20260808-01) |
| Drills | `SigForge-NativeSoak-Drill-Day3/7/12` → `restart_drill.py` → `build_testnet_app` |
| Watchdog | `SigForge-NativeSoak-DailyWatchdog` (logs under `data/soak_testnet/ops/daily`); `SigForge-Runtime-Watchdog` (v2 heartbeat, demo) |
| Config dirs | `config/soak_testnet/` exists (shared by demo service and legacy daily job); **`config/soak_testnet_v2` does NOT exist** (only `data/soak_testnet_v2`) — the plan renames configs to `config/soak_demo` |
| Tests | `test_binance_env.py` / `test_ccxt_factory_env.py` assert classic-testnet URLs; `test_testnet_factory.py`, `test_serve_trading_env_cli.py`, `test_mode_runtime_env.py`, `test_exit_code_contract.py`, `test_wp08d_reboot_sleep.py`, `test_single_instance.py`, `test_health_binance_env.py`, `test_heartbeat_env_meta.py` use `testnet` mode/args; 93 test files mention the string `testnet` (mostly mode/flag semantics) |

## 3. Target State

```text
DEMO     BINANCE_DEMO_API_KEY      -> demo-fapi.binance.com       (唯一正式测试/soak/recovery 环境)
MAINNET  BINANCE_MAINNET_API_KEY   -> fapi.binance.com            (legacy BINANCE_API_KEY 仅作 mainnet 兼容)
TESTNET  BINANCE_TESTNET_API_KEY   -> testnet.binancefuture.com   (DEPRECATED + FAIL-CLOSED + NO FALLBACK)
```

Hard invariants:

1. classic-testnet 路径**不允许** fallback 到 `BINANCE_API_KEY`、
   `BINANCE_MAINNET_API_KEY`、`BINANCE_DEMO_API_KEY`（任何 one）。
2. 调用 legacy testnet 路径（`--env testnet` / `--mode testnet` /
   `build_testnet_app` legacy 构造）→ **明确的 deprecation / fail-closed
   error**（exit code 契约：`CONFIG_ERROR=3`，NSSM 不重启循环），不允许静默 alias。
3. 不再存在“mainnet credential → testnet endpoint”的构造路径
   （即 `build_testnet_app` 的 `EnvSettings` 路径被移除）。
4. 内部执行 mode 标签保留 `testnet`（`TradingMode.TESTNET`，与运行中
   demo 服务一致：`mode=testnet` + `environment=demo`）；endpoint 由
   environment 决定，mode 标签不改（见 §14 冲突 3）。
5. `BINANCE_DEMO_*` 与 `BINANCE_MAINNET_*` 命名空间完全隔离
   （现状已满足，迁移保持并补回归测试）。
6. testnet credential 不再成为 live promotion 的必要条件（P0-E1 关闭方式
   从“修复 testnet 凭据”改为“退出 classic testnet”）。

### 设计决策：`--env testnet` / `--mode testnet` 是否保留

**保留为 deprecated compatibility selector，但行为 = fail-closed hard
error（选项 A），不做 alias→demo，不做静默降级。**

理由：

- alias→demo 会让调用者误以为自己仍在 classic testnet（P0-E1 已证明
  “以为自己在 testnet 实际打到别处”正是事故模式）；demo 与 classic testnet
  的 key/白名单语义不同，静默 alias 破坏 environment semantics。
- hard error（`CONFIG_ERROR=3`）与 NSSM `AppExit` 映射一致（Exit→不重启
  循环），符合 F-6 exit-code 契约；错误消息给出迁移指引
  （“use --env demo”），让误用者可自愈。
- 迁移期所有内部消费者（daily/drill/recovery/tests）在同一个 slice 内
  切到 demo，不存在“合法调用者仍需要 testnet”的空窗。

## 4. Dependency Inventory

### A. Runtime (src)

| 位置 | 依赖 | 分类 |
|---|---|---|
| `core/config/binance_env.py` (TESTNET profile) | endpoint + key 源 | 保留：deprecated + fail-closed |
| `core/secrets/provider.py` (testnet 分支) | `BINANCE_TESTNET_*` only | 保留（无 fallback 已满足），补回归测试 |
| `core/exchange/ccxt_factory.py` `_BINANCE_TESTNET_FAPI_URLS` | legacy `environment=None` 默认 | 改为 fail-closed（environment=None → error） |
| `core/exchange/ccxt_factory.py` `create_binance_futures_testnet_exchange` | 命名 legacy | 保留签名，内部按 environment 路由（或更名，见 §14） |
| `application/factory.py` `build_testnet_app` | **legacy EnvSettings → BINANCE_API_KEY** | 移除该构造；改为 demo 构建 |
| `application/factory.py` `resolve_environment_credentials` | TESTNET 支持 | 保留（fail-closed），补 deprecation 提示 |
| `runtime/service.py` | `config/soak_testnet` 文案 | 改 `config/soak_demo` |
| `cli/admin_native_recovery.py` | `--mode [testnet, live]` default testnet | 加 `demo`，`testnet` → deprecation error |
| `cli/analysis.py` | `--env testnet` / `--mode testnet` alias | fail-closed deprecation error |
| `cli/admin.py` | ledger-reconcile/fill-correction/online-tick/flatten/doctor testnet 默认 | 改 demo 默认 |
| `application/live_preflight.py` | mainnet-only（设计如此） | 不变；文档说明 demo 走启动校验 |

### B. CLI

| Selector | 现状 | 目标 |
|---|---|---|
| `serve-trading --env demo|mainnet|testnet` | testnet 有效 | testnet → deprecation error (rc=3) |
| `serve-trading --mode testnet` (legacy alias) | 映射 TESTNET | deprecation error (rc=3) |
| `admin native-recovery --mode testnet` (default) | 默认 testnet | 默认 demo；testnet → error |
| `admin ledger-reconcile / fill-correction / online-tick / flatten --mode` | default testnet | default demo |
| `admin doctor --testnet` | default True | 改 `--env demo`（或保留默认 demo 语义） |
| exit codes | 0/1/2/3 契约 | 不变；deprecation 用 3 |

### C. Config

| 文件 | 目标 |
|---|---|
| `config/soak_testnet/` | **保留运行中**；新生成 `config/soak_demo/`；重启窗口后退役 |
| `config/soak_testnet_v2/` | 不存在（说明：仅 `data/soak_testnet_v2`） |
| `config/integrations.yaml` | 移除/标注 testnet env 条目 |
| `.env.example` | 移除 classic testnet 段；`BINANCE_TESTNET=true` 标注 deprecated |
| `.env`（现值） | `BINANCE_TESTNET=true` flag 移除属配置变更，**执行阶段需用户确认**（不属凭据，但属运行时配置） |
| `config/small_live/` | 不受影响（隔离不变） |

### D. Scheduled jobs（Windows Task Scheduler）

| Task | 现状 | 目标 |
|---|---|---|
| `SigForge-NativeSoak-Daily` | daily_check → testnet recovery | demo recovery（`data/soak_testnet_v2` 或 `data/soak_demo`） |
| `SigForge-NativeSoak-DailyWatchdog` | 盯 `data/soak_testnet/ops/daily` | 盯 v2/demo 线 |
| `SigForge-NativeSoak-Drill-Day3/7/12` | restart_drill → testnet build | demo build/recovery |
| `SigForge-Runtime-Watchdog` | v2 demo heartbeat | 不变 |
| `SigForge-P0-DailyAlpha` / `P0-FillIngest` | 主网分析/回灌 | 不变（无 testnet 依赖） |
| `SigForge-Phase13-Accumulate` | 主网数据积累 | 不变（无 testnet 依赖） |

### E. Scripts

| 脚本 | 目标 |
|---|---|
| `scripts/ops/daily_check.py` | `native-recovery --mode demo`（或 `--env demo`） |
| `scripts/ops/restart_drill.py` | demo build/recovery |
| `scripts/native_soak_trade.py` | demo（或退役，由 soak_driver + serve-trading 取代） |
| `scripts/p0_validate_testnet.py` | 默认 `--env demo`；testnet → fail-closed 提示 |
| `scripts/p0_fix_ft_network.ps1` | 删除/退役（freqtrade legacy） |
| `freqtrade/user_data/config/sigforge_testnet.json` | 退役（freqtrade disabled） |
| `scripts/ops/run_daily.ps1` / `run_daily_watchdog.ps1` / `run_restart_drill.ps1` | 参数与日志目录切 demo |
| `scripts/ops/register_windows_tasks.ps1` / `install_service.ps1` / `service_control.ps1` | 默认 `config/soak_demo`、`--env demo` |

### F. Tests（分类）

1. **真正依赖 classic endpoint**：`test_ccxt_factory_env.py`（testnet URL 断言）、`test_binance_env.py`（TESTNET profile 断言）→ 改为 fail-closed/deprecated 断言。
2. **仅把 testnet 当 mode 名称**：`test_mode_runtime_env.py`、`test_trading_context_*.py`、`test_native_recovery_wiring.py`、`test_ops_gate*.py`、`test_risk_*.py` 等（mode 语义，非 endpoint）→ 保留，模式标签不变。
3. **应迁移到 demo**：`test_testnet_factory.py`（→ demo factory）、`test_serve_trading_env_cli.py`（testnet 分支 → deprecation error）、`test_exit_code_contract.py`（env=testnet 用例 → rc=3）、`test_wp08d_reboot_sleep.py`（mode testnet 参数）、`test_single_instance.py`（runtime 标签）、`test_health_binance_env.py` / `test_heartbeat_env_meta.py`（env=testnet 分支）。
4. **应删除的 legacy 测试**：ccxt testnet URL 正向断言（`test_ccxt_factory_env.py` 中 testnet 段）、`build_testnet_app` 的 `BINANCE_API_KEY` 路径测试（`test_testnet_factory.py::test_build_testnet_app_requires_api_keys_for_execution` 改造为 demo/无 fallback 断言）。
5. **必须保留的 fail-closed regression**：`test_binance_env.py::test_validate_demo_with_mainnet_credential_fails`、`test_validate_mainnet_with_demo_credential_fails`、`test_validate_demo_with_mainnet_endpoint_fails`、`test_resolve_unknown_environment_raises`、provider 缺失凭据 raise；新增 testnet no-fallback 断言。

### G. Documentation（需更新清单）

README.md、.env.example、config/integrations.yaml、docs/ops/p0-live-alpha-runbook.md、ov03c-native-soak-readiness.md、native-soak-14d-ops.md、native-soak-auto-ops.md、native-soak-restart-drill.md、native-shadow-testnet-live-runbook.md、production-hardening-status.md、reboot-sleep-drill.md、native-soak-daily-checklist.md、p0-daily-gate-checklist.md、docs/superpowers/specs/2026-08-07-binance-multi-env-credential-isolation-audit.md（§7.3 结论落地）、2026-08-07-sigforge-wp08f-readiness-design.md、2026-08-07-sigforge-wp08f-f5-soak-design.md、2026-08-08-mainline-to-small-capital-live-roadmap.md（P0-E1 关闭方式重述）。

## 5. Architecture Changes

```text
Before:
  build_testnet_app -> EnvSettings(BINANCE_API_KEY) -> ccxt sandbox(testnet.binancefuture.com)   [-2015]
  native-recovery --mode testnet (default)  -> 上述路径
  daily/drill -> testnet

After:
  build_app(mode, environment=DEMO) 唯一测试构造（build_demo_app 包装）
  native-recovery --mode demo (default) / --env demo|mainnet
  environment=None -> CCXTFailClosedError("explicit environment required")
  --env testnet / --mode testnet -> DeprecatedTestnetError -> rc=3
  TESTNET profile: deprecated, provider 无 fallback, endpoint 注册但不可达
```

无 Frozen Zone 语义变更（OMS/Risk/Safety/Truth/Fill 契约不动）；无
`TradingMode` 更名（见 §14 冲突 3）。

## 6. Code Changes

- `src/sigforge/core/config/binance_env.py`：TESTNET profile 增加
  `deprecated_reason` / `retirement_message` 元数据；`resolve_binance_environment`
  对 testnet 返回 profile 同时携带 deprecation 提示（不改变枚举语义）。
- `src/sigforge/core/exchange/ccxt_factory.py`：`create_execution_exchange`
  `environment=None` → raise fail-closed（消息要求显式 environment）；
  `binance_fapi_urls_for(TESTNET)` 保留但注释 deprecated。
- `src/sigforge/application/factory.py`：新增 `build_demo_app(...)`（或
  `build_app(..., environment=DEMO)` 包装）；`build_testnet_app` 改为 deprecated
  wrapper：`raise DeprecatedTestnetError`（含迁移指引）；`resolve_environment_credentials`
  testnet 分支增加 deprecation 日志。
- `src/sigforge/contracts/`：新增 `DeprecatedTestnetError`（放
  `core/config/binance_env.py` 或 `contracts/`，实现时定）。
- `src/sigforge/cli/admin_native_recovery.py`：`--mode` choices `[demo, live]`
  default `demo`；`--mode testnet` → `DeprecatedTestnetError`，rc=3。
- `src/sigforge/cli/analysis.py`：`--env testnet` / `--mode testnet` →
  deprecation error rc=3；帮助文本更新。
- `src/sigforge/cli/admin.py`：ledger-reconcile / fill-correction / online-tick /
  flatten `--mode` 默认 demo（choices 含 demo，testnet → error）；doctor
  `--testnet` 改 `--env demo`。
- `src/sigforge/runtime/service.py`：文案 `config/soak_demo`。
- `src/sigforge/application/secrets_status.py`：testnet 相关计数标注 deprecated。

## 7. Config Changes

- 新增 `config/soak_demo/`（4 YAML，复制 `config/soak_testnet/` 并校正
  `testnet: false` + header 注释）；`config/soak_testnet/` 退役（重启窗口后）。
- `config/integrations.yaml`：移除/标注 testnet env 段。
- `.env.example`：移除 classic testnet 段；`BINANCE_TESTNET=true` 标注
  deprecated（执行阶段需用户确认是否从实际 `.env` 移除）。
- `data/soak_demo/`：新运行时数据目录（未来）；`data/soak_testnet_v2` 保持
  当前 soak；`data/soak_testnet` 归档为 `data/archive/soak_testnet_legacy_<date>`。

## 8. Scheduled Task Changes（rollout 阶段执行，非本文件）

1. 重新注册 `SigForge-NativeSoak-Daily` → `daily_check.py --mode demo`
   （内部 `native-recovery --mode demo`，`data/soak_testnet_v2` 或新 `data/soak_demo`）。
2. `SigForge-NativeSoak-DailyWatchdog` → 盯 demo 线日报目录。
3. `SigForge-NativeSoak-Drill-Day3/7/12`（或未来 drill）→ demo build/recovery。
4. 禁用旧 classic-testnet 任务（若存在独立任务）并归档旧任务定义
   （`schtasks /query /xml` 导出留档）。
5. NSSM `SigForgeService` AppParameters：`--env demo --config-dir
   config/soak_demo --data-dir data/soak_testnet_v2`（**仅在服务重启窗口**）。

## 9. Test Plan（TDD，RED → GREEN）

### 新增测试文件

- `tests/test_native_recovery_demo.py`：
  `test_native_recovery_demo_mode_uses_demo_env`、
  `test_native_recovery_demo_report_verdict`、
  `test_native_recovery_mode_testnet_raises_deprecated`。
- `tests/test_demo_credential_isolation.py`：
  `test_provider_demo_never_reads_legacy_or_testnet`、
  `test_provider_testnet_missing_raises_no_fallback`、
  `test_endpoint_isolation_demo_mainnet_testnet`。
- `tests/test_testnet_fail_closed.py`：
  `test_serve_trading_env_testnet_rc3`、
  `test_serve_trading_mode_testnet_rc3`、
  `test_build_testnet_app_raises_deprecated`、
  `test_ccxt_environment_none_fails_closed`、
  `test_deprecation_message_guides_to_demo`。
- `tests/test_cli_testnet_retirement.py`：
  `test_native_recovery_parser_default_demo`、
  `test_admin_modes_default_demo`、
  `test_doctor_env_selector`。
- `tests/test_scheduled_task_demo_args.py`：
  `test_daily_check_builds_demo_recovery_cmd`、
  `test_restart_drill_builds_demo_app`、
  `test_register_tasks_use_demo_args`（静态断言脚本参数）。
- `tests/test_config_soak_demo.py`：
  `test_soak_demo_profile_loads`、
  `test_soak_demo_testnet_flag_false`、
  `test_soak_testnet_retired_not_default`。

### 修改的既有测试

- `test_binance_env.py`：TESTNET 断言改 deprecated 语义；保留全部
  fail-closed 用例。
- `test_ccxt_factory_env.py`：testnet URL 正向断言 → 替换为 fail-closed 断言。
- `test_testnet_factory.py`：改为 demo factory 用例（更名或新增
  `test_demo_factory_*`）。
- `test_serve_trading_env_cli.py`：testnet 分支 → rc=3 deprecation。
- `test_exit_code_contract.py`：`env=testnet` 用例 → rc=3。
- `test_mode_runtime_env.py`、`test_wp08d_reboot_sleep.py`、
  `test_single_instance.py`、`test_health_binance_env.py`、
  `test_heartbeat_env_meta.py`：testnet mode/参数 → demo。
- `test_admin_fill_correction.py`、`test_soak_profile_agents.py`：config
  路径默认值 → `config/soak_demo`。

### 回归保障

- 12 项 RED 主题全部覆盖；每 slice 结束跑目标测试 + WP-08 安全子集；
- 全量 pytest 前后各一次；既有 baseline flake（ccxt_registry 网络、
  phase13 C1_remaining）以 A/B 证据记录，不修；
- ruff 只对新改文件；不得删除/降低任何 safety/fail-closed 测试。

## 10. Documentation Plan

见 §4.G 清单；统一原则：所有“获取 classic testnet key”的指引改为
“demo 门户（demo.binance.com → API Management）”；testnet 引用统一标注
`DEPRECATED — fail-closed`；README 环境表移除 `--env testnet` 运行行；
`production-hardening-status.md` 与 roadmap 的 P0-E1 状态改为
“retired（迁移完成）”或“in migration”。

## 11. Rollout Plan

```text
1. implementation（S1–S6，分支 codex/retire-classic-testnet）
2. tests：targeted RED→GREEN → WP-08 子集 → 全量回归（A/B 记录 baseline）
3. isolated demo smoke（临时 data 目录 + port 8001，不触碰运行服务）：
   native-recovery --mode demo、serve-trading --env demo、demo order drill
4. scheduled-task migration（重新注册 demo 参数；导出旧定义留档）
5. service restart window（v2 soak 结束后或获批窗口）：
   NSSM AppParameters → config/soak_demo + data/soak_testnet_v2（重启服务）
6. post-restart verification：/health truth_verified=true、positionRisk、
   watchdog、daily report PASS
7. disable 旧 classic-testnet 任务
8. archive 旧数据：data/soak_testnet → data/archive/soak_testnet_legacy_<date>
9. 24h observation（daily PASS、无 -2015、无回退告警）
10. close P0-E1（状态：classic testnet retired；testnet credential 不再是
    live promotion 必要条件）
```

**当前 v2 soak 不迁移**：它已是 demo（environment=demo），路径更名零功能
收益且会破坏证据连续性与运行中服务；计划仅在下一个服务重启窗口切换新
profile 命名，不影响本 soak 的 Day 0–14 证据线。

## 12. Rollback Plan

- 每个 commit slice 可独立 `git revert`（TDD 保证逐 slice 绿）。
- NSSM AppParameters 变更前备份当前参数（`nssm dump`/注册表导出）；
  回滚 = 恢复参数 + `service_control.ps1 restart`。
- Scheduled Task 变更前 `schtasks /query /xml` 导出；回滚 = 原样注册。
- config 更名：`config/soak_demo` → 删除，`config/soak_testnet` 恢复为默认。
- data 归档为 move（`Move-Item` 到 `data/archive/`），**不删除**；
  回滚 = 移回。
- 回滚触发条件：post-restart verification 任一 gate 失败、24h 内出现
  -2015/凭据回退告警、daily 连续 2 次 FAIL。

## 13. Acceptance Gates

**Code**：demo recovery PASS；testnet fallback 不可能（provider + factory
双重 fail-closed 测试）；credential isolation PASS；endpoint isolation PASS；
CLI（parser/default/exit code）PASS。
**Operations**：daily 任务用 demo；restart drill 用 demo；watchdog 用 demo；
NSSM 配置正确；当前 soak 不受影响（/health 连续 healthy，heartbeat 新鲜）。
**Testing**：targeted migration tests 全绿；全量 pytest 绿，或所有既有
baseline failures 有 A/B 证据；ruff clean（changed files）。
**Runtime**：demo `/health` truth_verified=true；positionRisk PASS；
demo order drill PASS；startup recovery PASS。
**Documentation**：无活跃 runbook 指示获取 classic testnet 凭据；
deprecated testnet 引用全部明确标注。

## 14. Risks

| 风险 | 缓解 |
|---|---|
| 中途 slice 破坏既有测试 | 每 slice TDD + 目标/WP-08 回归 |
| 服务重启窗口与 soak 冲突 | 仅在 v2 soak 结束或获批窗口执行；计划明确时序 |
| config 更名遗漏引用 | §4.A–G 清单 + `rg config/soak_testnet` 全仓扫描 gate |
| 静默 alias 语义偏差 | `--env testnet`/`--mode testnet` 一律 hard error |
| legacy `BINANCE_API_KEY` 仍被某路径加载到 testnet | `build_testnet_app` 移除 + `environment=None` fail-closed + 回归测试锁定 |
| 文档漂移 | §4.G 清单 + 完成时 `rg testnet.binancefuture` 清零 gate |
| demo 端点/凭据漂移 | 探测脚本（positionRisk）纳入 acceptance |

### 设计冲突（STOP 项，不自行解决）

1. **config/soak_testnet 重命名 vs 运行中服务**：运行中服务使用
   `config/soak_testnet`；更名必须改 NSSM AppParameters → 服务重启 →
   与“不得停止/重启当前服务、不得修改运行中 soak config/data”冲突。
   计划将其排在 v2 soak 结束后的专门重启窗口（rollout step 5），
   由用户在窗口批准后执行。
2. **`--mode testnet` hard error vs 存量消费者**：daily/drill/测试当前
   大量使用 testnet mode；CLI 语义变更与消费者迁移必须在同一 slice 落地，
   否则中间 commit 不绿。commit slicing 已按此约束设计，仍需用户在
   slice 顺序上确认。
3. **内部 mode 标签 `TradingMode.TESTNET` 保留**：demo runtime 内部
   mode=testnet（运行中服务即如此）；更名 TradingMode 属 Frozen/大爆炸
   改动，计划不包含。若用户要求干净的 `demo` mode 标签，需单独设计。
4. **`.env` 中 `BINANCE_TESTNET=true` flag 移除**：属运行时配置（非凭据），
   但修改 `.env` 需要用户确认时机（避免影响运行中进程的 env 继承）。

## 15. Explicit Non-Goals

- 不改 Frozen Zone 语义（OMS/Risk/Safety/Truth/Fill 契约）。
- 不更名 `TradingMode` / 不改 mode 标签语义。
- 不修改运行中的 v2 demo soak 的 config/data；不停止/重启服务（除获批
  重启窗口）。
- 不修改任何凭据（`.env` key/secret）；不创建/删除 Binance Portal 条目。
- 不迁移 Phase13（无 testnet 依赖，保持不动）。
- 不改变 small-live promotion ladder 治理语义（仅 runbook 阶段名更新）。
- 不恢复/激活 freqtrade 主路径。
- 不新增测试环境（OKX 等）或新功能。
- 不执行真实资金交易。

## 16. Definition of Done

全部 Acceptance Gates（§13）通过；`rg 'testnet\.binancefuture\.com'` 在
src/scripts/config 中仅剩 deprecated 标注/注释；无活跃消费者走 classic
testnet；P0-E1 关闭；rollout step 9（24h observation）完成；本计划的
checkbox 全勾。

---

## 修改文件清单（实现阶段）

**代码**：`core/config/binance_env.py`、`core/exchange/ccxt_factory.py`、
`core/secrets/provider.py`（注释/测试）、`application/factory.py`、
`application/secrets_status.py`、`runtime/service.py`、
`cli/admin_native_recovery.py`、`cli/analysis.py`、`cli/admin.py`。
**脚本**：`scripts/ops/daily_check.py`、`scripts/ops/restart_drill.py`、
`scripts/ops/run_daily.ps1`、`scripts/ops/run_daily_watchdog.ps1`、
`scripts/ops/run_restart_drill.ps1`、`scripts/ops/register_windows_tasks.ps1`、
`scripts/ops/install_service.ps1`、`scripts/ops/service_control.ps1`、
`scripts/native_soak_trade.py`（或退役）、`scripts/p0_validate_testnet.py`、
`scripts/p0_fix_ft_network.ps1`（退役）。
**配置**：新增 `config/soak_demo/`（4 YAML）；`config/integrations.yaml`；
`.env.example`。
**测试**：§9 新增 6 个文件 + 修改 12 个既有文件。
**文档**：§4.G 全部。

## 新增测试清单

见 §9 六个新文件与用例名（TDD 每个用例 RED→GREEN）。

## 删除/废弃清单

- 废弃：`build_testnet_app` legacy 构造（移除 EnvSettings→BINANCE_API_KEY
  路径）、`--mode testnet`/`--env testnet` 有效语义、ccxt `environment=None`
  隐式 testnet、`scripts/p0_fix_ft_network.ps1`、
  `freqtrade/user_data/config/sigforge_testnet.json`（标注 retired）、
  旧 daily/drill testnet 任务定义。
- 删除：`test_ccxt_factory_env.py` 中 testnet URL 正向断言、
  `test_testnet_factory.py` 中 legacy EnvSettings 用例（替换为 demo/fail-closed）。

## Migration Commit Slicing（每 slice 独立可测可回滚）

| Slice | 内容 | 验证 |
|---|---|---|
| S1 | fail-closed 核心：ccxt `environment=None` error；TESTNET deprecation 元数据；provider/testnet no-fallback 回归测试 | `test_demo_credential_isolation.py` + `test_binance_env.py` |
| S2 | factory/CLI：`build_demo_app`；`build_testnet_app` raise；native-recovery `--mode demo`；`--env/--mode testnet` rc=3；admin 默认 demo | `test_native_recovery_demo.py` + `test_testnet_fail_closed.py` + `test_cli_testnet_retirement.py` + exit-code 回归 |
| S3 | 脚本/任务参数：daily_check、restart_drill、native_soak_trade、p0_validate_testnet、register/run 脚本 demo 化 | `test_scheduled_task_demo_args.py` + WP-08 子集 |
| S4 | 配置：新增 `config/soak_demo/`；integrations/.env.example 更新；admin/service 默认路径 | `test_config_soak_demo.py` + `test_soak_profile_agents.py` |
| S5 | 测试清理：迁移/删除 legacy testnet 用例 | 全量回归（A/B 记录 baseline） |
| S6 | 文档（§4.G） | `rg testnet.binancefuture` 清零 gate |
| OPS | rollout（§11）：任务重注册、NSSM 重启窗口、归档、24h 观察 | acceptance gates |
