# SigForge WP-08 Readiness Audit

> **Status:** AUDIT COMPLETE — no code changes performed.
> **Date:** 2026-08-07
> **HEAD:** `9e399bd`（WP-06）
> **Method:** evidence-first（commit diff / code / tests / runtime probes）；所有
> 状态以当前代码与当前环境为准，不采信历史文档结论。

---

## 1. Executive Verdict

**READY WITH CONDITIONS**

WP-01~WP-06 的代码级安全不变量（approval 原子性、intent 单飞、回调鉴权、
watchdog 观察-only、默认 profile fail-closed）在当前 HEAD 均被测试证实。
但真实运行面仍停留在“代码已建、未接线/未验证”：

- `serve` 当前**未运行**（8000 无监听、无心跳文件）；
- NSSM 服务**未安装**（本机无 nssm）；
- `ExecutionTruthStartup` **未接入 serve**；
- Submission Ledger 的 UNKNOWN/SUBMITTING **无生产 reconciliation 路径**
  （`resolve_unknown` 无调用者）；
- WP-05 watchdog **未注册**到 Task Scheduler / NSSM；
- Feishu **AES body 加密**未支持（生产配置依赖）；
- Windows reboot / sleep-wake / crash drill 全部 NOT VERIFIED。

这些恰是 WP-08 的职责范围。**结论：WP-08 可启动，但必须把
WP-08B（Startup Recovery 接线 + Ledger reconciliation）列为 MUST FIX，
并把 WP-08A/08C/08D 真实 drill 作为验收主体。**

---

## 2. Repository State

```text
HEAD       = 9e399bd (wp06: align maintainability docs and config)
Branch     = master
Python     = .venv / Python 3.11
Dirty      = phase13 pre-existing uncommitted changes only（10 M + 3 ??，与 WP-01 前一致）
phase13    = 未触碰（scripts/*、freqtrade_worker.py、cli/sf.py、obscura_client.py、
             kronos_runtime.py、subproc.py、phase13_accumulate_hidden.ps1、plan doc）
```

WP commit 范围（`git show --stat` 实证）：

| WP | Commit | 关键文件 |
| --- | --- | --- |
| WP-01 | `cc830c0` | `submission/ledger.py`（新）、`pipeline.py` +121、`factory.py`、config ×2、测试 ×2 |
| WP-02 | `725bb03` | `runtime_health.py`（新）、`runtime/service.py`（新）、`install/uninstall/service_status.ps1`、/health、测试 ×5 |
| WP-03 | `ab907a4` | `approval.py` +54、`store.py` +110、`repository.py` +134、`confirm_outcome.py`、测试 ×3 |
| WP-04 | `8c152b9` | `feishu_callback.py`（新）、`api/app.py` 路由、`api/auth.py`、`feishu.py` 日志、测试 |
| WP-05 | `334dab0` | `watchdog.py`（新）、`scripts/ops/watchdog.py`（新）、`runtime_health.py` 修复、测试 ×29 |
| WP-06 | `9e399bd` | 配置 `approval_timeout_sec=600`（soak）、README、audit/design 状态、docs/ops ×2、strategy_port docstring |

**本机运行时探测（2026-08-07）：**

```text
port 8000 listen          : NO
python process            : NONE
data/health/heartbeat     : NOT EXISTS
nssm command              : NOT INSTALLED
Scheduled Tasks           : SigForge-NativeSoak-Daily / DailyWatchdog / Drill-3,7,12 /
                            P0-FillIngest / Phase13-Accumulate（均为 soak/批处理；无 serve、无 runtime watchdog）
```

**真实运行事件（2026-08-07 09:30，审计期间观测到）：**

```text
Task Scheduler 的 soak 日任务实际执行了 `admin native-recovery`（testnet/native，
全部安全 flag ON），结果：
  recovery_state = failed
  opens_blocked  = true          ← fail-closed 生效
  truth_verified = false
  根因：Binance 测试网 key 无效（code -2015 Invalid API-key, IP, or permissions）
证据：data/soak_testnet/ops/recovery-report-20260807T013016Z.json
      docs/ops/native-soak-incident-log.md（INC-20260807-01）
```

