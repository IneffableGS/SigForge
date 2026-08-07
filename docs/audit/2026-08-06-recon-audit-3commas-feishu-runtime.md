# SigForge Recon Audit — 3Commas Benchmark · Feishu Approval Channel · Long-Running Runtime

| Field | Value |
|---|---|
| 类型 | 工程审计 + 架构演进设计（**只审计，不实现**） |
| 日期 | 2026-08-06 |
| 依据 | 当前 `master`（`4c468d4`）+ 工作区未提交 phase13 隐藏窗口加固；代码为唯一事实来源 |
| 状态 | **PENDING USER CONFIRMATION**（确认后按路线图分 Phase 实施） |
| 约束 | 不破坏 Frozen Zone（Execution Truth / OMS / RiskGate / Safety State Machine / Fill·Outcome 链路）；不替换现有 Native OMS / Risk / Safety / Truth / Reconciliation；先复用现有能力 |

---

## 1. Current System Reality

### 1.1 项目身份

| 维度 | 事实 |
|---|---|
| 名称 | SigForge — Crypto Alpha OS（L1→L7 分层 + 门控 TradeIntent 流水线） |
| 版本 | `0.6.0`（`pyproject.toml` / `src/sigforge/__init__.py`） |
| 语言 | Python >= 3.11；`.venv`（3.11）与 `.venv312`（3.12 实验）并存 |
| 依赖 | CCXT · Freqtrade 适配 · FastAPI · SQLite（`data/sigforge.db`）· APScheduler（可选，ops-only） |
| CLI | `sig-forge`（`sigforge.cli:main`）与 `sf`（`sigforge.cli.sf:main`） |
| 分支 | `master`（`4c468d4 docs(spec): small-capital live experiment design (approved)`） |
| 未提交 | 8 个文件修改 + 2 个新增，全部属于 phase13「隐藏窗口加固」（`subproc.py` + 脚本/启动器 `CREATE_NO_WINDOW`），业务语义未变 |

### 1.2 目录与部署工件（已扫描，非 README 推断）

| 路径 | 角色 |
|---|---|
| `src/sigforge/{layer0..layer7,application,api,cli,contracts,core,persistence,notifications,workflow,audit}` | 主源码 |
| `scripts/ops/` | 运维：`register_windows_tasks.ps1`、`run_scheduler.py`、`daily_check.py`、`restart_drill.py`、`_sigforge_launch.vbs` |
| `scripts/phase13_*` | OOS 数据累积/健康检查（计划任务驱动） |
| `deploy/` | 部署工件（systemd 参考等） |
| `docker-compose.y*ml` + `Dockerfile` | 容器化 `sig-forge serve --port 8000`，数据卷 `./data`、`./config`；**当前引擎未运行** |
| `freqtrade/` | 外部执行器适配（SignalBridge + 用户策略） |
| `docs/architecture/` · `docs/hardening/` · `docs/audit/` | 架构规格、冻结评审、审计 |
| `data/` | `sigforge.db`、bridge JSON、phase13 状态、审计日志 |

### 1.3 架构逆向：Current Architecture Reality Map（以代码为准）

```text
L1 Market Data（Binance / Glassnode / Santiment / Coinglass；snapshot_guard）
  ↓
L2 Forecast（heuristic / Kronos 等；forecast_store；data_gate）
  ↓
L3 Research（hybrid cognition 插件；research_engine）
  ↓
L4 Decision（multi-agent council → TradeIntent；DecisionOrchestrator）
  ↓
L5 Execution（TradeService → ExecutionPipeline.propose）
    ├─ Protector（protective stops / 持仓保护）
    ├─ RiskGuard.pre（RiskEngine pre_check：kill_switch / truth / ops_block / thin_capital / 风控限额）
    ├─ 需审批 → ApprovalManager.create_pending（PendingApproval）
    ├─ confirm_and_execute() → ensure_confirmable（过期/重复/终态校验）→ RiskGuard.pre+post 重跑
    ├─ OMS.execute_intent → OrderCommand → Exchange（paper / native Binance / freqtrade bridge）
    ├─ _after_execution → record_fill（fill_immutable_v0 幂等）→ PositionSync / FillRecovery（recovery_v0）
    └─ bridge/ledger（SignalBridge → freqtrade；DecisionLedger / EvaluationLedger）
  ↓
L6 Memory（memory_store）· L7 Evolution（alpha gates / leaderboard / signal outcome）
```

### 1.4 已实现 / 部分实现 / 缺口（真实代码证据）

| 能力 | 状态 | 代码证据 |
|---|---|---|
| TradeIntent 契约 | ✅ 已实现 | `contracts/intent.py`（intent_id / correlation_id / symbol / side / qty / price / valid_until / thesis） |
| HITL 审批 | ✅ 已实现 | `layer5_execution/approval.py` + `approval_policy.py`（testnet/live 的 OPEN/ADD/REVERSE 强制 HITL；CLOSE/REDUCE 可 `auto_close_reduce` 自动） |
| 审批过期/终态 | ✅ 已实现 | `ApprovalManager.ensure_confirmable`（valid_until + approval_timeout_sec=90s；expired 终态） |
| Risk Gate | ✅ 已实现 | `RiskGuard.pre/post`；确认后重跑 pre+post（审批不绕过风控） |
| Safety 状态机 | ✅ 已实现 | `SafetyStateMachine`（NORMAL→HALTED→RECOVERY…）+ KillSwitch + EmergencyFlatten（单飞、reduce-only） |
| OMS / Order 生命周期 | ✅ 已实现 | `oms.py` + `contracts/order_lifecycle.py`（OrderStatus 状态机，`can_transition`） |
| Fill 幂等 | ✅ 已实现（flag） | `fill_immutable_v0` + `_fill_seq`（**进程内存态**，见 §7） |
| Execution Truth / Reconciliation | ✅ 已实现（冻结） | PositionSync / FillRecovery / Startup Recovery；冻结报告 `docs/hardening/Execution_Truth_Freeze_Review_Report.md` |
| 事件总线 | ✅ 已实现 | `core/event_bus/inprocess.py` + `events/catalog.py`（APPROVAL_APPROVED / DENIED 等） |
| 飞书出站通知 | ✅ 已实现 | `notifications/feishu.py`（FeishuNotifier）+ `feishu_app.py`（FeishuAppClient，.env 已配凭据） |
| Ops 告警 | ✅ 已实现 | `layer5_execution/ops/notifier.py`（Alert/severity + FileNotifier） |
| API 确认入口 | ✅ 已实现 | `POST /trade/confirm|reject|pending`（API-Key Bearer/X-API-Key 中间件） |
| CLI 确认入口 | ✅ 已实现 | `sig-forge trade --confirm` / `trade-confirm <approval_id>` |
| **飞书入站回调（事件/卡片按钮 → 确认）** | ❌ 未实现 | 飞书侧只有出站 `_send_message`；无 URL verification / 卡片回调 / 事件订阅处理 |
| **跨进程审批一致** | ⚠️ 部分 | `ExecutionStore.get_pending` 只查内存 dict；SQLite 有持久化（`repo.save_pending`），但读回只在构造时 |
| **审批生命周期事件** | ⚠️ 部分 | `approval_approved/denied` 仅 `policy_spine_v1` 路径发事件；无 `approval_requested` 事件；pending 创建不触发通知 |
| **仓位级 TP/SL/Trailing 服务端编排** | ⚠️ 部分 | Protector（`protector_stops_v0`）+ exchange-side SL/TP 单；无 3Commas 式多级 TP / Move-to-BE / 网格 DCA 编排 |
| **Webhook/Signal Bot 鉴权模型** | ⚠️ 部分 | API-Key 存在；无 3Commas 式 per-bot secret + timestamp + max_lag 过期信号校验 |
| **长运行守护** | ❌ 未实现 | 无 Windows 服务 / NSSM / 开机自启 / supervisor（详见 §2） |

