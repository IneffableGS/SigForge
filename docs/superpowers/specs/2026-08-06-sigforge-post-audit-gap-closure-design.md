# SigForge Post-Audit Gap-Closure Design（二次审计 · 只设计不实现）

| Field | Value |
|---|---|
| 类型 | Post-Audit Recon → Gap Inventory → Design → Plan（**PENDING USER APPROVAL**） |
| 日期 | 2026-08-06 |
| 审计基线 | `master @ 4c468d4`（docs/audit/2026-08-06-recon-audit-3commas-feishu-runtime.md） |
| 当前 HEAD | `4c468d4`（**与基线一致，无漂移**） |
| 工作区 | 未提交修改 = phase13 隐藏窗口加固（`subproc.py` + 脚本 `CREATE_NO_WINDOW`），业务语义未变；保持不动 |
| 纪律 | 本阶段未修改任何业务代码/配置/服务/任务计划；仅新增本文档 |

---

## 1. Executive Summary

二次审计确认：审计报告的 R1/R2/R5/R6 等 finding 仍然成立（仓库无漂移），并**新发现**若干审计未覆盖的问题，其中两项直接影响交易正确性：

1. **P0-A：意图级重复提交防护缺失（可能重复下单）** — OMS 用确定性 `client_order_id = f"{intent.intent_id}_entry"` 提交，但提交前没有任何「该 intent 是否已提交」检查；`adapter_idempotency_v0`（query-before-submit）在默认 testnet profile（`config/sigforge.yaml`）中**关闭**。同一 intent 被二次提交（并发确认 / 崩溃重试 / 重放）时，理论上可能产生重复订单。
2. **P0-B：并发确认同一 approval_id 不是原子的** — `ApprovalManager.confirm` 只做内存检查 + `INSERT OR REPLACE` 写 SQLite，无 `UPDATE ... WHERE status='pending'` 原子迁移；两个进程同时确认同一 pending 时，**理论上两个进程都可能进入执行**（当前单进程 API 形态下风险低，但 Feishu 回调/多 worker 会放大）。
3. **P1：运行时无服务化常驻** — 当前「自动运行」仅为 Task Scheduler 批处理（FillIngest / Phase13 / Soak Daily），交易主服务未运行、无 NSSM/服务、无开机自启、无进程级 watchdog。
4. **P2：审批/飞书闭环缺口** — pending 跨进程读回缺失、无入站 Feishu 回调、无幂等/重放表；`approval_timeout_sec=90` 对人工确认过短。

**顺序原则**：P0（Correctness）→ P1（Runtime）→ P2（Approval/Feishu）→ P3（Cleanup）→ P4（3Commas 能力）。禁止先做 3Commas 自动化。

---

## 2. Current Reality（复核结论）

### 2.1 与审计报告一致的事实（已验证）

- 分层流水线 L1→L7、TradeIntent → RiskGuard.pre → Approval → RiskGuard.post → OMS → Exchange → Fill → PositionSync/对账，结构不变；
- 所有订单提交只经 `OMS`（`oms.py` 三处 `create_order`）；业务代码无直接 exchange 调用 → **无旁路路径**；
- 审批后 `confirm_and_execute` 重跑 protector + `ensure_confirmable` + RiskGuard pre/post；
- 无 python 进程、8000 未监听、8 个计划任务、无 Windows 服务、Docker 引擎未运行；
- Freqtrade 桥为 SQLite 消息队列，`consume` 原子（`UPDATE ... WHERE status='pending'`），策略侧零 sigforge 依赖；
- OpenBB = 原则参考 + 自有 `OpenBBMacroProvider`（无 SDK 依赖）；Nautilus = ADR 拒绝照搬；3Commas = 行为基准（详见审计报告 §2.1）；
- 关键测试通过：`tests/test_approval.py` + `tests/test_approval_expired.py`（15 passed）、`tests/integration/test_wp_g01b_golden_chain.py` + `tests/test_live_mvp_flags_default_off.py`（4 passed）。

### 2.2 审计报告未覆盖、本次复核新增的事实