该事件同时证明：（a）soak 日任务真实在跑（REAL ENV VERIFIED）；
（b）native recovery 在 venue 失败时正确保持 `opens_blocked`（fail-closed）；
（c）**当前 Binance 测试网凭据无效**——WP-08F trading soak 前必须修复 key。
工作区中 `docs/ops/native-soak-incident-log.md` 的修改即由此任务产生（非本人、
非 phase13），按纪律保留未回退。

---

## 3. WP-01~06 Verification Matrix

| WP | Implementation | Tests（当前 HEAD 实测） | Runtime evidence | Remaining gap |
| --- | --- | --- | --- | --- |
| WP-01 | IntentSubmissionLedger：`claim`（INSERT OR IGNORE + FAILED→RESERVED）、UNKNOWN fail-closed、`mark_unknown`/`resolve_unknown`；默认 profile analysis + live BLOCKED | `test_intent_submission_ledger.py`、`test_wp01_intent_single_flight_integration.py`、`test_live_mvp_flags_default_off.py` 全绿 | 仅代码/测试；未在任何真实运行中观测 | `resolve_unknown` 无生产调用者（见 §6） |
| WP-02 | 心跳 schema/写入、/health、NSSM 脚本（WhatIf dry-run 默认）、`runtime/service.py` | `test_wp02_*` 全绿 | **serve 未运行**；NSSM 未安装 | 真实 SCM install/start/restart/reboot 全部 NOT VERIFIED |
| WP-03 | 原子迁移 `UPDATE ... WHERE status='pending'` + `approval_events` 唯一键；跨进程读回；`expires_at` 幂等 migration | `test_wp03_*`（含双进程并发）全绿；92 项核心安全子集实测通过 | SQLite 短事务实测；多进程并发无真实压力 | SQLite 无 busy_timeout/WAL（低风险硬化项） |
| WP-04 | Feishu 签名（sha256(timestamp+nonce+key+raw)）+ token + event 幂等 + 路由 fail-closed | `test_wp04_feishu_callback.py` 19 项全绿 | 仅测试/模拟；无真实飞书 E2E | **AES body 加密未支持**；真实飞书配置未验证 |
| WP-05 | 进程级 watchdog（PID+identity+freshness）、alert 状态机、dedup/cooldown/recovery、Feishu+log | `test_wp05_watchdog.py` 29 项全绿 | 无注册/无 supervisor；watchdog 未运行 | “谁监控 watchdog”未解决；未注册到 Task Scheduler/NSSM |
| WP-06 | soak risk 600、README/audit/设计文档对齐、通知三层文档、compose canonical、strategy_port 定位 | `test_wp06_config_alignment.py` 4 项全绿 | 配置/文档 | 文档类收口完成；无行为遗留 |

**全量测试基线（WP-06 时实测，HEAD 未变）：** 2629 passed / 1 skipped /
5 deselected。两个 baseline issue（ccxt 网络 flake：isolated PASS；
phase13 `C1_remaining` 数据依赖 FAIL）与 WP 无关，未修改。

---

## 4. Finding Closure Matrix

### 4.1 Original Audit Findings（R1–R10）

