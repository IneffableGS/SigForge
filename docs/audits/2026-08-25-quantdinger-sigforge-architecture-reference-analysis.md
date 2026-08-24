# SigForge × QuantDinger — 架构参考与演进研究

- 日期：2026-08-25（Asia/Shanghai）
- SigForge 基线：`master` @ `2fbb11c`（= `origin/master`），当前 Mainline 已收口
  （Final Closure Audit = SAFE_TO_FREEZE / READY，FIX_REQUIRED = NONE）
- QuantDinger 基线：`OpenByteInc/QuantDinger` @ `615d90c`（`VERSION=5.0.17`，
  提交时间 2026-08-24 15:37 +0800，浅克隆）
- 性质：**只读研究**。不修改 SigForge 生产代码。只产出 Architecture Evolution
  Candidates，不产出 Development Backlog。

## 0. 研究纪律与证据标记

本研究遵循两条纪律：

1. 只信真实源码、模块关系、调用关系与实际实现，不信 README 宣传语或功能列表。
2. 每个结论必须落到证据来源；凡无法从真实源码确认的能力，一律标记
   `NOT VERIFIED`，不猜测。

标记约定（贯穿全文）：

- **FACT**：仓库客观事实（HEAD、文件数、代码行、类/函数定义）。
- **SOURCE EVIDENCE**：直接引用的源码/文档片段及其路径。
- **TOOL FINDING**：`rg`/`git`/`Get-Content` 等工具的实测结果。
- **INFERENCE**：从源码推导出的架构判断。
- **HUMAN JUDGMENT**：对比与取舍判断。
- **RECOMMENDATION**：建议（仅记录，不实施）。
- **NOT VERIFIED**：未能从源码确认、或确认不充分的能力。

## 1. 当前 SigForge 事实基线（复用已收口审计）

- **FACT**：四平面 + L0–L7 分层 + 契约脊（MarketSnapshot→…→TradeIntent→
  PolicyVerdict→OrderCommand→Order/Fill/Position→Outcome→EvolutionUpdate）。
- **FACT**：Frozen Zone = layer5_execution（risk/portfolio/approval/oms/safety/
  truth/recovery/exchange/bridge/fallback/submission）+ credential isolation +
  live_preflight + small_live/soak_demo。
- **FACT**：权威单一化——Hard Sizing Truth（PortfolioEngine）、OMS 真相、Venue
  真相、Submission 真相（IntentSubmissionLedger）、Final-flat 真相
  （reconcile_execution）、Approval 权威（ApprovalManager）、Safety 权威。
- **FACT**：首笔 Mainnet round-trip 已闭环（venue+OMS+reconciliation 三方证明）。
- **FACT**：全量测试 4712 passed / 0 failed（本会话前一轮实测）。

以上是本次对比的 SigForge 侧事实，不再重复审计。

## 2. QuantDinger 整体架构重建

### 2.1 产品定位

- **SOURCE EVIDENCE**：`README.md` 标题 "Open-source AI Trading OS"；一句话
  "Turn trading ideas into Python strategies, backtests, paper trading, live
  execution, and monitoring — all in one self-hosted stack."
- **HUMAN JUDGMENT**：定位是面向独立交易者/小团队的自托管 AI 交易操作系统，
  覆盖「AI 研究 → 策略代码 → 回测 → paper/live 执行 → 监控」闭环。与 SigForge
  的「gated multi-agent crypto alpha OS（认知→研究→信号→决策→门控执行→进化）」
  定位高度重叠，但 QuantDinger 更偏「产品化 + 多券商/多市场 + Agent 开放接入」，
  SigForge 更偏「单点 crypto + 治理/认证/可审计的 Alpha 闭环」。

### 2.2 核心运行时拓扑（真实进程模型）

- **SOURCE EVIDENCE**：`README.md` 的 mermaid 图与进程表。
- **FACT**：单一后端镜像由多个容器以不同命令复用：

| 进程 | 职责 |
| --- | --- |
| `migration` | 应用 schema 后退出 |
| `backend` | HTTP、鉴权、校验、durable command 提交（Flask + Gunicorn） |
| `trading-worker` | 策略 runtime、pending orders、券商会话、对账 |
| `scheduler-worker` | 组合/部署/支付/信号调度 |
| `celery-worker` | 有限可重试的 AI/回测/实验/报表/维护任务 |
| `celery-beat` | 周期性 Celery 任务分发 |

- **INFERENCE**：核心工程原则是「HTTP API 不拥有长生命周期 trading/scheduler
  loop」，把长循环放进 trading-worker、把有限任务放进 Celery、把 HTTP 收敛为
  校验+委托。这是 SigForge 目前最值得正视的一个结构性差异（见 §8.2）。

### 2.3 模块划分与数据流（真实目录 + 所有权）

- **SOURCE EVIDENCE**：`docs/architecture/ARCHITECTURE.md` 与
  `MODULE_BOUNDARIES.md` 的「Current Directory Ownership」表。
