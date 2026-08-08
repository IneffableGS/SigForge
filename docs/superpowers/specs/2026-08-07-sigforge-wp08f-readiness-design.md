# SigForge WP-08F Readiness Audit + Design — Full E2E Soak

> **Status:** DESIGN ONLY — implementation NOT started.
> **Date:** 2026-08-07
> **HEAD:** `95fe1c4`（WP-08D）
> **Verdict:** READY WITH CONDITIONS（代码层）→ **IMPLEMENTATION BLOCKED BY ENVIRONMENT**
> （Binance Testnet `-2015`，2026-08-07 实测复现）。
>
> **Outcome（2026-08-08, Retire Classic Testnet Migration S1–S6）：** classic
> testnet 已正式退役（fail-closed）；WP-08F 的真实环境验证改为 **Binance Demo
> Trading**（F-5 14 天 demo soak 已运行）。本文档保留为历史审计证据。

---

## 1. Executive Verdict

**`WP-08F DESIGN COMPLETE — IMPLEMENTATION BLOCKED BY ENVIRONMENT`**

代码层全部就绪（WP-08A~E + F1），但真实 Binance Testnet 鉴权失败
（`-2015 Invalid API-key, IP, or permissions for action`，AuthenticationError，
2026-08-07 只读探测实测复现）→ **真实 E2E / soak 无法执行**。不得绕过鉴权；
凭据修复后从 §13 指定的子包开始。

---

## 2. Current Repository State

```text
HEAD       = 95fe1c4 (wp08d: add startup heartbeat and reboot drill)
Branch     = master
Full test  = 2681 passed / 1 skipped / 5 deselected（WP-08D 时实测，HEAD 未变）
phase13    = 原样保留（未触碰/未暂存/未提交）
INC-20260807-01 = 保留
working tree = phase13 + incident log + WP-08 design specs（未提交）
Push       = 未执行
```

## 3. WP-08A~08E Verification Matrix

| WP | Commit | 交付 | 测试 | 状态 |
| --- | --- | --- | --- | --- |
| 08A | `9cf734c` | serve-trading 入口 + NSSM 脚本 | ✅ 8 项 | COMPLETE |
| 08B | `f6ff3aa` | Startup Recovery + Ledger reconciliation + BLOCKED 门控 | ✅ 25 项 | COMPLETE |
| 08C | `c0f3479` | 进程级 crash/restart drill（A–D + pending） | ✅ 6 项 | COMPLETE |
| 08E | `b34a65d` | Watchdog Supervisor（Task Scheduler 脚本） | ✅ 7 项 | COMPLETE（真实注册已核验） |
| 08D | `95fe1c4` | F1 启动心跳 + SIMULATED reboot drill + runbook | ✅ 6 项 | COMPLETE（真实 NSSM/reboot/S3 BLOCKED） |

## 4. Binance Credential / Environment Blocker

**2026-08-07 只读真实探测（本审计执行）：**

```text
env.is_configured : True（.env 存在 BINANCE_API_KEY/SECRET）
testnet flag      : True
endpoint          : https://testnet.binancefuture.com/fapi/v1（正确 testnet futures）
result            : AuthenticationError
                    error_code = -2015
                    error_msg  = "Invalid API-key, IP, or permissions for action"
```

**分类**：非 endpoint 错配（端点正确）、非凭据缺失（已配置）、非代码路径问题；
是 **testnet futures 平台鉴权/权限失败**。候选根因（需门户确认，无法仅凭代码判定）：
1. key 来自 mainnet 门户而非 Binance 测试网门户（最可能）；
2. 测试网 key 的 IP 白名单不含本机出口 IP；
3. key 权限未开启 futures 交易。

**结论**：真实 venue 请求（含 `fetch_balance`/position fetch/下单）全部失败 → E2E 链
的真实执行与 soak 无法进行。**不得绕过鉴权、不得 mock 声称 E2E。**

## 5. E2E Runtime Truth Matrix（逐层）

| 层 | 代码 | 测试（SIMULATED） | 真实 venue | 状态 |
| --- | --- | --- | --- | --- |
| startup heartbeat（F1） | ✅ WP-08D | ✅ | ❌（服务未运行） | SIMULATED |
| Ledger reconciliation | ✅ WP-08B | ✅（FileVenue） | ❌ -2015 | SIMULATED |
| ExecutionTruthStartup | ✅ WP-08B | ✅ | ❌（INC 失败路径 REAL） | SIMULATED + REAL(fail path) |
| runtime READY/BLOCKED | ✅ WP-08B | ✅ API | ❌ | SIMULATED |
| /health + watchdog | ✅ WP-05/08E | ✅ | ✅（watchdog 真实注册运行） | **REAL（watchdog 侧）** |
| explicit /trade → RiskGuard → Approval → Ledger → OMS | ✅ WP-01/03/08B | ✅ | ❌ -2015 | SIMULATED |
| Binance Testnet submit/fill | ✅ adapter | ✅ Fake | ❌ -2015 | **BLOCKED** |
| fill ingestion | ✅ freqtrade loop | ✅ | ❌ | NOT VERIFIED |
| Execution Truth / position sync / reconciliation | ✅ startup | ✅ | ❌（-2015 失败路径 REAL） | SIMULATED |
| outcome/event | ✅ PEW-1 | ✅ | ❌ | NOT VERIFIED |