| 事实 | 证据 | 影响 |
|---|---|---|
| **两套 execution profile 的 flag 组合完全不同** | `config/sigforge.yaml`（默认）：backend=freqtrade，仅 `fill_immutable_v0: true` + `emergency_gate_v0: true`，其余 `approval_expired_v0 / oms_lifecycle_v0 / kill_switch_v0 / adapter_idempotency_v0 / recovery_v0` 全部注释（默认 false）；`config/soak_testnet/sigforge.yaml`：backend=native，上述 5 个 flag **全部 true** | 默认 testnet 配置比 soak profile 弱；「安全 flag 全开」只在 soak/未来的 small_live 生效 |
| **已批准的 small-capital live 计划以 soak_testnet 为蓝本** | `docs/superpowers/plans/2026-08-05-small-capital-live-experiment-plan.md`：small_live profile = soak_testnet 复制 + backend=native + 安全 flag 保留 | 小资金实盘将走全开配置；默认 profile 是测试/分析用途 |
| **`auto_close_reduce` 默认 true** | `settings.py: ExecutionSettings.auto_close_reduce = True` | `approval_expired_v0` 开启后 CLOSE/FORCE_REDUCE 自动执行（OPEN/ADD/REVERSE 仍强制 HITL）——属于既定策略，但需在设计中显式声明 |
| **`recovery_v0` 默认关** | `settings.py: recovery_v0 = False`；默认 profile 未开启 | PositionSync/FillRecovery/Startup Recovery 只在 soak 生效 |
| **`strategy_port_v0` 默认关** | `settings.py: strategy_port_v0 = False`；`contracts/strategy_port.py` 存在但未启用 | 「StrategyPort 契约」是设计层存在，运行时未接入 |
| **`_fill_seq` 仅进程内存** | `pipeline.py: _fill_seq_by_order` + `_next_fill_seq` | `fill_immutable_v0` 开启时 fill_id=`order_key:seq`，重启后 seq 重置 → 可能与历史 fill_id 冲突（幂等 no-op 可能掩盖真实二次成交，也可能写入同 id 不同 fill） |
| **`/health` 缺心跳/审批滞留指标** | `api/app.py: health()` 返回 truth_verified/safety_state/ops_score，无 heartbeat age、无 pending 数 | 服务级可观察性不足 |
| **serve 只跑 alert watch，不跑交易循环** | `api/app.py` lifespan：watch_loop + fill ingest（freqtrade backend）；无策略循环/机器人 | 与「交易主服务」是两个概念，需在设计中明确边界 |

---

## 3. Audit Baseline Delta

```text
Audit baseline: master @ 4c468d4（2026-08-06 审计报告）
Current:       master @ 4c468d4（HEAD 未移动）
Changed:       仅新增 docs/audit/2026-08-06-recon-audit-3commas-feishu-runtime.md 与本文档；
               工作区未提交 = phase13 隐藏窗口加固（与基线相同，非本次改动）

结论：无漂移。审计报告所有 finding 以当前代码为准，全部有效。
```

---

## 4. New Findings（本次新识别）

### P0 — Safety / Correctness Blocker