---

## 2. Current Runtime Reality

```text
CURRENT RUNTIME STATUS

System:
  OS:       Windows（计划任务 Principal=LBW_R, LogonType=Interactive, RunLevel=Limited）
  Python:   3.11（.venv；另有 .venv312）
  Git:      master @ 4c468d4（ahead 1；8 文件未提交 = phase13 隐藏窗口加固）

Running: NO
  - 无 python/pythonw 进程（交易/服务进程）
  - 8000 端口无监听（Test-NetConnection 127.0.0.1:8000 = False）
  - 机器上的 node 进程为 Codex 桌面应用自身，非 SigForge

Detected services:
  - Windows 服务中无 SigForge 服务（Get-Service 过滤为空）
  - NSSM 未注册（无服务）

Detected workers:
  - 无常驻 worker / daemon / supervisor
  - Docker Desktop 已安装但引擎未运行（docker-compose 未启动）

Detected schedulers（Windows Task Scheduler，8 个 SigForge 任务）:
  - SigForge-P0-FillIngest: Ready，每 10 分钟（Duration 365d），wscript _sigforge_launch.vbs，今日多次成功
  - SigForge-Phase13-Accumulate: Ready，6 次/天（00:15/04:15/08:15/12:15/16:15/20:15），今日多次 exit 0
  - SigForge-NativeSoak-Daily 09:30 · DailyWatchdog 10:15: Ready，今日 PASS
  - SigForge-NativeSoak-Drill-Day3/7/12: 一次性任务（2026-07 末 / 08-03），已过期
  - SigForge-P0-DailyAlpha: Disabled
  - 配置：部分任务带 WakeToRun/StartWhenAvailable/RestartCount=3/RestartInterval=5min/MultipleInstances=IgnoreNew
    （FillIngest: StartWhenAvailable=True, WakeToRun=False, RestartCount=0）

Auto-start（开机自启）: NO
  - 全部任务 LogonType=Interactive：需用户登录后才执行；无登录不运行
  - Startup 文件夹 / 注册表 Run 键：未发现

Crash recovery: PARTIAL
  - 仅限 Task Scheduler 的 RestartCount（Soak/Phase13 类任务 3×5min）；FillIngest RestartCount=0
  - 无进程级 watchdog（任务本身退出后由下次触发兜底）

Restart recovery: PARTIAL
  - 无服务/无开机自启；重启后需用户登录且任务触发时间到达才运行

Sleep/Wake recovery: PARTIAL
  - 真实睡眠期间进程不执行（OS 机制，不承诺）
  - WakeToRun + StartWhenAvailable 可弥补错过的触发点；唤醒后任务会补跑

Evidence:
  - data/phase13_accumulation_status.json: 2026-08-06 12:15Z 运行 complete、exit 0、C1_remaining=204、readiness=NOT_READY
  - data/sigforge.db: 1 个开放仓位（BTC/USDT long 0.0022，open）
  - bridge: paper 37 consumed / freqtrade 2 consumed，无 pending intents
  - Get-ScheduledTask SigForge*（8 项）、Get-Service（无）、端口/进程（无）
```

**结论**：当前自动运行的是「数据累积 / 运维观察」类任务（FillIngest、Soak Daily、Phase13 Accumulate），**不是交易主服务**。交易主服务（`sig-forge serve` / trade loop）当前未运行；没有任何「开机自启 + 无登录运行 + 崩溃自动拉起 + 重启恢复」机制。

---

## 2.1 Open-Source / 3Commas Capability Provenance & Overlap Matrix

> 证据方法：git 历史（`git log --all -- <path>`）+ 依赖声明（`pyproject.toml`）+ import 扫描 + 代码命名/注释 + 仓库内 ADR 与参考文档。禁止把「文档提及」推断为「代码依赖」。

### 2.1.1 借鉴关系总览（Evidence First）

| 项目 | 与当前系统的真实关系 | Evidence | 分类 |
|---|---|---|---|
| **OpenBB** | 文档级「数据标准化/Provider」设计参考 + **自有命名适配器**（无 OpenBB SDK 依赖） | `src/.../providers/openbb_macro.py` 类注释 "OpenBB-style adapter — wraps existing FRED/Frankfurter/CoinGecko macro source"；`providers/__init__.py: standardize_macro`；`pyproject.toml` 无 openbb 依赖；git `d673a00` 引入 | 原则借鉴（Provider+Fetcher+标准化）；非代码依赖 |
| **NautilusTrader** | 仓库内**架构分析参考文档** + ADR 明确拒绝照搬；代码层有概念性对应物但非移植 | 根目录 `NautilusTrader-architecture.md`（源码 nautechsystems/nautilus_trader 分析，日期 2026-07-17）；`docs/adr/0011-benchmark-policy.md` "Benchmark 只允许借鉴原则，禁止照搬产品形态（Nautilus/TradingAgents 等）"；`docs/architecture/constitution.md` "不是 NautilusTrader Plus"；代码无 nautilus import | 原则借鉴（生命周期/分层/执行边界）；形态明确拒绝 |
| **Freqtrade** | **真实的外部执行器适配**（可选 extra 依赖 + 桥协议），且是唯一有真实 import 的参考系 | `pyproject.toml: freqtrade = ["freqtrade>=2024.1"]`；`freqtrade/user_data/strategies/SigForgeSignalStrategy.py: from freqtrade.strategy import IStrategy`；桥协议 = SQLite 消息队列（`signal_intents` pending→consumed 原子消费 + `fill_events` 回流）；策略侧零 sigforge 依赖（独立 venv 可运行）；git `ac4778c` 引入 | 可替换执行适配器（ADR-0001：外部执行系统 = 可替换执行适配器，非 alpha brain） |
| **3Commas** | **Trading Automation / Position Management / Execution Orchestration Benchmark**（本轮新增对标，见 §3） | 官方 help.3commas.io / developers.3commas.io；当前代码无 3commas 依赖或命名 | 行为基准，非代码参考 |