| Finding | 原状态 | 当前状态 | 代码证据 | 测试证据 | 是否 WP-08 | 是否新 WP |
| --- | --- | --- | --- | --- | --- | --- |
| R1 跨进程确认丢 | OPEN | **RESOLVED** | `store.get_pending` SQLite 回读；`repo.get_pending` | `test_wp03_concurrent_process.py` | — | — |
| R2 并发确认原子性 | OPEN | **RESOLVED** | `repo.claim_pending(... WHERE status='pending')` | `test_wp03_concurrent_process.py`（N 并发 → 1 winner） | — | — |
| R3 过期/陈旧确认 | PARTIAL | **PARTIAL** | `valid_until` + `expires_at` + quote age | `test_approval_expired.py`、`test_execution_quote_stale_gate.py` | SHOULD（卡片报价时间戳） | 否 |
| R4 消息重放 | OPEN | **RESOLVED** | `approval_events(event_id UNIQUE)` + Feishu event_key | `test_wp04_feishu_callback.py::test_replay_event_processed_once` | — | — |
| R5 `_fill_seq` 内存态 | OPEN | **PARTIAL / DEFERRED** | `pipeline._fill_seq_by_order` 仍为进程内存；`record_fill(immutable)` 幂等 no-op | `fill-id-design-review.md` 结论仍成立（非 P0） | DEFERRED（CAUTION） | 可拆独立 WP |
| R6 飞书回调鉴权 | OPEN | **RESOLVED（签名/token）/ OPEN（AES body 加密）** | `verify_lark_signature`；无 AES 解密路径 | 签名/伪造/重放测试全绿 | SHOULD（AES，取决于生产配置） | 否 |
| R7 `pending_symbols` 内存态 | OPEN | **RESOLVED** | `store.pending_symbols()` 合并 SQLite 回读 | `test_wp03_*` | — | — |
| R8 服务重启丢 in-flight 订单 | PARTIAL | **NOT VERIFIED** | Startup Recovery 冻结存在但未接入 serve | 无服务级 drill | **MUST（WP-08B/08C）** | 否 |
| R9 睡眠错过信号 | PARTIAL | **NOT VERIFIED** | — | 无 S3 真实 drill | **MUST（WP-08D）** | 否 |
| R10 通知失败静默 | OPEN | **RESOLVED（可见性）** | `FeishuNotifier` 失败日志；watchdog `emit` 落日志 | `test_wp04::test_notification_failure_is_logged`、`test_wp05::test_notification_failure_still_logged` | — | 重试为非目标 |

### 4.2 New Findings（NF-P0~P3）

| Finding | 当前状态 | 代码证据 | 测试证据 | 是否 WP-08 |
| --- | --- | --- | --- | --- |
| NF-P0-1 Intent 重复提交 | **RESOLVED** | `IntentSubmissionLedger.claim`（单飞） | `test_wp01_*`、`test_intent_submission_ledger.py` | — |
| NF-P0-2 默认 profile 安全 | **RESOLVED** | `profile_role=analysis`；`build_live_app()` 拒绝 | `test_live_mvp_flags_default_off.py`、`test_analysis_profile_blocks_live` | — |
| NF-P0-3 Approval 原子性 | **RESOLVED** | 条件 UPDATE + `approval_events`；与 Ledger 双层防线 | `test_wp03_*` | — |
| NF-P1-1 无服务常驻 | **PARTIAL / NOT VERIFIED** | NSSM 脚本存在（dry-run）；服务未安装 | `test_wp02_service_scripts.py`（脚本静态） | **MUST（WP-08A）** |
| NF-P1-2 `_fill_seq` | **PARTIAL / DEFERRED** | 见 R5 | 设计评审结论不变 | DEFERRED |
| NF-P1-3 /health | **RESOLVED** | /health 全字段 | `test_wp02_health_api.py` | — |
| NF-P2-1 跨进程 pending 读 | **RESOLVED** | SQLite 读回 | `test_wp03_*` | — |
| NF-P2-2 飞书入站 | **RESOLVED（基础）/ OPEN（AES/真实 E2E）** | callback adapter | `test_wp04_*` | SHOULD |
| NF-P2-3 timeout 一致 | **RESOLVED** | 600（默认 + soak，WP-06 测试锁定） | `test_wp06_config_alignment.py` | — |
| NF-P2-4 双重 ensure 窗口 | **RESOLVED** | `confirm` 原子迁移收敛 | `test_wp03_pipeline_confirm.py` | — |
| NF-P3-1 通知抽象并存 | **PARTIAL** | 三层文档化（WP-06）；N3 重复保留 | — | DEFERRED |
| NF-P3-2 workflow 并存 | **PARTIAL** | 历史计划标 superseded；phase13 未清 | — | DEFERRED |
| NF-P3-3 文档偏差 | **PARTIAL→RESOLVED（docs）** | WP-06 对齐 README/audit/design | — | — |

