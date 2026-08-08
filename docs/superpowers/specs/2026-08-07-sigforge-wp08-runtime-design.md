# SigForge WP-08 Runtime Design — Startup Recovery / Crash Recovery / Windows Operations

> **Status:** DESIGN FREEZE — implementation NOT started.
> **Date:** 2026-08-07
> **HEAD:** `9e399bd`
> **Inputs:** `2026-08-07-sigforge-wp08-readiness-audit.md`（READY WITH CONDITIONS）、
> `2026-08-06-sigforge-post-audit-gap-closure-design.md`、
> `2026-08-06-fill-id-design-review.md`、`2026-08-07-...-wp06-maintainability-design.md`、
> `docs/ops/runtime-status.md`、`docs/ops/notification-layers.md`、
> `docs/ops/native-soak-incident-log.md`、README、当前代码实证。

---

## 1. Executive Summary

WP-08 让已存在的安全交易链在 Windows 服务化、进程崩溃、服务/机器重启、
睡眠唤醒、exchange response loss 场景下保持**安全、可恢复、可观测**。
本设计冻结以下决策：

1. **Startup Recovery 接入 serve（trading profile 专用）**：启动序列增加
   `RECOVERING → READY | BLOCKED` 状态机；recovery 失败时服务继续运行但
   `/health=blocked`、`/trade` 拒绝（fail-closed）。
2. **Ledger UNKNOWN Recovery Protocol**：新增独立 Recovery Service（非
   watchdog），在 serve 启动与手动 admin 命令中执行 venue 对账后
   `resolve_unknown`；**UNKNOWN ≠ NOT_EXECUTED**，exchange 查询失败保持
   UNKNOWN。
3. **SQLite**：显式 `busy_timeout=5000` + `journal_mode=WAL`（SHOULD-FIX，
   低风险）。
4. **Windows Service（NSSM）**：复用 WP-02 命令构造；**secrets 绝不进命令行**；
   服务改用 trading 入口（见 §6.3 关键发现）。
5. **Watchdog supervisor**：推荐 Task Scheduler（自恢复 + StartWhenAvailable +
   failure restart）；watchdog 仍只 OBSERVE→DETECT→ALERT。
6. **Feishu AES**：`DEFERRED UNTIL REAL FEISHU E2E CONFIGURATION`（无部署证据，
   加密体当前被 fail-closed 拒绝）。
7. **`_fill_seq`**：DEFERRED（非 blocking；collision 窗口见 §14）。
8. **Binance Testnet**：当前 `-2015` key 无效 → **WP-08F BLOCKED until valid
   credentials**；不绕过鉴权。

**结论：`WP-08 DESIGN READY`**（存在外部条件：有效 Binance 测试网凭据）。

---

## 2. Current Runtime Architecture（代码实证）

```text
cli/analysis.py::cmd_serve
  └─ build_app("paper", config_dir, data_dir, with_execution=FALSE)   ← 关键：恒为 FALSE
      └─ create_app(sf, watch_loop)                                    ← lifespan: watch + fill-ingest + heartbeat
          └─ POST /trade → _rebuild(mode, execution=True)              ← 按需重建执行 pipeline

runtime/service.py                        ← 仅命令构造（NSSM install args），不注册服务
truth/startup.py::ExecutionTruthStartup    ← 仅 cli/admin_native_recovery.py 调用；未接入 serve
submission/ledger.py::IntentSubmissionLedger ← claim/mark_submitting/mark_unknown/resolve_unknown
                                              （resolve_unknown 无生产调用者）
```

当前运行时（2026-08-07 实测）：serve 未运行；8000 无监听；无心跳文件；NSSM
未安装；Task Scheduler 仅有 soak 批处理任务；09:30 日任务真实执行 native
recovery 失败（-2015）且 fail-closed 生效（`opens_blocked=true`、
`truth_verified=false`，见 `native-soak-incident-log.md` INC-20260807-01）。

---

## 3. Readiness Findings（WP-08 输入）

| ID | 严重度 | 状态 | 本设计处置 |
| --- | --- | --- | --- |
| NF-WP08-1 | P1 | Ledger UNKNOWN/SUBMITTING 滞留，`resolve_unknown` 无调用者 | §8 Recovery Service |
| NF-WP08-2 | P1 | Startup Recovery 未接入 serve | §7 启动状态机 |
| NF-WP08-3 | P2 | SQLite 无显式 busy_timeout/WAL | §10 SHOULD-FIX |
| NF-WP08-4 | P2 | watchdog 无 supervisor | §12 Task Scheduler |
| NF-WP08-5 | P2 | Feishu AES 未支持 | §13 DEFERRED |
| NF-WP08-6 | P3 | `_fill_seq` collision | §14 DEFERRED |

