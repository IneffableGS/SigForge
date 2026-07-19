# M5 AI Runtime 实现计划（M5 AI Runtime Implementation Plan）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans，按 **WP0 → WP-M5.1 → … → WP-M5.9 → WP-EXIT** 逐个实现。步骤使用 `- [ ]` 跟踪。  
> **前提:** `docs/architecture/M5_AI_Runtime_Design.md` = **Design Ready**；编码须遵守本文 Global Constraints 与设计 **C-M5-1…27**。  
> **本文性质:** 实现计划（文件级）；**仅当用户明确要求执行本计划时才开始改 `src/`**。  
> **与总控关系:** 本文细化并**取代** `SigForge_Implementation_Plan.md` 中旧版「WP-M5.1–5.5」骨架编号；总控验收仍以 Migration Phase 5 + Design §1.5 为准。

**Goal:** 落地 Agent Runtime、AI Output L0–L3 强制、Memory 三层门面、Evaluation→Evolution（版本化提案 + 受控 Production 流水线）、Decision Flow Replay；全部默认 flag 关闭可回滚；永不获得执行权。

**Architecture:** 方案沿用 Design — Runtime 治理壳包裹 Legacy L4 Pipeline（不替代）；治理以 Runtime Contract + Target L0–L3 为准；Memory Facade + Read/Write Policy；Evolution 只产 Proposal，Production 必须 Proposal→Validation→Approval→Apply；Replay 只读叙事组装（≠ Simulation）。

**Tech Stack:** Python 3.11+、Pydantic v2、pytest / pytest-asyncio、现有 `src/sigforge`（L4/L6/L7、M2 EventStore、M4 Plugin Host）、无新基础设施。

## Global Constraints

- 权威：Accepted ADR-0205（及 0002/0008）> Target §5–§6 / §9.8–§9.9 > **`M5_AI_Runtime_Design.md`** > `SigForge_Migration_Plan.md` Phase 5 > 本文 > 旧 docs / 总控旧 WP 编号。
- **不重新设计架构**；不修改 Design 正文已锁定语义（C-M5-1…27）。
- **不修改** M1 合同红线、M2 Bus 拓扑、M3 Policy/OMS、M4 Host 权威模型（只消费）。
- **严格** WP0 → 5.1 → 5.2 → 5.3 →（5.4 可与 5.3 后并行）→ 5.5 → 5.6 → 5.7 → 5.8（可与 5.5+ 部分并行）→ 5.9 → EXIT；一 WP 一 PR。
- Small Changes First（`development.mdc`）；禁止单 PR 横跨 Runtime + Policy spine + EventBus 拓扑。
- **Feature Flag 默认全关**；依赖图强制（C-M5-24）；禁止自动 Activate（C-M5-23）。
- **禁止提前实现 M6 / Evolution 扩展平台**（见 §Out of Scope）。
- **禁止** `engines/*` 大搬迁；不引入 Kafka/NATS/新 DB；不做 Simulation 引擎。
- 完成定义：代码 + 测试通过 + 架构一致 + 无明显回归 + Gap/migration-board 更新。

---

## 1. Implementation Scope

### 1.1 In Scope（本计划实现）

| 能力 | Design 锚点 | Gap |
|------|-------------|-----|
| AgentRuntime（生命周期 / SM / Timeout / Retry / Cost / Trace） | §2 | P1-09 |
| AI Output L0–L3 强制 + Supervisor/Builder | §3 | P0-06 闭环 |
| MemoryFacade + Read/Write Policy | §4 | — |
| Agent Evaluation → Evolution 输入集 | §5 | P2-11 |
| Evolution 版本化 Proposal + Research/Production 隔离 | §5 | — |
| Controlled Config Pipeline（Validation→Approval→Apply） | §5 / §7.4.1 | — |
| Decision Flow Replay Engine v0 | §6 | P2-03 |
| Flag 依赖图 + Negative Path + Drift 控制接线 | §8 | — |
| Legacy L4/L6/L7 适配（不删包） | §7 | — |