### 4.3 本轮审计新增 Findings

| ID | 严重度 | Finding | 证据 | WP-08 归属 |
| --- | --- | --- | --- | --- |
| NF-WP08-1 | P1 | **Submission Ledger UNKNOWN/SUBMITTING 无生产 reconciliation**：`resolve_unknown` 定义但无调用者；crash 于 claim→response 之间使 intent 永久滞留（fail-closed 但无法自动恢复） | `ledger.py::resolve_unknown` 无外部引用；`admin_native_recovery.py` 不触碰 ledger | **MUST（WP-08B）** |
| NF-WP08-2 | P1 | **Startup Recovery 未接入 serve**：`ExecutionTruthStartup` 仅 CLI 调用；trading profile 服务启动后 `/health` blocked，需人工 `admin native-recovery` | `cli/admin_native_recovery.py` 唯一调用点；serve lifespan 无 recovery | **MUST（WP-08B）** |
| NF-WP08-3 | P2 | **SQLite 无 busy_timeout/WAL**：多进程（API+callback+CLI+watchdog）短事务竞争存在 `database is locked` 风险 | `repository._connect` / `ledger._connect` 无 PRAGMA | SHOULD（低风险硬化） |
| NF-WP08-4 | P2 | **Watchdog 无 supervisor/注册**：“谁监控 watchdog”未解决；`scripts/ops/watchdog.py` 未注册 | Task Scheduler 仅有 soak 批处理任务；无 NSSM | **MUST（WP-08E）** |
| NF-WP08-5 | P2 | **Feishu AES body 加密未支持**：`{"encrypt": ...}` 会命中 unsupported_payload | `feishu_callback.py` 无解密路径 | SHOULD（生产配置依赖） |
| NF-WP08-6 | P3 | `_fill_seq` 低概率 collision 窗口（immutable 时新 fill 被静默丢弃；非 immutable 时历史 fill 被 REPLACE 覆盖） | `record_fill` 双分支 | DEFERRED（独立 WP） |

---

## 5. Runtime Truth Matrix

等级：`CODE`（代码存在）/ `UNIT`（单测）/ `SIMULATED`（subprocess/mock 模拟）/
`REAL`（真实 Windows 环境验证）/ `NOT VERIFIED`。

| Capability | Code | Unit Test | Simulation | Real Windows | Status |
| --- | --- | --- | --- | --- | --- |
| service install（NSSM） | ✅ `install_service.ps1` | ✅ 脚本静态测试 | ✅ `-WhatIf` dry-run | ❌ nssm 未安装 | **NOT VERIFIED** |
| service start | ✅ `runtime/service.py` | ✅ command 测试 | ✅ TestClient lifespan | ❌ | **NOT VERIFIED** |
| service stop | ✅ | ✅ | ✅ | ❌ | **NOT VERIFIED** |
| service restart | ✅ | ✅ | ✅ | ❌ | **NOT VERIFIED** |
| process kill → auto restart | ❌（无 supervisor） | ❌ | ❌ | ❌ | **NOT VERIFIED** |
| crash recovery | ❌（无接线） | ❌ | ✅ 仅提交级测试 | ❌ | **NOT VERIFIED** |
| reboot recovery | ❌ | ❌ | ❌ | ❌ | **NOT VERIFIED** |
| login-independent startup | ✅ 脚本参数 | ✅ 静态 | ❌ | ❌ | **NOT VERIFIED** |
| sleep/wake（S3） | ❌ | ❌ | ❌ | ❌ | **NOT VERIFIED** |
| watchdog 运行 | ✅ `scripts/ops/watchdog.py` | ✅ 29 项 | ✅ subprocess CLI | ❌ 未注册未运行 | **NOT VERIFIED** |
| watchdog 重启/自身恢复 | ❌ 无 supervisor | ❌ | ❌ | ❌ | **NOT VERIFIED** |
| startup recovery（Truth） | ✅ `ExecutionTruthStartup` | ✅ `test_execution_truth_startup.py` | ✅ CLI 层 | ❌ 未接入 serve | **NOT VERIFIED** |
| pending recovery | ✅ SQLite 持久化 | ✅ WP-03 | ✅ 双进程 | ❌ | **NOT VERIFIED** |
| position recovery | ✅ `position_sync` | ✅ 单测 | ✅ | ❌ | **NOT VERIFIED** |
| serve API runtime | ✅ | ✅ | ✅ TestClient | ❌ 当前未运行 | **NOT RUNNING**（实测） |
| soak 日任务（daily/native-recovery） | ✅ | ✅ | ✅ | ✅ 2026-08-07 09:30 实际运行并落盘 incident | **REAL VERIFIED（失败路径 fail-closed）** |
| native recovery（venue 失败时） | ✅ | ✅ | ✅ | ✅ opens_blocked=true / truth_verified=false 实测 | **REAL VERIFIED（fail-closed）** |

