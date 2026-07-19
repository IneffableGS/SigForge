# SigForge Quant OS Migration — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan **one work package at a time**. Steps use checkbox (`- [ ]`) syntax for tracking.  
> **Do not** start coding a later Migration Phase before the prior phase Exit checklist passes.

**Goal:** 按 M0→M5 小步将 SigForge 从七层门控流水线演进为可验收的 AI Native Quant OS 运行时（合同脊柱、事件骨干、引擎边界、Plugin Host、AI Evolution），且不削弱 ADR-0002/0005/0008 红线。

**Architecture:** 四平面 + Control；合同脊柱驱动语义；跨平面 EventBus + 平面内 Orchestrator 同步调度；OMS 唯一真相；Plugin Host 统一扩展；AI 只增强认知。实现策略：**先合同与适配器，后行为切换，最后才考虑目录搬迁**。

**Tech Stack:** Python 3.11+、Pydantic v2、现有 `src/sigforge`（Hatchling）、pytest / pytest-asyncio、SQLite persistence、进程内 `InProcessEventBus`。

**权威输入:**

| 文档 | 角色 |
|------|------|
| `docs/architecture/SigForge_Target_Architecture.md` | 目标态 |
| `docs/architecture/SigForge_Migration_Plan.md` | 阶段门禁与回滚 |
| `docs/architecture/SigForge_Gap_Analysis.md` | P0/P1/P2 差距 |
| `docs/adr/0001`–`0012`（Accepted） | Bootstrap 红线 |
| `docs/adr/0201`–`0206`（Proposed→须 Accepted） | Target 决策 |
| `docs/architecture/Phase1_Runtime_Citizens_Plan.md` | ADR-0101–0106 协同 |

## Global Constraints

- **不修改代码以外的本文件义务：** 执行本计划时才改代码；本文本身是规划。
- **Small Changes First / Incremental Evolution**（`development.mdc`）：单 PR 不横跨无关核心模块。
- **禁止：** 一次修改多个核心模块；为架构漂亮大搬迁 `layer*`→`engines/*`；AI/Plugin→Broker 旁路；Event Swarm 下单。
- **流程：** 需求分析 → 架构 → 方案 → ADR → 本计划工作包 → TDD → 编码 → 测试 → Review。
- **完成定义：** 代码完成、测试通过、架构一致、无明显回归、文档更新（含 Gap 状态）。
- **Feature flags：** 交易路径行为切换默认 paper 先、live 后。
- **双叙事：** 逻辑引擎名可先落在 `contracts/` / 新模块；物理包名可暂保留 `layer*`。
- **测试命令基线：** `pytest tests/ -q`（或工作包指定的单测文件）；Windows 下在仓库根、已 `pip install -e ".[dev,...]"`。

### 范围说明（给执行者）

本文件是 **Migration 总控实现计划**。每个工作包（WP）是可独立审查的交付单元；WP 内步骤已按 TDD 意图拆分。若某 WP 在执行时超出单会话容量，先为其另写 `docs/superpowers/plans/YYYY-MM-DD-mN-wpXX-<name>.md` 再编码——**不得**跳过测试与验收。

---

## 文件影响总览（按阶段）

| Phase | 主要 Create | 主要 Modify | 主要 Test |
|-------|-------------|-------------|-----------|
| M0 | 映射/看板文档、ADR 状态更新 | `docs/adr/020*.md`、`docs/adr/README.md`、Gap 追踪表 | 无（文档门禁） |
| M1 | `contracts/*.py` 新合同、`persistence/decision_ledger.py`、`layer4_decision/intent_builder.py` | `contracts/__init__.py`、`supervisor.py`、`pipeline.py`/`oms.py`（适配）、`layer7_evolution/schema.py` | `tests/test_contracts_*.py`、新建 ledger/builder 测试 |
| M2 | `core/events/commands.py`、`core/events/schema_registry.py`、ledger projector | `catalog.py`、`base.py`、`inprocess.py`、`event_store.py`、factory 埋点 | 事件契约/投影测试 |
| M3 | `layer5_execution/portfolio/` 或等价、`risk/exposure.py` 等拆分 | `risk/engine.py`、`pipeline.py`、`oms.py`、`bridge/*`、`approval.py` | policy 序、trading state、OMS 真相测试 |
| M4 | `src/sigforge/plugins/` Host+SDK | 各 `*registry*`、`application/factory.py`、config | Host/manifest/环检测测试 |
| M5 | `layer4_decision/runtime/`、`application/decision_replay.py` | memory、evolution、tools 权限 | runtime/分级/replay 测试 |