---

## 4. Goals

1. trading profile 服务化后：启动即 recovery → truth 校验 → READY；失败即
   BLOCKED（/health=blocked、/trade 拒绝）。
2. 进程崩溃/服务重启/机器重启/S3 唤醒后，状态可恢复且**绝不重复下单**。
3. Ledger UNKNOWN/SUBMITTING 有可执行的 reconciliation 闭环（自动 + 手动）。
4. Watchdog 具备 supervisor 与自恢复语义，仍非 execution actor。
5. 全部关键路径可观测（heartbeat、/health、结构化日志、Feishu 告警）。

## 5. Non-Goals

- ❌ 策略循环 / 自动 TradeIntent / 自动下单接入 serve。
- ❌ 自动 flatten / 自动恢复仓位 / 自动 kill（需单独批准）。
- ❌ WP-07（3Commas Bot/DCA/Grid/TP-BE-TSL）。
- ❌ 通知系统重构 / StrategyPort 重构 / dead-code 删除。
- ❌ Feishu AES 实现（本轮 DEFERRED）。
- ❌ `_fill_seq` 实现（本轮 DEFERRED）。
- ❌ 修改 phase13、修改 baseline flake 测试、修改 Binance 凭据。
- ❌ 任何 Frozen Zone 语义变更（除非 P0 证据，见 §25）。

---

## 6. Runtime State Machine

### 6.1 服务状态（trading profile）

```text
STOPPED
  ↓ (SCM start)
STARTING            # 进程启动、加载 config、校验 profile_role==trading
  ↓
CONFIG_LOADED       # 构建 execution-enabled app（with_execution=True）
  ↓
RECOVERY_REQUIRED   # 存在 ledger 非终态 或 上次 truth 非 verified
  ↓
RECOVERING          # 顺序：Ledger 对账 → FillRecovery → PositionSync → Reconciliation
  ├── SUCCESS ──► READY                # truth_verified=true 已持久化
  └── FAILURE ──► BLOCKED              # truth_verified=false / opens_blocked=true
                      ↓ (manual `admin native-recovery` 或下次启动重试)
                      └── SUCCESS ──► READY
```

**analysis profile**：跳过 recovery，直接 READY（现有 serve 语义不变）。

### 6.2 各状态对外行为

| 状态 | /health | /trade | approval confirm | heartbeat |
| --- | --- | --- | --- | --- |
| STARTING | 503 `starting` | 拒绝 | 拒绝 | 不写 |
| RECOVERING | 503 `recovering` | 拒绝 | 拒绝 | 写（status=recovering） |
| READY | healthy/degraded（按 WP-02 规则） | 允许（走完整门链） | 允许 | 写 |
| BLOCKED | `blocked`（truth_verified=false/opens_blocked=true） | **拒绝** | 拒绝 | 写（status=blocked） |

### 6.3 关键代码事实（决定实现方式）

- `cmd_serve` 恒 `with_execution=False`；trading 服务需要 execution pipeline。
- 设计：**新增 trading 服务入口**（如 `sig-forge runtime serve-trading --config-dir ... --data-dir ...`），
  内部 `build_app(mode="testnet", config_dir, data_dir, with_execution=True)` +
  `ExecutionTruthStartup.run()` + 状态机 + 复用 `create_app`。**不改现有
  `cmd_serve` 语义**（analysis/observation 保持 with_execution=False）。
- NSSM（WP-08A）改用该入口；`install_service.ps1` 拒绝 analysis profile 的
  校验保留。

---

## 7. Startup Recovery Architecture

### 7.1 顺序（以 `ExecutionTruthStartup.run()` 现状为基，设计为硬顺序）