---

## 6. Crash Window Matrix

执行边界逐段：`crash → persisted state → restart → reconciliation → retry decision`。

| 边界 | Crash 后持久状态 | Restart 后行为 | 是否重复下单 | 自动恢复 | 结论 |
| --- | --- | --- | --- | --- | --- |
| approval claimed | `pending_approvals`（SQLite） | 重新加载 pending；再次 confirm 幂等 no-op 或成功一次 | 否（原子迁移 + approval_events） | ✅ | SAFE |
| approval claimed → ledger claimed（RESERVED/SUBMITTING） | `intent_submissions` 行 | `claim` 拒绝（SUBMITTING ∉ allow）→ `[SINGLE_FLIGHT]` | 否 | ❌ 滞留直至 reconciliation | **FAIL-CLOSED BUT STRANDED（NF-WP08-1）** |
| exchange submit → response lost | ledger=SUBMITTING + 异常 → `mark_unknown` | `claim` 拒绝（UNKNOWN）→ 无盲重试 | 否 | ❌ 需 `resolve_unknown`（无调用者） | **FAIL-CLOSED BUT STRANDED（NF-WP08-1）** |
| exchange 已接受但未成交 | ledger=UNKNOWN；soak 另有 adapter query-before-submit | 手动核对 venue 后 resolve | 否（ledger+adapter 双层） | ❌ | 安全但需人工 |
| fill 写入（immutable） | `execution_fills` PRIMARY KEY | 重复 fill_id → no-op | 否 | ✅ 幂等 | SAFE |
| outcome 发布 | `approval_events` / outcome 事件 | 幂等 | 否 | ✅ | SAFE |
| 位置同步/对账 | `positions` / truth state | `admin native-recovery` 可重建 | 否 | ❌ 未自动 | 安全但需人工 |

**两道防线的真实性**：Approval 原子迁移（WP-03）与 Intent Ledger（WP-01）是
**独立**机制——前者防“同一 approval 多通道重复确认”，后者防“同一 intent
重复提交”，且 Ledger 从 UNKNOWN 不开放 claim。未发现两道防线之间存在旁路；
唯一弱点是 UNKNOWN/SUBMITTING 的自动收敛缺失（fail-closed 方向，不构成
重复下单风险）。

---

## 7. Security Review

| 项 | 判定 | 证据 |
| --- | --- | --- |
| duplicate submission | PASS | ledger `claim` 单飞；`[SINGLE_FLIGHT]` 测试 |
| replay（approval/callback） | PASS | `approval_events` 唯一键 + Feishu event_key 幂等 |
| callback spoofing | PASS | fail-closed：未配置/无签名一律 rejected |
| signature | PASS（非加密体） | `hmac.compare_digest` + raw body 校验 |
| event idempotency | PASS | `feishu:{event_id}` / `approval_id:action` 落 `approval_events` |
| PID reuse | PASS | psutil create_time vs heartbeat started_at（±30s） |
| stale heartbeat | PASS | age + instance_id + process identity 三重校验 |
| profile gate | PASS | `analysis` live BLOCKED；soak 全 flag ON |
| execution bypass | PASS | 无 Feishu→OMS/Exchange 路径；serve 无 trading loop；watchdog 无执行面 |
| **Feishu AES 加密体** | **OPEN** | 无解密路径（生产配置依赖） |
| **watchdog 自身存活** | **OPEN** | 无 supervisor（NF-WP08-4） |