- **FACT**：`backend_api_python/app` 共 376 个 `.py`（约 5.28 MB），关键模块：

| 目录 | 拥有 | 不得放入 |
| --- | --- | --- |
| `app/routes` | HTTP 解析/鉴权/响应 | 交易 loop、券商规则、长事务 |
| `app/openapi` | schema/导出/标签 | 业务逻辑 |
| `app/services` | 用例编排与领域工作流 | Flask request 对象 |
| `app/services/live_trading` | 券商/交易所适配器 | 策略生命周期/HTTP 响应 |
| `app/data_sources` | 原始行情适配器 | 下单/策略状态 |
| `app/data_providers` | 聚合行情 | 交易决策 |
| `app/config` | 环境配置 | 运行时副作用 |

- **FACT**（主要业务包体量，`.py` 数）：`live_trading` 37、`strategy_v2` 15、
  `grid` 14、`pending_orders` 12、`strategy_runtime` 12、`usdt_payment` 8、
  `execution_streams` 7、`quick_trade` 6、`factors` 4。

### 2.4 数据流与运行时路径（真实）

- **SOURCE EVIDENCE**：`README.md`「Main execution paths」表。
- **FACT**：
  - 同步 API：`app/routes` → `app/services` → DB/cache/行情/交易适配器。
  - Durable strategy command：API route → PostgreSQL command record →
    `trading-worker` → strategy runtime + broker adapter。
  - 有限后台任务：API/Celery beat → job Redis → `app/tasks` → PostgreSQL result。
  - Agent/MCP：MCP client → `mcp_server` → `/api/agent/v1` → 与人类 API 相同的
    service 层。

### 2.5 哪些是真实 runtime，哪些是示例/实验/兼容层

- **FACT（真实 runtime）**：`strategy_v2`（契约编译 + 部署 + runtime）、
  `strategy_runtime`（信号/意图/执行/状态）、`live_trading`（多交易所适配器）、
  `pending_orders`（异步派发）、`grid`（网格引擎）、`agent_v1` + `agent_token_service`
  + `ai_tool_registry`/`ai_skill_registry`（Agent Gateway）。
- **INFERENCE（实验/示例/兼容层）**：`services/bot_scripts`（2 文件，遗留 bot
  脚本运行时）、`services/grid` 与 `strategy_runtime` 并存的双 runtime 属于历史
  演进留下的多路径，与 SigForge 的 `policy_spine_v1`/`use_order_command` 类似。
- **NOT VERIFIED**：`mcp_server` 的完整工具面是否与 `ai_tool_registry` 100% 对齐
  （仅确认二者共存、`agent_v1` 提供 `/api/agent/v1/*` 路由，未逐条对账）。

### 2.6 核心 authority 与状态存储

- **FACT（authority）**：策略生命周期（start/stop/restart/reconcile）经
  `StrategyCommandRepository`（PostgreSQL durable queue）；策略运行时所有权经
  `qd_strategy_runtime_leases`（fencing token）；进程级所有权经 `qd_process_leases`；
  worker 存活经 `qd_worker_heartbeats`；下单幂等经 `pending_orders.idempotency_key`
  唯一索引；Agent 鉴权经 `qd_agent_tokens`（scope/paper_only/限额/allowlist）。
- **FACT（状态存储）**：PostgreSQL 承载所有 durable 状态；两个 Redis 分离
  （cache Redis 可丢弃 vs jobs Redis 持久）。
- **HUMAN JUDGMENT**：QuantDinger 的 authority 是以「数据库行 + 幂等键 + 租约/
  心跳/fencing」表达的分布式所有权；SigForge 的 authority 是以「单一模块 +
  状态机 + 对账」表达的领域真相。两者是不同层级的 authority 概念。

## 3. QuantDinger 工程设计重点分析

### 3.1 StrategyManifest（策略清单/契约）

- **SOURCE EVIDENCE**：`services/strategy_v2/models.py` 定义 `@dataclass(frozen=True)
  class StrategyManifest`，字段：`api_version`、`code_hash`、`strategy_type`、
  `universe`、`subscriptions`、`schedules`、`benchmark`、`handlers`、
  `factor_dependencies`、`fundamental_dependencies`、`warmup_bars`、
  `leverage_allowed`、`max_leverage`、`direction_mode`、`metadata_fields`。
- **SOURCE EVIDENCE**：`contract.py` `compile_strategy_v2(code)` 从源码编译出
  `StrategyManifest`（含 `code_hash` 内容寻址）。
- **SOURCE EVIDENCE**：`deployment.py` 用 manifest 校验部署：杠杆上限、方向模式
  冲突、market type、凭据/交易所映射、runtime config 白名单字段。
- **HUMAN JUDGMENT**：这是一个真实的、不可变的、内容寻址的策略身份 + 能力 +
  依赖 + 生命周期元数据表达。SigForge 当前的 strategy/alpha/candidate 表达被拆
  在 `strategy_engine`、`layer7_evolution/alpha`、`application/readiness` 等多处，
  没有一个单一、不可变、内容寻址的「策略清单」作为权威身份。这是最值得
  SigForge 借鉴的概念之一（分类 ADAPT，见 §8.1）。