### 2.1.2 Capability Provenance Matrix

| Capability | OpenBB | NautilusTrader | Freqtrade | 3Commas | 当前系统（证据） | 分类 |
|---|---|---|---|---|---|---|
| Provider 抽象 + 数据标准化 | ✅ 参考来源 | — | — | — | `layer1_data/providers/`（`standardize_macro`、`OpenBBMacroProvider`）+ `MarketDataHub` 多源注册（含 `StaticOrderBookSource`）+ `snapshot_guard` 质量门 | **Already Exists**（自有实现，Better Than Reference：带数据质量门与 PIT 校验） |
| Event-driven 数据/决策总线 | — | ✅ 参考来源 | — | — | `core/event_bus/inprocess.py` + `core/events/catalog.py`（spine 事件、事件存储、schema registry） | **Already Exists**（自有实现；未照搬 Nautilus 单线程模型） |
| Strategy 抽象（策略只发意图，不碰 OMS） | — | ✅ 参考来源 | ✅ 策略类 | ✅ Bot 抽象 | `contracts/strategy_port.py`（StrategyPort: propose(snapshot, context) → TradeIntent \| None；显式禁止依赖 OMS/Exchange/Repository） | **Already Exists**（比 Nautilus 更窄：只允许发 TradeIntent，Freqtrade 被排除在 MVP StrategyPort 之外） |
| Exchange Adapter | — | ✅ 参考来源 | ✅ ccxt 封装 | ✅ 多交易所 | `layer5_execution/exchange/`（`binance.py` ccxt-backed + `fake.py` + `execution_quotes.py` + `adapter_idempotency_v0`） | **Already Exists**（Better Than Reference：adapter 幂等、quote 新鲜度、native_fallback） |
| Order 生命周期状态机 | — | ✅ 参考来源 | ✅ 部分 | ✅ Deal 状态机 | `contracts/order_lifecycle.py`（OrderStatus + can_transition）+ OMS `oms_lifecycle_v0` | **Already Exists**（更严格；不替换） |
| Position / Portfolio 管理 | — | ✅ 参考来源 | ✅ 部分 | ✅ Deal/Position | `layer5_execution/portfolio/engine.py`（PortfolioEngine）+ PositionSync/FillRecovery（冻结） | **Already Exists**（Better Than Reference：Execution Truth 对账） |
| Backtest / Live 同构 | — | ✅ 参考来源（research-to-live parity） | ✅ 回测工具 | — | `application/backtest_spine.py`（BacktestPort：Fake adapter 全 spine）+ `admin freqtrade-backtest` | **Partially Exists**（有全 spine 回测；未做到 Nautilus 式同一引擎回测/实盘完全同构；属可借鉴原则，非当前缺口） |
| Bot / Deal 生命周期（enable/disable/panic） | — | — | ✅ 部分（bot 开关） | ✅ 强项 | 无显式 Bot 实体；有 KillSwitch（全局）+ mode_runtime promote/demote | **Missing**（3Commas 值得借鉴 → P4；映射为 TradePolicy/Bot 生命周期层） |
| DCA / Grid / 多级 TP / BE / TSL 编排 | — | — | ✅ 部分（protections/exit） | ✅ 强项 | Protector（`protector_stops_v0`）+ exchange-side SL/TP；无服务端多级 exit 编排 | **Missing**（3Commas 值得借鉴 → P4，新增模块，不改 OMS） |
| Webhook/Signal 鉴权（secret+timestamp+max_lag） | — | — | ✅ 部分 | ✅ 强项 | API-Key 中间件（default-deny）+ intent.valid_until；无 per-signal secret/max_lag | **Partially Exists**（补齐点 → P2） |
| 人工确认通道（HITL approval） | — | — | ✅ dry-run 开关 | ✅ 部分（UI/Telegram） | ApprovalManager + ApprovalPolicy（testnet/live 强制 HITL）+ `/trade/confirm` API + CLI | **Already Exists**（比 3Commas 更安全：审批不绕过 RiskGate；缺飞书入站 → P3） |
| 通知 / 命令通道 | — | — | — | ✅ 强项（Telegram） | FeishuNotifier 出站 + OpsNotifier + EventBus；无入站 | **Partially Exists**（补飞书入站 → P2/P3） |
| Execution Truth / Reconciliation | — | ✅ 部分（portfolio/risk 核对） | ✅ 部分 | ❌ 弱 | PositionSync / FillRecovery / Startup Recovery / fail-closed（冻结） | **Better Than Reference**（3Commas 明确排除，不引入） |
| Safety / Kill Switch / Emergency Flatten | — | — | ✅ 部分（protections） | ❌ 弱 | SafetyStateMachine + KillSwitch + EmergencyFlatten + ops_block（Phase 2B 冻结） | **Better Than Reference**（明确排除照搬） |
| Alpha / Research 链 | — | — | ❌ | ❌ | L2 forecast + L3 research + L4 council + alpha gates + EvaluationLedger | **Better Than Reference**（3Commas 无此能力；保留） |

### 2.1.3 关键结论

1. **Freqtrade 是唯一真实代码级借鉴/集成**（外部执行适配器，桥协议自带单飞语义：`UPDATE ... WHERE status='pending'` 原子消费 + fill 回流对账），OpenBB/Nautilus 均为原则级参考，3Commas 为行为基准；
2. **绝大多数「参考系能力」当前系统 Already Exists 且自有实现**（Provider、EventBus、StrategyPort、Exchange Adapter、Order/Position 生命周期、HITL、Truth/Safety）——**禁止重复实现**；
3. **3Commas 真正缺的是**：Bot/Deal 生命周期显式化、服务端 Exit 编排（多级 TP/BE/TSL）、DCA/Grid 订单编排、per-signal 鉴权+过期校验、消息内联确认入口；
4. **3Commas 借鉴发生层**：策略/编排层（TradePolicy、Bot 生命周期、ExitOrchestrator）+ 交互层（飞书回调）——**绝不进入 OMS/Risk/Safety/Truth 冻结区**；
5. **明确排除**：Deal 状态机照搬（现有 OrderStatus 更严格）、云托管模型（本系统要本地 Windows 常驻）、3Commas 风控（现有 RiskGate 更强）、以及任何绕过 Truth/Reconciliation 的执行路径；
6. **3Commas 是否需要新增代码**：需要，但只新增「编排/交互」模块（P2/P3/P4），其余是重新组织现有能力（复用现有 Approval/OMS/Protector/Feishu）。

---

## 3. 3Commas Benchmark

研究来源：3Commas 官方帮助中心（help.3commas.io）与开发者 API 文档（developers.3commas.io），覆盖 DCA Bot / Grid Bot / Signal Bot / SmartTrade / Deal 状态机 / API。