### 1.2 Out of Scope（M5 不涉及 / 禁止提前）

| 非范围 | 说明 |
|--------|------|
| **M6 及以后** | 未在 Migration 定义的下阶段能力一律不做 |
| **Evolution 扩展平台** | AutoML、完整模型市场、无人值守 Production Activate、热改 Hard Risk |
| Simulation / OHLCV backtest 与 Replay 合并 | C-M5-18 |
| 完整 Aggregate / ES Runtime | M2 已延后 |
| `layer*` → `engines/*` 物理大搬迁 | Design Non Goal |
| 重做 M3 Policy/OMS / 默认开 live `policy_spine_v1` | 只消费 |
| 削弱 M4 Host；新增第三套 registry | C-M5-3 |
| Workflow 未 parity 写 live OrderCommand | 双轨纪律 |
| OS 级沙箱 / 远程 Agent 市场 | Design Non Goal |

### 1.3 Legacy vs Target 迁移边界（总则）

| | Legacy | Target（本计划） |
|--|--------|------------------|
| L4 管道 | `agents/*` 实现步骤；**输入来源** | Runtime 治理壳；**不替代**管道（C-M5-20） |
| AI 分级 | `AiOutputLevel` enum 字符串 | `governance_level` L0–L3；enum **仅兼容翻译**（C-M5-6） |
| Memory | `MemoryKind` + `MemoryStore` | `MemoryFacade` 三层；Kind 映射（C-M5-10/20b） |
| Evolution | `ConfigPatch` / `optimizer_auto_apply` | Proposal + Registry + 受控流水线；**禁**直写 live（C-M5-12/21/23） |
| Replay | `by_trace` 原始读 | `ReplayEngine` 叙事；不写事实（C-M5-15） |
| Tools | `intelligence/tools` | flag0 legacy；flag1 Host（C-M5-3） |

**Flag OFF = 恢复对应 Legacy Path**（C-M5-25 R3）；不得半开第三条路径。

---

## 2. Module Mapping（现有目录 → 目标模块）

| 目标模块 | 现有目录 / 文件 | 本计划动作 |
|----------|-----------------|------------|
| AgentRuntime | （缺失）逻辑在 `layer4_decision/orchestrator.py` | **新建** `layer4_decision/runtime/` |
| Legacy Decision Pipeline | `layer4_decision/agents/*`、`json_agents/*` | **保留**；经 Runtime 调度 |
| Supervisor | `layer4_decision/agents/supervisor.py` | **修改**：L3 Candidate 校验 |
| TradeIntentBuilder | `layer4_decision/intent_builder.py` | **修改**：强制 `governance_level`；撤销无条件 ignore |
| AI Output Governance | `contracts/ai_output.py` | **扩展** Target level + Adapter；不删 legacy 枚举 |
| ToolGateway | `intelligence/tools/registry.py` | **新建** gateway；接 Host/legacy |
| MemoryFacade | `layer6_memory/*` | **新建** facade；Store 不变 |
| Agent Evaluator | `layer7_evolution/evaluator.py` | **扩展** EvaluationRecord |
| Reflector | `layer7_evolution/reflection.py` | **修改**：仅写 Episodic |
| Evolution Planner/Registry | `layer7_evolution/service.py`、`optimizer.py` | **新建** registry/proposal；收口 auto_apply |
| Controlled Config Pipeline | （隐含 optimizer_auto_apply） | **新建** 最小流水线 |
| Outcome 桥接 | `contracts/outcome.py`、`layer7_evolution/schema.py` | **消费/填实**；不大改脊柱 |
| ReplayEngine | EventStore `by_trace` | **新建** `persistence/replay/` 或 `application/decision_replay.py` |
| CLI replay | `cli/*` | **新增** 子命令（与 backtest 分离） |
| Settings / Flags | `core/config/settings.py` | **新增** M5 flag 段 + 依赖图校验 |
| Decision Ledger | `persistence/decision_ledger*` | **只读**（Replay/Evaluation）；Replay **不写** |
| Plugin Host | `plugins/*`（M4） | **只消费**（WP-M5.4） |
| EventStore / Schema Registry | `persistence/event_store*`、`core/events/*` | **只消费**（WP-M5.8/5.9） |