```text
1. Load config + validate profile_role == "trading"        （非 trading → 跳过 recovery）
2. Build execution-enabled app（FakeExchange 仅 paper；testnet→BinanceExchange）
3. Ledger reconciliation（§8）                              ← 新增（在本轮接线）
4. assert_skip_flags_allowed（BLK-1，hard fail）
5. fill_recovery.recover_open_orders()
6. PositionSync（universe = local_open ∪ recoverable ∪ configured）
7. reconcile_execution（local vs venue）
8. TruthSnapshot → is_truth_verified → save_execution_truth_state
9. SafetyState 读取（NORMAL 要求）                          ← 只读校验，不修改
10. READY | BLOCKED
```

### 7.2 Truth 与 Safety 先后关系

- **Truth 先于 Safety**：SafetyGate 在 hard 模式要求 `truth_verified=true`
  才放行 opens；先恢复 Truth 再读 Safety，避免用陈旧 safety 状态放行。
- Safety 本身由既有 `SafetyStateMachine` 管理；服务启动**只读**其状态，
  **不修改**。Safety 非 NORMAL → BLOCKED。

### 7.3 失败语义

| 失败点 | 服务继续运行 | /health | /trade | approval confirm |
| --- | --- | --- | --- | --- |
| config/profile 非法 | 否（退出，SCM 重启节流） | — | — | — |
| ledger 对账错误 | 是 | blocked | 拒绝 | 拒绝 |
| fill_recovery 异常 | 是 | blocked（truth_verified=false） | 拒绝 | 拒绝 |
| venue 不可达 | 是 | blocked | 拒绝 | 拒绝（避免在未验证状态下执行） |

### 7.4 解除 blocked

- 仅两种途径：服务下次启动自动重试 recovery；或手动
  `admin native-recovery`（已存在）。成功 → 持久化 truth_verified=true →
  BLOCKED→READY（通过 `/health` 轮询或 watchdog recovery 通知观测）。
- **不提供** 自动重试循环（避免误导性恢复）；重复启动执行 recovery 是幂等的
  （见 7.5）。

### 7.5 幂等性

- `ExecutionTruthStartup.run()` 只读 venue + 写 truth 快照；重复运行 N 次：
  fill recovery 幂等（fill_id PRIMARY KEY + immutable no-op）、position sync
  幂等（以 venue 为 truth）、reconciliation 幂等。无副作用累积。
- Ledger reconciliation（§8）原子迁移，重复对账 no-op。

---

## 8. Ledger UNKNOWN Recovery Protocol

### 8.1 原则

```text
UNKNOWN != NOT_EXECUTED
```

任何 retry 必须基于明确的 exchange evidence，且该 evidence 的查询本身成功。

### 8.2 触发者与时机

| 触发者 | 时机 | 职责 |
| --- | --- | --- |
| Recovery Service（新） | serve 启动 RECOVERING 阶段；trading profile | 自动对账 UNKNOWN/SUBMITTING |
| `admin ledger-reconcile`（新 CLI） | 手动 | 相同逻辑，可独立运行 |
| watchdog | **禁止** | 仅告警 |

### 8.3 Reconciliation source of truth

1. 主键：`client_order_id`（= `f"{intent_id}_entry"` 稳定值）查询 venue order；
2. 回退：`exchange_order_id`（ledger 已存时）；
3. 若 ledger 无 id 但 `oms_orders` 有对应行 → 用其 order_id。

### 8.4 判定规则

| Exchange evidence | 判定 | 迁移 |
| --- | --- | --- |
| order/fill 找到（按 client_order_id） | executed=True | UNKNOWN→SUBMITTED（禁重试） |
| order 存在但无 fill | executed=True | UNKNOWN→SUBMITTED（禁重试；等待 fill） |
| **查询失败 / 超时** | 不可判定 | **保持 UNKNOWN**（绝不转 retryable） |
| 明确 negative（查询成功、无订单） | executed=False | UNKNOWN→FAILED（可重试） |
| 多个 candidate 或 client_order_id 无匹配但同额同 symbol 存在 | 模糊 | 保持 UNKNOWN + 告警（人工） |
| ledger=SUBMITTING 但 venue 有 fill | executed=True | mark_submitted + 触发 fill 回填 |

### 8.5 幂等与原子性

- `resolve_unknown(intent_id, executed=...)` 为原子 `UPDATE ... WHERE
  state='unknown'`，重复调用 no-op（rowcount=0）。
- 对账结果写 `app_state`（`ledger_reconcile_<intent_id>`）留审计。
- **拒绝**“查询暂时失败 → 转 FAILED → 重试”的捷径。

---

## 9. Crash Window Model

