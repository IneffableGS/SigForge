# SigForge WP-08D Readiness Audit + Design — Reboot / Sleep-Wake / Login-Independent Runtime

> **Status:** DESIGN ONLY — implementation NOT started.
> **Date:** 2026-08-07
> **HEAD:** `b34a65d`（WP-08E）
> **Method:** evidence-first（当前代码 / git / 测试 / 本机运行探测）；不采信历史文档结论。

---

## 1. WP-08D Readiness Verdict

**READY WITH CONDITIONS**

- 代码级就绪：serve-trading + Startup Recovery + BLOCKED 门控 + watchdog
  supervisor 脚本均已实现并被测试覆盖（WP-08A/B/C/E）。
- 真实环境阻塞：NSSM 未安装、Task Scheduler 注册被权限拒绝（0x80070005）、
  本会话不允许真实 reboot/S3 sleep-wake。
- 发现 1 个需修复的代码缺口（F1：启动 recovery 期间无心跳，watchdog 可能
  误报 heartbeat_missing）→ 列为 proposed change，等待批准后随 WP-08D 实施。

---

## 2. Repository / Workspace Audit

```text
HEAD       = b34a65d (wp08e: supervise runtime watchdog)
Branch     = master
phase13    = 原样保留（未触碰/未暂存/未提交）
INC-20260807-01 = 保留（docs/ops/native-soak-incident-log.md，真实运行证据）
新文档     = 本文件（未提交，待批准）
```

WP 链：08A `9cf734c` → 08B `f6ff3aa` → 08C `c0f3479` → 08E `b34a65d`。

---

## 3. Real Code Evidence

### 3.1 Windows reboot recovery 路径

```text
scripts/ops/install_service.ps1
  ├─ ServiceArgs = -m sigforge.cli.main serve-trading --mode testnet
  │                --config-dir config/soak_testnet --data-dir data/soak_testnet
  │                --host 127.0.0.1 --port 8000
  ├─ nssm set Start SERVICE_AUTO_START
  ├─ nssm set AppExit Default Restart / AppRestartDelay 5000
  ├─ nssm set AppStdout/AppStderr data/logs/service_*.log
  └─ nssm set AppStopMethodConsole 30000

cli/analysis.py::cmd_serve_trading
  ├─ _serve_trading_validate()          # trading profile 必填（analysis fail-closed）
  ├─ build_app(mode, with_execution=True)
  ├─ sf._runtime_mode = mode            # /trade 模式锁定
  └─ run_trading_startup_recovery(sf)   # WP-08B：ledger 对账 → ExecutionTruthStartup
      └─ BLOCKED 时：服务继续运行，/health=blocked、/trade+confirm 503（WP-08B API 测试）

api/app.py
  └─ heartbeat loop 在 create_app lifespan 内（app.py:182-190）——仅 uvicorn 启动后运行
```

### 3.2 Sleep / Wake 相关

- 心跳文件：`write_heartbeat` 原子写（tmp+replace）；进程重启后 `service_instance_id`
  为每进程 uuid（WP-05 修复）→ 重启/reboot 后 instance 变化。
- watchdog：`scripts/ops/watchdog.py --once`（age/stale/blocked/dead/missing 分类 +
  dedup/cooldown/recovery）；state 为 JSON 文件（`watchdog_state.json`），跨 sleep/wake
  与跨进程存活（WP-05/WP-08E 进程级测试）。
- supervisor：`register_runtime_watchdog_task.ps1`（StartWhenAvailable + RestartCount=3/
  1min + MultipleInstances IgnoreNew + ExecutionTimeLimit 5min + S4U principal）。

### 3.3 Login-independent

- NSSM 服务账户：脚本未指定账户 → nssm 默认 LocalSystem（安装需管理员）；
  环境来自 `.env`（进程内读取），**命令行零 secrets**。
- watchdog 任务：S4U principal（登录无关）；注册需管理员（本机 0x80070005 → NOT VERIFIED）。

### 3.4 本机运行探测（2026-08-07）