---

## 3. Feature Flag 控制点（实现必须锁定）

| Flag | 默认 | 引入 WP | `requires`（依赖图 C-M5-24） | OFF 回滚 |
|------|------|---------|------------------------------|----------|
| `SIGFORGE_AGENT_RUNTIME` / `settings.ai.runtime_enabled` | **false** | WP0 / 5.1 | —（根） | Legacy L4 直调 |
| `SIGFORGE_AI_OUTPUT_GOVERNANCE` | **false** | WP0 / 5.3 | `AGENT_RUNTIME` | M1 ignore level |
| `SIGFORGE_MEMORY_LAYERS` | **false** | WP0 / 5.2 | `AGENT_RUNTIME`（主路径） | 直用 MemoryKind |
| `SIGFORGE_PLUGIN_HOST` | **false**（M4） | 5.4 | 建议与 Runtime 同开增强路径 | legacy tools |
| `SIGFORGE_AGENT_EVALUATION` | **false** | WP0 / 5.5 | `AGENT_RUNTIME` | 旧 Evaluation |
| `SIGFORGE_EVOLUTION_PROPOSE` | **false** | WP0 / 5.6 | `AGENT_EVALUATION`（及 Runtime） | 无提案 |
| `SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE` | **false** | WP0 / 5.7 | `EVOLUTION_PROPOSE`；**从不**自动开 | 不 Activate |
| `SIGFORGE_REPLAY_ENGINE` | **false** | WP0 / 5.8 | 可独立；软依赖 M2 Store | 模块下线 |

**解析：** 单一函数；env `0`/`1` 覆盖 settings；依赖不满足 → 子 flag **强制 OFF** + 警告（不半开）。  
**禁止：** `PRODUCTION_ACTIVATE` 因 Propose 自动打开（C-M5-23）。

---

## 4. Work Packages

### WP0 — 脚手架：Flags / 依赖图 / Negative Path 钩子

**Objective:** 落地 settings、flag 解析、依赖图校验、Negative Path 测试骨架；migration-board M5 → IN PROGRESS；**不改变**默认运行时行为。

**Files/Modules:**
- Create: `src/sigforge/layer4_decision/runtime/flags.py`（或 `core/config/m5_flags.py`）— `resolve_*` + `validate_flag_closure`
- Modify: `src/sigforge/core/config/settings.py` — `AiRuntimeSettings` 段
- Create: `tests/test_m5_flags.py`、`tests/test_m5_negative_paths.py`（骨架/xfail→WP 填实）
- Modify: `docs/architecture/migration-board.md` — M5 IN PROGRESS（仅文档）

**Dependencies:** Design Ready；M4 Exit（Host 可供 5.4 使用）。

**Implementation Steps:**
- [x] Step 1: 写失败测试 — 非法组合（如 Governance 无 Runtime）必须强制 OFF  
- [x] Step 2: 实现 flag 解析与依赖图  
- [x] Step 3: Negative Path 测试文件列出五边（Agent→Broker 等），先断言「无已知旁路」或挂接静态检查入口  
- [x] Step 4: 全 flag=0 烟雾 — `test_m5_flags` + `test_plugin_host_flag`（settings 默认路径无行为漂移）  
- [x] Step 5: 更新 migration-board → M5 IN PROGRESS  

**WP0 Status:** **DONE** (2026-07-19) — 19 M5 tests + M4 flag 回归绿；未启用任何 M5 运行时行为。  

**Tests:** `tests/test_m5_flags.py`；依赖图非法组合；默认全 false。

**Rollback:** 删除/闲置 settings 字段；无运行时行为变更则无需代码回滚。

---

### WP-M5.1 — AgentRuntime 壳 + SM + Timeout/Retry/Cost/Trace

**Objective:** 新建 AgentRuntime；Orchestrator 在 flag=1 时经 Runtime 调度 Legacy 管道步骤；Session/Agent SM 与交易 SM 隔离；可观测 timeout/retry/cost/trace。