---

# M0 — Architecture Foundation

**Depends on:** Governance Phase 0 Exit（已完成）  
**ADRs:** 推动 `0201`–`0206` Accepted；对齐 `0101`–`0106` 规划序  
**Code:** 默认不改运行时

### WP-M0.1: Accept Target ADRs

**Files:**
- Modify: `docs/adr/0201-four-plane-architecture.md` … `0206-oms-execution-separation.md`（Status）
- Modify: `docs/adr/README.md`（索引状态）
- Create: `docs/architecture/migration-board.md`（Gap↔Phase↔ADR 看板）

**Dependencies:** 架构负责人审阅  
**Risks:** 长期 Proposed → 实现漂移  
**Rollback:** Status 改回 Proposed；删除看板文件

- [ ] **Step 1:** 审阅 ADR-0201/0202/0205/0206 与 Target/Constitution 无矛盾  
- [ ] **Step 2:** 将上述 ADR Status 改为 `Accepted`（0203/0204 同步 Accepted 或在看板标注排期）  
- [ ] **Step 3:** 更新 `docs/adr/README.md` Target Architecture 索引状态  
- [ ] **Step 4:** 创建 `migration-board.md`，纳入 Gap P0 全部行  
- [ ] **Step 5:** 提交文档（仅 docs）

### WP-M0.2: Freeze layer↔Engine map & entry gates

**Files:**
- Create or update: `docs/architecture/engine-boundary-map.md`（确认与 Target §2.4 一致）
- Modify: `docs/architecture/SigForge_Gap_Analysis.md`（附录挂 Migration Phase）
- Modify: `docs/architecture/Phase1_Runtime_Citizens_Plan.md`（增加「与 Migration M1/M3 协同」一节，消除命名冲突）

**Dependencies:** WP-M0.1  
**Risks:** 与 Runtime Citizens 计划冲突  
**Rollback:** git revert 文档提交

- [ ] **Step 1:** 冻结映射表（Data=L0+L1 … Execution=L5 bridge/exchange）  
- [ ] **Step 2:** 书面写入 M1 入口条件：禁止多核心并行大改、禁止 `engines/*` 大搬迁  
- [ ] **Step 3:** 登记 ADR-0101–0106 与 M1/M3 依赖序  
- [ ] **Step 4:** M0 Exit 检查单全部勾选

### M0 阶段验收标准

- [ ] ADR-0201、0202、0205、0206 = Accepted  
- [ ] `migration-board.md` 存在且 P0 无孤儿  
- [ ] layer↔Engine 映射可引用  
- [ ] 与 Runtime Citizens 冲突点已消解说明  

**Exit → M1**

---

# M1 — Contract Layer

**Depends on:** M0 Exit；建议 ADR-0103（OMS/OrderCommand）至少 Proposed→推进  
**ADRs:** 0202（脊柱）、0205（AI 边界类型）、0003  
**Gap:** P0-01, P0-05, P0-07, P0-08(v0), P1-01…04（合同层）

### WP-M1.1: Spine contract types (no wiring)

**Files:**
- Create: `src/sigforge/contracts/research.py` — `ResearchEvidence`
- Create: `src/sigforge/contracts/prediction.py` — `Prediction`
- Create: `src/sigforge/contracts/alpha.py` — `AlphaAssessment`
- Create: `src/sigforge/contracts/signal.py` — `SignalBundle`
- Create: `src/sigforge/contracts/policy.py` — `PolicyVerdict`, `RiskVerdict`, `PortfolioSizingResult`
- Create: `src/sigforge/contracts/order_command.py` — `OrderCommand`
- Create: `src/sigforge/contracts/outcome.py` — `Outcome`（多维质量字段）
- Create: `src/sigforge/contracts/ai_output.py` — `AiOutputLevel` (0–3)
- Modify: `src/sigforge/contracts/__init__.py` — 导出
- Test: `tests/test_contracts_spine.py`