### 3.1 3Commas Capability Matrix

| 3Commas 能力 | Current project equivalent | Current implementation status | 3Commas advantage | Current project advantage | Gap | Should borrow? | Priority |
|---|---|---|---|---|---|---|---|
| **Strategy / Bot 抽象**（DCA / Grid / Signal Bot 显式 Bot 实体 + enable/disable） | TradeIntent + ExecutionPipeline；`sig-forge trade` | 已实现意图流水线；无「Bot 实例」生命周期概念 | Bot 级开关、账户绑定、panic 平仓语义清晰 | 意图级门控（RiskGate→Approval→OMS），比「Bot 开/关」更细粒度 | 「Bot 生命周期」（enable/disable/market-close）可映射为 TradePolicy/run profile | 部分（概念层） | P4 |
| **Signal（webhook 入站 + secret + max_lag 过期）** | `/trade` API + API-Key；intent.valid_until | 鉴权存在；无 per-signal secret、无信号到达时间戳过期校验 | max_lag 丢弃陈旧信号、bot_uuid 绑定 | valid_until + ApprovalManager 过期已在 OMS 前把关 | per-signal 时间戳 + max_lag 校验（对标 replay/stale 防护） | ✅ | P2 |
| **Position Management（Deal 对象 + 状态机 21 态）** | OMS + `OrderStatus` 状态机 + PositionSync + ledger | 已实现（冻结）；状态机更少但更严格 | Deal 显式状态公开、panic_* 终态清晰 | Fill 幂等 + Reconciliation + fail-closed，远超 3Commas | 无（保持冻结） | ❌ 不替换 | — |
| **Order Management（DCA 多单编排）** | OMS.execute_intent（单意图→订单）；无 DCA 编排 | 单订单路径稳定 | base + safety orders 阶梯、volume multiplier | 意图→OMS 全链路风险门控 | DCA/网格订单编排需新增（作为新意图类型或策略层，不碰 OMS 语义） | ✅ | P4 |
| **TP / SL / Trailing（多级 TP、Move-to-BE、TSL）** | EntrySpec/ExitSpec（stop_loss/take_profit/trailing_pct）+ Protector + exchange-side 单 | 部分：Protector（flag）+ 交易所侧 SL/TP | 服务端编排多级 TP / BE / Trailing，不依赖交易所单 | 交易所侧单 + Protector 双保险；native_fallback | 服务端仓位级 exit 编排（多级 TP / BE / TSL 状态机） | ✅ | P4 |
| **Execution（market/limit + reduce-only + panic_sell）** | OMS + OrderCommand + native_fallback（关/平仓） | 已实现（冻结） | — | reduce-only 平仓、Truth 校验 | — | ❌ | — |
| **Risk Control** | RiskEngine/RiskGuard/KillSwitch/ThinCapital/ops_block | 已实现（Phase 2B/3A–3F） | 基础限额 | pre+post 双检 + HITL + 安全状态机 | — | ❌ 不替换 | — |
| **Event / Notification** | EventBus + FeishuNotifier + OpsNotifier | 事件/通知已实现；飞书只有出站 | 消息内联操作（Telegram 命令） | 事件总线 + 审计 + 事件存储 | 飞书入站（卡片按钮/命令）→ 确认动作 | ✅ | P2/P3 |
| **Bot Lifecycle（enable/disable + account binding + panic_sell）** | 无显式 Bot 生命周期 | 无 | 一键停全部 Bot | KillSwitch（全局 HALTED） | Bot 级开关 + panic 平仓可映射到 safety 原语 | 部分 | P4 |
| **API / Webhook（鉴权 + 签名 + 过期）** | FastAPI + API-Key 中间件 | 已实现（Bearer/X-API-Key；default-deny） | token 粒度到 Bot、签名校验 | API-Key 默认拒绝 + 全链路审计 | per-bot token / 时间戳 / 防重放 | ✅ | P2 |
| **Monitoring / Observability** | /health + /metrics + audit + phase13 心跳 | 已实现 | 产品级看板 | 审计日志 + 事件存储 + 心跳文件 | 服务级健康看板（进程/队列/审批滞留） | 部分 | P1/P5 |
| **Recovery / Restart / Fault Tolerance** | Startup Recovery + FillRecovery + PositionSync（冻结） | 应用内恢复已实现；进程级守护无 | 云端托管天然高可用 | 状态恢复 fail-closed | **Windows 进程守护/自启层缺失** | ✅（runtime 层） | P1/P5 |
| **AI / strategy automation** | L3 research + L4 council + alpha gates | 已实现且为系统核心 | 信号 Bot 自动跟单 | Alpha / Truth / Reconciliation 是系统优势 | — | ❌ 不替换 | — |

### 3.2 当前系统已优于 3Commas、不应替换的部分

1. **Execution Truth / Reconciliation**（PositionSync、FillRecovery、Startup Recovery、fail-closed）— 3Commas 无此深度；
2. **RiskGate pre+post 双检 + 审批后重跑风控** — 审批不能绕过风控；
3. **Safety Control Plane**（KillSwitch、EmergencyFlatten、SafetyStateMachine、block_open）— 独立于策略，3Commas 无等价物；
4. **Fill 幂等 + OMS 生命周期 + 审计/事件存储** — 可审计性远超 3Commas；
5. **Alpha 研究链**（L2 forecast + L3 research + L4 council + alpha gates）— 3Commas 无自研 Alpha 能力。

---

## 4. Feishu Architecture（Notification + Human Confirmation Channel）

### 4.1 接入点（全部复用现有能力，禁止飞书直达订单）

```text
Strategy / TradeService
  ↓ intent
ExecutionPipeline.propose()
  ├─ Protector → RiskGuard.pre
  ├─ 需审批 → ApprovalManager.create_pending（PendingApproval, SQLite 持久化）
  ├─ ★新增：发出 approval_requested 事件 → FeishuNotifier 发送「确认卡片」
  └─ 返回 approval_id

User 在飞书点「确认/拒绝」或发命令
  ↓
★新增：Feishu Callback Adapter（入站）
  ├─ 校验: Feishu 加密 token / 事件签名 / 卡片回调 token
  ├─ 解析: action = {approval_id, action, actor, received_at, fingerprint}
  ├─ 防重放: Redis/内存去重表 + 事件指纹 + SQLite 幂等表
  ├─ 校验: approval 仍在 pending 且未过期（ensure_confirmable）
  └─ 调用现有链路（等价于 POST /trade/confirm）
        ↓
confirm_and_ensure_outcome() / pipeline.reject()
  ├─ ensure_confirmable（过期/终态/重复）→ 状态机确认
  ├─ RiskGuard.pre+post 重跑（不绕过）
  ├─ OMS.execute_intent → Exchange
  └─ 结果 → approval_result 事件 → Feishu 回执卡片
```