| Window | Crash 后持久状态 | Restart 观测 | Reconciliation | Retry? | 证据 |
| --- | --- | --- | --- | --- | --- |
| A. approval claim | `pending_approvals`（SQLite） | 重新加载；再次 confirm 幂等或成功一次 | 无需 | 否 | WP-03 原子迁移 |
| B. ledger RESERVED | `intent_submissions` row | claim 允许从 RESERVED 继续（同一 winner） | 无需 | 同一次提交继续 | `claim` INSERT OR IGNORE |
| C. ledger SUBMITTING | row=submitting | claim 拒绝 → 滞留 | **§8 对账** | 仅对账后 | `claim` allow_from 不含 SUBMITTING |
| D. exchange submit 前崩溃 | row=submitting | 同上 | 对账（venue 无单 → FAILED） | 对账后一次 | §8 |
| E. exchange 已接受、response 丢失 | row=submitting + 异常→unknown | claim 拒绝 | 对账（venue 有单 → SUBMITTED） | 否 | `mark_unknown` |
| F. ledger SUBMITTED | row=submitted | claim 拒绝 | 无需 | 否 | `[SINGLE_FLIGHT]` |
| G. fill 持久化 | `execution_fills` PK | 重复 fill_id no-op（immutable） | 无需 | 否 | `record_fill` |
| H. outcome 发布 | `approval_events`/事件 | 幂等 | 无需 | 否 | WP-03/WP-04 |
| I. position sync | `positions` + truth | `ExecutionTruthStartup` 重建 | 以 venue 为 truth | 否 | §7 |
| J. reconciliation | truth 快照 | 重新对账 | venue | 否 | §7 |

**保证**：client timeout 绝不等于“订单未提交”；D/E 窗口统一走 UNKNOWN→对账，
只有 `executed=False`（查询成功且无单）才允许 retry。

---

## 10. SQLite Concurrency Strategy

### 10.1 现状（代码实证）

- `repository._connect` / `ledger._connect`：`sqlite3.connect(path)`，无显式
  PRAGMA；Python 驱动默认 `timeout=5.0s`（busy 重试 5 秒后抛
  `database is locked`）；journal_mode=DELETE（默认）。
- 并发模型：API 进程 + Feishu callback（同进程内）+ 独立 CLI +
  watchdog（只读 heartbeat/state，不碰 sigforge.db）。

### 10.2 判定

**SHOULD-FIX（非 MUST）**。理由：事务短、默认 5s busy timeout 已覆盖多数竞争；
无证据表明当前出现 locked 风暴。但 WAL 带来明确收益：

| 项 | 收益/成本 |
| --- | --- |
| busy_timeout=5000 显式化 | 消除默认值依赖；对现有语义安全（仅延长等待） |
| journal_mode=WAL | 读写并发不互斥；服务+回调+CLI 多进程更稳 |
| WAL 成本 | 产生 `-wal/-shm` 文件；backup 需 checkpoint；Windows 支持良好 |
| 回滚 | `PRAGMA journal_mode=DELETE` 一键还原；无 schema 变化 |

### 10.3 设计

- 在 `Repository._connect` 与 `IntentSubmissionLedger._connect` 统一执行：
  `PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL;`
- 迁移/回滚：无数据迁移；`journal_mode` 可运行时切换；backup 前
  `PRAGMA wal_checkpoint(TRUNCATE)`。
- 不引入独立 DB；不改变任何表结构。

---

## 11. Windows Service Architecture（WP-08A）

### 11.1 NSSM 参数（复用 `runtime/service.py::build_nssm_install_args`）

| 项 | 值 | 说明 |
| --- | --- | --- |
| Application | `.venv\Scripts\python.exe` | 显式解释器 |
| AppParameters | `-m sigforge.cli runtime serve-trading --config-dir config/soak_testnet --data-dir data/soak_testnet --host 127.0.0.1 --port 8000` | trading 入口（§6.3） |
| AppDirectory | `D:\SigForge` | 工作目录显式 |
| Start | `SERVICE_AUTO_START` | 开机自启 |
| AppExit | `Default Restart` | 崩溃自动重启 |
| AppRestartDelay | 5000ms | 防 crash-loop 节流 |
| AppStdout/AppStderr | `data/logs/service_stdout.log` / `service_stderr.log` | 独立日志 |

### 11.2 服务账户