**Files/Modules:**
- Create: `src/sigforge/layer4_decision/runtime/__init__.py`
- Create: `src/sigforge/layer4_decision/runtime/agent_sm.py` — Agent / Session 状态枚举与合法迁移
- Create: `src/sigforge/layer4_decision/runtime/session.py` — SessionManager、CostLedger
- Create: `src/sigforge/layer4_decision/runtime/resilience.py` — timeout/retry 策略
- Create: `src/sigforge/layer4_decision/runtime/facade.py` — `AgentRuntime`
- Create: `src/sigforge/layer4_decision/runtime/trace_sink.py` — 桥接 analysis_trace
- Modify: `src/sigforge/layer4_decision/orchestrator.py` — flag=1 委托 Runtime；flag=0 旧路径
- Test: `tests/test_agent_runtime.py`、`tests/test_agent_session_sm.py`

**Dependencies:** WP0。

**Feature Flag:** `SIGFORGE_AGENT_RUNTIME=1`。

**Legacy / Target:** Runtime **不替代** Legacy Pipeline；管道仍为输入来源（C-M5-20）。

**Implementation Steps:**
- [x] Step 1: 失败测试 — ABORTED ⇒ `trade_intent is None`；cost/trace 字段存在  
- [x] Step 2: 实现 SM + Session + Resilience + Facade  
- [x] Step 3: Orchestrator 双路径（flag 分支）  
- [x] Step 4: 测试通过；确认 Session 状态未写入 OMS（Runtime 仅认知会话）  
- [ ] Step 5: 提交本 WP（由用户触发）  

**WP-M5.1 Status:** **DONE** (2026-07-19) — `test_agent_*` + `test_decision_orchestrator` 绿；默认 flag=0 走 Legacy `_analyze_impl`。

**Tests:**
- Session `ABORTED` / 超时 → 无 Intent  
- SM 非法迁移拒绝  
- flag=0 行为与改前等价（黄金样例或现有测试）  
- Runtime 无 OrderCommand / Broker 调用  

**Rollback:** `SIGFORGE_AGENT_RUNTIME=0` → Orchestrator 直调 Legacy Agents；`runtime/` 可闲置。

---

### WP-M5.2 — MemoryFacade + Read/Write Policy

**Objective:** Working/Episodic/Semantic 门面；Kind 映射；Write Policy（C-M5-10）+ Read Policy（C-M5-20b）；Agent 禁写 Semantic。

**Files/Modules:**
- Create: `src/sigforge/layer6_memory/layers.py` — `MemoryLayer` 枚举
- Create: `src/sigforge/layer6_memory/facade.py` — `MemoryFacade`
- Create: `src/sigforge/layer6_memory/policy.py` — caller_role 校验；Read Policy
- Create: `src/sigforge/layer6_memory/kind_map.py` — Kind↔Layer 唯一映射
- Modify: `layer4_decision/orchestrator.py` / Runtime — 召回/Working 写经 Facade（flag=1）
- Test: `tests/test_memory_facade.py`、`tests/test_memory_policies.py`

**Dependencies:** WP-M5.1（主路径 requires Runtime）。

**Feature Flag:** `SIGFORGE_MEMORY_LAYERS=1`（requires `AGENT_RUNTIME`）。

**Legacy / Target:** 底层仍 `MemoryStore`+`MemoryKind`；Facade 为 Target API。

**Implementation Steps:**
- [x] Step 1: 失败测试 — Agent 写 Semantic → 拒绝；Working 跨 session 读 → 空/拒绝  
- [x] Step 2: 实现 mapping + Facade + policy  
- [x] Step 3: Runtime/Orchestrator 接线（flag）  
- [x] Step 4: Semantic 召回不进入 Risk 权威输入（单测/边界断言）  
- [ ] Step 5: 提交  

**Tests:**
- Write Policy 三角色矩阵  
- Read Policy：Working/Episodic/Semantic  
- `MemoryKind.RESEARCH` ≠ `ResearchEvidence`（文档断言或类型隔离测试）  
- flag=0 旧 write/query 可用  