**红线**：飞书回调只允许产生「确认/拒绝某个 pending approval」动作；订单创建仍只能由 `confirm_and_execute` 走 OMS。飞书绝不持有下单权限。

### 4.2 Confirmation / Approval 生命周期（建议状态机，复用以 SQLite 为 truth）

```text
REQUESTED (approval_requested 事件 + 飞书卡片已发, 记录 msg_id)
  → PENDING（用户视角）
  → CONFIRMED（ensure_confirmable 通过 → 状态机置 confirmed → OMS 执行）
  → REJECTED（用户拒绝，记录 reason/actor）
  → EXPIRED（valid_until 或 approval_timeout 到期，终态）
  → CANCELLED（系统已平仓 / kill switch / 意图作废 → 卡片失效）
  → FAILED（OMS/交易所失败 → 卡片标记失败，不允许再次确认）
```

现有 `PendingApproval.status` 已覆盖 pending/confirmed/rejected/expired；**新增 CANCELLED/FAILED 需要评估**（可在 P3 以 `ApprovalOutcome` 侧面记录，避免改动冻结契约）。

### 4.3 必须防住的场景（设计约束，逐条对应实现）

| 场景 | 防护 | 落点 |
|---|---|---|
| 重复确认（双击/重放） | `ensure_confirmable` 终态拒绝 + 回调幂等表（approval_id+action+fingerprint） | ApprovalManager + 新幂等表 |
| 过期确认（用户 5 分钟前收到，现在才点） | valid_until + approval_timeout 双过期；确认时重校验报价新鲜度 | ensure_confirmable + execution_quote_v0 |
| 错误确认（approval_id 被篡改/串号） | 卡片 callback 内嵌 approval_id + 服务端重新从 SQLite 读 intent 全字段比对（symbol/side/qty/price/strategy/valid_until） | Callback Adapter |
| 消息重放（飞书事件重复投递） | 事件指纹（msg_id/callback token + 时间戳）幂等去重；已处理事件返回成功但不再执行 | 回调幂等表 |
| 服务重启后状态丢失 | SQLite 持久化 + `ExecutionStore.__init__` 从 repo 恢复 pending；确认走 SQLite 事务 | 已存在，补跨进程读 |
| 网络重试（飞书 API 失败） | 出站队列/重试 + 卡片重发幂等（msg_id）；确认请求重试幂等 | 通知 worker |
| 审批后意图已失效 | confirm 时重新 `ensure_confirmable` + RiskGuard 重跑；Protector 已平仓则拒绝 | confirm_and_execute |
| 用户批准但订单已无法执行 | OMS 失败 → FAILED 状态 + 飞书失败回执；不静默 | confirm_and_execute |
| 系统已 kill switch / 已平仓 | RiskGuard.pre（kill_switch/truth/ops_block）在确认路径重跑 | confirm_and_execute |
| 部分成交 | Fill 幂等 + PositionSync 对账（现有能力），回执展示实际 fill | OMS/ledger |

### 4.4 飞书消息/卡片设计（建议）

- **开仓/加仓/反手确认卡**：header（模式+方向）、正文（symbol / side / qty / price / 策略 / 置信度 / thesis 摘要 / 风控状态 / 过期时间）、按钮「✅ 确认」/「❌ 拒绝」，按钮 value 携带 `approval_id`；
- **平仓/减仓通知卡**：只通知 + 快捷确认（若 auto_close_reduce 关闭）；
- **状态卡**：pending 清单 / 成交回执 / 过期回执；
- **异常/风险卡**：kill switch 触发、Truth 不一致、flatten 失败、审批超时；
- **命令**（可选）：`/pending`、`/confirm <id>`、`/reject <id>`、`/status`、`/halt`（halt 仍走现有 KillSwitch confirm_token，不经飞书绕过）。

### 4.5 新增模块（P2/P3 范围）

| 模块 | 职责 | 复用 |
|---|---|---|
| `FeishuCallbackAdapter`（新） | 飞书事件订阅（URL verification、卡片回调、消息事件）→ 规范化 `ApprovalAction` | `FeishuAppClient` 出站不变 |
| `ApprovalRequest/ApprovalAction`（新） | 请求/动作数据类：approval_id、correlation_id、actor、action、received_at、fingerprint | `TradeIntent` 全字段 |
| 回调幂等表（新，SQLite） | action_fingerprint → processed_at 去重 | `Repository` 模式 |
| 通知 worker 订阅（新，薄层） | 订阅 `approval_requested` / `approval_result` / `alert` → FeishuNotifier | `InProcessEventBus` + `FeishuNotifier` |
| API 路由（新，薄层） | `POST /feishu/callback`（webhook）或长连接事件订阅 worker | `APIKeyMiddleware` 例外白名单 + 独立校验 |

**不修改**：OMS、RiskGuard、SafetyStateMachine、Fill/Position 冻结链路、ApprovalPolicy 的 HITL 矩阵语义。

---

## 5. Runtime / Self-Healing Architecture

### 5.1 方案对比

| 维度 | A. Task Scheduler（现状） | B. Windows Service / NSSM | C. Docker Compose + restart | D. 现有 runtime + watchdog（新增） |
|---|---|---|---|---|
| 稳定性 | 中（任务级，进程级弱） | 高（SCM 管理） | 高（容器内） | 中 |
| Windows 兼容 | 原生 | 原生 | 需 WSL2/Hyper-V；交易 API 网络/时区注意 | 原生 |
| 开机自启（无登录） | ✗（Interactive 才跑） | ✅（服务账户） | ✅（Docker Desktop 自启 + restart policy） | 部分（需触发） |
| 无登录运行 | ✗ | ✅ | ✅（引擎自启时） | ✗ |
| 崩溃自动恢复 | 仅下次触发/RestartCount | ✅（服务重启 + 自定义恢复动作） | ✅（restart: unless-stopped） | ✅（watchdog 拉起） |
| 重启恢复 | 需登录+触发点 | ✅（SCM 自动） | ✅ | 部分 |
| 唤醒后恢复 | ✅（StartWhenAvailable 补跑） | ✅（服务持续，睡眠期间暂停/唤醒恢复） | ✅（引擎持续） | ✅ |
| 日志 | 任务历史+脚本日志 | Event Log + stdout 文件 | docker logs | 文件 + 心跳 |
| 运维复杂度 | 低 | 中（NSSM 配置一次） | 中（Docker 技能） | 中 |
| 对当前项目侵入性 | 低（已有） | 低（包装 `sig-forge serve`） | 中（镜像化、数据卷） | 低 |
| 交易安全影响 | 中（无进程守护=风险窗口） | 低（常驻 + fail-closed 恢复） | 低（但 Windows 网络/API 密钥管理复杂） | 低 |