**Interfaces:**
- Produces: Pydantic models importable as `from sigforge.contracts...`
- Consumes: existing `TradeIntent`, `Position` patterns in `intent.py` / `position.py`

**Dependencies:** M0  
**Risks:** 类型过大难评审 → 单文件单聚合  
**Rollback:** 删除新文件；恢复 `__init__.py`

- [ ] **Step 1:** 编写 `tests/test_contracts_spine.py`：各合同可构造、关键字段约束（OrderCommand 不含 Broker 调用；Prediction 无 buy/sell 动作枚举）  
- [ ] **Step 2:** `pytest tests/test_contracts_spine.py -v` → FAIL（模块不存在）  
- [ ] **Step 3:** 实现最小 Pydantic 模型（字段对齐 Target §1.3 / §5.4 / Outcome 列表）  
- [ ] **Step 4:** `pytest tests/test_contracts_spine.py -v` → PASS  
- [ ] **Step 5:** 更新 `docs/architecture/ubiquitous-language.md` 术语一行表  
- [ ] **Step 6:** Commit：`feat(contracts): add quant OS spine contract types`

### WP-M1.2: Forecast/Research adapters (read-path only)

**Files:**
- Create: `src/sigforge/contracts/adapters/forecast_to_prediction.py`
- Create: `src/sigforge/contracts/adapters/research_to_evidence.py`
- Test: `tests/test_contract_adapters.py`
- Modify (optional thin): `src/sigforge/layer2_forecast/schema.py`（不改行为，仅文档字符串指向适配器）

**Interfaces:**
- Produces: `to_prediction(forecast: Forecast) -> Prediction`；`to_research_evidence(research) -> ResearchEvidence`
- Consumes: WP-M1.1 types；现有 Forecast/Research

**Dependencies:** WP-M1.1  
**Risks:** 字段丢失 → 适配器单测锁定必填映射  
**Rollback:** 删除 adapters；主路径未切换则无运行时影响

- [ ] **Step 1:** 失败测试：适配器把样例 Forecast 转为 Prediction  
- [ ] **Step 2:** 实现适配器  
- [ ] **Step 3:** PASS + Commit：`feat(contracts): add forecast/research adapters`

### WP-M1.3: TradeIntent Builder (mandatory normalization)

**Files:**
- Create: `src/sigforge/layer4_decision/intent_builder.py` — `TradeIntentBuilder.build(...)`
- Create: `src/sigforge/contracts/intent_source.py` — `IntentSource` enum (`SIGNAL|AI_COUNCIL|HUMAN|EXTERNAL`)
- Modify: `src/sigforge/layer4_decision/agents/supervisor.py` — 委托 Builder（保留 validate）
- Test: `tests/test_intent_builder.py`（新建或扩展现有 supervisor 测试）

**Interfaces:**
- Produces: `TradeIntentBuilder.build(source, payload, ...) -> TradeIntent`
- Consumes: `TradeIntent`；Supervisor 校验结果

**Dependencies:** WP-M1.1  
**Risks:** 破坏现有 analyze → 先委托、行为黄金样例对比  
**Rollback:** Supervisor 内联回退 `to_trade_intent` 旧实现

- [ ] **Step 1:** 测试：不同 `IntentSource` 均经 Builder；无 source 字段失败  
- [ ] **Step 2:** 实现 Builder；Supervisor 调用之  
- [ ] **Step 3:** `pytest tests/test_intent_builder.py tests/test_contracts_intent.py -v`  
- [ ] **Step 4:** Commit：`feat(decision): extract TradeIntentBuilder`

### WP-M1.4: Decision Ledger v0

**Files:**
- Create: `src/sigforge/persistence/decision_ledger.py` — `DecisionLedger.append` / `get_chain`
- Create: `src/sigforge/persistence/decision_ledger_schema.sql`（或内嵌 DDL）
- Modify: `src/sigforge/application/factory.py` 或 `trade_service.py` — paper 路径写 ledger（**仅追加写入**，不改成交逻辑）
- Test: `tests/test_decision_ledger.py`