**Status:** Steps 1–4 DONE（2026-07-19）；待用户要求后提交。  
**Rollback:** `MEMORY_LAYERS=0` → 直用 MemoryKind；Facade 闲置。

---

### WP-M5.3 — AI Output L0–L3 强制治理

**Objective:** Target `governance_level`；Legacy enum 仅 Adapter；Supervisor + Builder 强制；固定链路 Candidate→Supervisor→Builder→TradeIntent→Policy；Runtime Gate 不含 Policy。

**Files/Modules:**
- Modify: `src/sigforge/contracts/ai_output.py` — 增加 Target level（或并行枚举）+ `to_governance_level`
- Create: `src/sigforge/layer4_decision/runtime/output_level_gate.py`
- Modify: `src/sigforge/layer4_decision/intent_builder.py` — **校验** level；非 L3 → None  
- Modify: `src/sigforge/layer4_decision/agents/supervisor.py` — 确认 L3 Candidate；通过后才调 Builder  
- Modify: Runtime / Orchestrator — 显式 promote 到 L3；管道完成 ≠ 自动 L3  
- Test: `tests/test_ai_output_governance.py`、`tests/test_intent_builder_governance.py`

**Dependencies:** WP-M5.1；建议 WP-M5.2 已合（非硬依赖）。

**Feature Flag:** `SIGFORGE_AI_OUTPUT_GOVERNANCE=1`（requires `AGENT_RUNTIME`）。

**Legacy / Target:** Legacy enum **不得**作治理判断（C-M5-6）；L3 Candidate ≠ TradeIntent（C-M5-5）。

**Implementation Steps:**
- [x] Step 1: 失败测试 — L2/`TradeDecision` 直送 Policy 失败；非 Builder 不能产出 Intent；缺 level 的 AI 源拒绝  
- [x] Step 2: Adapter + Gate + Builder/Supervisor 强制  
- [x] Step 3: flag=0 保持 M1 ignore 兼容  
- [x] Step 4: Negative：Agent→OrderCommand = 0  
- [ ] Step 5: 提交  

**Tests:**
- G-1…G-10 设计不变量（可表驱动）  
- `if AiOutputLevel.INTENT` 不得单独放行（必须经 governance_level）  
- Runtime Gate 不调用 RiskEngine  

**Status:** Steps 1–4 DONE（2026-07-19）；待用户要求后提交。  
**Rollback:** `AI_OUTPUT_GOVERNANCE=0` → Builder 忽略 level（M1 行为）；登记债务。

---

### WP-M5.4 — ToolGateway ↔ Plugin Host

**Objective:** Tool 调用经 Gateway；flag=1 Host、flag=0 legacy；禁止 Agent invoke Execution Adapter；禁止 Plugin→Risk Override。

**Files/Modules:**
- Create: `src/sigforge/layer4_decision/runtime/tool_gateway.py`
- Modify: Runtime — WAITING_TOOL 经 Gateway  
- Modify:（必要时）`intelligence/tools/registry.py` — 保持 legacy 可调用  
- Test: `tests/test_tool_gateway.py`

**Dependencies:** WP-M5.1；M4 Host 可用。

**Feature Flag:** `SIGFORGE_PLUGIN_HOST`（增强路径）；与 `AGENT_RUNTIME` 合法闭包。

**Legacy / Target:** C-M5-3；Target 终态仅 Host。

**Implementation Steps:**
- [x] Step 1: 失败测试 — 非 Execution Engine 调 adapter → 拒绝；永久禁止权拒绝  
- [x] Step 2: 实现 Gateway 双路径  
- [x] Step 3: Negative：Plugin→Risk Override = 0  
- [ ] Step 4: 提交  

**Tests:** caller_role；flag0/1；无第三路径。

**Status:** Steps 1–3 DONE（2026-07-19）；待用户要求后提交。  
**Rollback:** `PLUGIN_HOST=0` → legacy `ToolRegistry.call`。

---

### WP-M5.5 — Agent Evaluation + Reflector→Episodic