### 5.2 推荐方案：B（NSSM/Windows 服务）+ A（保留 Task Scheduler 做运维调度）+ D（应用内 watchdog 可选）

理由：
1. 项目已在 Windows 原生环境验证（计划任务、Freqtrade bridge、SQLite 文件）；Docker 引擎当前未运行，迁移成本与密钥/时区/网络风险最高；
2. Windows 服务（NSSM 包装 `sig-forge serve`）满足：开机自启、无登录运行、SCM 崩溃重启、重启后自动恢复；
3. 保留 Task Scheduler 承担「周期运维任务」（FillIngest、phase13、daily check）——这些是批处理而非常驻服务，两者职责分离；
4. 睡眠语义如实处理：服务进程在 S3 睡眠期间暂停执行（OS 机制），唤醒后恢复；靠服务自启 + 任务 StartWhenAvailable 兜底补跑；
5. 交易安全：服务启动后先走 Startup Recovery（Truth 校验，不一致则 fail-closed 只允许 CLOSE/REDUCE），再进入交易；与冻结语义一致。

### 5.3 目标运行形态（P1/P5 验收蓝图）

```text
开机（无登录）
  → Windows SCM 启动 SigForgeService（NSSM）
  → sig-forge serve --port 8000（服务账户，工作目录 D:\SigForge）
  → Startup Recovery：Truth/Position 校验；不一致 → HALTED/fail-closed
  → /health 200；心跳文件更新；事件/日志落盘

锁屏      → 服务继续运行（会话锁定不影响服务）
睡眠(S3)  → 进程暂停（OS 机制，不承诺执行）；唤醒后续跑
崩溃      → SCM/NSSM 重启（RestartThrottle 防风暴）+ 启动恢复
重启      → SCM 自动拉起 → 同上
关机      → 服务停止（Stop 脚本走优雅退出）
```

### 5.4 状态可检查 / 日志可追踪

- `sc query SigForgeService` / NSSM status；
- `GET /health`（含 mode、approval pending 数、heartbeat age、Truth 状态）；
- 日志：stdout/stderr → 文件（NSSM AppStdout/AppStderr），审计 → `data/audit/`，事件 → SQLite event store；
- 心跳：`data/health/sigforge_heartbeat.json`（服务进程每 N 秒写，watchdog 检查 age，超龄告警——复用 phase13 心跳模式）。

---

## 6. Gap Analysis（当前系统缺什么）

| 缺口 | 现状 | 影响 | 方案 |
|---|---|---|---|
| 无交易主服务常驻运行 | 仅批处理计划任务 | 策略不自动跑、审批无人驱动 | NSSM 服务（P1/P5） |
| 飞书只有出站 | 无入站回调 | 无法在飞书确认/拒绝 | Callback Adapter（P2/P3） |
| 审批跨进程不可靠 | `get_pending` 内存态 | API 与回调跨进程确认丢 | SQLite 幂等 + 读回（P3） |
| 无 approval_requested/result 事件 | 仅 spine 路径发 approved/denied | 通知与审计不完整 | 事件扩展（P2） |
| 无 Bot/Deal 生命周期 | 无 enable/disable/panic 语义 | 运维控制粗 | TradePolicy/Bot 生命周期层（P4） |
| 无服务端多级 TP/BE/TSL | 交易所侧单 + Protector | 单腿退出、无 BE/多级 | Exit 编排状态机（P4，新增模块） |
| 无 per-signal 时间戳/防重放 | API-Key 仅鉴权 | 陈旧信号/重放 | webhook 校验（P2） |
| 无进程级健康告警 | 心跳只覆盖 phase13 | 服务死无人知 | watchdog + 飞书告警（P1/P5） |

---

## 7. Security Review（误开仓 / 重复下单 / 旧确认生效风险）

### 7.1 风险清单（基于真实代码路径）

| # | 风险 | 路径 | 现有防护 | 剩余风险 / 建议 |
|---|---|---|---|---|
| R1 | 跨进程确认丢失 | `confirm_and_execute` 在 API 进程；回调/CLI 在其他进程 → `get_pending` 内存 miss → KeyError（而非误单，安全但不可用） | SQLite `repo.save_pending` 持久化 | P3：`get_pending` 增加 SQLite 回读 + 幂等表；确认以 DB 事务为准 |
| R2 | 重复确认产生重复订单 | 同一 approval_id 并发 confirm（API+飞书+CLI） | `ensure_confirmable` 先查内存状态 | 并发下两个进程可能同时读到 pending → 需原子状态迁移（SQLite UPDATE ... WHERE status='pending'） |
| R3 | 过期/陈旧确认生效 | 确认时重新 fetch_ticker_price；`execution_quote_v0` 校验 max age | valid_until + timeout + quote age | 确认后价格跳变仍可能（市场滑点，非逻辑错误）；建议确认卡片显示报价时间戳 |
| R4 | 消息重放（飞书重复事件） | 回调重复投递 → 重复确认/重复拒绝 | 无 | P3 幂等表（fingerprint=msg_id+approval_id+action+ts） |
| R5 | `_fill_seq` 进程内存态 | `fill_immutable_v0` 的 fill_id 序号在重启后重置 | fill_id 以 order_id 为基础稳定；重复重启可能同 id | P4：评估 fill seq 持久化或改用 order_id+nonce |
| R6 | 飞书回调鉴权不足 → 伪造确认 | 若回调仅 API-Key 或公开路径 | 无 | P2：飞书事件签名/encrypt_key 校验 + 独立 secret + 回调不得开放 |
| R7 | `pending_symbols` 只查内存 | 多进程各持一份 pending | 单符号防重 | P3 与 R1 同源 |
| R8 | 服务重启丢失 in-flight 订单 | Startup Recovery（冻结）处理 | 冻结 | 保持冻结；P5 验证服务级重启 drill |
| R9 | 睡眠期间错过信号 | 无进程执行 | 任务 StartWhenAvailable 补跑 | 如实承诺唤醒后恢复；不允许「睡眠期间成交」的承诺 |
| R10 | 通知失败静默 | FeishuNotifier 返回 ok=False 不重试 | 部分（ops FileNotifier） | P2 通知重试 + 告警；发送失败不阻塞审批（审批仍可在 API/CLI 完成） |

### 7.2 安全边界声明

```text
Feishu → 只产生 ApprovalAction → ApprovalManager（幂等/过期/终态）
  → confirm_and_execute → RiskGuard.pre+post（kill/truth/ops/limits）
  → OMS → Exchange
```

不存在 `Feishu → 直接下单` 路径；所有新代码不得引入该路径。

---

## 8. Proposed Architecture（推荐架构总览）