**Interfaces:**
- Produces: `append(correlation_id, stage, contract_ref, payload)`；`get_chain(correlation_id) -> list[LedgerEntry]`
- Consumes: EventStore/Repository 可选只读补全

**Dependencies:** WP-M1.1  
**Risks:** DB 路径冲突 → 独立 sqlite 文件或表前缀 `decision_ledger_*`  
**Rollback:** 停止写入；表可保留

- [ ] **Step 1:** 测试 append/get_chain  
- [ ] **Step 2:** 实现 SQLite ledger  
- [ ] **Step 3:** paper trade 路径挂最小写入（Intent + OrderResult 阶段）  
- [ ] **Step 4:** `pytest tests/test_decision_ledger.py tests/test_analyze_service.py -q`  
- [ ] **Step 5:** Commit：`feat(persistence): decision ledger v0`

### WP-M1.5: OrderCommand adapter path (flagged)

**Files:**
- Create: `src/sigforge/layer5_execution/order_command_factory.py` — `from_intent_and_policy(...) -> OrderCommand`
- Modify: `src/sigforge/layer5_execution/pipeline.py` — flag `use_order_command` 时经 Command 再调 OMS  
- Modify: `src/sigforge/layer5_execution/oms.py` — 新增 `execute_command(cmd: OrderCommand, ...)`；旧 `execute_intent` 保留并内部可委托  
- Modify: `src/sigforge/core/config/settings.py`（或 yaml）— flag 默认 false  
- Test: `tests/test_order_command_path.py`

**Dependencies:** WP-M1.1；PolicyVerdict 可先用「Risk PASS + 空 Approval stub」合成  
**Risks:** live 误开 flag → 默认 false；仅测 paper  
**Rollback:** flag=false

- [ ] **Step 1:** 测试 flag=true paper：Intent→OrderCommand→OMS mock  
- [ ] **Step 2:** 实现 factory + OMS 重载 + pipeline 分支  
- [ ] **Step 3:** 全量相关执行测试  
- [ ] **Step 4:** Commit：`feat(execution): optional OrderCommand path behind flag`

### WP-M1.6: Outcome schema + evolution bridge

**Files:**
- Modify: `src/sigforge/layer7_evolution/schema.py` — 与 `contracts/outcome.py` 对齐或桥接  
- Modify: evaluation 写入点（定位现有 `EvaluationLedger` 调用）— 填多维字段默认/占位  
- Test: `tests/test_outcome_contract.py`

**Dependencies:** WP-M1.1  
**Rollback:** 新字段 Optional 默认 None

### M1 阶段风险（汇总）

| 风险 | 缓解 |
|------|------|
| 大爆炸换调用点 | 适配器 + flag；主路径默认旧行为 |
| 合同与旧 Forecast 双真理 | 单一适配入口；禁止手改两套字段 |
| 横跨 L4+L5+L7 同 PR | **禁止**；按 WP 顺序合并 |

### M1 阶段验收标准

- [ ] 脊柱合同类型存在且 `tests/test_contracts_spine.py` PASS  
- [ ] Builder 强制规范化；Supervisor 委托  
- [ ] Ledger v0 可按 correlation/trace 查到 Intent→结果链（paper）  
- [ ] OrderCommand 路径 flag 可跑通 paper 单测  
- [ ] Outcome schema 含多维质量字段  
- [ ] `analyze` / `trade --paper` 默认路径无明显回归  
- [ ] 更新 Gap / migration-board  

**Exit → M2**

---

# M2 — Event Backbone

**Depends on:** M1 Exit  
**ADRs:** 0203、0008  
**Gap:** P1-05, P1-06, P1-10, P2-01(v0)  
**Status (2026-07-18):** **DONE** — 细粒度 WP0–WP10 见 `docs/implementation/M2_Event_Implementation_Plan.md`；验收 58 passed；ReplayEngine / Aggregate Runtime / Policy 全序 **未**宣称。

### WP-M2.1: EventType catalog expansion ✅

**Files:**
- Modify: `src/sigforge/core/events/catalog.py`
- Test: `tests/test_event_catalog_spine.py`