| ID | Finding | Evidence | Recommended Action | Frozen Zone Impact |
|---|---|---|---|---|
| **NF-P0-1** | 意图级重复提交防护缺失：同一 `intent_id` 可被二次提交（并发确认 / 崩溃重试 / 重放），`client_order_id` 确定性但无 pre-submit 检查 | `oms.py: client_order_id = f"{intent.intent_id}_entry"`；`binance.py create_entry_order` 仅当 `adapter_idempotency_v0` 开启才 query-before-submit；默认 profile 该 flag 关闭 | 应用层新增「Intent Submission Ledger」：提交前查 intent_id 是否已提交（SQLite 唯一键 + 状态），已提交则返回既有结果（单飞）；**不改 OMS** | SAFE（新增应用层模块 + Repository 表；不动 OMS/Risk/Safety 语义） |
| **NF-P0-2** | 默认 testnet profile（`config/sigforge.yaml`）安全 flag 组合弱于 soak：`adapter_idempotency_v0 / kill_switch_v0 / recovery_v0 / approval_expired_v0 / oms_lifecycle_v0` 全关 | 见 §2.2 第一行 | 决策：明确默认 profile 定位（分析/观察）；小资金实盘必须走 `config/small_live`（全开）；把「默认 profile 禁止 live 模式」做成显式校验 | SAFE（配置 + 校验，不改代码语义） |
| **NF-P0-3** | `confirm` 非原子：内存检查 + `INSERT OR REPLACE`，无 `UPDATE ... WHERE status='pending'` 原子迁移 | `approval.py confirm()` → `store.update_pending` → `repo.save_pending`（INSERT OR REPLACE） | Approval 原子迁移（见 WP-03）；回答「两个进程同时确认是否可能产生两个订单」= **理论可能，需关闭** | CAUTION（`store.py`/`approval.py` 属应用层；`contracts.execution.PendingApproval` 状态机保持） |

### P1 — Runtime / Reliability Blocker

| ID | Finding | Evidence | Recommended Action | Frozen Zone Impact |
|---|---|---|---|---|
| **NF-P1-1** | 交易主服务无常驻：无服务/无开机自启/无进程 watchdog；「运行中」只有批处理任务 | 见审计报告 §2；`Get-Service` 空、8000 未监听 | NSSM Windows 服务 + Task Scheduler 职责分离（WP-02） | SAFE |
| **NF-P1-2** | `_fill_seq` 进程内存态：重启后可能与历史 fill_id 冲突 | `pipeline.py:_fill_seq_by_order` | 评估持久化 seq 或改为「order_id + 时间戳/单调 nonce」；或依赖 `result.trade_id`（exchange 提供时优先） | CAUTION（fill_id 生成属 Fill Truth 边界 → 需设计评审，默认不动） |
| **NF-P1-3** | `/health` 无 heartbeat age / pending 数 / 进程信息 | `api/app.py health()` | 增强只读指标（heartbeat、approval pending、服务启动时间、truth 状态） | SAFE（只读） |

### P2 — Operational Blocker

| ID | Finding | Evidence | Recommended Action | Frozen Zone Impact |
|---|---|---|---|---|
| **NF-P2-1** | 跨进程 `get_pending` 仅内存；SQLite 有持久化但只在构造时读回 | `store.py get_pending()` 只查 dict；`repo.get_pending` 存在但未用 | WP-03：`get_pending` 内存 miss → SQLite 回读 | SAFE |
| **NF-P2-2** | 飞书只有出站；无入站回调/URL verification/签名校验/幂等 | `feishu.py/feishu_app.py` 仅 `_send_message*` | WP-04：Callback Adapter + 幂等表 | SAFE（新增模块） |
| **NF-P2-3** | `approval_timeout_sec=90` 对人工确认过短；`valid_until`（intent_builder 默认 300s）与 store timeout 是两个独立维度 | `config/sigforge_risk.yaml: approval_timeout_sec: 90`；`intent_builder.py: approval_timeout_sec: int = 300` | 统一审批时效模型：显式配置（建议 300–900s）+ 文档 | SAFE（配置） |
| **NF-P2-4** | `confirm_and_ensure_outcome` 先 `ensure_confirmable` 再进入 `confirm_and_execute`（内部又查一次）——重复检查不是 bug，但与原子迁移合并后需保证不产生窗口 | `confirm_outcome.py` | 与 WP-03 一起收敛为「单次原子迁移 + 单次执行」 | CAUTION |

### P3 — Architecture / Maintainability