- 默认 `LocalSystem`（本机数据/config 目录 + venv 已满足可写性）；
- 备选：专用低权账户（仅 `D:\SigForge` 读写 + 网络）——列为可选加固，非本轮
  必须（涉及账户创建，独立操作）。
- **secrets**：绝不写入命令行/AppParameters；凭据仅经 `.env` 由进程内
  `load_provider_env_settings()` 读取。NSSM 不配置 AppEnvironmentExtra 传递
  secrets。

### 11.3 优雅停止

- uvicorn 处理 SIGTERM；NSSM `AppStopMethodConsole`（默认）→ 超时后
  `AppStopMethodWindow`/`AppKillProcessTree`；stop timeout 建议 30s。
- 停止不产生新 intent、不绕过 Safety、不修改 Truth、不强制 flatten。

### 11.4 状态检查

- `scripts/ops/service_status.ps1`（SCM 状态）+ `/health`（业务状态）+
  heartbeat freshness（进程活性）。

---

## 12. Watchdog Supervisor Architecture（NF-WP08-4）

### 12.1 选项比较

| 维度 | A. Task Scheduler | B. 第二个 NSSM 服务 | C. SCM wrapper | D. 其他 |
| --- | --- | --- | --- | --- |
| 自恢复 | ✅ StartWhenAvailable + failure restart | ✅ SCM | ✅ SCM | — |
| 权限 | 当前用户/服务账户 | 系统 | 系统 | — |
| 开机自启 | ✅ | ✅ | ✅ | — |
| 无登录运行 | ✅（服务账户任务） | ✅ | ✅ | — |
| crash 恢复 | ⚠️ 下次触发/重启策略 | ✅ 强 | ✅ 强 | — |
| 重复 watchdog | 需 start-when-available 去重（watchdog 自身 state 已去重） | 需单例锁 | 需单例锁 | — |
| 运维简单度 | 高（已有任务模式） | 中 | 低 | — |

### 12.2 推荐：**A. Task Scheduler**

- 理由：watchdog 是**短生命周期批处理**（每 60s 一次检查），Task Scheduler
  天然匹配；无需再注册一个常驻服务；watchdog state 文件已具备 dedup/cooldown，
  重复触发无害；`StartWhenAvailable` 覆盖睡眠错过；`RestartCount/RestartInterval`
  处理单次崩溃；心跳告警由下一次触发自然补充。
- 注册内容：`scripts/ops/register_runtime_watchdog_task.ps1`（新增）：
  每 1 分钟运行 `scripts/ops/watchdog.py --once`（分析/trading 共用；
  `--no-feishu` 由配置决定），`StartWhenAvailable=$true`，
  failure restart（RestartCount=3，RestartInterval=1min）。
- **watchdog 自身死亡的检测**：Task Scheduler `LastTaskResult` +
  每日运维任务校验任务存在（复用 phase13 模式）；诚实记录残余风险：若任务
  被删除且无人发现，将无告警——由独立 daily check 兜底。
- **watchdog 仍只 OBSERVE→DETECT→ALERT**：不得获得任何 execution/recovery
  权限；新增 `admin ledger-reconcile` 不暴露给 watchdog。

---

## 13. Feishu AES Decision（NF-WP08-5）

### 13.1 证据

- 当前部署无真实飞书 E2E 配置证据（未验证 body encryption 是否启用）。
- `feishu_callback.py`：`handle_raw` 对 `{"encrypt": ...}` 体 → `_extract_action`
  = None → `rejected(unsupported_payload)`（**fail-closed，安全**）。
- 签名在解密前按 raw body 校验（官方规范），适配器结构兼容“先验签再解密”。

### 13.2 判定

**`DEFERRED UNTIL REAL FEISHU E2E CONFIGURATION`**

- 若真实配置启用 Encrypt Key 加密体：WP-08 追加子项实现 AES-256-CBC 解密
  （官方 `encrypt` base64 → 解密 → 再走现有 handle），并更新测试。
- URL verification 与加密事件不同处理：URL verification 明文 token 校验
  保持现状；仅事件体需要解密分支。
- 当前 fail-closed 拒绝加密体 → 无安全风险，仅功能缺失。

---

## 14. `_fill_seq` Decision（NF-WP08-6 / R5）

### 14.1 复确认

- 条件：`fill_immutable_v0|oms_lifecycle_v0` ON + venue 无 `trade_id` + 同一
  order 跨进程重启后再成交。