```text
┌─ 现有（冻结/复用）────────────────────────────┐
│ L1→L4 数据/预测/研究/决策 → TradeIntent        │
│ L5: Protector → RiskGuard.pre → Approval      │
│     → RiskGuard.post → OMS → Exchange → Fill   │
│ Execution Truth / Safety / Reconciliation      │
└───────────────────────────────────────────────┘
            │ approval_requested / result 事件
            ▼
┌─ 新增 P2/P3：Feishu Channel ────────────────┐
│ Notification Worker（订阅事件→飞书卡片）       │
│ Feishu Callback Adapter（入站→ApprovalAction）│
│ 幂等表 + 过期/重放防护（SQLite）               │
└──────────────────────────────────────────────┘
            │ 只调用 confirm/reject（现有链路）
            ▼
┌─ 新增 P1/P5：Runtime ───────────────────────┐
│ NSSM/Windows 服务（sig-forge serve 常驻）     │
│ SCM 崩溃重启 + 开机自启 + 无登录运行           │
│ Startup Recovery（复用，fail-closed）         │
│ 心跳 + /health + 飞书异常告警                 │
│ Task Scheduler 保留：批处理运维任务            │
└──────────────────────────────────────────────┘
            ▼
┌─ 新增 P4（可选）：3Commas-inspired Automation ┐
│ Bot/Deal 生命周期层（enable/disable/panic）    │
│ Exit 编排（多级 TP / Move-to-BE / TSL）        │
│ DCA/网格意图（作为新 IntentType/策略，不改 OMS）│
└──────────────────────────────────────────────┘
```

---

## 9. Implementation Roadmap

> 每个 Phase 完成 TDD + 回归（`tests/integration/test_wp_g01b_golden_chain.py`、`tests/test_live_mvp_flags_default_off.py`）；交易相关改动必须有测试；runtime 改动必须有 启动/停止/崩溃恢复/重启恢复 测试。**等待用户确认后启动 P0 收尾 → P1。**

### P0 — Audit 收尾（当前）
- 目标：固化审计基线
- 模块：仅文档（本报告 + 分支 `codex/recon-audit`）
- 新增：无业务代码
- 不应修改：无
- 测试：无
- 验收：报告评审通过；未提交 diff 保持现状说明
- 风险：无

### P1 — Runtime Baseline（Windows 服务常驻）
- 目标：`sig-forge serve` 以 Windows 服务运行：开机自启、无登录运行、SCM 崩溃重启、重启恢复
- 修改：`scripts/ops/`（新增 NSSM 安装/卸载/状态脚本；`sig-forge serve` 启动参数化）；`api/app.py` 的 /health 增强（heartbeat age、approval pending 数、Truth 状态，只读）
- 新增：`scripts/ops/install_service.ps1`、`uninstall_service.ps1`、`service_status.ps1`；心跳文件写入
- 不应修改：OMS/Risk/Safety/冻结链路
- 测试：服务启动/停止/杀进程自动重启/重启后恢复 drill（复用 restart_drill 模式）
- 验收：`sc query` 正常；重启后服务自动拉起；kill 后自动重启；/health 200；心跳新鲜
- 风险：服务账户权限（数据目录写权限）、时区/环境变量隔离

### P2 — Feishu Notification（入站 + 出站事件化）
- 目标：飞书成为完整通知通道（交易/状态/异常/风险消息）；入站回调骨架
- 修改：`notifications/`（出站保持，新增事件订阅薄层）；`core/events/catalog.py`（+approval_requested/approval_result，仅枚举扩展）
- 新增：FeishuCallbackAdapter（URL verification + 卡片回调 + 事件校验）、通知 worker、回调 API 路由
- 不应修改：OMS / RiskGate / Safety
- 测试：出站卡片构造、入站签名校验、URL verification、伪造回调拒绝
- 验收：approval 创建→飞书收到卡片；飞书回调被正确接收并校验；发送失败有重试与告警
- 风险：飞书开放平台事件订阅配置、加密 token 管理

### P3 — Approval / Confirmation 闭环
- 目标：飞书确认/拒绝 → 现有 confirm/reject 链路；幂等、过期、重放、跨进程、重启恢复完整
- 修改：`layer5_execution/approval.py` + `store.py`（SQLite 回读 pending；原子状态迁移）；`application/confirm_outcome.py` 不动
- 新增：回调幂等表（action fingerprint）、ApprovalAction 数据类、回执卡片
- 不应修改：`ApprovalPolicy` HITL 矩阵语义、OMS、RiskGuard
- 测试：重复确认、过期确认、重放、并发确认（两个进程）、重启后确认、拒绝后确认、系统已平仓后确认
- 验收：上述场景全部 fail-closed；audit 完整（actor/时间/approval_id/correlation_id）
- 风险：并发原子性（SQLite 写锁）、确认与订单执行之间失败的回执语义

### P4 — 3Commas-inspired Automation（可选增强）
- 目标：Bot/Deal 生命周期 + Exit 编排（多级 TP / Move-to-BE / TSL）+ DCA/网格意图
- 修改：`contracts/intent.py`（新增 IntentType，保持向后兼容）；`layer5_execution/`（新增 exit 编排模块、Bot 生命周期层，**不改 OMS 语义**）；策略层（新 TradePolicy）
- 新增：ExitOrchestrator、BotRegistry、DCA/GridIntent 规划器（复用 RiskGate/Approval/OMS）
- 不应修改：OMS/执行 Truth/Safety 冻结区；不替换现有单订单路径（新能力旁路新增）
- 测试：DCA 多单编排单飞、TP 触发、BE 移动、TSL 回撤、panic 平仓、禁用 Bot 后不产生新意图
- 验收：全部经由现有 RiskGate→Approval→OMS 链路；无绕过路径；回归 golden chain
- 风险：范围膨胀——建议独立 work package 拆解

### P5 — Runtime Self-Healing（强化）
- 目标：崩溃/重启/唤醒恢复闭环 + 健康告警
- 修改：`scripts/ops/`（watchdog 检查服务心跳+审批滞留→飞书告警）；`api/app.py` /health 增强
- 新增：心跳 watchdog 脚本、异常重启通知（WP-05 实际实现：`WatchdogAlert → FeishuNotifier + structured log`；`OpsNotifier` 仅用于 soak 批处理工具链，不参与 watchdog）
- 不应修改：交易冻结区
- 测试：杀服务→自动重启→恢复；睡眠/唤醒（人工标注 OS 限制）→恢复；心跳超龄→告警
- 验收：任何进程级故障在 ≤N 分钟内自动恢复并产生飞书通知；无重复订单
- 风险：重启风暴（RestartThrottle）、恢复期间 fail-closed 窗口

### P6 — Integration Hardening
- 目标：飞书 + Runtime + 3Commas 能力全链路集成加固
- 修改：按 P2–P5 集成点收口；配置集中（.env / config）；权限最小化
- 新增：端到端测试（flyway 式）与演练剧本（drill）
- 不应修改：核心语义
- 测试：全链路（信号→审批→飞书→确认→OMS→fill→对账→回执）E2E；故障注入
- 验收：所有安全边界属性（§7.2）有自动化断言
- 风险：测试环境与 live 配置漂移