### 3.2 ExecutionAdapter（执行适配器）

- **SOURCE EVIDENCE**：`services/live_trading/contracts.py` 定义：
  - `@dataclass(frozen=True) OrderIntent`（symbol/side/quantity/market_type/
    price/pos_side/reduce_only/client_order_id/leverage/margin_mode/post_only/
    quote_amount/…）；
  - `class ExchangeOrderAdapter(Protocol)`（place_market_order / place_limit_order /
    cancel_order / wait_for_fill / query_position）；
  - `signal_to_order_sides`（open_long→buy/long/非reduce；close_long→sell/long/
    reduce_only…）。
- **SOURCE EVIDENCE**：`adapters.py` 实现 `place_market_order` 等；`executors.py`
  `MarketExecutor`/`LimitExecutor` 接受 `ExchangeOrderAdapter`；`pending_order_worker.py`
  与 `strategy_v2/live_execution.py` 使用 `OrderIntent`。
- **FACT（但需谨慎）**：`OrderIntent` 是真实 runtime 类型；但 `contracts.py`
  顶部 docstring 明言 "The concrete REST clients still expose exchange-specific
  methods... the stable domain language the rest of the backend should move
  toward"，即 `ExchangeOrderAdapter(Protocol)` 是目标契约，各券商具体 REST
  client 尚未完全收敛到该 Protocol。属部分实现。
- **NOT VERIFIED**：所有券商适配器是否都已实现 `ExchangeOrderAdapter` 协议（未逐
  个核验 7+ 交易所 × 2 market type）。
- **HUMAN JUDGMENT**：QuantDinger 的 `OrderIntent`/`signal_to_order_sides` 与
  SigForge 的 `TradeIntent → OrderCommand → OMS` 是同一层语义，但 SigForge 的
  契约脊 + OMS + safety/approval 边界更完整、更安全。QuantDinger 的优势只是
  「OrderIntent 作为跨券商归一化输入」这个局部抽象。不建议用其替换 SigForge
  已验证的 OMS/安全边界（分类 REJECT 替换、ADAPT 局部借鉴，见 §8.2）。

### 3.3 Agent Gateway / AI 能力

- **SOURCE EVIDENCE**：`services/agent_token_service.py`：
  - scope 体系 `R/T/C`（C=credentials 仅管理员可发）；
  - `paper_only` 默认 `True`；
  - live 需同时满足 `paper_only=false`（token）且 `AGENT_LIVE_TRADING_ENABLED=true`
    （server）且 `ack_live_trading_risk=true`；
  - `max_order_notional` / `max_daily_notional` 限额；`rate_limit_per_min`；
    `markets` / `instruments` allowlist；`expires_in_days`；`token_hash` 存储。
- **SOURCE EVIDENCE**：`routes/agent_v1/_security.py`：`redact_secrets`（`_SECRET_KEYS`
  黑名单脱敏）、`redact_strategy_row`（exchange_config/trading_config 脱敏）、
  `assert_strategy_code_size`（512 KiB 上限）。
- **SOURCE EVIDENCE**：`services/ai_tool_registry.py`：`ToolDefinition` 带
  `risk_level`（read/write_draft/write_config/runtime_control/trading）、`read_only`、
  `safety`（面向 agent 的安全指令）、`requires`/`produces`。`ai_skill_registry.py`
  `SkillDefinition` 仅允许 `kind=prompt`、显式禁止 `code/script/python/shell/exec/
  webhook` 等可执行字段。
- **HUMAN JUDGMENT**：这是一个 read-only-first、scoped-token、分层 live 授权、
  有 risk_level/safety 标注的 AI 工具边界。这是 SigForge AI capability layer 可以
  借鉴的工程模式（分类 BORROW_CONCEPT，见 §8.3）。但 SigForge 的
  「AI 永不直接下单（ADR-0002/0205）+ 逐笔 HITL approval」是更强的权威边界，
  QuantDinger 的 flag/token 授权不能替代它。

### 3.4 Data / Research / Backtest / Runtime

- **SOURCE EVIDENCE**：`strategy_v2/__init__.py` 同时导出 `StrategyV2BacktestRunner`
  与 `StrategyV2LiveSession`（均来自 `strategy_v2/runtime.py`）。
- **INFERENCE**：QuantDinger 用同一个 StrategyManifest 契约驱动 backtest 与
  live 两条 runtime，做到了「Research→Backtest→Paper→Live 共用契约」。这是真实
  存在的统一抽象（SOURCE EVIDENCE 已确认两个 runner 在同一模块）。
- **SOURCE EVIDENCE**：`services/backtest_execution.py` 仅做 fee/slippage 归一化；
  `services/backtest.py`（`ARCHITECTURE.md` 列为 legacy high-risk 文件）是历史回测
  主实现。