## 6. Crash Window Matrix（WP-08F 覆盖要求 vs 现状）

| 窗口 | WP-08C 覆盖 | 真实 venue 覆盖 | WP-08F 追加 |
| --- | --- | --- | --- |
| A approval persisted → crash | ✅ 进程级 | 待 -2015 | 真实 confirm 后 kill |
| B ledger claimed → submit → response lost | ✅ 进程级（FileVenue） | 待 -2015 | 真实 UNKNOWN 对账 |
| C exchange accepted → local response lost | ✅ 进程级 | 待 -2015 | 真实 venue 有单对账 |
| D fill persisted → outcome interrupted | ✅ 进程级 | 待 -2015 | 真实 fill→outcome |
| E position/reconciliation interruption | ⚠️ 部分（startup 覆盖） | 待 -2015 | 真实 position sync 中断 |
| F restart/recovery 后再执行 | ✅ 进程级 | 待 -2015 | 真实重启后恰一次 |

不变量（全部已在 SIMULATED 层验证，真实层待 -2015）：不重复下单 / UNKNOWN≠NOT_EXECUTED /
UNKNOWN·SUBMITTING 禁盲重试 / venue 明确无单才 retry 且恰一次 / approval 原子 /
ledger 单飞 / fill·event 幂等 / pending 不丢 / recovery 失败→BLOCKED→/trade·confirm 拒绝 /
watchdog 无执行权限。

## 7. Security Invariants

与 WP-08B/C 一致；WP-08F 只增加真实 venue 观测，不新增任何旁路或权限。

## 8. Soak Scope

真实 E2E 链：serve-trading（或显式 CLI）→ /trade → RiskGuard → Approval →
Ledger → OMS → Binance Testnet → fill → Truth → position → reconciliation →
outcome → watchdog/health。覆盖：restart、crash、pending 持久、UNKNOWN 对账、
重复 confirm、重复 intent、recovery 失败、watchdog alert/recovery、无重复执行。

## 9. Soak Duration / Sample Requirements（重新核对）

来源：`2026-07-20-native-shadow-testnet-live-design.md`（Testnet ≥14 天 + ≥50 valid
Native Outcome samples，Hard gate）、`native-soak-14d-ops.md`。

**核对结论**：
- **≥14 天**：仍适用——其目标是证明 Native OMS + Recovery + RiskGuard + Binance
  Testnet 连续稳定运行，与 WP-08F 目的一致。作为**推荐 soak 时长**。
- **≥50 valid Native Outcome samples**：原为 **live-alpha 升档资格门**
  （Phase-2 sample-statistics gate），不是运行时稳定性门。WP-08F 应**跟踪并报告**
  样本数，但**不把 50 作为 WP-08F 完成阻塞**；live 资格门保持独立（P0 gate checklist）。
- **WP-08F 最短时长**：7 天（覆盖 ≥2 次强制 restart、≥3 次 reconciliation 周期、
  ≥1 次 watchdog alert/recovery 循环）。推荐 14 天。

## 10. Real / Simulated / Not Verified Matrix

| 项 | 状态 |
| --- | --- |
| watchdog 注册/每分钟运行/dedup | REAL VERIFIED |
| recovery 失败→BLOCKED（-2015 路径） | REAL VERIFIED（INC-20260807-01） |
| crash 窗口 A–F | SIMULATED（WP-08C） |
| Startup Recovery 状态层 | SIMULATED |
| Binance 真实提交/fill/对账 | **BLOCKED（-2015）** |
| fill ingestion / outcome 真实 | NOT VERIFIED |
| NSSM / reboot / S3 | BLOCKED BY ENVIRONMENT |

## 11. Blocking Conditions

```text
硬阻塞：valid Binance Testnet futures credentials（当前 -2015）
  修复动作（外部）：在 testnet.binancefuture.com 门户创建/确认 key、
  配置 IP 白名单、开启 futures 权限；更新 .env。
其他：NSSM 安装、管理员会话、允许 reboot/S3（若 soak 含服务级 drill）
```

## 12. MUST / SHOULD / DEFERRED / NON-GOAL

- **MUST（凭据修复后）**：真实 /trade→Binance→fill→Truth→reconciliation 闭环；
  UNKNOWN 真实对账；restart/crash 真实 drill；soak ≥7 天（推荐 14）。