- 后果：`fill_id` PRIMARY KEY；immutable → 新 fill 静默丢弃（对账可发现）；
  非 immutable → 历史 fill 被 REPLACE 覆盖。
- 不影响重复下单（ledger + adapter 幂等独立防线）；影响 fill 数据完整性
  与 reconciliation 的一致性，但**低概率**。

### 14.2 判定

**DEFERRED（独立 CAUTION WP）**。非 WP-08 blocking。未来方向（仅记录）：
`trade_id` 优先（OMS 捕获 `order["trades"][].id`）→ `order_id:trade_id` →
UUID；需要 OMS 执行语义 CAUTION 评审。

---

## 15. WP-08 Work Package Dependency Graph

```text
WP-08A Runtime Installation（NSSM + trading 入口 + 服务状态）
    ↓
WP-08B Startup Recovery + Ledger Recovery（状态机 + Recovery Service + CLI）
    ↓
WP-08C Crash / Restart Drill（§9 各窗口实测）
    ↓
WP-08E Watchdog Supervisor（注册 + 自恢复 + 告警闭环）
    ↓
WP-08D Reboot / Sleep-Wake Drill（依赖 A+B）
    ↓
WP-08F Full E2E Soak（依赖 B + 有效 Binance 测试网凭据）
```

依赖理由：B 必须先于 C（drill 依赖 recovery 已接线）；E 可在 C 后独立；
D 依赖 A+B（重启后要跑 recovery）；F 依赖 B 与**有效测试网凭据**（当前
`-2015` BLOCKED）。

---

## 16. Security Model

```text
Windows Service → serve-trading → RECOVERING gate → READY
  /trade → RiskGuard.pre → Approval(atomic claim) → Ledger claim → OMS → Exchange
  crash 窗口 → UNKNOWN → Recovery Service（venue 证据）→ 唯一 retry 决定
Watchdog → OBSERVE → DETECT → ALERT（无执行权限）
Feishu callback → 签名/token → ApprovalAction → 现有 confirm/reject（无旁路）
```

新增面最小化：Recovery Service 只允许
`resolve_unknown(executed=...)` 与 truth 快照写入（已有 contract），无
OrderCommand/Flatten 权限；watchdog 无任何新权限。

---

## 17. Failure Modes

| 模式 | 行为 | 恢复 |
| --- | --- | --- |
| venue 查询失败（对账） | 保持 UNKNOWN + 告警 | 下次启动/手动重跑 |
| recovery 失败 | BLOCKED（truth=false/opens_blocked=true） | 手动/下次启动 |
| 服务 crash-loop | NSSM 5s 节流；AppExit Restart | 检查日志 |
| 心跳超龄 | watchdog SEV1 告警（dedup） | 人工介入 |
| watchdog 任务删除 | daily check 发现 | 重新注册 |
| SQLite locked | 5s busy 重试；WAL 后基本消除 | 日志可见 |
| Binance -2015 | recovery failed、opens_blocked | 修复凭据（外部） |

---

## 18. Migration Plan

1. 代码：新增 `runtime/serve_trading.py`（或 `cli` 子命令）+ Recovery Service
   + `admin ledger-reconcile` + SQLite PRAGMA（2 处 _connect）。
2. Schema：**无新表**（ledger 对账审计写入 `app_state`）；无需数据迁移。
3. 配置：`config/soak_testnet/sigforge.yaml` 无需变更；NSSM 服务参数更新。
4. 部署：先 analysis serve 回归 → 再 trading 服务灰度。

## 19. Rollback Plan

1. 关闭 trading 服务（`nssm stop/remove`）→ 回退到显式 CLI 模式。
2. `PRAGMA journal_mode=DELETE`（WAL 一键回退，无 schema 变化）。
3. Recovery Service 由 flag/入口开关控制（默认 trading 入口才启用），analysis
   路径完全不受影响。
4. 不删除任何历史表/数据；`approval_events`/`intent_submissions` 保留审计。

---

## 20. Real Windows Drill Plan

每个 drill 记录：precondition → 命令 → 期望状态 → 期望日志 → 期望 DB →
期望 /health → PASS/FAIL。