- **HUMAN JUDGMENT**：SigForge 的 `analyze/trade` 主链 vs `workflow bridge_paper`
  旁路 vs `backtest_spine`/`execution_backtest`，存在多套回测/paper 路径。QuantDinger
  的「单契约驱动回测与 live」概念有价值（分类 ADAPT，见 §8.4），但 SigForge 已有
  契约脊 + `SignalBridge`，差距主要是「回测/live 是否严格共享同一 strategy 契约
  身份」，而非缺契约本身。

### 3.5 API / CLI / Service 架构

- **SOURCE EVIDENCE**：`ARCHITECTURE.md` 的 Route Rules / Service Rules / Adapter
  Rules / File Size Guidance。
- **FACT**：路由应「薄」；service 只接纯值、拥有幂等/事务/重试边界；adapter 归一化
  第三方；文件软上限（route 400 / service 800 / adapter 900 / utility 300 行）。
- **SOURCE EVIDENCE**：`ARCHITECTURE.md` 明确列出 High-Risk Legacy Files
  （`trading_executor.py`、`backtest.py`、`ai_chat.py`、`settings.py`、`quick_trade.py`、
  `user.py`、`pending_order_worker.py`、`fast_analysis.py`）。
- **HUMAN JUDGMENT**：QuantDinger 的「薄路由 + service 幂等边界 + 显式 legacy
  文件清单 + 文件行数纪律」是成熟的工程治理，SigForge 的 control/orchestration 层
  （factory/admin/pipeline）可借鉴其「显式文件大小阈值 + 高风险遗留文件清单」这个
  过程纪律（分类 BORROW_CONCEPT，见 §8.5）。但 SigForge 已完成 factory/admin
  拆分，差距已缩小。

### 3.6 Plugin / Extension 架构

- **SOURCE EVIDENCE**：`docs/architecture/EXTENSION_GUIDE.md`。
- **FACT**：QuantDinger 的「扩展」本质是约定 + 适配器注册 + 数据源工厂，不是
  运行时插件宿主：
  - 市场数据源 → `app/data_sources` + `DataSourceFactory` 注册；
  - 交易所/券商 → `app/services/live_trading`（+ `factory.py` 选择）；
  - Agent 工具 → `ai_tool_registry` / MCP 工具；
  - 指标/策略 → Strategy API V2 源码 + 编译。
- **HUMAN JUDGMENT**：QuantDinger 没有 SigForge 那样的 `plugins/` 插件宿主
  （manifest/lifecycle/permissions/resolver）。两者扩展模型不同：QuantDinger 是
  「静态适配器注册 + 源码编译」，SigForge 是「插件宿主 + provider/resolver/factory +
  registry」。SigForge 的 plugins 层在闭源审计中被判定为「宿主动态，但空钩子」，
  是否吸收 QuantDinger 的更扁平、更静态风格需谨慎（分类 RESEARCH_LATER）。

## 4. QuantDinger vs SigForge 系统对比

（QuantDinger Advantage / SigForge Advantage 列只写源码已核验的差异；是否值得
借鉴为 HUMAN JUDGMENT。）

| Dimension | QuantDinger | SigForge | Q 优势 | S 优势 | 是否值得借鉴 |
| --- | --- | --- | --- | --- | --- |
| Architecture | 多进程（API/trading/scheduler/celery） | 单进程 + serve/serve-trading | 进程角色与所有权清晰 | 领域分层清晰（L0–L7） | ADAPT（进程模型） |
| Strategy | StrategyManifest（不可变 content-addressed） | strategy/alpha/candidate 拆分 | 单一清单表达 | 治理/认证闭环 | ADAPT |
| Data | data_sources + data_providers 双层 | layer1_data 多源 | 缓存 key 规范明确 | 与 L1 data gate 一致 | KEEP_CURRENT |
| Research | AI 研究 + 回测 | L2–L3 + R2/R3 研究波 | 产品化快 | 可证伪/认证严谨 | RESEARCH_LATER |
| AI / Agent | scoped token + read-only-first 工具 | 契约脊 + AI 不下单 ADR | 工具边界/risk_level 标注 | 权威边界更强 | BORROW_CONCEPT |
| Execution | OrderIntent + ExchangeOrderAdapter | TradeIntent→OrderCommand→OMS | 归一化输入局部清晰 | 契约+安全更完整 | ADAPT（局部） |
| OMS | pending_orders/grid/strategy_runtime 分散 | 单一 OMS 真相 | 无 | 单一权威 | KEEP_CURRENT |
| Risk | 分散在 account_risk/live_trading | RiskGuard + risk_state 冻结区 | 无 | 硬风险真相单一 | KEEP_CURRENT |
| Portfolio | portfolio_monitor/positions | PortfolioEngine（Hard Sizing） | 无 | 单一 sizing 真相 | KEEP_CURRENT |
| Safety | gate/native_protection/position_ownership | safety/ 冻结区 | 无 | 状态机+kill/flatten 完整 | KEEP_CURRENT |
| HITL | token scope + flag + ack | 逐笔 approval（单胜者） | 部署简单 | 逐笔可审计授权更强 | REJECT（替换） |
| Reconciliation | funding/fill/alpaca 分散对账 | reconcile_execution 单一权威 | 无 | 单一 final-flat 权威 | KEEP_CURRENT |
| Ledger | 各服务 DB 行 | submission/decision/evaluation ledger | 无 | 单一 ledger 权威 | KEEP_CURRENT |
| Evidence | audit log 表（agent_audit） | WORM/FAIL 证据链 | 无 | 不可篡改证据 | KEEP_CURRENT |
| Configuration | 多环境变量 + Settings UI | sigforge.yaml + profile overlay | Settings UI 产品化 | fail-closed 多环境隔离 | KEEP_CURRENT |
| Plugin | 静态适配器 + 源码编译 | plugins 宿主 + resolver | 无宿主复杂度 | 有插件宿主 | RESEARCH_LATER |
| API / CLI | 薄路由 + OpenAPI | api + cli + workflow | OpenAPI 契约导出 | 门控执行 CLI | BORROW_CONCEPT（薄路由纪律） |
| Testing | unit/contract/integration/release_gate | 4712 tests + golden chain | release_gate 分层 | 冻结区契约覆盖 | BORROW_CONCEPT（release gate） |
| Observability | Prometheus/Grafana/Alertmanager 可选层 | metrics + heartbeat | 产品化监控层 | 轻量 | RESEARCH_LATER |
| Extensibility | 多交易所/多券商适配器 | 多环境 + freqtrade bridge | 多券商广度 | 安全深度 | RESEARCH_LATER |