```text
nssm                    : NOT INSTALLED
SigForge-Runtime-Watchdog: NOT REGISTERED（注册尝试被 0x80070005 拒绝）
serve / serve-trading   : 未运行（8000 无监听）
Binance Testnet         : -2015（key 无效）
```

---

## 4. Findings

| ID | 严重度 | Finding | 证据 | 处置 |
| --- | --- | --- | --- | --- |
| F1 | P2 | **启动 recovery 期间无心跳**：`run_trading_startup_recovery` 在 `create_app`/uvicorn 之前同步执行，而心跳循环在 lifespan 内 → recovery 窗口（可能数十秒~分钟，含 venue 调用）心跳文件缺失/陈旧，watchdog 可能误报 `heartbeat_missing` | `cli/analysis.py:288` recovery 先于 `create_app`；`api/app.py:182` 心跳循环在 lifespan | **proposed change**：cmd_serve_trading 在 recovery 前写一次性 startup 心跳（`process_status=starting/recovering`） |
| F2 | P2 | watchdog 对 missing heartbeat 无启动宽限 | `watchdog.py` observe_service missing → alert | F1 修复后覆盖；如不修复则记录为可接受的启动期单次告警（dedup 限流） |
| F3 | P3 | watchdog 任务真实注册需管理员（S4U） | 本机 0x80070005 | 脚本 IMPLEMENTED；真实注册 NOT VERIFIED（提权后执行） |
| F4 | P3 | NSSM 未安装 → service install/reboot drill 无法真实执行 | `nssm` 不在 PATH | BLOCKED BY ENVIRONMENT |
| F5 | P3 | recovery 失败保持 BLOCKED；无自动重试循环（防重复恢复/执行） | `run_trading_startup_recovery` 单次同步 + 状态机 | VERIFIED（代码+测试） |
| F6 | P3 | sleep/wake 真实 S3 行为无法在本会话验证 | 环境不允许 | NOT VERIFIED；watchdog state JSON 文件持久化 = SIMULATED 覆盖 |
| F7 | P3 | restart/reboot 后 instance_id 变化 → watchdog 新 fingerprint；旧 ALERTING 触发 recovery 恰一次 | `test_service_instance_restart_recovery`（WP-05） | VERIFIED（状态层） |
| F8 | P3 | 无真实 Windows 集成测试；reboot 相对 crash 无新状态窗口（SQLite 持久 + WAL 自恢复），但需真实 NSSM/任务启动顺序验证 | WP-08C 进程级 drill + WAL 隐式恢复 | 新增 REAL drill（人工）+ 可选 SIMULATED reboot drill |

### 4.1 依赖顺序 race 检查

| Race | 现状 | 判定 |
| --- | --- | --- |
| watchdog 先于 heartbeat | 启动 recovery 期间心跳缺失 → 可能误报（F1） | **需修复/记录** |
| heartbeat 先于 recovery | 当前 recovery 先于心跳循环 → 与 F1 同源 | **proposed change** |
| service 未 READY 而 watchdog 已告警 | BLOCKED 时心跳含 truth_status=false → watchdog `service_blocked` 告警（**符合预期**） | VERIFIED |
| recovery 失败后重复恢复/执行 | 无自动重试循环；仅手动/重启 | VERIFIED |
| restart 后 instance_id 变化致 dedup/recovery 状态错误 | 新 fingerprint + 旧 ALERTING → recovery 恰一次 | VERIFIED |

---

## 5. Proposed WP-08D Scope

### MUST（代码，最小）

1. **F1 修复**：`cmd_serve_trading` 在 `run_trading_startup_recovery` 前写入一次性
   startup 心跳（复用 `write_heartbeat(build_heartbeat_payload(...))`，
   `process_status="recovering"`）；recovery 后正常 lifespan 心跳接管。
   - 不改 heartbeat schema；不改 watchdog 语义。

### MUST（真实环境 drill，人工执行，REAL）