- **SHOULD**：50 valid samples 跟踪（不作为完成阻塞）；真实 watchdog alert/recovery 闭环。
- **DEFERRED**：`_fill_seq`、Feishu AES、N3 合并、phase13。
- **NON-GOAL**：修复凭据本身（外部）、绕过鉴权、mock E2E、live trading、
  Strategy Loop、自动 flatten、Frozen Zone 变更、baseline flake 修复。

## 13. Proposed WP-08F Subpackages（凭据修复后）

```text
WP-08F-1  Venue Credential Gate      （只读探测 fetch_balance/position 成功 → 继续；失败 → BLOCKED）
WP-08F-2  Real E2E Order Drill       （显式 /trade → 真实成交 → fill → Truth → reconciliation；每次一条）
WP-08F-3  Real Crash/Restart Drill   （真实 Binance 下 kill/restart：UNKNOWN 对账、无重复单）
WP-08F-4  Watchdog Alert/Recovery    （真实服务 down/up → alert 恰一次 + recovery 恰一次）
WP-08F-5  Soak Run（≥7 天，推荐 14） （连续运行 + 每日 reconciliation + 强制 restart ×2 + 样本跟踪）
```

执行顺序：F-1 → F-2 → F-3 → F-4 → F-5。每子包独立 TDD/验证/commit。

## 14. Acceptance Criteria

```text
AC1  只读探测成功：fetch_balance_usdt 返回（非 -2015）
AC2  显式 /trade（testnet）→ Binance 真实订单 → fill 落库 → truth_verified 更新
AC3  kill 服务 → 重启 → UNKNOWN 对账 → 恰一次 retry 决定；无重复 client_order_id
AC4  restart 后 pending approval 保留；confirm 恰一次执行
AC5  recovery 失败注入 → truth_verified=false / opens_blocked=true / /trade 503
AC6  watchdog：service down → alert 恰一次；up → recovery 恰一次；dedup 存活
AC7  soak ≥7 天（推荐 14）：每日 reconciliation 通过、≥2 次 restart、无重复单
AC8  全量回归无新增失败；Frozen Zone 干净；phase13/incident log 原样
```

## 15. Failure / Stop Conditions

```text
停止条件（立即停止 soak 并上报）：
  - 重复下单 / 重复 fill（P0）
  - Truth 不一致且 reconciliation 无法收敛（P0）
  - /trade 在 BLOCKED 下返回非 503（P0，门控失效）
  - 连续 3 次 UNKNOWN 对账失败且无人工确认
  - watchdog 告警风暴（dedup 失效）
  - 日志/审计缺口导致无法判定上述任一条件
```

## 16. Evidence Collection Plan

```text
1. 每次订单：approval_id / intent_id / client_order_id / exchange_order_id / fill_id
2. /health 快照（phase、truth_verified、heartbeat_age）每小时
3. watchdog_state.json + 任务 LastTaskResult 每日
4. recovery-report-*.json（每次 recovery）
5. 数据库查询：approval_events / intent_submissions / execution_fills 唯一性检查
6. Binance 侧 client_order_id 去重核对（查询历史订单）
```

## 17. Frozen Zone

禁止修改：Execution Truth / OMS / RiskGuard / SafetyStateMachine / Fill /
PositionSync / Reconciliation / ApprovalPolicy / Submission Ledger 原子语义 /
Feishu callback security。WP-08F 只新增观测与真实执行验证，不改语义。

## 18. Baseline Failure Policy

ccxt 网络依赖 + phase13 C1_remaining 数据依赖：保持原样，isolated-rerun 分类；
不得顺带修复。每轮全量回归必须报告这两个项。

## 19. Remaining Gaps

- 真实 venue 全链（-2015）。
- NSSM 服务级 drill / reboot / S3（环境）。
- 真实 fill ingestion / outcome（随真实订单产生）。
- 50 valid samples 与 live 资格门（独立跟踪）。

## 20. Final Gate

```text
WP-08F DESIGN COMPLETE — IMPLEMENTATION BLOCKED BY ENVIRONMENT

Blocker          : Binance Testnet futures credentials -2015（2026-08-07 实测）
已验证到哪一层   : watchdog REAL；recovery 失败路径 REAL（INC）；其余 SIMULATED
缺什么真实证据   : 真实下单/fill/对账/UNKNOWN 恢复/outcome（均依赖有效凭据）
凭据修复后从哪步 : WP-08F-1（只读探测门）→ F-2 → F-3 → F-4 → F-5
下一次 Codex 直接执行：先跑只读探测；成功则按 §13 子包实施；失败则维持 BLOCKED
```

---

**声明：本轮未修改任何业务代码/测试；未尝试绕过鉴权；Implementation NOT STARTED。**