## 5. 第一性原理判断：哪些复杂度值得吸收？

对每个潜在借鉴点，区分四类复杂度来源：

- A. Domain complexity（量化/交易/AI agent 本身不可避免）
- B. Architecture complexity（代码组织方式）
- C. Engineering complexity（技术栈导致）
- D. Product complexity（产品目标不同导致）

| QuantDinger 设计 | 复杂度归因 | 是否 SigForge 必需 |
| --- | --- | --- |
| 多进程 + durable command queue | B + C（分布式部署导致） | 仅当 SigForge 未来需多实例时 |
| 租约/fencing/heartbeat | B + A（多 worker 所有权是真实难题） | 与上述绑定 |
| StrategyManifest | A + B（策略身份是领域必需，清单化是工程选择） | 是，SigForge 缺单一清单 |
| Agent scoped token | A + D（开放接入是产品目标） | 部分，SigForge 更看重权威隔离 |
| 多交易所适配器广度 | D（产品目标不同） | 否，SigForge 是 crypto 单点 |
| Settings UI / OpenAPI 导出 | D（产品化目标） | 否，非核心 |
| 文件大小阈值纪律 | B（纯工程纪律） | 可低成本吸收 |

核心判断（HUMAN JUDGMENT）：QuantDinger 的大部分复杂度来自 D（多券商/多市场/
多租户产品化）和 C（Celery/Redis/Postgres 分布式栈），这些是 SigForge 不需要的。
真正对 SigForge 有长期价值的，是少量 B/A 类设计：durable command + 租约/fencing、
StrategyManifest、Agent 只读优先工具边界、显式幂等契约、文件/模块边界纪律。

## 6. SigForge 当前架构 Gap Analysis（基于收口审计重新判断）

1. 已足够成熟、不需要动的：Frozen Zone 全部（risk/portfolio/approval/oms/
   safety/truth/recovery/exchange/bridge/fallback/submission）、credential
   isolation、live_preflight、contract spine、ledger/reconciliation/evidence 权威。
2. 存在长期演进空间的：
   - 单进程/单实例执行模型（无多 worker 所有权）——与 QuantDinger 有关；
   - 策略身份/能力清单是隐式拆分（strategy vs alpha vs candidate）——与
     QuantDinger 的 StrategyManifest 有关；
   - AI 能力层边界（只读优先工具 + risk_level 标注）欠正式化——与 QuantDinger
     Agent Gateway 有关；
   - 幂等/并发契约是散点（single-flight、approval replay）而非成文契约——
     与 QuantDinger 的 CONCURRENCY_MODEL 有关；
   - control/orchestration 层复杂度（factory/admin/pipeline 已拆一次）——与
     QuantDinger 的薄路由/文件阈值纪律有关。
3. QuantDinger 提供有价值参考的：§3.1（Manifest）、§3.2（OrderIntent 局部）、
   §3.3（Agent 工具边界）、§3.5（文件/路由纪律）、进程模型与租约/fencing。
4. QuantDinger 反而不适合 SigForge 的：多券商适配器广度（D 类）、flag/token
   授权替代逐笔 HITL、分散对账替代单一 reconciliation 权威。
5. 应保持独立、不得合并的边界（SigForge 宪法级保护）：
   Safety Boundary、HITL Authorization、OMS Authority、Venue Truth、Ledger
   Authority、Reconciliation Authority、Evidence Authority、Execution Truth。
   任何借鉴都不得削弱这些边界。

## 7. 候选架构能力分类