**Objective:** EvaluationRecord 指标集写入 Evolution 输入；Reflector 仅写 Episodic（C-M5-10）；消费 Outcome/Ledger 事实，不用 Memory 当交易事实。

**Files/Modules:**
- Create: `src/sigforge/layer7_evolution/evaluation_record.py`（或扩展 schema）
- Modify: `src/sigforge/layer7_evolution/evaluator.py` — 多维指标 + cost/trace  
- Modify: `src/sigforge/layer7_evolution/reflection.py` — Facade 写 Episodic；`caller_role=reflector|evaluation`  
- Modify: Outcome 桥接路径 — 尽力填质量字段  
- Test: `tests/test_agent_evaluation.py`、`tests/test_reflector_episodic.py`

**Dependencies:** WP-M5.1 + WP-M5.2（Write Policy）。

**Feature Flag:** `SIGFORGE_AGENT_EVALUATION=1`（requires Runtime）。

**Legacy / Target:** 保留 `Evaluation`/`TradeOutcome` 兼容；新记录为 Target 形状。

**Implementation Steps:**
- [x] Step 1: 失败测试 — 指标字段齐全；Reflector 写 Semantic → 拒绝  
- [x] Step 2: 实现 EvaluationRecord + 接线  
- [x] Step 3: Evaluation Gate 钩子（供 Drift / 5.6：无最低质量则不可升 Production）  
- [ ] Step 4: 提交  

**Tests:** 输入集四族指标；C-M5-9（不读 Memory 当成交事实）；flag=0 旧路径。

**Status:** Steps 1–3 DONE（2026-07-19）；待用户要求后提交。  
**Rollback:** `AGENT_EVALUATION=0`；停写新评估段。

---

### WP-M5.6 — Evolution 版本化 Proposal + Registry

**Objective:** 每次新 version；不覆盖生产；只产 EvolutionProposal；Research/Production 分 lane；**不** Apply；**不**直写 Live Config。

**Files/Modules:**
- Create: `src/sigforge/layer7_evolution/evolution_update.py` — 合同模型  
- Create: `src/sigforge/layer7_evolution/evolution_registry.py` — append-only versions  
- Create: `src/sigforge/layer7_evolution/planner.py` — propose only  
- Modify: `layer7_evolution/service.py` / `optimizer.py` — ConfigPatch→Proposal Adapter；禁用直写 live  
- Test: `tests/test_evolution_propose.py`、`tests/test_evolution_registry.py`

**Dependencies:** WP-M5.5。

**Feature Flag:** `SIGFORGE_EVOLUTION_PROPOSE=1`（requires Evaluation+Runtime）。

**Legacy / Target:** `optimizer_auto_apply` **不得**映射为 Activate（C-M5-23）。

**Implementation Steps:**
- [x] Step 1: 失败测试 — propose 不改配置文件/内存 live；新 version 不覆盖旧；Research≠Production 指针  
- [x] Step 2: 实现 Registry + Planner  
- [x] Step 3: Negative：Evolution→Live Config = 0  
- [ ] Step 4: 提交  

**Tests:** C-M5-11…14；touches_hard_risk 提案不可静默生效；无 OMS/Risk 真相写。

**Status:** Steps 1–3 DONE（2026-07-19）；待用户要求后提交。  
**Rollback:** `EVOLUTION_PROPOSE=0`；历史 version 保留只读。

---

### WP-M5.7 — Controlled Pipeline：Validation → Approval → Apply

**Objective:** Production 强制四段流水线；Activate flag 仅允许进入流水线；**禁止自动 Activate**；Apply 后可 rollback 指针；可选 Semantic 受控更新。

**Files/Modules:**
- Create: `src/sigforge/layer7_evolution/controlled_pipeline.py` — validate / approve / apply / rollback  
- Modify: settings — `PRODUCTION_ACTIVATE` 不自动联动 Propose  
- Modify: MemoryFacade — Semantic 写仅 `caller_role=evolution|evaluation` 且经 Apply  
- Test: `tests/test_evolution_controlled_pipeline.py`