| ID | Finding | Evidence | Recommended Action | Frozen Zone Impact |
|---|---|---|---|---|
| **NF-P3-1** | 通知抽象三处并存：`notifications/feishu.py`（FeishuNotifier）、`layer5_execution/ops/notifier.py`（Alert/Notifier 协议）、`tools/ops/notify.py`（OpsNotifier：Feishu+webhook+SMTP，独立于 Pipeline/OMS） | 三个文件均存在且各自实现 | 收敛为单一通知入口（本轮仅记录，不重构） | SAFE |
| **NF-P3-2** | `workflow/`（YAML DAG 实验轨）与 `application/` 主路径并存，`workflow.nodes.council` import 应用层 | `workflow/nodes/council.py: from sigforge.application.decision_pipeline import run_council` | 维持 ADR-0009「workflow 不替代 analyze/trade」；本轮不清理 | SAFE（观察项） |
| **NF-P3-3** | 文档/代码偏差：`strategy_port_v0` 默认关但契约存在；`docs/superpowers/plans/...` 称「soak 全开」而默认 profile 未开 | 见 §2.2 | P3 文档对齐（profile 矩阵写入 docs/ops） | SAFE |

### P4 — Capability Enhancement（3Commas-inspired，**本轮不实现**）

| ID | Capability | Status | 落点建议 |
|---|---|---|---|
| NF-P4-1 | Bot/Deal 生命周期（enable/disable/panic） | Missing | P4：TradePolicy/BotRegistry（应用层），映射 KillSwitch 原语 |
| NF-P4-2 | DCA/Grid 订单编排 | Missing | P4：新 IntentType/策略层，经 RiskGate→Approval→OMS（不改 OMS 语义） |
| NF-P4-3 | 多级 TP / Move-to-BE / Trailing SL | Missing | P4：ExitOrchestrator（服务端编排，配合现有 Protector） |
| NF-P4-4 | per-signal secret + timestamp + max_lag 过期校验 | Missing | P2/P4：webhook 鉴权增强（对标 3Commas Signal Bot） |

---

## 5. Existing Findings Status（审计报告 R1–R10）

> 2026-08-07 更新：以下状态基于 WP-01~WP-05 实际提交与测试证据刷新
> （详细证据见 `docs/audit/2026-08-06-recon-audit-3commas-feishu-runtime.md` 附录）。

| ID | 状态 | 说明 |
|---|---|---|
| R1 跨进程确认丢 | **RESOLVED** | WP-03：SQLite 读回 + 原子迁移（`test_wp03_concurrent_process.py`） |
| R2 并发确认原子性 | **RESOLVED** | WP-03：`UPDATE ... WHERE status='pending'` + `approval_events` 唯一键；N 并发确认 ≤1 执行 |
| R3 陈旧/过期确认 | **PARTIAL** | `valid_until`+timeout+quote age 已有；确认卡片报价时间戳未做（P2/P3） |
| R4 消息重放 | **RESOLVED** | WP-03/WP-04：`approval_events` 幂等 + callback event 幂等 |
| R5 `_fill_seq` 内存态 | **PARTIAL** | 设计评审完成：`2026-08-06-fill-id-design-review.md`；实现未做 |
| R6 飞书回调鉴权 | **RESOLVED** | WP-04：`X-Lark-Signature` + verification token + fail-closed |
| R7 `pending_symbols` 只查内存 | **RESOLVED** | WP-03：SQLite 回读参与 pending 集合 |
| R8 服务重启丢失 in-flight 订单 | **PARTIAL** | Startup Recovery 冻结存在但 `recovery_v0` 默认关；服务化后需验证（WP-02/WP-08） |
| R9 睡眠期间错过信号 | **PARTIAL** | 如实承诺唤醒后恢复（服务化后） |
| R10 通知失败静默 | **RESOLVED（silent 部分）** | WP-04/05：失败落日志 + watchdog 告警可见；通知重试为非目标 |

### WP-01~WP-05 Implementation Status（2026-08-07）

| WP | Commit | 状态 |
| --- | --- | --- |
| WP-01 Intent Ledger / Default Profile | `cc830c0` | COMPLETE |
| WP-02 Windows Runtime Baseline | `725bb03` | COMPLETE（真实 SCM drill 属 WP-08） |
| WP-03 Approval Atomicity / Persistence | `ab907a4` | COMPLETE |
| WP-04 Feishu Callback | `8c152b9` | COMPLETE（生产侧 E2E 未验证） |
| WP-05 Watchdog / Alerting | `334dab0` | COMPLETE（外部 supervisor 属 WP-08） |
| WP-06 Maintainability / Docs | （进行中） | 见 `2026-08-07-sigforge-wp06-maintainability-design.md` |
| WP-07 3Commas capability | — | **未实施**（独立 work package，需另行批准） |
| WP-08 集成 + 真实 drill | — | **未完成** |