**Produces:** 枚举含 `ALPHA_ASSESSED`, `SIGNAL_READY`, `RISK_PRE_PASSED/REJECTED`, `PORTFOLIO_SIZED`, `RISK_POST_*`, `APPROVAL_*`, `ORDER_COMMAND_ISSUED`, 等（与 Target §9.5 对齐）  
**Rollback:** 仅增枚举，消费者未订阅则无害

### WP-M2.2: Event envelope fields ✅

**Files:**
- Modify: `src/sigforge/core/events/base.py` — 可选字段 `correlation_id`, `causation_id`, `schema_version`, `plane`；`trace_id` 保留  
- Modify: `src/sigforge/persistence/event_store.py` — 持久化新字段  
- Test: `tests/test_event_envelope.py`

**Risks:** 旧事件反序列化 → 字段默认空  
**Rollback:** 字段 Optional

### WP-M2.3: Command model (not ledger facts) ✅

**Files:**
- Create: `src/sigforge/core/events/commands.py` — `Command` envelope  
- Create: `src/sigforge/core/events/command_bus.py` 或扩展 application handler 注册表  
- Test: `tests/test_command_event_separation.py` — 断言 Command 不写入 DecisionLedger 事实表  

**Dependencies:** WP-M2.2、M1 Ledger  
**Rollback:** 删除 Command 层，恢复直接调用

### WP-M2.4: Spine emit points (thin) ✅（flag 控 dual-publish；非全 layer 埋点）

**Files:**
- Modify: `application/decision_pipeline.py`（或等价）— forecast/research/council 完成发事件  
- Modify: `layer5_execution/pipeline.py` — risk/approval/command 发事件  
- Test: `tests/test_spine_events_emitted.py`（paper 路径收集 event_type 集合）

**Rule:** 平面内可同步；**完成必发事件**  
**Risks:** 漏发 → 契约测试锁集合  
**Rollback:** 埋点 no-op flag

### WP-M2.5: Ledger projector + Schema Registry v0 ✅

**Files:**
- Create: `src/sigforge/persistence/decision_ledger_projector.py`
- Create: `src/sigforge/core/events/schema_registry.py`
- Modify: factory — 订阅 Bus → Projector  
- Test: `tests/test_ledger_projector.py`, `tests/test_schema_registry.py`

**Failure handling v0:** handler 异常记录 + 跳过（完整 DLQ 可本阶段末或延后）

### M2 阶段风险 / 回滚 / 验收

| 项 | 内容 |
|----|------|
| 风险 | 双路径漏事件；性能回退 |
| 回滚 | 关闭投影订阅；新 EventType 忽略 |
| 验收 | 信封字段就绪；Command≠事实；paper 路径事件集合达标；Registry 可查询；Gap 更新 |

**Exit → M3**

---

# M3 — Engine Boundary

**Depends on:** M2 Exit；ADR-0101/0103/0104 推进 Accepted  
**ADRs:** 0201, 0206, 0005, 0007  
**Gap:** P0-02, P0-03, P0-04, P1-07, P1-11, P1-12

### WP-M3.1: Portfolio Engine v0

**Files:**
- Create: `src/sigforge/layer5_execution/portfolio/engine.py` — `PortfolioEngine.size(intent, context) -> PortfolioSizingResult`
- Create: `src/sigforge/layer5_execution/portfolio/__init__.py`
- Modify: `layer4_decision/agents/portfolio_manager.py` — 文档标明软顾问；不再作为最终 size 真相  
- Move/wrap: `risk/sizing.py` → 由 PortfolioEngine 调用  
- Test: `tests/test_portfolio_engine.py`

**Dependencies:** M1 `PortfolioSizingResult`  
**Rollback:** flag 回退 `compute_order_amount` 直调

### WP-M3.2: Policy sequence wiring

**Files:**
- Modify: `layer5_execution/pipeline.py` —  
  `Risk.pre → Portfolio.size → Risk.post → Approval → OrderCommand → OMS`  
- Modify: `layer5_execution/risk/engine.py` — post 使用 sizing 结果做暴露校验  
- Test: `tests/test_policy_sequence.py`

**Flag:** `policy_spine_v1` 默认 paper 开、live 关直至稳定  
**Rollback:** 旧 Risk+Approval 序

### WP-M3.3: Risk split + explainability