**Dependencies:** WP-M5.6。

**Feature Flag:** `SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE=1`（requires Propose；仍须 Approval）。

**Legacy / Target:** 替代/收口 `optimizer_auto_apply` 生产写路径。

**Implementation Steps:**
- [x] Step 1: 失败测试 — Proposal→Apply 短路失败；无 Approval 不 Apply；Activate flag 单独为真但 Propose=0 → 强制 OFF  
- [x] Step 2: 实现四段流水线 + version 指针  
- [x] Step 3: rollback 不修改 EventStore/Ledger/OMS 历史（C-M5-25 R1）  
- [ ] Step 4: 提交  

**Tests:** C-M5-21/23；Research 不可静默升 Production；Apply 发事件（若接 M2）但不经 Replay 激活。

**Status:** Steps 1–3 DONE（2026-07-19）；待用户要求后提交。  
**Rollback:** `PRODUCTION_ACTIVATE=0` + `rollback(to_version)`；指针回退。

---

### WP-M5.8 — ReplayEngine + 版本溯源 + CLI

**Objective:** Decision Flow Replay；只消费 EventStore/Ledger/OMS Projection；不产生 Event、不改 Store、不写 Ledger；Narrative≠Decision；版本 unavailable；与 Simulation/OHLCV 入口隔离。

**Files/Modules:**
- Create: `src/sigforge/persistence/replay/engine.py`（或 `application/decision_replay.py`）
- Create: `src/sigforge/persistence/replay/types.py` — ReplayRequest/Narrative/GapMarker  
- Create: `src/sigforge/persistence/replay/assembler.py` — spine + gaps + provenance  
- Modify: CLI — `replay` 子命令（**禁止**与 `replay_backtest` 混名）  
- Modify: Orchestrator/application — replay 用例编排（只调 Engine）  
- Test: `tests/test_decision_replay.py`、`tests/test_replay_negative.py`

**Dependencies:** M2 EventStore/Schema（软依赖：不足则多 gaps）；不依赖 WP-M5.7。可与 5.5+ 并行。

**Feature Flag:** `SIGFORGE_REPLAY_ENGINE=1`（可独立于 Runtime）。

**Legacy / Target:** 增强 `by_trace` 为叙事；不删旧查询。

**Implementation Steps:**
- [x] Step 1: 失败测试 — 无写 Store/Ledger；缺失 version=`unavailable`；无 CommandBus/Broker 依赖  
- [x] Step 2: 实现 Engine + Assembler  
- [x] Step 3: CLI/API 接线；文档字符串区分三种/四种 replay 词汇  
- [x] Step 4: Negative：Replay→CommandBus = 0  
- [ ] Step 5: 提交  

**Tests:** C-M5-15…19/22；spine_coverage；不重算 Risk/Approval；与 Simulation 类型隔离。

**Status:** Steps 1–4 DONE（2026-07-19）；CLI=`decision-replay`（与 `replay-backtest` / `trace replay` 隔离）；待用户要求后提交。  
**Rollback:** `REPLAY_ENGINE=0` 整模块下线；无事实污染。

---

### WP-M5.9 — 认知事件埋点 + AI Drift 控制接线

**Objective:** 补齐 Candidate/Supervisor 等认知事件（供 Replay）；接线 Runtime Trace、Version Pinning、Evaluation Gate、Replay Validation（C-M5-26）。

**Files/Modules:**
- Modify: Runtime / Supervisor — 发布已注册 EventType（经 M2 Schema Registry）  
- Create: `src/sigforge/layer4_decision/runtime/version_pinning.py` — session refs  
- Modify: Evolution Propose 路径 — Evaluation Gate（未达阈值不可升 Production）  
- Modify: Replay — Replay Validation（gaps/coverage 报告）  
- Test: `tests/test_m5_drift_controls.py`、事件契约测试扩展  

**Dependencies:** WP-M5.1/5.3/5.5/5.6/5.8（可薄实现后补强）。

**Feature Flag:** 随 envelope / 上述 flags；不新增「跳过依赖」开关。