| # | Drill | 关键期望 |
| --- | --- | --- |
| 1 | install → start → /health → heartbeat | `nssm status` RUNNING；/health=blocked|healthy；heartbeat 文件新鲜 |
| 2 | logout（无登录） | 服务存活 |
| 3 | kill serve → SCM restart | 新 `service_instance_id`；heartbeat 恢复；无重复单 |
| 4 | kill watchdog → supervisor 恢复 | 任务重触发；无 alert flood |
| 5 | 机器 reboot | 服务自动启动 → recovery → health |
| 6 | sleep/wake | 进程恢复/安全重启；heartbeat 重新新鲜 |
| 7 | restart 前 pending approval | pending 保留；restart 后 confirm 恰一次执行 |
| 8 | restart 前 UNKNOWN submission | 启动对账 → venue 证据 → retry 决定恰一次 |
| 9 | recovery 失败注入 | truth_verified=false；opens_blocked=true；/health=blocked；/trade 拒绝 |
| 10 | recovery 成功 | 回到 READY 运营态 |

## 21. E2E Soak Plan（WP-08F）

- 前置：**有效 Binance 测试网凭据**（当前 -2015，BLOCKED）。
- 连续 ≥7 天 trading profile 运行：每日审批（API/CLI/Feishu 三通道）、
  订单/fill/对账、崩溃 drill、告警/恢复通知；验收无重复单、无滞留
  UNKNOWN、日志可审计。

---

## 22. Acceptance Criteria（可验证）

```text
1. Process kill → 服务自动重启 → service_instance_id 变化 → pending approval 保留
   → ledger 保留 → 无重复执行
2. Exchange response lost → UNKNOWN → restart → reconciliation（venue 证据）
   → executed=True → SUBMITTED 禁重试 / executed=False → FAILED 可重试恰一次
3. Startup recovery 失败 → truth_verified=false → opens_blocked=true
   → /health=blocked → /trade rejected
4. Machine reboot → 服务无登录自动启动 → recovery → /health 可观测
5. Watchdog crash → supervisor 恢复 → 无重复告警洪泛 → 无交易执行
6. SQLite：WAL 生效（PRAGMA journal_mode=wal）；并发 API+callback+CLI 回归无
   database is locked 新增失败
7. 全量回归（排除两个已知 baseline flake）无新增失败；Frozen Zone git audit 干净
8. phase13 工作区 + INC-20260807-01 原样保留
```

---

## 23. NOT VERIFIED（实施后仍需真实 drill）

```text
Windows Service install/start/stop/restart/kill/auto-restart   NOT VERIFIED（drill 1/3）
logout 无登录运行                                              NOT VERIFIED（drill 2）
reboot 自动拉起                                               NOT VERIFIED（drill 5）
Sleep(S3)/wake                                                NOT VERIFIED（drill 6）
UNKNOWN 对账真实 venue                                         NOT VERIFIED（drill 8；受 -2015 阻塞）
Feishu 生产 E2E（含 AES 决策）                                 NOT VERIFIED
Binance Testnet 成功路径                                       NOT VERIFIED（-2015）
```

---

## 24. Deferred Items

- `_fill_seq` 持久化/venue trade_id（独立 CAUTION WP）。
- Feishu AES 解密（真实配置确认后）。
- DB 增长清理/归档（audit 影响评估）。
- N3 与 N1 Feishu client 合并。
- phase13 工作区清理。

---

## 25. Frozen Zone Review

本设计**不修改**：Execution Truth contract（仅新增“接线”与已存在的
`save_execution_truth_state` 调用路径）、OMS semantics、RiskGuard、
SafetyStateMachine（只读校验）、Fill/Outcome、PositionSync、Reconciliation、
ApprovalPolicy、Submission Ledger semantics（仅新增 `resolve_unknown` 的
**调用者**，不改变状态机）、Approval atomic semantics、Feishu callback
security semantics。若实施中发现必须触碰 Frozen Zone：停止并报告
finding/evidence/proposed design/migration/rollback，不自行扩大。

---

## 26. Final Implementation Gate

```text
WP-08 DESIGN READY

阻塞条件（外部，非设计缺陷）：
  - WP-08F（E2E Soak）需有效 Binance Testnet 凭据（当前 -2015）
  - 真实 Windows drill 需本机管理员权限安装 NSSM（执行时确认）

推荐首个实施 WP：WP-08A（Runtime Installation；trading 入口 + NSSM）
→ WP-08B（Startup Recovery + Ledger Recovery）
```

**结论：`WP-08 DESIGN READY` — implementation NOT started。**