---

## 6. Frozen Zone（禁止修改 / 需要 CAUTION 的边界）

```text
FORBIDDEN（无充分证据不得改语义）:
  Execution Truth（PositionSync / FillRecovery / Startup Recovery / fail-closed）
  OMS 状态机与执行语义（OrderStatus / execute_intent / execute_command）
  RiskGuard / RiskEngine pre+post
  SafetyStateMachine / KillSwitch / EmergencyFlatten / block_open
  Fill / Outcome 链路（fill_immutable 语义）
  ApprovalPolicy HITL 矩阵（OPEN/ADD/REVERSE 在 testnet/live 强制 HITL）

CAUTION（可在设计评审后最小改动）:
  fill_id 生成（`_fill_seq`）— 属于 Fill Truth 边界
  Approval 状态迁移原子性（store.py / approval.py 应用层，契约不动）

SAFE（新增应用层/编排层/配置，不触碰冻结区）:
  Intent Submission Ledger（新表 + 应用层单飞）
  Feishu Callback Adapter（新模块，只调用现有 confirm/reject）
  NSSM 服务包装（不改 serve 逻辑）
  /health 只读增强
  config profile 校验
```

默认原则：**凡可通过新增 adapter / orchestration / application layer 解决，不得修改 Frozen Zone。**

---

## 7. Gap Inventory（统一表）

| ID | Area | Finding | Evidence | Severity | Status | Proposed Fix | Frozen Zone Impact |
|---|---|---|---|---|---|---|---|
| NF-P0-1 | Execution Safety | 意图级重复提交无防护 | `oms.py` 确定性 client_order_id；默认 profile 无 idempotency | **P0** | New | Intent Submission Ledger 单飞 | SAFE |
| NF-P0-2 | Config | 默认 profile flag 弱 | `config/sigforge.yaml` vs soak | **P0** | New | profile 定位 + live 校验 | SAFE |
| NF-P0-3 | Approval | confirm 非原子 | `save_pending` INSERT OR REPLACE | **P0** | New | 原子迁移 | CAUTION |
| NF-P1-1 | Runtime | 无服务常驻 | 无服务/无自启/无 watchdog | P1 | New | NSSM + watchdog | SAFE |
| NF-P1-2 | Truth | `_fill_seq` 内存态 | `pipeline.py` | P1 | New | 设计评审 | CAUTION |
| NF-P1-3 | Observability | /health 不完整 | `api/app.py` | P1 | New | 只读增强 | SAFE |
| NF-P2-1 | Approval | 跨进程 pending 不可读 | `store.py` | P2 | New | SQLite 回读 | SAFE |
| NF-P2-2 | Feishu | 无入站 | `feishu*.py` | P2 | New | Callback Adapter | SAFE |
| NF-P2-3 | Approval | timeout 90s 过短 | `sigforge_risk.yaml` | P2 | New | 统一时效模型 | SAFE |
| NF-P2-4 | Approval | 双重 ensure_confirmable 窗口 | `confirm_outcome.py` | P2 | New | 收敛原子迁移 | CAUTION |
| NF-P3-1..3 | Architecture | 通知抽象并存 / workflow 并存 / 文档偏差 | 见 §4 | P3 | New | 记录为主 | SAFE |
| NF-P4-1..4 | 3Commas | Bot/DCA/TP/信号鉴权缺失 | 审计报告 §3 | P4 | New | 独立 WP | SAFE |
| R1/R2/R4/R6/R7/R10 | Approval/Feishu | 审计 finding 仍成立 | 见 §5 | P0–P2 | OPEN | 并入 WP-03/04 | SAFE/CAUTION |
| R3/R8/R9 | 过期/恢复/睡眠 | 部分 | 见 §5 | P1/P2 | PARTIAL | WP-02/08 验证 | SAFE |