**Files:**
- Create: `layer5_execution/risk/exposure.py`
- Create: `layer5_execution/risk/rules.py`
- Create: `layer5_execution/risk/decision.py`
- Modify: `risk/engine.py` — 门面委托  
- Extend: `RiskVerdict` / reasons → `rule_id` 等  
- Test: `tests/test_risk_explainability.py`

**Rollback:** 保留 facade 同行为

### WP-M3.4: TradingState

**Files:**
- Create: `src/sigforge/contracts/trading_state.py` — enum NORMAL/REDUCING/HALTED  
- Modify: `RiskContext`、CircuitBreaker 集成  
- Test: `tests/test_trading_state.py`

### WP-M3.5: OMS sole truth + Execution boundary

**Files:**
- Modify: `layer5_execution/bridge/*`、`pipeline.py` — Adapter 回执 → OMS 收录后才 Filled  
- Modify: `oms.py` — 明确唯一真相 API  
- Docs: `docs/architecture/engine-boundary-map.md` OMS/Execution Forbidden  
- Test: `tests/test_oms_truth_source.py`（bridge 成功 ≠ filled）

**Rollback:** 保持映射层；关闭严格断言 flag（债务）

### WP-M3.6: Alpha assessment boundary

**Files:**
- Create: `src/sigforge/layer2_alpha/` 或 `layer7_evolution/alpha/assessment_engine.py` — 只产出 `AlphaAssessment`  
- Modify: 调用点与 Prediction 分离  
- Test: `tests/test_alpha_assessment_boundary.py`

### M3 阶段验收标准

- [ ] paper 路径可见完整 Policy 序  
- [ ] PortfolioEngine 边界测试 PASS  
- [ ] Hard Reject 不可覆盖  
- [ ] Explainability 含稳定 rule_id/原因码  
- [ ] Adapter 成功 ≠ Filled  
- [ ] TradingState 三态行为测试 PASS  
- [ ] Gap / board 更新  

**Exit → M4**

---

# M4 — Plugin Host

**Depends on:** M3 Exit；ADR-0204 Accepted；设计见 `M4_Plugin_Host_Design.md`  
**Detailed plan:** `docs/implementation/M4_Plugin_Host_Implementation_Plan.md`  
**Gap:** P1-08, P2-09/10(v0)  
**Approach:** 方案 2 — Host 权威 + 旧 Registry Compatibility Adapter（门面）  
**First migrate:** Research Cognition + Forecast Model  
**Do not change:** M1 Contract / M2 Event / M3 Policy·OMS 已确认边界；禁止提前实现 M5

### M4 Global Constraints（C1 / C2 / C3）

| ID | 约束 |
|----|------|
| **C1** | Flag 开启后 Host 为**唯一** Registry 权威；旧 registry **无独立状态**，仅 Compatibility Adapter；`register`/`discover`/`activate` **必须委托** Host；**禁止**双写、双读、双激活 |
| **C2** | Manifest `permissions` = 申请 ≠ 拥有；Host 在 **activation** 与 **invoke** 校验；永久禁止：Hard Reject 覆盖、Approval 放行、OMS 真相写入、Broker 直连；Execution Adapter Plugin **仅** Execution Engine 可调用 |
| **C3** | 必须完整回滚；`SIGFORGE_PLUGIN_HOST=0` 恢复旧路径；flag=1 时 Host 为**唯一激活入口**；迁移期**禁止第三条**插件加载路径 |

**Deprecate:** 旧门面保留至废弃条件满足（见 `M4_Plugin_Host_Design.md` §6.4）；删除门面须单独可回滚 PR。

### WP-M4.0: Switch skeleton + board

**Files:**
- Modify: `core/config/settings.py` — `plugins.host_enabled`（默认 false）；环境变量 `SIGFORGE_PLUGIN_HOST`
- Modify: `docs/architecture/migration-board.md` — M4 IN PROGRESS
- Test: `tests/test_plugin_host_flag.py` — 默认 0；解析 0/1

### WP-M4.1: Plugin SDK + Manifest

**Files:**
- Create: `src/sigforge/plugins/sdk/base.py` — `BasePlugin`
- Create: `src/sigforge/plugins/sdk/manifest.py` — Manifest schema  
- Create: `src/sigforge/plugins/sdk/validator.py` — 含永久禁止权拒绝  
- Create: `src/sigforge/plugins/sdk/lifecycle.py`  
- Test: `tests/test_plugin_sdk.py`