---

## 8. WP-08 Scope

### MUST FIX

1. **WP-08A Runtime Installation**：NSSM 安装/启动/停止/重启/kill/崩溃自动拉起/
   开机自启/无登录运行/服务状态/日志。
2. **WP-08B Startup Recovery Wiring**：
   - `ExecutionTruthStartup` 接入 serve 启动序列（仅 trading profile；analysis
     跳过），顺序：`load config → validate profile → startup recovery →
     truth check → safety check → heartbeat → READY`；recovery 失败 → 服务
     `blocked` 而非 healthy（fail-closed），/trade 拒绝直至恢复；
   - **Submission Ledger reconciliation**：启动/ops 命令对 UNKNOWN/SUBMITTING
     按 `client_order_id` 查询 venue → `resolve_unknown(executed=?)` →
     SUBMITTED（禁重试）/ FAILED（可重试）。
3. **WP-08C Crash/Restart Drill**：覆盖 §6 全部边界的杀进程→重启→恢复→无重复单
   实测（approval/ledger/exchange/fill 每个边界）。
4. **WP-08D Reboot / Sleep-Wake Drill**：真实重启后服务自动拉起；S3 唤醒后
   恢复+心跳 freshness 重校验。
5. **WP-08E Watchdog Runtime Integration**：注册 watchdog 到 Task Scheduler
   （或 NSSM）；心跳/告警实测；明确“watchdog 自身死亡”由 Task Scheduler
   下次触发兜底或独立 supervisor（设计选择）。
6. **WP-08F End-to-End Soak**：trading profile 连续运行 + 告警 + 恢复通知 +
   审批（API/CLI/Feishu 三通道）无重复单。

### SHOULD FIX

- SQLite `busy_timeout`（建议 5s）+ WAL（多进程读写；低风险、可回退）。
- Feishu AES body 解密（若生产采用 Encrypt Key 加密体；需要与真实飞书配置
  确认后实施）。
- R3 确认卡片报价时间戳。

### DEFERRED

- `_fill_seq` 持久化/改用 venue trade_id（NF-P1-2/R5，独立 CAUTION WP）。
- `execution_fills`/`approval_events` 增长清理（audit 影响需评估）。
- N3 与 N1 Feishu client 合并（通知 consolidation）。
- phase13 工作区清理。

### NON-GOAL

- ❌ 把 Strategy Loop / 自动 TradeIntent / 自动下单接入 serve。
- ❌ WP-07（3Commas Bot/DCA/Grid/TP-BE-TSL）。
- ❌ 自动 flatten / 自动恢复仓位（KILL/FLATTEN 类动作需单独批准）。
- ❌ 通知系统重构 / StrategyPort 重构 / 删除“dead code”。
- ❌ 任何 Frozen Zone 语义变更（除非审计证明 P0，需先停）。

---

## 9. Proposed WP-08 Work Packages

仓库证据支持拆分（范围过大且依赖真实环境演练）：

```text
WP-08A Runtime Installation       （NSSM install/start/stop/restart/kill/auto-restart/开机自启/无登录）
WP-08B Startup Recovery Wiring    （TruthStartup 接入 serve + Ledger UNKNOWN/SUBMITTING reconciliation + fail-closed 门）
WP-08C Crash/Restart Drill        （§6 每个边界：杀进程→重启→恢复→无重复单；approval/ledger/exchange/fill）
WP-08D Reboot / Sleep-Wake Drill  （真实重启自动拉起；S3 唤醒恢复 + 心跳重校验）
WP-08E Watchdog Runtime           （注册 watchdog；supervisor/兜底策略；alert 闭环实测）
WP-08F End-to-End Soak            （trading profile 长跑 + 三通道审批 + 告警/恢复 + 无重复单）
```