---

## 8. Security Model

```text
Strategy / Automation
  → TradeIntent
  → RiskGuard.pre
  → ApprovalPolicy（testnet/live OPEN/ADD/REVERSE = HITL 强制）
  → [Feishu 人工确认 → 只产生 ApprovalAction]
  → 原子确认迁移（唯一一次执行）
  → RiskGuard.pre+post 重跑
  → Intent Submission Ledger 单飞（防重复提交）
  → OMS → Exchange
  → Fill（幂等）→ PositionSync / Reconciliation
```

不存在 `Feishu → 直接下单`、`Strategy → Exchange`、`Strategy → 绕过 RiskGuard` 的路径。

---

## 9. Runtime Model

```text
Windows SCM → SigForgeService（NSSM 包装 sig-forge serve）
  → Startup Recovery（复用；truth 不一致 → fail-closed 仅 CLOSE/REDUCE）
  → /health + 心跳文件（heartbeat age）
  → 崩溃 → SCM 重启（throttle 防风暴）
  → 重启 → SCM 自动拉起
  → 睡眠(S3) → 进程暂停（OS 机制）；唤醒后恢复

Task Scheduler（保留，只做批处理）:
  FillIngest（10min）/ Phase13 Accumulate / Soak Daily / Watchdog

独立进程（明确边界）:
  Trading Engine（服务）
  Ops Scheduler（Task Scheduler 批处理）
  Watchdog（心跳检查 + 告警，可独立于引擎）
  Notification Worker（飞书出站/入站，P2 后）
```

---

## 10. Approval Model（目标状态）

```text
create_pending（SQLite 持久化）
  → approval_requested 事件 → 飞书确认卡片（含 approval_id/全字段/过期时间）
  → confirm/reject（回调 / API / CLI 三入口收敛到同一原子迁移）
      - SQLite 原子迁移：UPDATE pending_approvals SET status='confirmed'
        WHERE approval_id=? AND status='pending' AND created_at<=? 
      - 迁移成功 → 唯一执行；失败 → 幂等返回（已终态/已过期/已处理）
  → RiskGuard.pre+post 重跑 → Intent Ledger 单飞 → OMS → Exchange
  → approval_result 事件 → 飞书回执 → audit
```

防重复确认 / 过期确认 / 错误确认 / 重放 / 服务重启：

- 重复确认 → 原子迁移 + 幂等表（approval_id+action+fingerprint）；
- 过期确认 → `valid_until` + `approval_timeout_sec`（统一时效模型）；
- 错误确认 → 服务端从 SQLite 读 intent 全字段比对（symbol/side/qty/price/strategy/valid_until）；
- 重放 → 事件指纹幂等；
- 重启 → SQLite 为 truth，`ExecutionStore` 构造时恢复 + 运行时回读；
- 确认后系统已平仓 / kill switch → RiskGuard 重跑拦截（fail-closed）。

---

## 11. Feishu Model

| 层 | 内容 | 复用 |
|---|---|---|
| 出站 | 事件订阅 → 卡片（确认卡/通知卡/风险卡/回执卡） | `FeishuNotifier` / `FeishuAppClient`（已配 .env） |
| 入站 | `POST /feishu/callback`：URL verification、事件签名/encrypt_key 校验、规范化 ApprovalAction | 新模块 |
| 幂等 | action fingerprint 表（approval_id+action+msg_id+ts） | Repository 模式 |
| 审计 | actor / received_at / approval_id / correlation_id / 结果 | AuditLogger + EventBus |
| 红线 | 回调只产生 ApprovalAction；不持有 OMS/Exchange 权限 | 设计约束 |

---

## 12. 3Commas Capability Boundary

> 3Commas is a behavioral/capability benchmark, not a codebase to copy.

允许借鉴：capability / workflow / automation concept / user interaction / position orchestration concept。
禁止：把 3Commas Deal 状态机复制进 OMS；任何绕过 Risk/Truth/Reconciliation 的执行路径。
发生层：P4 新增 TradePolicy/BotRegistry/ExitOrchestrator（应用层），一律经 TradeIntent → RiskGuard → Approval → OMS。
明确排除：Deal 状态机照搬、3Commas 风控、云托管模型、无 Truth 对账的执行。