2. NSSM 安装（管理员）→ `serve-trading` 启动 → `/health` → 心跳。
3. 无登录重启 → 服务自动拉起 → Startup Recovery → READY/BLOCKED。
4. 服务 kill → SCM 自动重启 → 新 instance_id → 心跳恢复（沿用 WP-08C 状态层 + 真实验证）。
5. 机器 reboot → 服务自动启动 → recovery → /health。
6. S3 sleep → wake → 心跳恢复、watchdog 无告警风暴、recovery 恰一次。
7. watchdog 任务注册（提权）→ StartWhenAvailable 行为观察。

### SHOULD（SIMULATED 测试）

8. 可选 SIMULATED reboot drill：新进程复用同一数据目录 + 未验证 truth →
   `run_trading_startup_recovery` → BLOCKED（状态层；venue 用 FileVenueExchange 模拟）。
   仅在 F1 修复的 TDD 测试之外补充，不重复 WP-08C。

### NON-GOAL（绝对不做）

- ❌ WP-08F E2E soak；修复 Binance 凭据；Feishu AES；`_fill_seq`；phase13；
  通知重构；Strategy Loop；自动 flatten；Frozen Zone 语义变更；baseline flake 修复。

---

## 6. Design Options

### A — Minimal（仅文档 + F1 一行心跳写入）

- 只修 F1 + 输出 drill runbook。风险最低；不新增任何抽象。

### B — Recommended（最小代码 + 真实 drill 验收框架）

- A 的基础上：把 WP-08D 验收固化为 `docs/ops/reboot-sleep-drill.md` runbook
  （每项含 operation / expected / evidence / REAL·SIMULATED·NOT VERIFIED 分类）；
  新增 `scripts/ops/` 无代码改动（NSSM 脚本已具备）；可选 SIMULATED reboot 测试。
- 理由：F1 是唯一被证据支持的代码缺口；其余为环境执行问题。无需架构改动。

### C — Broad（服务化启动状态机重写）

- 把 serve-trading 改成异步 lifespan 状态机（STARTING→RECOVERING→READY/BLOCKED 全生命周期
  进 /health，心跳全程在线）。优点：/health 覆盖 recovery 窗口；缺点：改动 create_app
  生命周期、风险高、无证据表明 A/B 不满足需求。**不推荐**。

**推荐：B。**

---

## 7. Acceptance Criteria（可执行 / 可观察 / 可审计）

每项给出 operation / expected / evidence / 分类。

| # | 操作 | 预期结果 | Evidence | 分类 |
| --- | --- | --- | --- | --- |
| AC1 | `pytest tests/test_wp08d_*` | F1 启动心跳测试通过；全量无新增失败 | pytest 输出 | TEST |
| AC2 | 管理员 PowerShell 执行 `install_service.ps1` | `nssm status` RUNNING；AUTO_START；AppExit Restart；5s delay；stdout/stderr 独立 | nssm/SCM 输出 | REAL |
| AC3 | 服务启动后 `GET /health` | 心跳新鲜；phase=ready\|blocked（按 recovery 结果） | /health JSON | REAL |
| AC4 | 无登录重启 | 服务自动启动 → recovery → /health 可观测 | SCM + 日志 | REAL |
| AC5 | kill 服务进程 | SCM 自动重启；新 `service_instance_id`；心跳恢复；无重复单 | heartbeat JSON + 日志 | REAL |
| AC6 | 机器 reboot | 服务自动拉起 → Startup Recovery → READY/BLOCKED；BLOCKED 时 /trade 503 | SCM + /health + /trade | REAL |
| AC7 | S3 sleep → wake | 心跳恢复；watchdog 不告警风暴；恢复恰一次 | heartbeat age + watchdog state/log | REAL |
| AC8 | 提权注册 watchdog 任务 | 任务存在；StartWhenAvailable=true；RestartCount=3 | `-Verify` 输出 | REAL |
| AC9 | recovery 失败注入 | truth_verified=false；opens_blocked=true；/health=blocked；/trade 503 | 报告 + API | REAL |
| AC10 | F1 修复后 recovery 期间 | 心跳存在（status=recovering）；watchdog 不误报 missing | 心跳文件 + watchdog 日志 | REAL（实施后） |
| AC11 | 全量回归 | 无新增失败；Frozen Zone git audit 干净 | pytest + git diff | TEST |

---