### P7 — End-to-End Verification
- 目标：生产就绪验证
- 模块：全部
- 测试：golden chain 回归 + live MVP 默认关闭回归 + 7 天 soak（含重启 drill、飞书确认 drill）
- 验收：P1–P6 验收全过；报告交付（含 3Commas 对标结论、飞书闭环证据、runtime 证据）
- 风险：soak 周期长（按用户节奏）

---

## 附：待用户确认的问题

1. P1 是否接受「Windows 服务（NSSM）+ 保留 Task Scheduler」作为运行时方案（而非 Docker）？
2. P3 中 Approval 超时当前 90s（`limits.approval_timeout_sec`）对飞书人工确认是否过短？建议调整到 5–15 分钟（需要改配置，不改语义）。
3. P4 的 DCA/网格/多级 TP 是否要纳入本轮（可拆独立 work package）？
4. 报告放置 `docs/audit/` 是否合适（建议保留在仓库内供评审）？

---

## 附录：Finding Status after WP-01 ~ WP-05（2026-08-07 更新）

> 本节依据 WP-01~WP-05 的实际提交与测试证据更新，不是重新猜测状态。

| ID | Finding | Status | Evidence / Commit |
| --- | --- | --- | --- |
| NF-P0-1 | Intent 级重复提交防护缺失 | **RESOLVED** | Intent Submission Ledger（WP-01 `cc830c0`；`tests/test_intent_submission_ledger.py`、`test_wp01_intent_single_flight_integration.py`） |
| NF-P0-2 | 默认 profile 安全 flag 弱 | **RESOLVED** | 默认 `config/` 定位 analysis、live 执行被 `build_live_app()` 拒绝（WP-01） |
| NF-P0-3 | Approval 非原子迁移 | **RESOLVED** | SQLite 条件更新原子迁移（WP-03 `ab907a4`）；与 Submission Ledger 构成双层防线 |
| NF-P1-1 | 交易主服务无常驻 | **PARTIAL** | NSSM 脚本已建（WP-02 `725bb03`）；**真实 Windows SCM install/start/restart/reboot drill 未验证**（WP-08） |
| NF-P1-2 | `_fill_seq` 内存态 | **PARTIAL** | 设计评审完成：`docs/superpowers/specs/2026-08-06-fill-id-design-review.md`（WP-01）；**实现未做** |
| NF-P1-3 | /health 不完整 | **RESOLVED** | /health 暴露 heartbeat age / pending / process / profile / truth / safety（WP-02；`test_wp02_health_api.py`） |
| NF-P2-1 | 跨进程 pending 不可读 | **RESOLVED** | SQLite 回读 + 幂等表（WP-03；`test_wp03_concurrent_process.py`） |
| NF-P2-2 | 无飞书入站 | **RESOLVED** | Feishu Callback Adapter + URL verification + 签名（WP-04 `8c152b9`；`test_wp04_feishu_callback.py`） |
| NF-P2-3 | approval timeout 90s 过短 | **RESOLVED** | 统一 `approval_timeout_sec=600`；WP-06 将 soak_testnet 配置同步为 600 |
| NF-P2-4 | 双重 ensure 窗口 | **RESOLVED** | confirm 原子迁移收敛（WP-03） |
| NF-P3-1 | 通知抽象并存 | **PARTIAL** | 三层职责已文档化（WP-06）；N3 与 N1 Feishu client 重复仍存在，合并为 future work |
| NF-P3-2 | workflow 并存 | **PARTIAL** | 历史计划已标记 superseded（WP-06）；phase13 未清理（future work） |
| NF-P3-3 | 文档/代码偏差 | **PARTIAL** | profile 矩阵与 serve 职责文档补齐（WP-06）；`strategy_port_v0` 定位为 experimental/backtest track |
| R1 | 跨进程确认丢失 | **RESOLVED** | WP-03（SQLite 读回 + 原子迁移） |
| R2 | 重复确认重复订单 | **RESOLVED** | WP-03（`UPDATE ... WHERE status='pending'` + `approval_events` 唯一键；`test_wp03_concurrent_process.py`） |
| R3 | 过期/陈旧确认 | **PARTIAL** | `valid_until` + timeout + quote age 已生效；**确认卡片报价时间戳未实现** |
| R4 | 消息重放 | **RESOLVED** | WP-03/WP-04（`approval_events` 幂等 + callback event 幂等；`test_wp04_feishu_callback.py::test_replay_event_processed_once`） |
| R5 | `_fill_seq` 内存态 | **PARTIAL** | 设计评审完成（见 NF-P1-2）；实现未做 |
| R6 | 飞书回调鉴权不足 | **RESOLVED** | WP-04（`X-Lark-Signature` + verification token + fail-closed；`test_wp04_feishu_callback.py`） |
| R7 | `pending_symbols` 只查内存 | **RESOLVED** | WP-03（SQLite 回读参与 pending 集合） |
| R8 | 服务重启丢失 in-flight 订单 | **PARTIAL** | Startup Recovery 冻结存在；**未接入 serve、未做服务级 drill**（WP-08） |
| R9 | 睡眠错过信号 | **PARTIAL** | 如实承诺唤醒后恢复；**S3 行为未在真实服务上验证**（WP-08） |
| R10 | 通知失败静默 | **RESOLVED（silent 部分）** | WP-04/05：FeishuNotifier 失败落日志、watchdog 告警发送失败可见且不影响交易状态；**通知重试明确为非目标** |

### 明确 NOT VERIFIED（不得写成 VERIFIED）

```text
Windows Service install/start/stop            NOT VERIFIED（WP-08）
SCM crash restart                             NOT VERIFIED（WP-08）
Windows reboot recovery                       NOT VERIFIED（WP-08）
Sleep(S3)/wake 行为                           NOT VERIFIED（WP-08）
Task Scheduler 注册的 watchdog                NOT VERIFIED（WP-08）
Feishu 生产侧 E2E（真实 webhook/卡片回调）    NOT VERIFIED（需真实飞书配置）
Live trading                                  NOT VERIFIED（从未声称）
Startup Recovery 接入 serve                   NOT VERIFIED（代码存在，未接线）
```

### strategy_port_v0 定位（WP-06 文档重定位）

> `StrategyPort`（`contracts/strategy_port.py`）是 **experimental / backtest track**：
> 唯一消费者是 `BacktestSpineRunner`（`backtest_spine.py`），
> `execution.strategy_port_v0` 默认 OFF 且两个 config 均为 OFF。
> **Production execution 不经过 StrategyPort**：生产路径是
> `L4 DecisionOrchestrator → TradeIntent → pipeline.propose`。
> 契约、实现与 flag semantics 均不变更。