**Produces:** 合法 Manifest 可解析；含 `risk.hard_reject.override` 等 → 注册级拒绝

### WP-M4.2: Plugin Host core + Tier + Permissions

**Files:**
- Create: `src/sigforge/plugins/host.py` — register/activate/disable/list/invoke_gate  
- Create: `src/sigforge/plugins/tiers.py` — Sandbox Tier 0–3  
- Create: `src/sigforge/plugins/permissions.py` — REQUESTED vs GRANTED；caller_role  
- Test: `tests/test_plugin_host.py`, `tests/test_plugin_permissions.py`

**Rule:** Tier3 无交易决策权；activation + invoke 双阶段鉴权；Execution Adapter 非 Execution Engine → 拒绝

### WP-M4.3: Compatibility + Dependency Resolver

**Files:**
- Create: `src/sigforge/plugins/compatibility.py`  
- Create: `src/sigforge/plugins/resolver.py` — graph、拓扑、环检测  
- Test: `tests/test_plugin_resolver.py`, `tests/test_plugin_compatibility.py`

**Rule:** 环 → 整批拒绝激活（禁止部分 ACTIVE）

### WP-M4.4: Migrate Research + Forecast facades

**Files:**
- Modify: `layer3_research/plugin_registry.py` — flag=1 委托 Host（**无**本地插件状态）；flag=0 旧路径  
- Modify: `layer2_forecast/registry.py` — 同上  
- Modify: `application/factory.py` — Profile 仅经唯一入口装载（Host 或 legacy，由 flag 二选一）  
- Test: `tests/test_plugin_host_research_forecast.py` — 含无双写/无双激活/无第三路径断言  

**Rollback:** `SIGFORGE_PLUGIN_HOST=0` 完整恢复旧 registry 路径  
**Forbidden:** factory 在 flag=1 时直接 `engine.register` 绕过 Host

### WP-M4.5: Catalog placeholder + Exit docs

**Files:**
- Create: `docs/plugins/CATALOG.md` 或 `persistence` 表结构草稿  
- Modify: Gap / migration-board — P1-08、P2-09/10(v0)  
- Test: 可选 Host list API 单测

### M4 阶段验收标准

- [ ] Host 可列出 plugin_id/version/binds_engine/permissions(granted)/tier/state  
- [ ] Research + Forecast 经 Host 激活（flag=1）  
- [ ] 环依赖拒绝；劣质 Manifest 拒绝；永久禁止权拒绝  
- [ ] activation + invoke 鉴权；Execution Adapter 调用方受限  
- [ ] 无 Plugin→Broker / Hard override / Approval 放行 / OMS 真相写  
- [ ] flag=1：旧 registry 无独立状态；无双写/双读/双激活；无第三路径  
- [ ] flag=0：旧路径完整回滚验证通过  
- [ ] 未改 M1/M2/M3 已确认边界；未实现 M5 能力  
- [ ] Gap 更新；Deprecate/废弃条件已文档化  

**Exit → M5**

---

# M5 — AI Evolution

**Depends on:** M4 Exit；ADR-0205  
**Gap:** P0-06(闭环), P1-09, P2-03, P2-11  

> **Superseded for file-level work (2026-07-19):** 下列旧版 WP-M5.1–5.5 骨架编号已被  
> [`docs/implementation/M5_AI_Runtime_Implementation_Plan.md`](../implementation/M5_AI_Runtime_Implementation_Plan.md)  
> （WP0 → WP-M5.1…9 → EXIT）取代。**Phase M5 = DONE**（flags default off）。保留本节仅作历史索引。

### WP-M5.1: Agent Runtime + state machine

**Files:**
- Create: `src/sigforge/layer4_decision/runtime/agent_runtime.py`
- Create: `src/sigforge/layer4_decision/runtime/states.py` — CREATED…REFLECTED  
- Modify: orchestrator 经 Runtime 调 Agent  
- Test: `tests/test_agent_runtime.py`

**Produces:** timeout/retry/cost/trace 字段  
**Rollback:** flag 关 Runtime