执行顺序建议：A → B（含 ledger reconciliation）→ C → E → D → F；B 必须在 C 之前
（drill 依赖 recovery 已接线）。每 WP 独立 TDD + 独立 commit；真实环境 drill
全部手工记录，禁止以单元测试代替。

---

## 10. Acceptance Criteria（可验证）

每个条目给出可执行验证：

```text
1. nssm status SigForgeService = SERVICE_RUNNING；Get-Service 可查
2. 无用户登录重启 → 服务自动启动；服务账户下 `python -m sigforge.cli serve` 存活
3. kill 服务进程 → ≤60s 内 SCM 自动拉起；heartbeat instance_id 变化；/health 最终 healthy
4. 服务停止/启动期间：pending approval 不丢（SQLite 回读）；无重复 exchange 订单
5. trading profile 启动：先 recovery → truth_verified=true → READY；recovery 失败 → /health=blocked 且 /trade 拒绝
6. ledger UNKNOWN/SUBMITTING：启动 reconciliation 按 client_order_id 查询 venue →
   executed=True → SUBMITTED（禁重试）/ executed=False → FAILED（可重试）
7. crash 注入于 §6 每个边界（approval→ledger→exchange→fill）：restart 后无重复单；
   UNKNOWN 正确形成；reconciliation 给出唯一 retry 决定
8. 真实重启 → 服务自动拉起；S3 睡眠唤醒 → 进程恢复 + heartbeat 重新新鲜
9. watchdog 已注册；心跳超龄/进程死亡 → Feishu 告警一次（dedup）；恢复 → 一条 recovery 通知
10. 全量回归（排除已知两个 baseline flake）无新增失败；Frozen Zone git audit 干净
11. phase13 工作区保持原样
```

---

## 11. NOT VERIFIED（真实证据缺失，不得视为已验证）

```text
Windows Service install/start/stop/restart/kill/auto-restart   NOT VERIFIED
Windows reboot recovery                                        NOT VERIFIED
Sleep(S3)/wake                                                 NOT VERIFIED
login-independent startup                                      NOT VERIFIED
serve 真实长跑（当前未运行）                                    NOT VERIFIED
Startup Recovery 接入 serve                                    NOT VERIFIED
Submission Ledger reconciliation 接线                           NOT VERIFIED（resolve_unknown 无调用者）
WP-05 watchdog 注册/运行                                       NOT VERIFIED
watchdog 自身 supervisor                                       NOT VERIFIED
Feishu 真实生产 E2E（webhook/卡片回调/AES 加密体）              NOT VERIFIED
Live trading                                                   NOT VERIFIED
```

---

## 12. Final Gate

**WP-08 READY WITH CONDITIONS**

阻塞/条件项（均为 WP-08 自身 MUST FIX，不阻止 WP-08 启动）：

1. WP-08B 必须实现 Startup Recovery 接线 + Ledger UNKNOWN/SUBMITTING
   reconciliation（NF-WP08-1/2，fail-closed 但滞留）。
2. WP-08A 真实 NSSM install/start/kill/restart/reboot drill 是验收主体。
3. WP-08E 必须回答“谁监控 watchdog”。
4. **Binance 测试网凭据当前无效（-2015）**：WP-08F trading soak 前必须修复
   API key/IP 白名单（2026-08-07 实测 recovery 失败并保持 opens_blocked）。
5. 两个 baseline test flake 保持原样（ccxt 网络依赖；phase13 数据依赖），
   不得在 WP-08 中“顺带修复”。
6. 若生产决定启用 Feishu 加密体，WP-08 需追加 AES 解密（SHOULD）。

非阻塞（DEFERRED）：`_fill_seq` 持久化、DB 增长清理、N3 合并、phase13。

**结论：可以进入 WP-08，但必须按 §9 拆分并先完成 WP-08A/B。**