**Implementation Steps:**
- [x] Step 1: 失败测试 — 无 Evaluation 窗口不可 Production promote；Replay coverage 报告  
- [x] Step 2: 埋点 + Drift 四控制最小实现  
- [x] Step 3: 提交  

**Tests:** DRIFT-1…4；事件先注册再发布。

**Status:** DONE（2026-07-19）— cognitive events + DriftControls + VersionPinning + Replay Validation。  
**Rollback:** 停发新事件类型；Gate 可配置为 warn-only（登记债务，Exit 前须强制）。

---

### WP-EXIT — 验收与看板

**Objective:** Migration Phase 5 Exit；Gap/board 更新；全 Negative Path 绿；全 flag=0 回归绿。

**Files/Modules:**
- Modify: `docs/architecture/migration-board.md`、Gap 状态  
- Modify:（可选）`SigForge_Implementation_Plan.md` M5 节指向本文  
- Test: 全量相关套件 + `tests/test_m5_negative_paths.py`  

**Dependencies:** WP-M5.1–5.9。

**Implementation Steps:**
- [x] Step 1: 跑满 §5 Exit / Design §1.5 验收清单  
- [x] Step 2: Negative Path 五边全部硬断言  
- [x] Step 3: Flag 依赖图非法组合全覆盖  
- [x] Step 4: 更新 Gap P0-06 / P1-09 / P2-03 / P2-11；board M5=DONE  
- [x] Step 5: 确认未实现 Out of Scope 项  

**Tests:** 见下节验收矩阵；`tests/test_m5_exit.py`。

**Status:** **EXIT DONE（2026-07-19）** — M5 board = DONE；flags default off。  
**Rollback:** N/A（文档+验证）；若失败则保持 board IN PROGRESS，不宣称 Exit。

---

## 5. 阶段验收矩阵（对齐 Design / Migration）

| 项 | 验证 |
|----|------|
| Runtime timeout/retry/cost/trace | WP-M5.1 |
| 仅 L3→Supervisor→Builder→TradeIntent→Policy | WP-M5.3 |
| Memory 三层 + Read/Write Policy | WP-M5.2 |
| Evaluation → Evolution 输入 | WP-M5.5/5.6 |
| Propose≠Activate；无自动 Activate；四段流水线 | WP-M5.6/5.7 |
| Replay 叙事 + unavailable + 只读 | WP-M5.8 |
| Negative Path 五边 | WP0→EXIT |
| Flag 依赖图 | WP0 |
| AI/RL/Plugin/Evolution/Replay 无执行权 | 全程 |
| 全 flag=0 回归 | 每 WP + EXIT |
| Gap / board | WP-EXIT |

---

## 6. 回滚总原则（C-M5-25）

1. **不修改** EventStore / Ledger / OMS **历史事实**  
2. **不破坏** Contract / Schema  
3. **Flag OFF → Legacy Path**（无第三条半开路径）  

另：不削弱 Hard Risk / AI→Broker 禁令；Production 用 version 指针 rollback。

---

## 7. 实现纪律备忘

| 规则 | 说明 |
|------|------|
| TDD | 每 WP：失败测试 → 最小实现 → 绿灯 → 提交 |
| 一 WP 一 PR | 可审查、可 `git revert` |
| 命令前缀 | 仓库要求使用 `rtk`（若环境可用） |
| 不改 Design | 发现缺口 → 先修订 Design/ADR，再改计划 |
| 不提前 M6 | Out of Scope 清单为硬门禁 |

---

## 附录 A：计划过程记录

- 依据：`M5_AI_Runtime_Design.md`（Design Ready）、Target、Migration Phase 5  
- 对齐 Design §9 WP0 / WP-M5.1–9 / EXIT（取代总控旧 5.1–5.5 编号）  
- **本文仅实现计划；未修改任何业务代码**  

## 附录 B：C-M5 速查（实现门禁）

实现期不得削弱 C-M5-1…27（全文见 Design 附录 B）。关键执行项：C-M5-5/6/10/20/20b/21/23/24/25/26/27。