### WP-M5.2: AI Output level enforcement

**Files:**
- Modify: Supervisor / Builder — 仅 Level 3 进 Policy  
- Modify: tools registry — 权限等级  
- Test: `tests/test_ai_output_levels.py`

### WP-M5.3: Memory three tiers

**Files:**
- Modify: `layer6_memory/schema.py` — Working/Episodic/Semantic 映射或新枚举  
- Test: `tests/test_memory_tiers.py`

### WP-M5.4: Agent Evaluation → Evolution

**Files:**
- Create: `src/sigforge/layer7_evolution/agent_evaluation.py`
- Modify: evolution 输入管道  
- Test: `tests/test_agent_evaluation.py`  
**Rule:** 优化提案不得自动改 Hard Risk / 直接下单

### WP-M5.5: Decision Replay Engine v0

**Files:**
- Create: `src/sigforge/application/decision_replay.py` — 从 EventStore+Ledger 重建叙事  
- Modify: `cli/trace_cmd.py` 或新 `cli/replay_cmd.py`  
- Test: `tests/test_decision_replay.py`  

**Clarifies:** 叙事重建 ≠ 交易所成交重放；区别于 `replay_backtest` OHLCV 重算

### M5 阶段验收标准

- [ ] Runtime 可观测 timeout/retry/cost/trace  
- [ ] 仅 L3→Supervisor→Builder→Policy  
- [ ] Evaluation 可进入 Evolution 输入  
- [ ] Replay 按 correlation_id 重建 Intent→Policy→Order/Outcome 叙事  
- [ ] AI/RL/Plugin 无 Execution 控制权（测试+审查）  
- [ ] Gap 关闭对应项；migration-board 标记 M5 Exit  

---

## 跨阶段执行纪律

| 规则 | 说明 |
|------|------|
| 一 WP 一 PR | 便于 revert |
| 测试先于实现 | 每个 WP Step 1 先 FAIL |
| 文档同步 | Gap、board、Language Pack、boundary map |
| 红线 CI（建议） | 禁止新增 Broker 调用自 `layer3_*`/`layer4_*`/`intelligence` |
| live 开关 | 行为切换默认 paper 验证 ≥1 个迭代再 testnet |

---

## 依赖关系图

```mermaid
flowchart LR
  M0 --> M1
  M1 --> M2
  M2 --> M3
  M3 --> M4
  M4 --> M5
  ADR020x["ADR-0201..0206 Accepted"] --> M0
  ADR010x["ADR-0101..0104"] --> M3
```

---

## Self-Review（对照 Migration / Target / Gap）

| 要求 | 本计划落点 |
|------|------------|
| M0 Foundation | WP-M0.1–0.2 |
| M1 Contract Spine | WP-M1.1–1.6 |
| M2 Event Backbone | WP-M2.1–2.5 |
| M3 Engine Boundary | WP-M3.1–3.6 |
| M4 Plugin Host | WP-M4.0–4.5（见 `M4_Plugin_Host_Design.md`） |
| M5 AI Evolution | WP-M5.1–5.5 |
| 小步迁移 | 每 WP 独立；flag；禁大搬迁 |
| 文件影响 | 各 WP Files + 总览表 |
| 依赖 | Depends on / ADRs / 图 |
| 风险与回滚 | 各 WP + 阶段表 |
| 验收标准 | 各阶段 Exit checklist |
| P0 Gap | 主要 M1+M3（Ledger/AI 类型 M1，Runtime M5） |

**占位符扫描：** 无 TBD/TODO 实现空洞；可选深化（Fusion 全策略、完整 DLQ）明确标为 M2 末/M5 可选，不阻塞 Exit。

---

## 执行交接

计划已保存至：

`docs/architecture/SigForge_Implementation_Plan.md`

（用户指定路径；覆盖 writing-plans 默认 `docs/superpowers/plans/`。）

**尚未修改任何 Python 代码。**

准备落地时二选一：

1. **Subagent-Driven（推荐）** — 每 WP 新开子代理，WP 间审查  
2. **Inline Execution** — 本会话按 `executing-plans` 批量执行并设检查点  

从 **WP-M0.1** 开始。需要我按哪种方式执行？