| 候选 | 分类 | 理由 |
| --- | --- | --- |
| 进程角色 + durable command queue + 租约/fencing | ADAPT | 分布式所有权是真实难题；但 SigForge 当前单实例无需；须按 SigForge 契约/安全重设计 |
| StrategyManifest | ADAPT | 策略身份/能力/依赖/生命周期清单真实价值高；须与 SigForge alpha/candidate 治理融合，不得破坏 R2/R3/22bps 语义 |
| Agent 只读优先工具边界（risk_level/safety） | BORROW_CONCEPT | 借思想（read-only-first + 显式风险标注），不复制；不得削弱「AI 不下单 + 逐笔 HITL」 |
| 显式幂等/并发契约 | ADAPT | 借其「成文 + 测试化」纪律，落到 SigForge 既有 single-flight/approval replay 上 |
| 文件大小阈值 + 高风险遗留文件清单 | BORROW_CONCEPT | 低成本过程纪律 |
| OrderIntent 归一化 | ADAPT（局部） | 借「单一 order intent 输入」思想；但 SigForge 契约脊已更完整 |
| 多交易所/多券商适配器广度 | REJECT | 产品目标不同，且会稀释 crypto 安全深度 |
| flag/token 授权替代逐笔 HITL | REJECT | 与 SigForge 治理/审计模型冲突 |
| 分散对账替代单一 reconciliation | REJECT | 会削弱 Evidence/Reconciliation 单一权威 |
| OpenAPI 导出 / Settings UI | RESEARCH_LATER | 产品化方向，非核心，证据不足 |
| Prometheus/Grafana 监控层 | RESEARCH_LATER | 可选，非架构核心 |
| 插件宿主 vs 静态适配器注册 | RESEARCH_LATER | 两者模型差异大，需更多证据 |

## 8. 特别寻找的架构提升（源码证据支持）

### 8.1 StrategyManifest / CapabilityManifest —— 存在，值得 ADAPT

- SOURCE EVIDENCE：见 §3.1。
- 判断：能改善 SigForge 的策略身份（单一不可变、内容寻址）、版本、能力、
  参数、依赖、生命周期、治理元数据表达。
- 约束：不得替代或绕过 SigForge 的 alpha/candidate/certification 治理；
  只能作为「策略身份清单」这一层，向下对齐 TradeIntent 契约脊。

### 8.2 ExecutionAdapter —— 局部 ADAPT，绝不合并安全边界

- SOURCE EVIDENCE：见 §3.2。
- 判断：`OrderIntent`/`signal_to_order_sides` 是「策略→意图→执行」的干净输入
  归一化，但 SigForge 已有 `TradeIntent→PolicyVerdict→OrderCommand→OMS`。
- 约束：只可借鉴「单一 order intent 输入」思想；不得绕过 Safety/OMS/Ledger/
  Reconciliation；不得用 QuantDinger 的分散适配器替换 SigForge 的单一 OMS 真相。

### 8.3 Agent Gateway —— 值得 BORROW_CONCEPT

- SOURCE EVIDENCE：见 §3.3。
- 判断：可形成「AI Agent → 只读/受限工具 → 治理 → 人工审批 → TradeIntent」
  的更清晰边界，尤其 `risk_level`/`read_only`/`safety` 标注值得吸收。
- 约束：SigForge 的「AI 永不直接下单 + 逐笔 HITL」是更强的权威隔离，应保留；
  QuantDinger 的 token/flag 授权是补充，不是替代。

### 8.4 Runtime / Research Separation —— 局部 ADAPT

- SOURCE EVIDENCE：`strategy_v2` 同时驱动 backtest 与 live。
- 判断：「同一策略契约驱动回测与 live」有价值。SigForge 已有契约脊 +
  SignalBridge，但「单一策略身份清单贯穿回测/paper/live」的显式性可加强。
- 约束：不得破坏 SigForge 的 R2/R3 研究边界与 22bps 门。

### 8.5 Plugin / Provider Architecture —— RESEARCH_LATER

- 判断：QuantDinger 用「静态适配器注册 + 源码编译」替代 SigForge 的
  「plugins 宿主 + resolver/factory/registry」。是否值得收敛 SigForge 的
  resolver/provider/factory/adapter/registry 历史复杂度，证据尚不足，不能为了减少
  类数量而合并安全边界。留待后续研究。

## 9. 潜在收益评估（仅对值得借鉴的 5 项）

| Problem | SigForge 现状 | Q 做法 | 为何更好 | 所需改造 | 安全影响 | 复杂度影响 | 迁移成本 | 收益 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 多进程所有权 | 单进程 + single-flight ledger | durable command queue + 租约/fencing/heartbeat | 可安全扩展到多 worker | 重（引入队列/租约） | 中（须重设计） | 增 | 高 | MEDIUM |
| 策略身份清单 | strategy/alpha/candidate 拆分 | StrategyManifest | 单一不可变身份 | 中 | 低 | 降 | 中 | HIGH |
| AI 工具边界 | 契约脊 + AI 不下单 | read-only-first + risk_level 标注 | 边界更显式 | 低 | 低（不弱化 HITL） | 持平 | 低 | MEDIUM |
| 幂等/并发契约 | 散点 single-flight/approval | 成文 + 测试化契约 | 可维护性 | 低 | 低 | 降 | 低 | HIGH |
| 文件/路由纪律 | factory/admin 已拆 | 文件阈值 + legacy 清单 | 过程治理 | 低 | 无 | 降 | 低 | MEDIUM |