---

## 13. Architecture Changes（推荐）

```text
现有（冻结）                      新增（应用层/编排层）
─────────────                    ─────────────────
L1–L4 数据/预测/研究/决策          Intent Submission Ledger（单飞，P0）
RiskGuard / ApprovalPolicy         Approval 原子迁移（P0/P2）
ApprovalManager（扩展）             Feishu Callback Adapter（P2）
OMS / Safety / Truth（不动）        Notification Worker（P2）
                                    NSSM 服务 + 心跳 + watchdog（P1/P5）
                                    BotRegistry / ExitOrchestrator（P4 可选）
```

不改动：OMS、RiskGuard、SafetyStateMachine、Fill/Outcome、PositionSync、Reconciliation、ApprovalPolicy 语义。

---

## 14. Testing Strategy

新增测试必须覆盖（现有 435 个测试文件未覆盖的 failure mode）：

| 测试 | 说明 |
|---|---|
| 并发确认测试 | 两个独立 pipeline 实例（同一 SQLite）同时 confirm 同一 approval_id → 恰一个执行 |
| 意图单飞测试 | 同一 intent_id 二次提交 → 返回既有结果，不产生第二个订单 |
| 崩溃重试测试 | OMS 提交后异常（模拟 exchange 超时/进程 kill）→ 重试不重复下单 |
| 重启恢复测试 | 重启后 pending 可从 SQLite 恢复；confirmed 状态不可再确认 |
| 重放测试 | 同一 approval_action fingerprint 二次投递 → 幂等 |
| 过期确认测试 | 超时后 confirm → fail-closed |
| 旁路审计测试 | 断言不存在 Feishu→OMS / Strategy→Exchange 路径（import/调用图静态检查） |
| E2E | 信号 → 审批 → 飞书卡片 → 确认 → RiskGuard → OMS → fill → 对账 → 回执 |

保留并持续回归：`tests/integration/test_wp_g01b_golden_chain.py`、`tests/test_live_mvp_flags_default_off.py`、`tests/test_approval*.py`、`tests/test_binance_client_order_id_idempotency.py`。

---

## 15. Migration Strategy

1. 所有新能力默认 flag OFF（沿用 Live MVP 惯例），逐 WP 开启；
2. P0 先修正确性（单飞 + 原子确认），不改变现有单进程行为；
3. P1 服务化只包装 `sig-forge serve`，不改 serve 内部逻辑；
4. P2 飞书/审批闭环新增模块，三入口（API/CLI/Feishu）收敛到同一原子路径；
5. P4 3Commas 能力独立 work package，默认 OFF；
6. 小资金实盘继续按已批准计划走 `config/small_live`（全开 flag）。

---

## 16. Rollback Strategy

- 所有改动 flag-gated：回滚 = 关闭 flag / 恢复配置，不删除数据；
- Intent Submission Ledger / 幂等表为新增表，删除即回退（不触碰现有表）；
- NSSM 服务可卸载回退到脚本启动（p0_start.ps1）；
- 代码回滚：`git revert <wp-commit>`；冻结区文件任何修改需双人评审 + 专门回滚预案。

---

## 17. Acceptance Criteria（最终）

1. **Architecture**：无新增 bypass path（静态断言）；
2. **Safety**：不存在 Feishu→OMS / Strategy→Exchange / 绕过 RiskGuard 路径；
3. **Execution Truth**：crash / restart / duplicate event / concurrent confirmation / exchange timeout 均不导致重复下单或错误仓位；
4. **Runtime**：boot→start→recover→serve；crash→restart→recover；restart→recover 全部可验证；
5. **Approval**：create→persist→notify→confirm/reject→atomic transition→re-risk-check→execute→outcome→audit 全链路；
6. **3Commas capability**：新增能力一律经 TradeIntent → RiskGuard → Approval → OMS → Truth；
7. **观察性**：/health + 心跳 + 飞书告警可用；
8. **测试**：上述 failure-mode 测试全绿；golden chain / live MVP 默认关 回归全绿。