## 8. REAL / SIMULATED / NOT VERIFIED 矩阵

| Capability | Code | Unit/Proc Test | Simulation | Real Windows | Status |
| --- | --- | --- | --- | --- | --- |
| NSSM install/start/stop | ✅ WP-08A 脚本 | ✅ dry-run | — | ❌ nssm 未装 | **BLOCKED BY ENVIRONMENT** |
| reboot 自动拉起 + recovery | ✅ 代码 | ✅ 状态层 | ✅（WP-08C + F1 修复后） | ❌ | **NOT VERIFIED** |
| sleep(S3)/wake | ✅ 心跳/state 文件 | ✅ dedup 跨进程 | ✅ state JSON 持久 | ❌ | **NOT VERIFIED** |
| login-independent（NSSM） | ✅ LocalSystem 设计 | ✅ 参数 | — | ❌ | **NOT VERIFIED** |
| login-independent（watchdog） | ✅ S4U 脚本 | ✅ dry-run | — | ❌ 注册被拒 | **NOT VERIFIED / BLOCKED** |
| watchdog StartWhenAvailable | ✅ 脚本 | ✅ 参数断言 | — | ❌ | **NOT VERIFIED** |
| startup recovery → READY/BLOCKED | ✅ WP-08B | ✅ API 测试 | ✅ | ❌ | **NOT VERIFIED（真实 venue）** |
| recovery 失败 fail-closed | ✅ | ✅ 测试 | ✅ | ✅（INC-20260807-01 真实） | **REAL（失败路径）** |
| secrets 不进命令行 | ✅ | ✅ 检查 | — | ✅ 设计 | VERIFIED |

---

## 9. 前置条件 / Blocking Conditions

```text
WP-08D 真实 drill 前置：
  1. 管理员 PowerShell（NSSM 安装 + Task Scheduler 注册）
  2. NSSM 二进制（当前未安装）
  3. 允许执行 reboot 与 S3 sleep-wake（物理机/VM 授权）
  4. （可选）valid Binance Testnet credentials —— 仅影响 recovery 成功路径的真实
     验证；若凭据仍为 -2015，recovery 成功路径 drill 降级为“失败→BLOCKED”路径
     （该路径已被 INC-20260807-01 真实验证）。非 08D 硬阻塞。
  5. 先完成 WP-08E 真实注册（提权后 `register_runtime_watchdog_task.ps1`）
```

**结论：WP-08D 可在代码层（F1 + SIMULATED 测试）先行，真实 drill 需上述外部条件；
不因环境阻塞伪造 PASS。**

---

## 10. Scope Discipline（重复确认）

WP-08D 不实施：WP-08F、Binance 凭据修复、Feishu AES、`_fill_seq`、phase13、
通知重构、Strategy Loop、自动 flatten、Frozen Zone 语义变更、baseline flake 修复。

---

## 11. Implementation Plan（批准后执行）

```text
WP-08D-1  F1 修复（TDD）：
          test: cmd_serve_trading recovery 前写入 startup 心跳（status=recovering）
          impl: cli/analysis.py 在 run_trading_startup_recovery 前 write_heartbeat
          regression: wp08* + api + watchdog；full
WP-08D-2  SIMULATED reboot drill（可选，状态层）：
          新进程 + 同一数据目录 + 未验证 truth → run_trading_startup_recovery → BLOCKED
WP-08D-3  docs/ops/reboot-sleep-drill.md（runbook + acceptance 模板）
WP-08D-4  真实 drill（外部条件满足后执行，逐项记录 REAL/NOT VERIFIED）
```

---

## 12. Explicit NOT VERIFIED / 不虚构声明

```text
NSSM install/start/stop/restart            NOT VERIFIED（环境）
reboot 自动拉起                            NOT VERIFIED（环境）
S3 sleep/wake                              NOT VERIFIED（环境）
watchdog 任务真实注册/StartWhenAvailable   NOT VERIFIED（0x80070005）
真实 venue recovery 成功路径               NOT VERIFIED（-2015）
```

---

**声明：Implementation NOT STARTED。等待批准后按 §11 执行。**