## 10. 关于不形成开发 backlog（强制）

本任务不创建 Wave / Sprint / implementation task / refactor task / migration
task / issue / PR / code change。不修改 Safety Gate、HITL、OMS、Protection、
Reconciliation、Ledger、Evidence、REAL_TRADING_ELIGIBLE、CERTIFIED_CANDIDATE、
R3、P5。只输出 Architecture Evolution Candidates。

## 11. Architecture Evolution Matrix

| Candidate | Source Evidence | SigForge Problem | Proposed Concept | Classification | Benefit | Cost | Risk | Priority |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Durable command + lease/fencing | strategy_command_repository.py | 单实例执行，无多 worker 所有权 | DB 命令队列 + 租约/fencing/heartbeat | ADAPT | MEDIUM | HIGH | MEDIUM | P2 |
| StrategyManifest | strategy_v2/models.py | 策略身份/能力/依赖隐式拆分 | 单一不可变 content-addressed 清单 | ADAPT | HIGH | MEDIUM | LOW | P1 |
| Read-only-first agent tools | ai_tool_registry.py / agent_token_service.py | AI 工具边界欠正式化 | risk_level/read_only/safety 标注工具注册 | BORROW_CONCEPT | MEDIUM | LOW | LOW | P1 |
| Idempotency/concurrency contract | CONCURRENCY_MODEL.md | 幂等契约散点 | 成文 + 测试化的幂等/claim-before-work/状态机 | ADAPT | HIGH | LOW | LOW | P1 |
| Module/file-size hygiene | ARCHITECTURE.md | control 层复杂度 | 文件阈值 + 高风险遗留清单 | BORROW_CONCEPT | MEDIUM | LOW | NONE | P2 |
| OrderIntent normalization | live_trading/contracts.py | 已有更完整契约脊 | 单一 order intent 输入 | ADAPT（局部） | LOW | LOW | LOW | P3 |
| Release-gate test tier | tests/release_gate | 冻结区契约测试已强 | 分层 release-gate | BORROW_CONCEPT | MEDIUM | LOW | LOW | P2 |
| Multi-broker adapter breadth | live_trading 37 files | 无此需求 | 多券商适配器 | REJECT | — | — | — | P3 |
| flag/token HITL replacement | agent_token_service.py | 已有逐笔 HITL | token+flag 授权 | REJECT | — | — | — | P3 |
| OpenAPI/Settings UI/monitoring | openapi + ops | 产品化方向 | 契约导出/监控层 | RESEARCH_LATER | — | — | — | P2 |

Priority 语义：P0 = 不建议现在做；P1 = 值得下一阶段重点评估（非立即开发）；
P2 = 中长期考虑；P3 = 不值得引入。

## 12. 最终结论（回答 12 问）

1. 最值得学习的 3–5 个设计：① StrategyManifest（单一不可变策略清单）；②
   durable command queue + 租约/fencing/heartbeat（分布式所有权）；③ read-only-first
   agent 工具边界（risk_level/safety）；④ 显式幂等/并发契约；⑤ 文件大小阈值 +
   高风险遗留文件清单。
2. SigForge 已做得更好的：逐笔 HITL 授权（单胜者防重放）、Frozen Zone + ADR
   治理、reconciliation/ledger/evidence 单一权威、alpha/candidate/certification 闭环、
   多环境 fail-closed 凭据隔离、WORM/FAIL 证据。
3. 不适合 SigForge 的 QuantDinger 思想：多券商适配器广度、flag/token 授权替代
   逐笔 HITL、分散对账替代单一 reconciliation、为产品化引入 Celery/Redis 分布式栈。
4. SigForge 当前最大架构短板：单进程/单实例执行模型（无多 worker 所有权）；
   其次是策略身份清单隐式拆分、AI 工具边界欠正式化。
5. 与 QuantDinger 无关的短板：control/orchestration 层历史复杂度（factory/admin/
   pipeline，已在收口前拆过一次）——这是 SigForge 自身演进遗留，QuantDinger 的
   `trading_executor.py`/`backtest.py` 同样存在类似 legacy 文件。
6. 是否存在值得建立的 StrategyManifest：是（ADAPT，P1）。价值高、风险低。
7. 是否存在值得建立/强化的 ExecutionAdapter：局部是（ADAPT 局部，P3）。
   SigForge 已有更完整契约脊，只值得借鉴「单一 order intent 输入」，绝不替换 OMS。