---

## 18. Explicit Non-Goals

- 不实现 3Commas 功能（本轮）；
- 不做 OMS / Risk / Safety / Truth 语义修改；
- 不做大规模重构 / dead code 大扫除（仅记录 P3 观察项）；
- 不迁移 Docker（Windows 原生服务优先）；
- 不承诺「睡眠期间进程执行」（OS 机制限制）；
- 不引入多交易所（超出 Personal/Small Prop 目标）；
- 不在用户批准前修改任何业务代码。

---

## 19. Implementation Plan（Work Packages，待批准）

| WP | Scope | 关键文件（可能修改） | 禁止修改 | 测试 | 验收 | Rollback |
|---|---|---|---|---|---|---|
| WP-00 | Baseline/Delta 固化 | docs 仅 | — | 现有回归 | 报告与代码一致 | 无 |
| WP-01 | P0 正确性：Intent Submission Ledger + 默认 profile 定位校验 | 新表（Repository/迁移）、`layer5_execution` 应用层单飞、config 校验 | OMS/Risk/Safety/Truth 语义 | 意图单飞、并发提交、crash 重试、旁路断言 | 同一 intent 二次提交不产生第二个订单 | flag OFF / 删新表 |
| WP-02 | P1 Runtime：NSSM 服务 + /health + 心跳 | `scripts/ops/`、`api/app.py`（只读） | serve 逻辑 | 服务启停/杀进程重启/重启恢复 drill | 开机自启、无登录运行、崩溃自愈 | 卸载服务回退脚本启动 |
| WP-03 | P2 审批：SQLite 原子迁移 + 跨进程回读 + 幂等表 | `store.py`/`approval.py`（应用层）、Repository、confirm_outcome | ApprovalPolicy 语义、OMS | 并发确认、重启恢复、重复/过期/重放 | 恰一次执行；fail-closed | flag OFF |
| WP-04 | P2 飞书：Callback Adapter + 事件化通知 + 幂等 | 新模块 `notifications/feishu_callback.py`、API 路由、catalog 事件 | 无冻结区 | URL verification、签名、伪造拒绝、重放、E2E | 飞书确认/拒绝走现有 confirm/reject 链路 | 新路由/新表可删 |
| WP-05 | P1/P5 可观察性：heartbeat/watchdog/告警 | `scripts/ops/`、`api/app.py` | 冻结区 | 心跳超龄告警、服务故障通知 | 服务死亡 ≤N 分钟告警 | 配置关闭 |
| WP-06 | P3 清理（仅明确收益项）：profile 矩阵文档、通知抽象收敛评估 | docs + 评估 | 不做大规模重构 | 回归 | 文档与代码一致 | 无 |
| WP-07 | P4 3Commas 自动化（**独立批准后执行**） | 新模块（BotRegistry/ExitOrchestrator/新 IntentType） | OMS/Risk/Safety/Truth | 全部经 gate 链路测试 | 无旁路 | flag OFF |
| WP-08 | 全链路集成 + Soak + Recovery Drill | 验证脚本 | 冻结区 | E2E + 7 天 soak + drill | 验收标准 §17 全过 | — |

**执行顺序**：WP-00 → WP-01 → WP-02 → WP-03 → WP-04 → WP-05 → WP-06 →（用户批准后）WP-07 → WP-08。

---

## 20. 待用户确认

1. 是否批准「先 P0 正确性（单飞 + 原子确认），后 Runtime，后飞书，后 3Commas」的顺序？
2. NF-P0-2：默认 `config/sigforge.yaml` 是否应显式声明为「分析/观察 profile、禁止 live」并加校验？
3. NF-P2-3：审批时效是否统一调整为 300–900s（仅配置）？
4. NF-P1-2（`_fill_seq`）是否在 WP-01 一并做设计评审（不改代码，只出方案）？
5. WP-07（3Commas 能力）是否作为独立 work package 另行批准？