8. 是否存在值得建立的 Agent Gateway：是（BORROW_CONCEPT，P1）。借 read-only-first
   + risk_level 标注，不复制 token/flag 授权，不弱化逐笔 HITL。
9. 是否存在值得统一的 Research/Runtime abstraction：部分（ADAPT，P2）。「单契约
   驱动回测与 live」概念有价值，但 SigForge 已有契约脊，改造须谨慎。
10. 是否存在值得重新整理的 Provider/Resolver/Factory 边界：是（RESEARCH_LATER）。
    证据不足，且不得为减少类数量而合并安全边界。
11. 哪些改进能真正降低长期维护成本：StrategyManifest、显式幂等契约、文件/路由
    纪律（三者均为 LOW 风险 + 降复杂度）。
12. 哪些优化只是为了架构漂亮、应拒绝：把 flag/token 授权替换逐笔 HITL、把
    分散适配器替换单一 OMS/reconciliation、引入 Celery/Redis/Postgres 分布式栈仅为了
    「看起来现代化」、为统一而合并 Safety/OMS/Ledger/Reconciliation/Evidence 边界。

## 13. 最终判定块

```text
QUANTDINGER_REFERENCE_VALUE =
  MEDIUM

TOP_5_BORROWABLE_CONCEPTS =
  1. StrategyManifest (immutable, content-addressed strategy identity/capability/dependency/lifecycle)
  2. Durable command queue + lease/fencing/heartbeat (distributed ownership)
  3. Read-only-first agent tool boundary (risk_level / read_only / safety annotations)
  4. Explicit idempotency / concurrency contract (idempotency keys, claim-before-work, state machines)
  5. Module boundary + file-size hygiene (thin routes, legacy-file list)

SIGFORGE_ALREADY_STRONGER =
  Per-approval HITL (single-winner, replay-safe); Frozen Zone + ADR governance;
  single-authority reconciliation/ledger/evidence; alpha/candidate/certification
  loop (R2/R3/22bps); fail-closed multi-env credential isolation; WORM/FAIL evidence

REJECTED_CONCEPTS =
  Multi-broker adapter breadth; flag/token authorization replacing per-approval HITL;
  scattered reconciliation replacing single reconciliation authority;
  Celery/Redis/Postgres distributed stack introduced for "modernization" only

ARCHITECTURE_GAPS =
  Single-process/single-instance execution (no multi-worker ownership);
  implicit split of strategy identity (strategy vs alpha vs candidate);
  under-formalized AI tool boundary; scattered idempotency/concurrency contract

P1_EVOLUTION_CANDIDATES =
  StrategyManifest (ADAPT); Read-only-first agent tools (BORROW_CONCEPT);
  Explicit idempotency/concurrency contract (ADAPT)

IMMEDIATE_CODE_CHANGE =
  NONE

PRODUCTION_CODE_CHANGED =
  NO

CURRENT_MAINLINE_STATUS =
  UNCHANGED

SAFE_TO_FREEZE_CURRENT_MAINLINE =
  YES
```

## 14. 证据清单与命令

```text
# SigForge 侧基线
git rev-parse HEAD                              # 2fbb11c（= origin/master）
git diff --name-only -- src/ config/ tests/     # 0（生产代码未改）

# QuantDinger 侧（仓库外临时目录 %TEMP%\qd_research\qd）
git ls-remote https://github.com/OpenByteInc/QuantDinger.git HEAD  # 615d90c
git clone --depth 1 ... qd
Get-Content VERSION                              # 5.0.17
rg -n "manifest|OrderIntent|ExchangeOrderAdapter|signal_to_order_sides" backend_api_python/app
Get-Content backend_api_python/app/services/strategy_v2/models.py
Get-Content backend_api_python/app/services/live_trading/contracts.py
Get-Content backend_api_python/app/services/strategy_command_repository.py
Get-Content backend_api_python/app/services/agent_token_service.py
Get-Content backend_api_python/app/services/ai_tool_registry.py
Get-Content backend_api_python/app/routes/agent_v1/_security.py
Get-Content docs/architecture/{ARCHITECTURE,MODULE_BOUNDARIES,CONCURRENCY_MODEL,EXTENSION_GUIDE}.md
```

## 15. 合规声明与结束条件

本任务未修改 SigForge 生产代码、config、contracts、Safety Gate、HITL、OMS、
Protection、Reconciliation、Ledger、Evidence、REAL_TRADING_ELIGIBLE、
CERTIFIED_CANDIDATE、R3、P5。QuantDinger 源码被 clone 到仓库外临时目录
（`%TEMP%\qd_research\qd`），未污染 SigForge 工作区。本报告是唯一交付物。

不开始实现任何建议。不创建新 Wave。不创建 backlog。不因为发现架构机会而认为
当前 Mainline 不完整——当前 Mainline 已收口，SAFE_TO_FREEZE_CURRENT_MAINLINE =
YES。本任务的目的仅是判断 QuantDinger 是否提供真正有价值、可验证、值得吸收的
设计思想；结论为 MEDIUM 参考价值 + 3 个 P1 候选（仅评估，不实施）。
