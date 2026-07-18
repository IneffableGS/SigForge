# M5 AI Runtime 设计（AI Runtime / Evolution Design）

> **阶段:** M5 AI Evolution（Runtime 为本文主叙事；含 Evaluation / Evolution / Replay）  
> **日期:** 2026-07-18  
> **状态:** **Design Ready** — §1–§9 完整；§2–§8 含确认约束并锁定；可进入 Implementation Plan  
> **依据:** `SigForge_Target_Architecture.md` §5–§6 / §9.8–§9.9、`SigForge_Migration_Plan.md` Phase 5、`M1_Contract_Design.md`、`M2_Event_Design.md` §8、`M3_Engine_Boundary_Design.md`、`M4_Plugin_Host_Design.md`、ADR-0205（Accepted）  
> **代码变更:** 本文**不修改代码**；实现须另走 ADR（若需）→ Implementation Plan → TDD  
> **裁决顺序:** Accepted ADR > Constitution / spine / lifecycle > Target > 本文 > 旧 docs  

---

## 1. Scope Definition

### 1.1 Objective

M5 补齐 **AI Runtime / 评估 / 演进闭环** 与 **Decision Flow Replay**，使 Outcome → Evolution 可运营，且 **永不获得执行权**。

本阶段 Exit 时，运行时必须成立：

1. **Agent Runtime（v0）** — 生命周期、Context、Tool 调用、Timeout / Retry、Cost tracking、Execution trace  
2. **Agent State Machine** 与 AI Output **L0–L3 强制治理**（接 M1 类型；仅 L3 经 Supervisor + TradeIntent Builder 进入 Policy）  
3. **Memory 语义对齐** — Working / Episodic / Semantic（映射既有 `layer6_memory`，不大爆炸重写）  
4. **Agent Evaluation → Evolution 输入** — Evidence 质量、Recommendation 贡献、Outcome 相关性、Cost 效率可写入演进输入集  
5. **Evolution / Optimization（受控）** — 消费完整多维 Outcome；产出优化提案 / `EvolutionUpdate`；**禁止**直接下单或热改 Hard Risk  
6. **Replay Engine（v0）** — 兑现 M2 §8 契约：`Historical Event Stream → Decision Flow Replay`（审计/调试叙事；≠ 交易所重放 / ≠ OHLCV 回测）  

Gap 关闭目标（看板）：`P0-06`（闭环）、`P1-09`、`P2-03`、`P2-11`；可选 P2（What-if / Fusion / Feature Engine）不阻塞 Exit。

**一句话：** 在 M1–M4 已冻结的合同 / 事件 / Policy·OMS / Plugin Host 之上，增强 Cognition / Evolution 可运营性；脊柱与执行红线不变。

---

### 1.2 Non Goals

M5 **明确不做**（或仅文档/接口预留、不计入 Exit）：

| 非目标 | 说明 |
|--------|------|
| 修改 M1 合同字段语义 / Builder 红线（R-P1-* / R-P2-*） | 只消费与填实运营字段 |
| 重设计 M2 Bus 拓扑、完整 DLQ、分布式 EventBus、Aggregate Runtime / ES 框架 | Replay 只读 Store；不实现完整 ES rehydrate |
| 削弱或改写 M3 Policy 全序、Risk 三件套、OMS 唯一真相、TradingState | Evolution / Agent 不得旁路 |
| 削弱 M4 Host 唯一权威或新增第三套 registry | Tools/Agent 经 Host；禁止旁路装载 |
| `layer*` → `engines/*` 物理大搬迁 | 双叙事继续；可选薄重导出非 Exit 条件 |
| Agent Swarm 无编排下单 / AI·Plugin·RL 直连 Broker | 永久红线 |
| Replay 触发 live Command / 触达 Broker / 比特级重放交易所 | 三种 replay 词汇保持分离（M2 §8.1） |
| Evolution 自动直播改 Hard Risk / Approval / OMS 真相 | 仅提案 + 人工/门禁生效 |
| OS 级沙箱、远程 Agent 市场、任意代码热加载 | 权限靠 M4 Tier + Runtime 策略 |
| Workflow 未 parity 写 live `OrderCommand` | 双轨纪律不变 |
| 以超低延迟撮合内核为产品中心 | Target 非目标 |
| live 默认打开高成本 Agent Runtime | paper / analyze 优先；超时偏失败安全 |

---

### 1.3 Dependency from M1–M4

```
M1 Contract → M2 Event → M3 Engine Boundary → M4 Plugin Host → M5 AI Runtime / Evolution
```

硬依赖（Migration）：

- M2 关键事件与 Store 查询未就绪 → Replay **仅能降级**（不得宣称审计级叙事完成）  
- M4 Host 未 Exit → **禁止**再为 Agent/Tools 新建互不相认的 registry 权威  

| 前置阶段 | M5 依赖的冻结资产 | M5 立场 |
|----------|-------------------|--------|
| **M1** | 脊柱合同；`TradeIntentBuilder`；`AiOutputLevel` L0–L3 **类型**；多维 `Outcome` schema；Ledger v0 键 / `correlation_id`；Intent 多源 | **消费并强制执行** L0–L3；填实 Outcome 质量字段运营路径；不改合同红线 |
| **M2** | `EventEnvelope`；EventStore 按 correlation/aggregate 有序读；Schema Registry；Projector；**Replay 契约**（`ReplayRequest` / `ReplayNarrative`） | **实现** ReplayEngine；发 Event 走既有 Bus；Command 不入 Replay 事实流（默认） |
| **M3** | Policy 全序；Portfolio 硬 sizing；OMS 真相；Hard Reject；Adapter≠Filled；TradingState | **只读对齐**；Intent 一律进既有 Policy；Evolution 无执行权 |
| **M4** | Plugin Host；SDK；Tier；权限双阶段；永久禁止权；Research/Forecast 门面模式 | Agent/Tool **经 Host** 激活与 invoke；Event Publisher 经 Host gate |

可选深化（不阻塞 Exit，依赖上述基座）：

- Risk What-if（M3 Risk 边界上的只读仿真）  
- Fusion 策略插件 / Feature Engine 独立（Prediction 内部可演化边界）  

---

### 1.4 Boundary Constraints

#### 1.4.1 永久红线（M5 不可削弱）

- AI / Agent / RL / Plugin / Evolution / Replay **不得**直连 Broker  
- **不得**覆盖 Hard Reject、伪造 Approval、写入 Order / Position / Fill 真相  
- **不得**在无 Policy 的路径上生成可执行 `OrderCommand`  
- Agent / Tool / MCP **不得**直接产生 Order / OrderCommand / Exchange 调用  
- Soft Advisor（AI Risk/Portfolio 建议）≠ Hard Risk / Portfolio Engine  
- Execution Adapter 成功 **≠** Filled（OMS 仍唯一真相）  

#### 1.4.2 AI 决策段强制路径

```
Agents（≤ L2 = Proposal，不进 Policy）
  → 仅 L3 候选
  → Supervisor（强制）
  → TradeIntent Builder（强制）
  → Policy（M3 全序）
  → OrderCommand → OMS → Execution
```

| Level | 名称 | 是否进 Supervisor + Builder + Policy |
|-------|------|--------------------------------------|
| 0 | Observation | 否 |
| 1 | Evidence | 否 |
| 2 | Proposal | 否 |
| 3 | TradeIntent（候选） | **是** |

#### 1.4.3 Runtime / Evolution / Replay 职责边界

| 组件 | 允许 | 禁止 |
|------|------|------|
| **Agent Runtime** | 调度 Agent；管 Context/Tool/Timeout/Retry/Cost/Trace；发布认知面 Event | 持有仓位真相；跳过 Supervisor/Builder；dispatch 下单 Command |
| **Memory** | 三层读写服务 Runtime / Evaluation | 成为第二本成交账；绕过 Policy 写执行状态 |
| **Agent Evaluation** | 产出演进输入指标 | 自动放行交易；改 Hard 规则 |
| **Evolution / Optimization** | 消费 Outcome；产出提案 / `EvolutionUpdate` | 直接下单；热改 Hard Risk；旁路 OMS |
| **Replay Engine** | 只读重建 Intent→Policy→Order/Outcome 叙事；标记 `gaps` | live CommandBus；触达 Broker；脑补缺失 OrderCommand |

#### 1.4.4 与 M1–M4 的接口纪律

| 边界 | 约束 |
|------|------|
| → M1 | 输出须映射既有合同；Prediction 仍无 BUY/SELL；requested vs authorized 不合并 |
| → M2 | 领域事实经 EventBus；Ledger 只认 Event/投影；EventStore 不可变 |
| → M3 | 所有交易意图经 Policy 序；Hard Reject 后不得出 OrderCommand |
| → M4 | 插件装载无第三路径；永久禁止权在 Manifest 即拒；Execution Adapter 仅 Execution Engine invoke |

#### 1.4.5 范围切片纪律（`development.mdc`）

- Small Changes First；feature flag 默认可回滚（paper / analyze 先）  
- 单 PR 不横跨无关核心模块（禁止同 PR 大改 Runtime + Policy spine + Bus 拓扑）  
- 先 Adapter / 兼容映射，后切默认路径  

---

### 1.5 Acceptance Criteria

对照 `SigForge_Migration_Plan.md` Phase 5；设计层承诺如下（实现另开 Plan 锁测试）：

#### 1.5.1 功能 / 行为

- [ ] Agent 路径强制 **Supervisor + Builder**；仅 **L3** 进入 Policy  
- [ ] Runtime 具备 **timeout / retry / cost / trace** 可观测字段（可查询或落审计）  
- [ ] Agent Evaluation 指标可写入 Evolution 输入集  
- [ ] Outcome 多维质量可驱动至少一种**受控**优化提案（**非**自动直播改 Hard Risk）  
- [ ] Replay Engine：给定 `correlation_id` 可重建决策叙事（Intent→Policy→Order/Outcome）；缺失节点进 `gaps`，不静默填假  
- [ ] 静态/测试：AI / RL / Plugin / Evolution / Replay **无** Execution 控制权  
- [ ] Memory Working / Episodic / Semantic 有明确映射与读写边界（允许底层存储渐进）  

#### 1.5.2 事件 / Ledger / 真相源（不破坏 M1–M3）

- [ ] Runtime / Evolution 发布的领域 Event 符合 M2 Envelope + Schema Registry  
- [ ] Command 仍不入 EventStore / Ledger 事实表  
- [ ] Replay **只读**；默认不写生产 Ledger；不修改 OMS  
- [ ] 与 OMS 冲突时仍以 **OMS 事实为准**  
- [ ] 现有 M2/M3/M4 关键验收无非故意回归  

#### 1.5.3 Plugin / Host（不破坏 M4）

- [ ] Agent/Tool 在 Host flag=1 时经 Host 激活 / invoke  
- [ ] 无 Plugin→Broker；不能覆盖 Hard Reject；不能写 OMS 真相；不能批 Approval  
- [ ] 未新增互不相认的第三套 registry 权威  

#### 1.5.4 工程纪律

- [ ] 未修改 M1 合同语义红线 / M2 Bus 拓扑 / M3 Policy·OMS 边界 / M4 权威模型  
- [ ] 无 `engines/*` 强制大搬迁；无新分布式基础设施作为 Exit 条件  
- [ ] feature flag 可完整回滚 Runtime / 自动 Evolution / Replay 模块  
- [ ] `analyze` / `trade --paper` 默认路径无明显回归（超时偏失败安全）  
- [ ] Gap / migration-board：P0-06、P1-09、P2-03、P2-11 状态更新  

#### 1.5.5 明确不宣称（Exit 时）

- 物理包树 Target 终态完成  
- live 默认高成本多 Agent 全开  
- Replay = 交易所成交重放或 OHLCV 回测替代  
- Evolution 无人值守改 Hard Risk  
- 完整 Aggregate Runtime / Event Sourcing 执行框架  

**Exit = Target Architecture 运行时主路径可达（目录迁移仍可继续渐进）。**

---

## 2. Agent Runtime 架构

### 2.0 设计摘要与范围锁定

#### 2.0.1 目标

将 Target §6.2 / ADR-0205 要求的 **Agent Runtime** 从「缺失的一等边界」落地为可执行设计，使现有 L4 合议管道获得统一的：

- 生命周期与 **Agent State Machine**
- Context 管理
- Tool 调用门禁（接 M4 Host）
- Timeout / Retry / Cost / Trace

且 **不**把 Orchestrator 变成 God Object，**不**引入无编排 Swarm 下单。

#### 2.0.2 总体方案（推荐）

**方案 B — Runtime 治理壳 + 既有 Decision 管道（Small Changes First）**

| 方案 | 描述 | 结论 |
|------|------|------|
| A. 推倒重写为自由 Agent Swarm | 多 Agent 自主互调、经 Bus 竞态推进 Intent | **拒绝** — 违 ADR-0008/0205；M5 Non Goal |
| **B. Runtime 壳包裹既有管道** | 新建 `AgentRuntime`（契约+调度策略）；`DecisionOrchestrator` 各阶段 Agent 经 Runtime 执行；Council→…→Supervisor→Builder 序保留 | **采纳** |
| C. 仅文档/观测，不加 Timeout/Cost | 只扩 `analysis_trace` | **拒绝作为 M5 Exit** — 无法关闭 P1-09 |

```
[Control] Orchestrator — 跨 Engine 用例编排（唯一编排权威）
       │ 启动 AI 会话 / 等待结果 / 再调度 Policy…
       ▼
┌──────────────────────────────────────────┐
│ AgentRuntime (M5)                        │
│  · 仅 Agent 生命周期 / 预算 / Tool 门禁    │
│  · Session SM ≠ TradeIntent/Order SM     │
│  · 不替代 Orchestrator                   │
└──────────────────┬───────────────────────┘
                   │ 调度 Legacy 实现步骤（非 Target Level）
                   ▼
┌──────────────────────────────────────────┐
│ Legacy Implementation Layer (L4 管道)    │
│  Analysts → Council → Debate → SoftRisk  │
│  → Memory → PM → Supervisor → Builder    │
│  ※ 包名 layer4 / 管道阶段 ≠ AI Output L0–L3 │
└──────────────────┬───────────────────────┘
                   │ 仅 Target AI Output L3 候选（§3）
                   ▼
            Policy (M3) → …
```

#### 2.0.3 范围锁定（§2）

| 决策 | 选择 |
|------|------|
| Runtime 与 Orchestrator 关系 | **Orchestrator** = 跨 Engine 用例编排；**AgentRuntime** = 仅 Agent 生命周期管理；**互不替代** |
| Session SM 隔离 | Runtime Session / Agent SM **严格隔离**于 TradeIntent / PolicyVerdict / Order / Position SM；**不产生**交易状态语义 |
| Legacy L4 管道 | 属于 **Legacy Implementation Layer**；**不属于** Target AI Output L0–L3（见 §3.1） |
| 管道序 | **保留**现网 Council→…→Supervisor→Builder 作为实现步骤；不改为自由拓扑 |
| Timeout / Retry / Cost | **做** v0 策略与可观测字段；默认保守，超时 → 失败安全（无 Intent） |
| Trace | **演进**现有 `analysis_trace` / `correlation_id`；不另建平行真相源 |
| Tool / Registry 权威 | **迁移期：** flag=0 → legacy path；flag=1 → Plugin Host；**Target 终态：仅 Plugin Host 为唯一权威**（legacy 仅 Adapter） |
| L0–L3 强制细则 | **§3**（本节只定 Runtime 挂载点与出口分级钩子） |
| Memory 三层 | **§4**（本节只定 Runtime 的 recall/write 端口） |
| Evolution / Replay | **§5 / §6** |
| 物理迁 `engines/ai` | **不做** |

#### 2.0.4 与 §1 / M1–M4 的关系

| 资产 | §2 立场 |
|------|---------|
| §1 Boundary | 不削弱；Runtime 无执行权 |
| M1 Builder / `AiOutputLevel` | Runtime 出口预留 level 标注；强制校验见 §3 |
| M2 Event | 阶段完成可发认知面 Event；不入 Ledger 当 Command |
| M3 Policy | Runtime **只**产出候选 Intent；Hard 在 L5 |
| M4 Host | Tool/Agent 插件 activate/invoke 经 Host（flag=1） |

---

### 2.1 当前代码映射

| 目标能力 | 现状 | 差距 |
|----------|------|------|
| Agent Runtime | **缺失**一等模块；逻辑嵌在 `layer4_decision/orchestrator.py` | P1-09 |
| 生命周期 / SM | Agent 多为函数/类一次性调用；无统一状态枚举 | 需 Runtime SM |
| Context | `ToolContext` + orchestrator 局部状态 / `DecisionState` | 无 session 级预算与隔离切片 |
| Tool | `intelligence/tools/registry.py`；v1 仅 `AuthLevel.NONE` | 未挂 M4 Host；无 L2 显式声明路径 |
| Timeout | 仅 Approval/`valid_until` 相关；**无** per-agent/LLM/tool 超时 | 需策略 |
| Retry | **无**失败重试策略（LLM tool-call rounds ≠ Retry） | 需分类重试 |
| Cost | **无** token/cost budget | 需累计与限额 |
| Trace | `analysis_trace` spans（LAYER/PHASE/AGENT/TOOL/LLM）较完整 | 需与 Runtime session / cost 关联 |
| Supervisor / Builder | `agents/supervisor.py` → `intent_builder.py` | 路径存在；`ai_output_level` **故意忽略**（M1 预留） |
| Soft Risk / PM | `agents/risk.py`、`portfolio_manager.py` | 正确为软顾问；Hard 在 M3 |

**现状管道（简化）：**

```
Analysts (+ JsonAgent seats)
  → regime / dual_brain / debate
  → soft risk → memory recall → PM.decide
  → Supervisor.validate → TradeIntentBuilder
  → Event TRADE_INTENT / PORTFOLIO_DECISION
```

---

### 2.2 Runtime 职责（Engine Contract 风格）

| 字段 | 定义 |
|------|------|
| **responsible** | 管理 Agent 执行会话：生命周期、Context、Tool 门禁、Timeout/Retry/Cost/Trace；保证出口可被 Supervisor/Builder 消费 |
| **inputs** | 用例上下文（symbol、snapshot refs、correlation_id、profile 预算、TradingMode paper/analyze…）；可选 Memory 召回句柄 |
| **outputs** | `AgentSessionResult`：分级产出列表（L0–L3 候选）、`TradeDecision`（兼容）、trace/cost 摘要、失败原因 |
| **commands** | `StartAgentSession`；`RunPipelineStep`（内部）；**不**发 `IssueOrderCommand` |
| **events** | 可选：`agent_session_started/completed/failed`；阶段完成沿用/扩展认知面 Event；**不**发可执行下单 Event |
| **forbidden** | 直连 Broker；写 OMS 真相；覆盖 Hard Reject；伪造 Approval；绕过 Supervisor/Builder 进 Policy；Bus 上 Swarm 下单 |
| **dependencies** | L4 Agents；Supervisor；Builder；Memory 端口；Tool 门禁（Host 或 legacy registry）；EventBus；analysis_trace |

**Orchestrator vs Runtime（确认锁定）：**

| 角色 | 负责 | 不负责 |
|------|------|--------|
| **Orchestrator（Control）** | 跨 Engine **用例编排**（analyze/trade/replay…）；决定何时启动 AI 会话、如何把结果交给 Policy/OMS；等待事件 | Agent 内部 Timeout/Retry/Cost 会计；替代 Runtime；持有仓位真相 |
| **AgentRuntime** | **仅** Agent 生命周期管理（SM、Context、Tool 门禁、Timeout/Retry/Cost/Trace） | 跨 Engine 编排；替代 Orchestrator；Policy/OMS/下单；产生 TradeIntent/Order 状态语义 |

Runtime Session 状态（`PENDING/RUNNING/SUCCEEDED/DEGRADED/ABORTED`）与 Agent SM（`CREATED…REFLECTED`）**只描述认知执行会话**，不得映射为或冒充 `TradeIntent` / `Order` / `Position` 生命周期。

---

### 2.3 架构组件

```
AgentRuntime
├── SessionManager          # session_id ↔ correlation_id；预算；终态
├── AgentScheduler          # 按管道 DAG/固定序调度；非自由拓扑
├── ContextManager          # 每 Agent 的 context slice；脱敏；引用合同 ref
├── ToolGateway             # 迁移期二选一；Target 仅 Host（见 §2.6）
├── OutputLevelGate         # 出口 Target L0–L3 钩子（细则 §3）；非交易 SM
├── Resilience              # Timeout / Retry 分类器
├── CostAccountant          # tokens / 调用次数 / 预估费用
└── TraceSink               # 桥接 analysis_trace + 可选领域 Event
```

建议新建路径（实现期，双叙事）：

```
src/sigforge/layer4_decision/runtime/
  session.py
  scheduler.py
  context.py
  tool_gateway.py
  resilience.py
  cost.py
  agent_sm.py
  facade.py          # AgentRuntime
```

**不做：** 强制迁到 `engines/ai/`；不删除 `orchestrator.py`（改为委托 Runtime）。

---

### 2.4 Agent State Machine（v0）

对齐 Target §6.3；**每 Agent 调用一次**经历：

```
CREATED
  → CONTEXT_LOADED
  → RUNNING
  → WAITING_TOOL   (可选循环)
  → COMPLETED | FAILED
  → REFLECTED      (可选；写入 Memory / Evaluation 钩子)
```

| From → To | 触发 |
|-----------|------|
| `CREATED` → `CONTEXT_LOADED` | ContextManager 装载成功 |
| `CONTEXT_LOADED` → `RUNNING` | Scheduler 开始执行 |
| `RUNNING` → `WAITING_TOOL` | ToolGateway 调用中 |
| `WAITING_TOOL` → `RUNNING` | Tool 返回 |
| `RUNNING` → `COMPLETED` | 正常产出 |
| `*` → `FAILED` | timeout / 超预算 / 不可重试错误 / 取消 |
| `COMPLETED` → `REFLECTED` | 可选 reflection 钩子成功 |
| `FAILED` | **不得**静默升格为 L3 Intent |

会话级状态（Session）：

```
PENDING → RUNNING → SUCCEEDED | DEGRADED | ABORTED
```

- `DEGRADED`：部分 Agent 失败但管道可安全降级（例如无 Intent、仅报告）  
- `ABORTED`：超时/超预算/硬错误 → **不产生** TradeIntent  

契约测试可用表驱动；**不**实现完整 Event Sourcing Aggregate Runtime。

---

### 2.5 Context 管理

| 规则 | 说明 |
|------|------|
| Session Context | `correlation_id`、symbol、mode、budget、profile、上游合同 refs（snapshot/research/prediction） |
| Agent Slice | 只读子集 + 本 Agent 工作区；禁止把 Broker 密钥/OMS 写句柄注入 |
| 引用优先 | 大对象用 `payload_ref` / 合同 id，避免每 Agent 深拷贝全市场 |
| 工具上下文 | 映射现有 `ToolContext` 字段；增 `session_id`、`granted_permissions`、`caller_role=agent_runtime` |
| 结束 | Session 结束释放可变工作区；trace/cost 摘要持久化（可挂 Ledger 投影或 session store） |

---

### 2.6 Tool 调用门禁

**Registry 权威（确认锁定，对齐 M4 C1/C3）：**

| 阶段 | `SIGFORGE_PLUGIN_HOST` | 权威 |
|------|------------------------|------|
| 迁移期 | `0` | **legacy path**（现有 `intelligence/tools` 等；完整回滚） |
| 迁移期 | `1` | **Plugin Host 唯一权威**；legacy 模块仅 Compatibility Adapter，无独立状态 |
| **Target 终态** | 默认开启且稳定后 | **仅 Plugin Host**；legacy registry **不得**再作为并行权威（最终废弃条件见 M4 §6.4） |

```
Agent (RUNNING)
  → ToolGateway.request(tool_id, args, required_perm)
       → [flag=0] legacy ToolRegistry.call          # 迁移期 Adapter 路径
       → [flag=1] M4 Host.invoke(caller_role=agent_runtime, …)
       → 校验：永久禁止权；不得 broker.connect / oms.truth.write / approval.grant
       → CostAccountant + TraceSink
  → WAITING_TOOL → RUNNING
```

| 规则 | M5 v0 |
|------|------|
| 默认工具权 | 只读 / 研究（对齐 ADR-0205：默认对应 Target AI Output ≤ L1 所需工具） |
| 触发候选 Intent 的工具 | 须显式声明（对应可产生 L2/L3 候选的用例）；仍不得直出 OrderCommand |
| Execution Adapter 类插件 | **禁止**由 AgentRuntime invoke（M4：仅 Execution Engine） |
| 第三条路径 | 禁止；不得 factory/Agent 旁路 Host 与 legacy 之外的第三装载器 |

---

### 2.7 Timeout / Retry / Cost / Trace

#### 2.7.1 Timeout

| 层级 | v0 策略 |
|------|---------|
| Tool call | 单次 wall timeout（配置；超时 → 可重试或失败） |
| Single Agent | agent deadline；超时 → `FAILED`，管道按 Scheduler 策略降级 |
| Session | session deadline（analyze/trade profile）；超时 → `ABORTED`，**无 Intent** |

失败安全：超时 **偏拒绝产出 Intent**，不偏「假设 Agent 同意下单」。

#### 2.7.2 Retry

| 错误类 | 策略 |
|--------|------|
| 瞬时（网络/429/超时且幂等工具） | 有限次指数退避 |
| 校验/权限/schema | **不重试** |
| LLM 空/解析失败 | 有限次；耗尽 → Agent `FAILED` |
| Hard 业务拒绝 | 不重试 |

Retry **不是**绕过 Supervisor 的手段。

#### 2.7.3 Cost

最小可观测字段（Session + 可选 per-agent）：

```text
CostLedger:
  session_id, correlation_id
  llm_calls, llm_tokens_in, llm_tokens_out
  tool_calls
  estimated_cost_usd | credits   # 允许先占位汇率
  budget_limit, budget_remaining
  truncated: bool                 # 因预算中止
```

超预算 → 停止调度新 Agent → Session `ABORTED` 或 `DEGRADED`（配置）；**不**产生 L3 Intent。

#### 2.7.4 Trace

- 保留并关联现有 `analysis_trace` spans  
- 每个 Agent SM 迁移可记 span 属性：`agent_id`、`state`、`attempt`  
- `correlation_id` 与 M1/M2/M3 Ledger 链对齐  
- Trace **不是** OMS 真相；也不是 Decision Ledger 的替代（Ledger 仍只认领域 Event 投影）

---

### 2.8 管道调度与出口

#### 2.8.1 Scheduler（固定序）

v0 **固化**与现网对齐的阶段序（可配置跳过可选座，不可乱序插入下单）：

```
ANALYSTS → (JSON_SEATS) → REGIME/DUAL_BRAIN → DEBATE
  → SOFT_RISK → MEMORY_RECALL → PM → SUPERVISOR → BUILDER
```

- 平面内同步调度允许（M2）  
- 阶段完成应能发领域 Event（薄埋点；类型先经 Schema Registry）  
- **禁止** Agent 回调 Scheduler 要求「直接 OMS」  

#### 2.8.2 出口契约（与 §3 衔接）

```text
AgentSessionResult:
  session_id, correlation_id
  status: SUCCEEDED | DEGRADED | ABORTED
  outputs[]: { agent_id, level, payload_ref }   # level 语义见 §3
  trade_decision: TradeDecision | None          # 兼容现网
  trade_intent: TradeIntent | None              # 仅 Supervisor+Builder 成功后
  cost: CostLedger
  trace_ref: str
  abort_reason: str | None
```

不变量：

- `trade_intent != None` ⇒ 已经过 Supervisor + Builder，且 level 允许（§3）  
- `status == ABORTED` ⇒ `trade_intent is None`  
- Runtime **永不**直接构造 `OrderCommand`  

---

### 2.9 Feature Flag 与回滚（Runtime 段）

| Flag | 默认 | 含义 |
|------|------|------|
| `SIGFORGE_AGENT_RUNTIME` / `settings.ai.runtime_enabled` | **false** | `0`=现网 Orchestrator 直调 Agents；`1`=经 AgentRuntime 壳 |
| （复用）`SIGFORGE_PLUGIN_HOST` | M4 默认 false | ToolGateway 路径选择 |

回滚：

1. Runtime flag=0 → 完整回退当前 Council 同步路径（Migration Phase 5）  
2. 单 Agent 失败不影响 Hard Risk 内核  
3. `layer4_decision/runtime/` 可整包停用  

---

### 2.10 风险（Runtime 段）

| ID | 风险 | 缓解 |
|----|------|------|
| RT-1 | Runtime 变 God Object | 职责表 + Orchestrator/Runtime 分表；禁止搬 Risk/OMS 公式 |
| RT-2 | 超时过紧导致分析空洞 | profile 分档（analyze 宽 / trade paper 中 / live 默认关 Runtime 增强） |
| RT-3 | Retry 放大成本 | 预算会计 + 最大 attempt |
| RT-4 | Tool 旁路 Host | 与 M4 相同：无第三路径测试 |
| RT-5 | 未接 §3 时伪 L3 进 Policy | Builder 挂 level 钩子；§3 强制前 flag 下 Intent 路径保持现网等价 + 测试锁定 |
| RT-6 | 与 Orchestrator 双调度 | 单一入口：flag=1 时阶段执行只经 Runtime |

---

### 2.11 §2 验收对照（设计层）

| 项 | 落点 |
|----|------|
| Runtime 具备 timeout/retry/cost/trace 字段 | §2.7 |
| 生命周期 / SM | §2.4 |
| Session SM ≠ 交易 SM | §2.0.3、§2.2、§2.12 |
| Orchestrator 编排 / Runtime 不替代 | §2.0.3、§2.2、§2.12 |
| Tool：flag0 legacy / flag1 Host；Target 仅 Host | §2.6、§2.12 |
| Legacy L4 ≠ AI Output Level | §2.0.3、§3.1 |
| 无执行权 / 无 OrderCommand | §2.2、§2.8.2 |
| 可回滚 | §2.9 |
| 不重写 Swarm | §2.0.2 |
| L0–L3 强制细则 | **§3** |

---

### 2.12 确认约束补丁（评审锁定）

> 2026-07-18 确认 §2 方向通过后追加；与上文冲突时以本表为准。

| ID | 约束 |
|----|------|
| **C-M5-1** | AI Runtime **Session / Agent SM** 与 **TradeIntent / PolicyVerdict / Order / Position** 状态机**严格隔离**；Runtime 状态**不产生**交易状态语义，不得被投影为 Filled/Open 等 |
| **C-M5-2** | **Orchestrator** 负责跨 Engine 用例编排；**AI Runtime** 只负责 Agent 生命周期管理；Runtime **不替代** Orchestrator |
| **C-M5-3** | M4 legacy registry **仅**迁移期 Adapter：`flag=0` → legacy path；`flag=1` → Plugin Host；**Target 终态仅 Plugin Host 为唯一权威** |
| **C-M5-4** | 现有 **L4 决策管道**属于 **Legacy Implementation Layer**，**不属于** Target **AI Output L0–L3**；禁止用「L4」称呼输出等级以免与 `layer4_decision` 包层级混淆 |

---

## 3. AI Output L0–L3 强制治理

### 3.0 设计摘要与范围锁定

#### 3.0.1 目标

落实 Target §6.4 / ADR-0205：**AI 输出分级治理**，使

- 仅 **Level 3（TradeIntent 候选）** 可进入 **Supervisor → TradeIntent Builder → Policy**  
- Level 0–2 **不得**直达 Policy，更不得直达 OMS / Broker  
- 分级语义与 **合同脊柱阶段**、**layer\* 包编号**、**Legacy L4 管道步骤** 三者严格区分  

#### 3.0.2 范围锁定（§3）

| 决策 | 选择 |
|------|------|
| 权威分级模型 | **Target AI Output Level L0–L3**（本节 §3.2） |
| M1 `AiOutputLevel` 枚举 | **兼容映射**（§3.3）；治理以 Target 语义为准；实现可扩展枚举或加 `level: 0..3` 字段，**不**静默把 RESEARCH 当 L3 |
| 强制点 | Runtime 出口标注 + Supervisor 校验 + Builder **拒绝非 L3**（M1 的 `del ai_output_level` 在 M5 撤销忽略） |
| Legacy L4 管道 | 实现载体；管道阶段**无**固有 L0–L3 编号（C-M5-4） |
| Soft Risk / PM Agent | 产出 ≤ L2（建议/提案）；**不**因职衔升格为 L3 |
| 人类 / 外部 Intent | 非本分级对象；仍经 Builder + `IntentSource`；不与 L0–L3 混名 |
| OrderCommand / OMS | **永远**在分级模型之外（Policy 之后） |

---

### 3.1 三套「层级」禁止混淆

SigForge 文档与代码中至少存在三套易混名称。**M5 强制分名：**

| 名称空间 | 含义 | 示例 | 是否 AI Output Level |
|----------|------|------|----------------------|
| **A. Package / Legacy Layer** | 历史包分层 `layer0`…`layer7` | `layer4_decision`、`layer5_execution` | **否** |
| **B. Legacy Implementation Pipeline** | L4 合议实现步骤 | Analysts→Debate→PM→Supervisor | **否**（C-M5-4） |
| **C. Contract Spine Stage** | 合同脊柱节点 | `ResearchEvidence` → `Prediction` → `SignalBundle` → `TradeIntent` | **否**（脊柱阶段 ≠ 输出等级） |
| **D. Target AI Output Level** | 本节治理对象 | L0 Observation … L3 Intent Candidate | **是** |

**禁止表述：**

- 「L4 输出」指 AI Level 4（不存在 Level 4）  
- 「走完 L4 管道 = L3」——管道完成只表示 Legacy 步骤结束；**是否 L3 必须显式判定**  
- 「有 Prediction 合同 = Agent 已是 L3」——Prediction 是脊柱合同，可由非 Agent 路径产生  

---

### 3.2 权威定义：Target AI Output Level

| Level | 名称 | 含义 | 进 Supervisor+Builder+Policy？ |
|-------|------|------|--------------------------------|
| **L0** | Observation | 原始观察、工具原始读数、无交易主张的笔记 | **否** |
| **L1** | Evidence | 结构化证据/研究结论片段；可引用合同 refs；无下单主张 | **否** |
| **L2** | Proposal | 交易或配置**建议**（含软风控/PM 建议、辩论结论）；**不是**标准化 TradeIntent | **否** |
| **L3** | Intent Candidate | **显式**申请成为交易意图的**候选载荷**；**还不是**正式 `TradeIntent` | **是**（仅此级可进入下链） |

**硬区分（确认锁定）：**

| 对象 | 是什么 | 谁可以创建 |
|------|--------|------------|
| **L3 Intent Candidate** | AI 治理标签下的候选载荷 | Agent / promote 步骤（仍属认知面） |
| **TradeIntent** | 合同脊柱正式意图 | **仅 `TradeIntentBuilder`** |
| **OrderCommand** | Policy 授权执行指令 | Policy 通过后的 factory（非 AI） |

固定链路（不可旁路、不可缩短）：

```
Agent Output (L3 Candidate)
  → Supervisor
  → TradeIntent Builder     ← 唯一可创建正式 TradeIntent
  → TradeIntent
  → Policy (M3 全序)
  → (可选) OrderCommand → OMS → …
```

```
L0/L1/L2 ──► 报告 / Memory / Ledger 认知段（若有）──► 停止
L3 Candidate ──► Supervisor ──► Builder ──► TradeIntent ──► Policy ──► …
```

补充：

- L3 Candidate →（Supervisor 拒绝）→ **终止**，Builder 不被调用，无 `TradeIntent`  
- Supervisor / Runtime **不得**直接构造 `TradeIntent`  
- L3 Candidate **不得**被投影为已提交订单或 Filled

---

### 3.3 与 M1 `AiOutputLevel` 的兼容映射

现状（M1）：`contracts/ai_output.py` 为

`RESEARCH | PREDICTION | SIGNAL | INTENT`

该命名**偏脊柱阶段**，易与 §3.1-C 混淆。

**确认锁定：** Legacy enum（`RESEARCH/PREDICTION/SIGNAL/INTENT`）**仅作兼容层**；**不得**成为 Target Governance 的判断依据。门禁、Supervisor、Builder **只认** Target `governance_level`（L0–L3）。兼容 Adapter 可把 legacy 值**翻译**为 governance_level，但业务代码禁止 `if level == INTENT: allow_policy()` 这类直接依赖。

| M1 枚举值（仅兼容翻译） | 翻译为 Target Level | 说明 |
|-------------------------|---------------------|------|
| `RESEARCH` | **≤ L1** | 翻译后治理；不得因枚举名进 Policy |
| `PREDICTION` | **≤ L1** 或 **≤ L2**（含交易建议时） | 默认 L1；**永不**因名为 PREDICTION 进 Policy |
| `SIGNAL` | **≤ L2** | 须显式 promote 才到 L3 Candidate |
| `INTENT` | **L3 Candidate**（翻译结果） | 仍须 Supervisor + Builder；**≠** `TradeIntent` |

**实现建议（设计级，不在本文改代码）：**

1. 权威字段：`governance_level: Literal[0,1,2,3]`（或 `OBSERVATION|EVIDENCE|PROPOSAL|INTENT_CANDIDATE`）  
2. Legacy 字符串经**唯一** Adapter `to_governance_level(...)`；调用方只消费翻译结果  
3. Builder / Supervisor **只认** `governance_level`；禁止只认「管道跑完」或 raw legacy enum  

---

### 3.4 强制路径与门禁点

#### 3.4.1 端到端

```
Legacy Pipeline steps (Implementation)
  → 各步骤产出打上 governance_level（默认保守：能低则低）
  → AgentRuntime.OutputLevelGate 汇总
  → 若存在 L3 候选:
        Supervisor.validate (强制)
          → 拒绝: 无 TradeIntent；记原因；Session 可 DEGRADED
          → 通过: TradeIntentBuilder.build(..., governance_level=L3)  (强制)
               → TradeIntent (IntentSource.AI)
               → Orchestrator 交给 Policy (M3)
  → 若无 L3: 允许 analyze 报告结束；trade 路径无 Intent
```

#### 3.4.2 门禁职责

| 门禁 | 职责 | 失败行为 |
|------|------|----------|
| **Runtime Gate**（含 OutputLevel 标注钩子） | **仅** AI Runtime 安全治理：schema、permission、tool、lifecycle、trace；级别标签完整性 | 见 §3.4.4；**不**做 Risk/Portfolio/Approval |
| **Supervisor** | 业务校验（置信度、冲突票、过期数据等）+ **确认输入为 L3 Candidate** | 拒绝 → **不调用** Builder；无 `TradeIntent` |
| **TradeIntentBuilder** | **唯一**创建正式 `TradeIntent`；**强制** `governance_level == L3`（Target）；否则 `None` | 不发 TradeIntent |
| **Orchestrator** | 仅当拿到 Builder 产出的 `TradeIntent` 才进入 Policy 用例 | 不得把 L3 Candidate / `TradeDecision`/L2 直接当 Intent |
| **静态/CI 检查** | 无 Agent/Tool → OrderCommand/Broker 边；无 L0–L2 → Policy 调用边；无非 Builder 创建 TradeIntent | 阻断合并 |

#### 3.4.3 撤销 M1「忽略 level」

M1 允许 Builder `ai_output_level` 预留且忽略（R-P3-1）。**M5 强制治理开启后（flag）：**

- Builder **必须校验** level  
- 缺省 level：**不得**默认为 L3；缺省按 **L2 或拒绝**（推荐：AI 来源缺省拒绝进 Builder，迫使显式标注）  
- `IntentSource.AI` 路径缺 L3 → 构建失败  

兼容：`SIGFORGE_AI_OUTPUT_GOVERNANCE=0` 时可保持 M1 忽略行为（仅迁移/回滚）；Target 终态默认开启。

#### 3.4.4 Runtime Gate 职责边界（确认锁定）

Runtime Gate **仅**负责 AI Runtime **安全治理**：

| 允许 | 禁止 |
|------|------|
| schema 校验（Agent 输出/工具参数形状） | **Risk** 判断（Hard/Pre/Post） |
| permission / Tool 门禁（接 M4） | **Portfolio** sizing（硬仓位） |
| lifecycle（Session/Agent SM 合法迁移） | **Approval** 放行/拒绝 |
| trace / cost 钩子完整性 | 创建 `TradeIntent` / `OrderCommand` |
| governance_level **标注完整性**（缺省、高抬、ABORTED 清 L3） | 用 Gate 结果冒充 `PolicyVerdict` |

Risk / Portfolio / Approval 仍仅存在于 **M3 Policy Plane**；Orchestrator 在获得正式 `TradeIntent` 之后调度它们。

---

### 3.5 Legacy L4 管道 ↔ 级别标注（非等价）

管道步骤是 **Implementation**，级别是 **Governance**。建议默认标注（可配置，须保守）：

| Legacy 步骤 | 默认 governance_level | 说明 |
|-------------|----------------------|------|
| Analysts / Council seats / JSON agents | L0–L1 | 观察与证据 |
| Debate / Dual-brain 结论 | L2 | 提案 |
| Soft Risk Agent | L2 | 软建议；**不是** Hard RiskVerdict |
| Portfolio Manager Agent | L2 | 建议仓位；**不是** PortfolioEngine sizing |
| 「准备提交交易」显式节点 | **L3 候选** | 唯一升格点；通常由 PM 决策经 Supervisor 前的显式 promote |
| Supervisor / Builder | 门禁，不产出更高级别 | Builder 输出是合同 `TradeIntent`，退出 AI Output 分级模型 |

**升格规则（强制）：**

- 仅允许 `≤L2 → L3` 经 **显式 promote**（函数/步骤名可观测，写入 trace）  
- **禁止**因「置信度高」「票数多」「LLM 说 BUY」自动升格  
- **禁止** Prediction/Signal 合同对象自动视为 L3  

---

### 3.6 各级允许 / 禁止载荷

| Level | 允许 | 禁止 |
|-------|------|------|
| L0 | 原始文本/数值观察；tool 原始结果摘要 | 交易动作枚举冒充订单；OrderCommand 字段 |
| L1 | 结构化证据；refs 到 Research/Prediction | `size_pct` 授权语义；绕过 Builder 的 Intent |
| L2 | `TradeDecision` 类建议；软风控意见；辩论胜方 | 直接 `execute_*`；声称 Hard Reject 已覆盖 |
| L3 | 候选意图载荷（供 Supervisor）；明确 symbol/side/建议 size 等 | 自带 `authorized_*` 冒充 Policy；Broker 凭证；跳过 Supervisor |

L3 候选经 Builder 后：`TradeIntent.size_pct_equity` 仍为**建议仓位**（R-P1-3）；`authorized_*` 仅 Policy/Portfolio 之后出现在 `OrderCommand`。

---

### 3.7 Tool / MCP 权限与 Output Level

对齐 ADR-0205，与 §2.6 一致：

| 工具声明 | 可支持的产出上限 | 说明 |
|----------|------------------|------|
| 默认只读 | ≤ L1 | 研究/数据 |
| 显式 L2 工具 | ≤ L2 | 可触发提案类用例 |
| 显式「候选 Intent」工具 | 可协助组装 L3 **候选** | 仍须 Supervisor+Builder；工具本身无 Policy 权 |
| 任何工具 | **无** L4+；**无** 交易写权限 | 无 `broker.connect` / `oms.truth.write` / `approval.grant` |

Tool 的 `AuthLevel`（现网）与 Target AI Output Level **不同名空间**；须在 ToolGateway 维护映射表，避免把 `AuthLevel.NONE` 误解为「无治理」。

---

### 3.8 与 Session SM / 交易 SM 的隔离（呼应 C-M5-1）

| 状态机 | 命名空间 | 示例状态 | 可否表示「已下单」 |
|--------|----------|----------|-------------------|
| Agent Session / Agent SM | Runtime | `RUNNING` / `ABORTED` | **否** |
| AI Output Level | 治理标签 | L0…L3 | **否**（L3 只是候选） |
| TradeIntent SM | 领域（M2 契约） | `Submitted` / `UnderPolicy` | 意图域 |
| Order SM | OMS | `Filled` | **是**（唯一成交语义来源之一） |

**禁止：** 把 `AgentSessionResult.status=SUCCEEDED` 解释为订单成功；把 L3 解释为已审批/已成交。

---

### 3.9 不变量与测试锁（设计层）

| ID | 不变量 |
|----|--------|
| G-1 | 不存在 L0/L1/L2 → Policy 的合法边 |
| G-2 | L3 Candidate → Policy 必须经 Supervisor **与** Builder；链路固定为 Candidate→Supervisor→Builder→TradeIntent→Policy |
| G-3 | **仅 Builder** 可创建正式 `TradeIntent`；L3 Candidate ≠ TradeIntent |
| G-4 | `TradeDecision` / PM 建议单独出现 ⇒ 视为 ≤ L2 |
| G-5 | Legacy 管道完成 ≠ 自动 L3 |
| G-6 | AI Output Level ≠ `layer*` 包号 ≠ 脊柱阶段名 |
| G-7 | Runtime Session 状态变化不写入 Order/Position 真相 |
| G-8 | 无 Agent/Tool → Broker / `OrderCommand` 边 |
| G-9 | Target Governance **不**以 legacy enum 字面为判断依据 |
| G-10 | Runtime Gate **不**做 Risk / Portfolio sizing / Approval |

---

### 3.10 §3 验收对照（设计层）

| Migration / §1 项 | 本文落点 |
|-------------------|----------|
| 仅 L3→Supervisor→Builder→Policy | §3.2、§3.4、§3.11 |
| L3 Candidate ≠ TradeIntent；仅 Builder 创建 Intent | §3.2、G-3、C-M5-5 |
| AI Output L0–L3 强制治理 | §3 全文 |
| Legacy enum 仅兼容 | §3.3、C-M5-6 |
| Runtime Gate 不含 Policy | §3.4.4、C-M5-7 |
| 不与 Legacy L4 / 脊柱混淆 | §3.1、§3.5、C-M5-4 |
| 无执行权 | §3.6、§3.7、§3.9 |
| Gap P0-06 闭环部分 | 本分级强制；Runtime 见 §2 |

**明确不做（§3）：** 不把人类/External 源塞进 L0–L3；不在本节实现 Evolution；不改 M3 Policy 序。

---

### 3.11 确认约束补丁（评审锁定）

> 2026-07-18 确认 §3 通过后追加；与上文冲突时以本表为准。

| ID | 约束 |
|----|------|
| **C-M5-5** | **L3 Intent Candidate ≠ TradeIntent**。**只有** `TradeIntentBuilder` 可创建正式 `TradeIntent`。固定链路：`Agent Output(L3 Candidate) → Supervisor → TradeIntent Builder → TradeIntent → Policy` |
| **C-M5-6** | Legacy enum `RESEARCH/PREDICTION/SIGNAL/INTENT` **仅**兼容层；**不得**作为 Target Governance 判断依据 |
| **C-M5-7** | Runtime Gate **仅** AI Runtime 安全治理（schema / permission / tool / lifecycle / trace）；**不得**承担 Risk 判断、Portfolio sizing、Approval |

---

## 4. Memory 三层对齐

### 4.0 设计摘要与范围锁定

#### 4.0.1 目标

将 Target §6.5 的 Memory 三层：

- **Working Memory**
- **Episodic Memory**
- **Semantic Memory**

与现有 `layer6_memory`（`MemoryKind` + `MemoryStore`）对齐为**可执行语义边界**，供 AgentRuntime 召回/写入，并服务后续 Agent Evaluation（§5）——**不**大爆炸重写存储，**不**让 Memory 获得执行权或交易真相语义。

#### 4.0.2 总体方案（推荐）

**方案 B — Target 三层语义门面 + Legacy MemoryKind 映射（Adapter）**

| 方案 | 描述 | 结论 |
|------|------|------|
| A. 一次性删除七种 MemoryKind，只留三层存储 | 破坏现网召回/写入 | **拒绝** — 违 Small Changes First |
| **B. 三层门面 + Kind 映射** | 新增 `MemoryLayer`（Working/Episodic/Semantic）API；底层仍写 `MemoryKind`；Runtime 只依赖门面 | **采纳** |
| C. 仅文档映射、无 API | 无法关闭「三层对齐」验收 | **拒绝作为 M5 Exit** |

```
AgentRuntime / Orchestrator
        │
        ▼
┌─────────────────────────────┐
│ MemoryFacade (M5)           │
│  working / episodic /       │
│  semantic  read·write       │
└─────────────┬───────────────┘
              │ Adapter map
              ▼
┌─────────────────────────────┐
│ Legacy MemoryStore          │
│  MemoryKind × MemoryDoc     │
│  (InMemory / Chroma …)      │
└─────────────────────────────┘
```

#### 4.0.3 范围锁定（§4）

| 决策 | 选择 |
|------|------|
| 权威语义 | Target **Working / Episodic / Semantic** |
| Legacy `MemoryKind` | **仅**存储/兼容标签；经唯一映射表；不得另发明第四「治理层」 |
| 与 AI Output L0–L3 | **正交**：Memory 存内容，**不**决定 governance_level |
| 与交易 SM | Memory **不是** Order/Position 真相；成交事实以 OMS + 领域 Event 为准（C-M5-1） |
| 与 Decision Ledger | Ledger = 决策链投影；Memory = 认知回忆；可互相引用 id，**不**互相替代 |
| 与 Runtime Gate | Memory I/O 经 Runtime/Facade 可追 trace；Gate **不做** Risk/Portfolio/Approval（C-M5-7） |
| 向量 DB / 新基础设施 | **不**作为 Exit 条件；沿用现有 Store 实现 |
| Evolution 消费 | 预留 episodic/semantic 只读查询；写入策略见 §5 |

---

### 4.1 当前代码映射

| 能力 | 现状 | 路径 |
|------|------|------|
| Kind 枚举 | `SHORT/LONG/STRATEGY/EXPERIENCE/REFLECTION/TRADE/RESEARCH` | `layer6_memory/schema.py` |
| Store Protocol | `write` / `query` / `recent` | `layer6_memory/store.py` |
| 实现 | `InMemoryMemoryStore`、`ChromaMemoryStore` | `chroma_store.py` |
| L4 召回 | 优先 `REFLECTION` query；空则 `SHORT` recent | `orchestrator.py` |
| L4 写入 | 决策后写 `SHORT`；部分路径写 `EXPERIENCE` | `orchestrator.py` |

**差距：** 无 Working/Episodic/Semantic 一等 API；Kind 七值与 Target 三层未正式映射；Memory 与 Session/Ledger 边界未文档化。

---

### 4.2 Target 三层定义

| 层 | 职责 | 生命周期（语义） | 典型内容 |
|----|------|------------------|----------|
| **Working** | 当前会话工作区：本 Session 内上下文、中间草稿、工具摘要 | **随 Agent Session**；Session `ABORTED/SUCCEEDED` 后可归档或丢弃策略化 | 本轮 analyst 草稿、tool 摘要、recall 拼装缓冲 |
| **Episodic** | 按时间/用例的情节记忆：一次分析/交易叙事片段 | **跨会话保留**；按 `correlation_id` / symbol / 时间可查 | 决策 rationale、reflection、单次 trade 经验摘要（**非** OMS 持仓行） |
| **Semantic** | 长期知识**上下文**（策略笔记、沉淀归纳） | **长寿命**；仅受控更新（§4.3.1 / C-M5-10） | strategy notes、已固化教训；**不是**实时行情/研究事实 |

**隔离规则：**

- Working **不得**被当成跨会话权威知识  
- Episodic 中的「交易叙述」**引用** `intent_id` / `order_id` / Outcome refs，**不**复制 OMS 数量真相  
- Semantic **不得**存放 Broker 密钥或可执行 OrderCommand  
- **Semantic ≠ 实时事实**（C-M5-8）：不替代 `ResearchEvidence` / `Prediction`；不直接影响 `RiskVerdict`  

---

### 4.3 Legacy `MemoryKind` → 三层映射

唯一映射表（设计冻结；实现期单测锁定）：

| MemoryKind（legacy） | Target Layer | 备注 |
|----------------------|--------------|------|
| `SHORT` | **Working** | 现网决策后短记；Session 工作区 |
| `TRADE` | **Episodic** | 情节化交易叙述（非 OMS）；Target 写入权见 §4.3.1 |
| `EXPERIENCE` | **Episodic** | 经历片段 |
| `REFLECTION` | **Episodic** | 反思情节；**不得**由 Agent 直接升 Semantic |
| `RESEARCH` | **Semantic** | 仅表示存储标签；**≠** 合同 `ResearchEvidence` |
| `STRATEGY` | **Semantic** | 策略语义上下文 |
| `LONG` | **Semantic** | 长留知识；与 Chroma 长向量一致 |

#### 4.3.1 Memory Write Policy（确认锁定）

| 层 | 谁可以写 | 谁不可以写 |
|----|----------|------------|
| **Working** | **AgentRuntime** 会话内临时写（及经 Runtime 的 Agent 工作区） | 把 Working 当 Episodic/Semantic 权威；跨会话直写冒充情节 |
| **Episodic** | **仅** Outcome 落地路径 / **Reflector** / **Agent Evaluation** 产生 | Agent / Runtime 在会话中**直接**写 Episodic 当终态（迁移期 legacy 直写须收口到上述生产者） |
| **Semantic** | **仅**经 **Evolution / Evaluation 受控更新**（显式提案 + 门禁/人工策略） | **Agent 不允许直接修改 Semantic Memory**；Runtime Gate 不得写 Semantic |

```
Working  ←── Runtime（临时）
Episodic ←── Outcome | Reflector | Evaluation（唯一生产者集）
Semantic ←── Evolution/Evaluation 受控更新（唯一写入口）
```

- 受控更新 **必须**可观测（trace / `EvolutionUpdate` ref / metadata）  
- Working 内容若需进入 Episodic：须经 Reflector/Evaluation **再生产**，禁止静默整包拷贝升格  
- 写 Memory **不**改变 governance_level，**不**创建 TradeIntent，**不**改 Risk 规则  

#### 4.3.2 Semantic 与实时认知合同隔离（确认锁定）

| 对象 | 角色 |
|------|------|
| `ResearchEvidence` / `Prediction` | 脊柱**实时/准实时认知事实输入**（经 Data/Research/Prediction Engine） |
| **Semantic Memory** | **长期知识上下文**；辅助提示/检索 |

**禁止：**

- 用 Semantic 条目**替代**本轮 `ResearchEvidence` 或 `Prediction` 作为管道事实输入  
- 将 Semantic 召回结果标为「当前市场事实」而无 snapshot/asof 溯源  
- Semantic 命中 **直接**改写或否决 `RiskVerdict`（Hard Risk 仍只认 Risk Engine + 合法合同输入）  
- `MemoryKind.RESEARCH` 存储行冒充合同 `ResearchEvidence`  

Semantic 召回最多作为 Agent **上下文材料**（默认 ≤ L1 素材），仍须走 §3 治理与实时合同路径。
---

### 4.4 MemoryFacade 契约（设计级）

```text
MemoryLayer = WORKING | EPISODIC | SEMANTIC

MemoryFacade
  write(layer, doc, *, caller_role, session_id?, correlation_id?, symbol?) -> doc_id
    # caller_role 强制：WORKING←runtime；EPISODIC←outcome|reflector|evaluation；
    # SEMANTIC←evolution|evaluation（受控）；agent 直写 SEMANTIC → 拒绝
  query(layer, text, *, symbol?, k?) -> list[MemoryDocLike]   # 只读；不升格事实层级
  recent(layer, symbol, *, n?) -> list[MemoryDocLike]
  # 不提供 Agent 可用的 promote→Semantic；Semantic 仅 Evolution/Evaluation 受控更新

# Adapter
layer_to_kinds(layer) -> list[MemoryKind]     # 查询时可多 kind
kind_to_layer(kind) -> MemoryLayer            # 写入标注
```

元数据最小字段（写入时建议强制/尽力填充）：

| 字段 | 说明 |
|------|------|
| `correlation_id` | 与 M1/M2/M3 链对齐 |
| `session_id` | Runtime Session（若有）；**不是** order_id |
| `governance_level` | 可选快照；**不**由 Memory 重算门禁 |
| `source_agent_id` | 可选 |
| `refs` | prediction_ref / intent_id / outcome_id 等 |

---

### 4.5 与 Runtime / Orchestrator 的集成

| 调用方 | 允许 | 禁止 |
|--------|------|------|
| **AgentRuntime** | **Working** 临时读写；**只读**召回 Episodic/Semantic 作上下文；Cost/Trace 记录 I/O | 写 Episodic/Semantic；用 Memory 绕过 Supervisor/Builder；写 OMS |
| **Orchestrator** | 用例级决定「是否召回 / 召回哪一层」；把正式结果交给 Evaluation/Reflector | 把 Memory 当交易事实或 Policy 输入替代 TradeIntent / ResearchEvidence |
| **Supervisor / Builder** | 只读召回摘要（若需要） | 因 Memory 命中跳过 L3 或直出 TradeIntent；用 Semantic 改 Risk |
| **Reflector / Evaluation / Evolution（§5）** | 按 Write Policy 写 Episodic；受控更新 Semantic | Agent 直写 Semantic；热改 Hard Risk；经 Memory 下单 |
| **Replay（§6）** | 可选展示当时 Memory refs；默认不重放写入 | 回放时污染生产 Semantic |

现网召回行为兼容：

```
flag 迁移期:
  Facade.query(EPISODIC, …) ≈ query(REFLECTION) else recent(SHORT)  # SHORT 属 Working 只读并查
  Facade.query(WORKING, …)  ≈ recent(SHORT)
```

---

### 4.6 边界：Memory vs Ledger vs OMS vs 实时合同

**确认锁定（C-M5-9）：**

| 存储 | 角色 | 可否作为交易事实来源 |
|------|------|----------------------|
| **Decision Ledger** | **已发生事实**的决策链投影：Decision / Execution / Outcome（及上游引用） | 审计/追溯用；成交数量仍以 **OMS** 为准 |
| **EventStore** | 领域事实日志（append-only） | 事实源（非 Memory） |
| **OMS** | Order / Position / Fill **唯一交易状态真相** | **是**（交易态） |
| **Memory** | **推理上下文**（Working/Episodic/Semantic） | **否** — 不可作为交易事实来源 |
| `ResearchEvidence` / `Prediction` | 认知面实时/准实时合同输入 | 管道事实输入（≠ Semantic） |
| **AI Output Level** | 治理标签 | 否 |

强化规则：

- Ledger **不**因 Memory 内容被改写；Memory 可**引用** Ledger/`correlation_id`  
- Episodic 可由 Evaluation 基于 Ledger/Outcome **派生**叙述，派生结果仍是上下文，不是第二本成交账  
- 任何 Policy / Risk / OMS 路径 **禁止**读取 Memory 作为唯一或权威事实依据  
- Replay / 审计重建以 EventStore + Ledger + OMS 为准，Memory 仅辅助  

---

### 4.7 权限与安全

| 规则 | 说明 |
|------|------|
| 无执行权 | Memory API **无**下单、无 Approval、无 Hard override |
| 无交易事实权 | Memory **不可**作为交易事实来源（C-M5-9） |
| 无密钥 | 禁止写入 exchange secrets |
| Write Policy | 见 §4.3.1；Agent **禁止**直写 Semantic |
| Tool 写入 | 经 ToolGateway 的 memory 工具：默认仅 Working；写 Episodic/Semantic 须 caller 为 Evaluation/Evolution 角色 |
| 失败安全 | Memory 读写失败 → 召回为空 + 降级继续；**不**因此放宽 L3/Policy 或跳过实时 Research/Prediction |
---

### 4.8 Feature Flag 与回滚（Memory 段）

| Flag | 默认 | 含义 |
|------|------|------|
| `SIGFORGE_MEMORY_LAYERS` / `settings.ai.memory_layers_enabled` | **false** | `0`=调用方继续直用 `MemoryKind`；`1`=经 MemoryFacade 三层 API |

回滚：

1. flag=0 → 现网 `MemoryStore` + Kind 路径  
2. Facade 停用后底层数据仍可读（Kind 未删）  
3. 映射表变更须版本化；禁止静默改同版本语义  

---

### 4.9 风险（Memory 段）

| ID | 风险 | 缓解 |
|----|------|------|
| MEM-1 | Kind↔Layer 双真理 | 唯一 Adapter；禁止业务双写两套语义 |
| MEM-2 | Working 泄漏为长期「伪知识」 | Write Policy：Episodic/Semantic 非 Runtime 直写 |
| MEM-3 | Episodic/Memory 被当成 OMS/交易事实 | C-M5-9；无 Position 真相 API |
| MEM-4 | Semantic 替代 ResearchEvidence / 影响 Risk | C-M5-8；测试锁定 |
| MEM-5 | Agent 直写 Semantic | C-M5-10；Facade 拒绝非 Evolution/Evaluation caller |
| MEM-6 | 召回内容被当成 L3 | G-5/G-9；召回默认上下文素材 |
| MEM-7 | Chroma/空实现差异 | Facade 契约测试不依赖特定后端 |

---

### 4.10 §4 验收对照（设计层）

| §1 / Migration 项 | 落点 |
|-------------------|------|
| Memory Working / Episodic / Semantic 对齐 | §4.2、§4.3 |
| Write Policy / 映射与读写边界 | §4.3.1、§4.5–§4.7、§4.11 |
| Semantic ≠ 实时事实 / ≠ ResearchEvidence | §4.3.2、C-M5-8 |
| Memory ≠ 交易事实；Ledger = 已发生事实 | §4.6、C-M5-9 |
| 不获执行权 | §4.6、§4.7 |
| 可回滚 / 不大爆炸 | §4.0.2、§4.8 |
| 与 Runtime/治理正交 | §4.0.3、C-M5-1、C-M5-7 |

**明确不做（§4）：** 新向量平台；完整知识图谱；用 Memory 替换 Ledger/Replay；在 Memory 内做 Policy；Semantic 驱动 Hard Risk。

---

### 4.11 确认约束补丁（评审锁定）

> 2026-07-18 确认 §4 基本通过后追加；与上文冲突时以本表为准。**§4 至此锁定。**

| ID | 约束 |
|----|------|
| **C-M5-8** | **Semantic Memory** 仅作长期知识上下文；**不是**实时事实；**不替代** `ResearchEvidence`；**不直接影响** `RiskVerdict` |
| **C-M5-9** | **Ledger** = 已发生事实（Decision / Execution / Outcome 投影）；**Memory** = 推理上下文；Memory **不可**作为交易事实来源 |
| **C-M5-10** | **Write Policy：** Working ← Runtime 临时写；Episodic ← 仅 Outcome / Reflector / Evaluation；Semantic ← 必须经 Evolution/Evaluation **受控更新**；**Agent 不允许直接修改 Semantic** |

---

## 5. Agent Evaluation → Evolution

### 5.0 设计摘要与范围锁定

#### 5.0.1 目标

落实 Target §6.6 / Migration Phase 5：

1. **Agent Evaluation** 产出可审计指标，写入 **Evolution 输入集**  
2. **Evolution / Optimization** 消费完整多维 **Outcome**（及 Evaluation），产出受控 **`EvolutionUpdate` / 优化提案**  
3. 按 §4 Write Policy 写 **Episodic**、受控更新 **Semantic**  
4. **永不**获得执行权：不直接下单、不热改 Hard Risk、不伪造 Approval、不写 OMS 真相  

#### 5.0.2 总体方案（推荐）

**方案 B — Evaluation 管道 + Evolution 提案门禁（dry-run 默认）**

| 方案 | 描述 | 结论 |
|------|------|------|
| A. Outcome 后自动改权重/规则并直播生效 | 含 Hard Risk / 无人值守 | **拒绝** — 违红线与 §1 Non Goals |
| **B. 评估产物 → 提案 → 受控应用** | Evaluator/Reflector 写指标与 Episodic；Evolution 出 `EvolutionUpdate`（默认 dry-run）；应用须门禁 | **采纳** |
| C. 仅人工报表、无结构化输入集 | 无法关闭 P2-11 / Outcome→Evolution 运营 | **拒绝作为 Exit** |

```
Outcome (M1 合同 / L7 桥接)
  → Agent Evaluator          → EvaluationRecord (+ metrics)
  → Reflector                → Episodic Memory（C-M5-10）
  → Evolution Planner        → EvolutionUpdate (proposal)
       │
       ├─ dry-run / 报告（默认）
       ├─ 受控 apply（非 Hard Risk；须门禁）
       └─ Semantic 受控更新（仅此路径写 Semantic）
```

#### 5.0.3 范围锁定（§5）

| 决策 | 选择 |
|------|------|
| 输入权威 | **Outcome** + Decision Ledger 链 + Runtime cost/trace；Memory **仅**上下文，非事实源（C-M5-9） |
| 实时合同 | Evaluation **不**用 Semantic 替换本轮 ResearchEvidence/Prediction（C-M5-8） |
| 输出 | `EvaluationRecord`、`EvolutionUpdate`（提案）；可选 `ConfigPatch` 兼容现网 |
| Hard Risk / Approval / OMS | **只读对齐**；禁止 Evolution 修改否决权与成交真相 |
| 自动 apply | 默认 **关闭**；允许的 apply 白名单（如 regime 权重建议文件）须显式 flag + dry-run 优先 |
| Replay | Evolution **可消费** Replay 叙事作分析输入；不得因 Replay 下单（§6） |
| 物理大迁 | **不做**；演进 `layer7_evolution/*` |

---

### 5.1 当前代码映射

| 目标 | 现状 | 路径 |
|------|------|------|
| Outcome | `TradeOutcome` + M1 `Outcome` 桥接 | `layer7_evolution/schema.py`、`contracts/outcome.py` |
| Evaluation | `Evaluation` + `AgentAttribution` | `evaluator.py`、`schema.py` |
| Reflection | `Reflection` 文本/lessons | `reflection.py` |
| Optimization | `RegimeWeightOptimizer` + `ConfigPatch`；`optimizer_auto_apply` 等 | `service.py`、`optimizer.py` |
| Ledger（进化侧） | `EvaluationLedger`（与 Decision Ledger 并存，需边界） | `ledger.py` |
| Alpha 评估 | analyzers/report（Assessment 侧，Hard Risk 外） | `alpha/*` |

**差距：** 多维 Outcome 质量字段未稳定驱动 Evolution；Agent Evaluation 指标集未标准化进 Evolution 输入；Semantic 受控写入口未建；`auto_apply` 与「禁止热改 Hard Risk」需设计层收口；EvaluationLedger vs Decision Ledger 易混。

---

### 5.2 组件职责

| 组件 | responsible | inputs | outputs | forbidden |
|------|-------------|--------|---------|-----------|
| **Agent Evaluator** | 对一次用例/会话的 Agent 贡献与质量打分 | Outcome、Ledger 链、session cost/trace、可选 Episodic 上下文 | `EvaluationRecord` | 下单；改 Risk；写 Semantic；当交易事实源 |
| **Reflector** | 生成反思叙述并写入 **Episodic** | EvaluationRecord、Outcome | Episodic doc；`Reflection` 兼容 | 写 Semantic；直出 TradeIntent |
| **Evolution Planner** | 汇总评估 → **仅提案**（versioned） | Evaluation 输入集、多维 Outcome、历史窗口 | `EvolutionUpdate` + `EvolutionProposal[]`（新 version） | 直接改运行配置；覆盖生产 version；写 OMS/Risk 真相 |
| **Evolution Registry** | 版本目录、激活指针、rollback | 新 `EvolutionUpdate` | `version` 谱系；`active_production_ref` | 静默覆盖历史 version |
| **Controlled Config Pipeline** | 将**已批准**提案落入 Risk/Portfolio/Execution/Live 配置 | 经审批的 Production Evolution | 新配置 version 生效 | Evolution 进程内直写 live 文件/内存当正式源 |
| **Optimization（并列）** | 参数/权重搜索建议（挂 Planner） | 指标窗口 | 提案片段 | 同 Evolution forbidden |

---

### 5.3 Agent Evaluation 指标（Evolution 输入集）

对齐 Target §6.6；M5 v0 最小集合：

| 指标族 | 字段（设计级） | 说明 |
|--------|----------------|------|
| **Evidence Quality** | `evidence_quality: float \| None` | 证据/研究类产出对后续正确性的贡献代理 |
| **Recommendation Contribution** | `agent_attributions[]` / `contribution_score` | 兼容现网；按 agent_id |
| **Outcome Correlation** | `hit`、`pnl_*`、与 prediction_accuracy 等关联 | 与 Outcome 多维字段对齐 |
| **Cost Efficiency** | `cost_per_decision`、`tokens`、`tool_calls` | 来自 Runtime CostLedger |
| **Risk Decision Quality** | 引用 Outcome.`risk_decision_quality` | **评估指标**，不重算 Hard Verdict |
| **Execution Quality** | 引用 Outcome.`execution_quality` | 同上 |
| **Governance** | `promoted_to_l3`、`supervisor_rejected`、`aborted` | 门禁行为可观测 |

```text
EvaluationRecord:
  evaluation_id, correlation_id, symbol, asof
  outcome_ref
  metrics: { evidence_quality, cost_efficiency, ... }
  agent_attributions: [...]
  summary: str
  schema_version
```

写入 Evolution 输入集：append-only 存储或投影（可挂 Decision Ledger 扩展段 / EvaluationLedger，须标明**非 OMS 真相**）。

---

### 5.4 Outcome → Evolution 数据流

```
OMS/Fill + 管道结果
  → Outcome (多维质量；满足 M1 R-P2-1 最低字段)
  → Decision Ledger 投影（事实链）
  → Agent Evaluator.evaluate(correlation_id)
       → EvaluationRecord  → Evolution 输入集
       → Reflector.reflect → Episodic Memory（C-M5-10）
  → Evolution Planner.propose(window)
       → EvolutionUpdate { version=NEW, class=RESEARCH|PRODUCTION, proposals[] }
       → Evolution Registry.append(version)   # 不覆盖生产
       → （可选）Controlled Config Pipeline（仅已批准 Production）
            → 新配置 version 生效 / 可 rollback
            → Semantic 受控更新（C-M5-10；偏 Research 或已批准路径）
       → 领域 Event: evaluation_recorded / evolution_proposed / evolution_versioned / config_version_activated
```

失败安全：Evaluation 失败 → 记 gaps、不阻断已完成成交真相；**不**因此自动激活生产配置。

---

### 5.5 `EvolutionUpdate` / Proposal 合同（设计级）

```text
EvolutionUpdate:
  update_id
  version: str                     # 单调/半开版本；每次 propose 新 version（C-M5-11）
  parent_version: str | None       # 谱系；支持 rollback 指向
  class: RESEARCH | PRODUCTION     # C-M5-13；隔离
  proposals: list[EvolutionProposal]
  dry_run: bool                    # 默认 true；Evolution 本身不直写 live config（C-M5-12）
  requires_human_ack: bool
  evidence_refs: [evaluation_id...]
  schema_version

EvolutionProposal:                 # Evolution 的唯一对外变更形状（C-M5-12）
  kind: WEIGHT_TUNE | PROMPT_NOTE | SEMANTIC_UPSERT | MODEL_SUGGEST
      | RISK_RULE_SUGGEST | PORTFOLIO_CONSTRAINT_SUGGEST
      | EXECUTION_PARAM_SUGGEST | LIVE_CONFIG_SUGGEST | ...
  target: str
  payload: dict
  touches_hard_risk: bool
  touches_portfolio_constraint: bool
  touches_execution_param: bool
  touches_live_config: bool
  touches_approval_or_oms: bool    # 必须 false 否则拒绝
```

**Evolution 进程内禁止：** 直接修改运行中的 Risk Rule / Portfolio Constraint / Execution Parameter / Live Config 内存或生产文件。上述类别**只能**以 `EvolutionProposal` 形式出现，经 **Controlled Config Pipeline**（审批 + 新配置 version + 可 rollback）后生效（C-M5-12）。

现网 `ConfigPatch` → Adapter → `EvolutionProposal`；`optimizer_auto_apply` 不得绕过版本注册与分类隔离。

---

### 5.5.1 输出版本化与 Rollback（确认锁定）

| 规则 | 说明 |
|------|------|
| 每次 Evolution 产出 | 分配**新** `version`，append 入 Evolution Registry |
| 不覆盖生产 | 生产指针 `active_production_version` **仅**经受控激活更新；历史 version **不可变** |
| Rollback | `rollback(to_version)` 将激活指针移回已存在 version；**不删除**谱系；发 Event |
| Research vs Production | 两套激活指针或命名空间隔离（见 §5.5.2）；Research 激活**不影响** Production 指针 |

---

### 5.5.2 Evolution 分类隔离（确认锁定）

| 类别 | 含义 | 可影响线上行为？ | 额外审批 |
|------|------|------------------|----------|
| **Research Evolution** | 模型、特征、Prompt、策略**研究**优化；实验权重；Semantic 研究笔记 | **否**（默认只进研究命名空间 / paper profile） | 研究门禁即可 |
| **Production Evolution** | 任一拟影响**线上行为**的变更（含 Risk/Portfolio/Execution/Live Config 提案落地） | **是**（仅激活后） | **必须**额外审批 + Controlled Config Pipeline |

```
Research Evolution ──► research version lane ──► 实验/分析
Production Evolution ──► production version lane ──► 审批 ──► 激活 / rollback

禁止：混用同一激活指针；Research 静默晋级为 Production
```

- Research → Production **必须**显式 promote + Production 审批，禁止自动晋级  
- `class=PRODUCTION` 且 `touches_hard_risk|…_live_config` → `requires_human_ack=true`  

---

### 5.5.3 权限边界：建议 vs 真相（确认锁定）

| Evolution **可以** | Evolution **不拥有** |
|--------------------|----------------------|
| 提出 **Alpha** 优化建议（评估/权重/特征…） | **Alpha Truth**（Assessment 权威仍在 Alpha Engine；Generation 在 Prediction） |
| 提出 **Risk** 规则/限额**优化建议**（Proposal） | **Risk Verdict**（Hard 否决权仍在 Risk Engine） |
| 提出 **Portfolio** 约束/sizing 策略建议 | **Portfolio State** / 硬 sizing 真相（Portfolio Engine） |
| 提出 Execution 参数建议 | **OMS State**（Order/Position/Fill 真相） |
| 版本化提案 + 请求受控激活 | 直接放行交易、覆盖 Hard Reject、伪造 Approval |

---

### 5.6 受控应用门禁（Controlled Config Pipeline）

| 提案触及 | Research lane | Production lane |
|----------|---------------|-----------------|
| 模型/Prompt/特征软建议 | 可版本化实验 | promote + 审批后方可影响 live |
| Semantic upsert | 研究 Semantic 命名空间 | 生产 Semantic 须 Production 审批 |
| Risk Rule / Portfolio Constraint / Execution Param / Live Config | **仅提案**；不激活生产 | **必须**审批 + 新 config version；支持 rollback |
| Hard Risk / Approval / OMS 真相 | 可建议文本报告 | **永不**由 Evolution 直接写入；无「Evolution 拥有 Verdict」 |

要点：

- Evolution **只产** `EvolutionProposal` / versioned `EvolutionUpdate`  
- 配置生效 = Pipeline 激活某 version，**不是** Planner 就地改内存  
- 激活与 rollback 均发领域 Event；失败不影响 OMS  

---

### 5.7 与 Memory / Ledger / Policy 的边界

| 边界 | 规则 |
|------|------|
| Evaluation → Episodic | Reflector/Evaluation **可以写**（C-M5-10） |
| Evolution → Semantic | **仅**受控更新；Agent 不可写；区分 research/production 命名空间 |
| Evaluation 读 Semantic | 允许作上下文；**不可**当实时事实或 Risk 输入替代（C-M5-8） |
| Ledger | Evaluation **消费** Ledger/Outcome 事实；结果可投影回评估段 |
| Policy / 真相 | Evolution **不拥有** Risk Verdict / Portfolio State / OMS State / Alpha Truth（C-M5-14） |
| 运行配置 | Evolution **不直接修改**；经 Proposal + Controlled Pipeline（C-M5-12） |
| Runtime Gate | 不参与 Evolution 激活（C-M5-7） |

---

### 5.8 EvaluationLedger vs Decision Ledger

| | Decision Ledger | EvaluationLedger（现网 L7） |
|--|-----------------|------------------------------|
| 角色 | 脊柱决策–执行**投影**（M1/M2） | 进化侧评估/归因存储（可过渡） |
| M5 | **权威审计链**仍以 Decision Ledger + EventStore 为准 | Adapter 同步/双写评估段；禁止第二套成交真相 |
| 长期 | 评估指标投影进 Ledger 或专用表，但标注为 evaluation 投影 | 可降为 Facade 后端 |

---

### 5.9 Feature Flag 与回滚（Evolution 段）

| Flag | 默认 | 含义 |
|------|------|------|
| `SIGFORGE_AGENT_EVALUATION` | **false** | 开启结构化 EvaluationRecord 管道 |
| `SIGFORGE_EVOLUTION_PROPOSE` | **false** | 允许产出 versioned EvolutionUpdate |
| `SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE` | **false** | 允许 Production lane 受控激活（仍须审批） |
| （废弃语义）`optimizer_auto_apply` | 现网 | **不得**绕过 version / class / Controlled Pipeline |

回滚：

1. 关 Propose → 只读评估  
2. 关 Production 激活 → 仅 Research lane / 提案  
3. `rollback(to_version)` 恢复生产指针（C-M5-11）  
4. Semantic 受控写关闭 → Semantic 只读  

---

### 5.10 风险（Evolution 段）

| ID | 风险 | 缓解 |
|----|------|------|
| EVO-1 | 直写 live 配置 / 覆盖生产 version | C-M5-11/12；Registry 不可变历史 |
| EVO-2 | Research 静默升 Production | C-M5-13；显式 promote + 审批 |
| EVO-3 | 宣称拥有 Risk/OMS/Alpha 真相 | C-M5-14；边界测试 |
| EVO-4 | Evaluation 用 Memory 当成交事实 | C-M5-9 |
| EVO-5 | Semantic 污染实时研究 | C-M5-8 |
| EVO-6 | 成本指标缺失导致瞎优化 | 无 cost 则仅报告提案 |

---

### 5.11 §5 验收对照（设计层）

| §1 / Migration 项 | 落点 |
|-------------------|------|
| Agent Evaluation 指标可写 Evolution 输入集 | §5.3、§5.4 |
| 受控优化提案（非自动改 Hard Risk） | §5.5–§5.6、C-M5-12/14 |
| 版本化 + rollback | §5.5.1、C-M5-11 |
| Research / Production 隔离 | §5.5.2、C-M5-13 |
| 无执行权 / 无真相所有权 | §5.5.3、C-M5-14 |
| 与 Memory Write Policy 一致 | §5.4、§5.7、C-M5-10 |
| Gap P2-11 / P0-06 闭环部分 | 本节 + §2/§3 |

**明确不做（§5）：** 无人值守改 Hard Risk；Evolution 下单；覆盖生产 version；Research/Production 混指针；完整 AutoML 平台。

---

### 5.12 确认约束补丁（评审锁定）

> 2026-07-18 确认 §5 基本通过后追加；与上文冲突时以本表为准。**§5 至此锁定。**

| ID | 约束 |
|----|------|
| **C-M5-11** | Evolution **输出版本化**：每次产生**新** `version`；**不覆盖**生产版本；支持 **rollback** |
| **C-M5-12** | Evolution **不直接修改运行配置**；只能产生 `EvolutionProposal`。Risk Rule / Portfolio Constraint / Execution Parameter / Live Config **必须**经受控流程（Controlled Config Pipeline）更新 |
| **C-M5-13** | **Research Evolution**（模型/特征/Prompt/策略研究）与 **Production Evolution**（影响线上行为、需额外审批）**隔离**；禁止静默晋级 |
| **C-M5-14** | Evolution 可提出 Alpha/Risk/Portfolio **优化建议**；**不拥有** Alpha Truth、Risk Verdict、Portfolio State、OMS State |

---

## 6. Replay Engine 实现设计

### 6.0 设计摘要与范围锁定

#### 6.0.1 目标

兑现 M2 §8 契约与 Migration Phase 5：实现 **Decision Flow Replay**——

```
Historical Event Stream → ReplayNarrative
```

给定 `correlation_id`，只读重建 **Intent → Policy → Order/Outcome**（及可得上游）决策叙事，用于审计/调试；**不是**交易所重放，**不是** OHLCV 回测重算。

#### 6.0.2 四种相关词汇（强制分名）

| 名称 | 含义 | 本引擎？ |
|------|------|----------|
| Bus/Store 读回放 | EventStore/`by_trace` 原始事件流读取 | 输入面（M2 已有） |
| OHLCV 回测重算 | Evolution/backtest 行情重算 | **否** |
| **Decision Flow Replay** | **事实回放** → 决策叙事 | **是（本节）** |
| **Simulation** | **假设分析**（what-if / 未发生路径） | **否** — 接口隔离（C-M5-18） |

#### 6.0.3 总体方案（推荐）

**方案 B — 只读叙事组装器（无 live 副作用）**

| 方案 | 描述 | 结论 |
|------|------|------|
| A. 回放时重跑 Orchestrator/Agent/下单 | 可能触达 Broker / 改状态 | **拒绝** |
| **B. 读 EventStore (+ 可选 OMS/Ledger 快照 ref) 组装 Narrative** | 纯函数式组装；gaps 显式 | **采纳** |
| C. 完整 ES Aggregate Runtime rehydrate | 超出 M2/M5 范围 | **拒绝作为 Exit** |

```
CLI/API/Orchestrator (replay 用例)
  → ReplayEngine.replay(ReplayRequest)
       → EventStore.read(correlation_id) 有序
       → Schema 兼容降级（warnings）
       → 组装 steps + gaps
       → （可选）只读 OMS snapshot ref / Ledger 投影视图
  → ReplayNarrative   # 禁止 CommandBus.dispatch / Broker
```

#### 6.0.4 范围锁定（§6）

| 决策 | 选择 |
|------|------|
| 契约 | 遵循 M2 §8：`ReplayRequest` / `ReplayNarrative` / `ReplayEngine` |
| 默认 | `include_commands=false`；叙事以 **Event** 为准 |
| 写路径 | **默认不写**生产 Ledger / Memory / OMS；可选「导出文件」 |
| Evolution 消费 | 可作分析输入；**不**获执行权；**不**因此激活 Production Evolution |
| 缺失节点 | `gaps`；**禁止**脑补 `OrderCommand` / Fill |
| 与 Session SM | Replay **不**驱动 AgentRuntime Session（C-M5-1） |

---

### 6.1 依赖（M1–M4 / 前序节）

| 依赖 | 用途 |
|------|------|
| M2 EventStore + Envelope | 有序事实流；correlation/causation/schema_version |
| M2 脊柱 EventType 埋点 | Intent/Policy/OrderCommand/Outcome 等节点 |
| M1 合同 refs | `payload_ref` → 合同对象展示 |
| M3 Policy/OMS 语义 | 叙事阶段命名与「Adapter≠Filled」解释 |
| Decision Ledger | 可选只读对照；冲突以 OMS/EventStore 为准 |
| §5 Evolution | 可订阅 Narrative；不得经 Replay 下单或直改 live config |

M2 关键事件未覆盖时：Replay **降级**交付（多 gaps），不得宣称审计级完整叙事（Migration 硬依赖）。

---

### 6.2 契约接口（实现对齐 M2）

```text
ReplayRequest:
  correlation_id: str
  # event range
  from_occurred_at?: datetime
  to_occurred_at?: datetime
  event_types?: list[str]
  # version provenance（C-M5-17）— 缺失标 unavailable，禁止推断
  schema_version?: str | "unavailable"
  model_refs?: list[VersionRef]      # 缺失项 → unavailable
  plugin_refs?: list[VersionRef]
  config_refs?: list[VersionRef]     # 含 evolution/config version 指针
  include_commands: bool = false
  include_oms_snapshot_refs: bool = true
  include_ledger_view: bool = false  # 只读内存视图，禁止写回 Ledger

VersionRef:
  name: str
  version: str | "unavailable"
  source: str                        # registry / manifest / event payload

ReplayStep:
  sequence | occurred_at
  event_id, event_type, producer, plane?
  schema_version: str | "unavailable"
  payload_ref | payload_summary
  aggregate_type?, aggregate_id?, declared_state?   # 仅展示事件已声明状态
  contract_refs: { intent_id?, policy_verdict_id?, order_command_id?, … }
  provenance: { model_refs?, plugin_refs?, config_refs? }

GapMarker:
  expected_spine_node: str
  reason: MISSING_EVENT | SCHEMA_DOWNGRADE | LEGACY_UNMAPPED
        | VERSION_UNAVAILABLE | PROVENANCE_MISSING
  detail: str

ReplayNarrative:
  correlation_id: str
  steps: list[ReplayStep]
  gaps: list[GapMarker]
  warnings: list[str]
  spine_coverage: dict[str, bool]
  provenance_summary: { schema_versions, model_refs, plugin_refs, config_refs }
  read_only: true
  produces_facts: false              # 常量：不产生领域事实（C-M5-15）
  is_decision: false                 # 常量：≠ Decision（C-M5-16）

ReplayEngine:
  replay(request: ReplayRequest) -> ReplayNarrative
```

不变式：

- `read_only == true` 且 `produces_facts == false`  
- 无 `OrderCommand` 事件 ⇒ gap，**不**合成假 Command  
- 版本字段缺失 ⇒ `"unavailable"` 或 `GapMarker(VERSION_UNAVAILABLE)`，**禁止推断/脑补**  
- **不**产生领域 Event；**不**修改 EventStore；**不**写 Decision Ledger  
- **不**重新生成 Risk Verdict / Approval / Order 决策（仅解释历史）  
- 不调用 `CommandBus` / Execution / Broker；无 Config Mutation  

---

### 6.2.1 Replay 不产生事实（确认锁定）

| 允许消费（只读） | 禁止 |
|------------------|------|
| EventStore | 产生领域 Event |
| Decision Ledger（投影读） | 修改 EventStore |
| OMS Projection（快照 ref / 只读视图） | **写** Decision Ledger |
| 合同 payload_ref 解析（只读） | 写 OMS / Memory 生产路径 |

Replay 是 **解释器**，不是 **生产者**。

---

### 6.2.2 ReplayNarrative ≠ Decision（确认锁定）

| ReplayNarrative | Decision（历史已发生） |
|-----------------|------------------------|
| 解释/展示历史事实链 | Risk Verdict / Approval / Order 等**当时**决策结果 |
| 可引用事件中已记录的 verdict/order | **不**在回放时重新调用 Risk/Approval/OMS 决策逻辑以「再裁决」 |

禁止：把 Narrative 当作新的 `PolicyVerdict` / `OrderCommand` 输入再进 Policy。

---

### 6.2.3 Replay vs Simulation（确认锁定）

| | Replay | Simulation |
|--|--------|------------|
| 本质 | **事实回放** | **假设分析** |
| 输入 | 已发生 Event/Ledger/OMS 投影 | 假设参数 / 反事实场景 |
| 输出 | `ReplayNarrative` | 独立 Simulation 结果类型（非本引擎） |
| 接口 | `ReplayEngine.replay` | **不得**与 Replay 共用入口或返回类型冒充 |

OHLCV backtest / Risk what-if 属 Simulation（或回测）族，**禁止**挂在 `replay` 子命令下无差别暴露。

---

### 6.3 叙事脊柱覆盖（最小）

组装器按事件重建并检查覆盖（与 M3 Ledger 最小链对齐）：

1. TradeIntent（Submitted）  
2. Risk Pre  
3. Portfolio Sized  
4. Risk Post  
5. Approval  
6. PolicyVerdict  
7. OrderCommand（若签发）  
8. Order / Fill（OMS 事件）  
9. Outcome（若有）  

可选上游：Prediction / Research（有则展示，无则 gap 或 warning，不虚构 Signal）。

AI 段（若有事件）：可展示 L3 Candidate / Supervisor 拒绝等**认知事件**；仍须遵守 L3 Candidate ≠ TradeIntent（C-M5-5）。

---

### 6.4 架构组件

```
ReplayEngine
├── EventStreamLoader      # EventStore 查询与序
├── SchemaNormalizer       # legacy envelope / schema_version 降级 → warnings
├── SpineAssembler         # steps + spine_coverage
├── GapDetector            # 缺失关键节点
├── SnapshotRefResolver    # 可选 OMS/合同 ref 只读解析
└── NarrativeExporter      # CLI/API JSON；禁止写生产真相
```

建议路径：`src/sigforge/persistence/replay/` 或 `src/sigforge/bus/replay/`（实现期二选一，不强制 `engines/*`）。

---

### 6.5 与 Orchestrator / CLI

| 角色 | 行为 |
|------|------|
| **Orchestrator** | 提供 `replay` **用例编排**（C-M5-2）：校验入参 → 调 ReplayEngine → 返回 Narrative |
| **CLI/API** | `sigforge replay --correlation-id …`（审计）；输出 JSON/文本 |
| **AgentRuntime** | **不**被 Replay 驱动重跑 |
| **Simulation 模块** | **独立接口**；不得经 ReplayEngine 入口（C-M5-18） |

---

### 6.6 安全红线与权限（确认锁定）

**只读允许：** EventStore、Decision Ledger（投影读）、OMS Projection。

**禁止注入/调用：** CommandBus、Execution Engine、Broker、Config Mutation（含 Evolution Production 激活）。

| 禁止 | 说明 |
|------|------|
| 产生领域 Event / 改 EventStore / 写 Ledger | C-M5-15 |
| 回放时重算 Risk/Approval/Order 决策 | C-M5-16 |
| 推断缺失 schema/model/plugin/config version | C-M5-17 → `unavailable` |
| Replay 与 Simulation 接口混用 | C-M5-18 |
| CommandBus / Execution / Broker / Config Mutation | C-M5-19 |
| 脑补 OrderCommand / Fill | gaps only |
| Evolution 经 Replay 激活 Production | C-M5-13 |
| Memory 填补交易事实 | C-M5-9 |

---

### 6.7 Feature Flag 与回滚

| Flag | 默认 | 含义 |
|------|------|------|
| `SIGFORGE_REPLAY_ENGINE` | **false** | 开启 Decision Flow Replay API/CLI |

回滚：flag=0 整模块下线；因不写事实，无 Ledger/EventStore 迁移负担。

---

### 6.8 风险

| ID | 风险 | 缓解 |
|----|------|------|
| RP-1 | 与 OHLCV / Simulation 混淆 | C-M5-18；CLI 分离 |
| RP-2 | 事件空洞被当成完整审计 | gaps + spine_coverage |
| RP-3 | 回放误触执行或写事实 | C-M5-15/19；无写依赖注入 |
| RP-4 | 版本推断伪装完整溯源 | C-M5-17；`unavailable` |
| RP-5 | Narrative 被当新 Decision | C-M5-16；`is_decision=false` |

---

### 6.9 §6 验收对照（设计层）

| Migration / §1 项 | 落点 |
|-------------------|------|
| 给定 correlation_id 重建叙事 | §6.2、§6.3 |
| 版本溯源 + unavailable | §6.2、C-M5-17 |
| 不产生事实 / ≠ Decision | §6.2.1–6.2.2、C-M5-15/16 |
| Replay ≠ Simulation | §6.2.3、C-M5-18 |
| 只读权限 | §6.6、C-M5-19 |
| Gap P2-03 | 本节 |

**明确不做（§6）：** 交易所重放；Simulation；完整 Aggregate Runtime；回放写生产；替代 OHLCV backtest。

---

### 6.10 确认约束补丁（评审锁定）

> 2026-07-18 确认 §6 基本通过后追加；与上文冲突时以本表为准。**§6 至此锁定。**

| ID | 约束 |
|----|------|
| **C-M5-15** | Replay **不产生事实**：只消费 EventStore / Ledger / OMS Projection；**不**产生领域 Event；**不**修改 EventStore；**不**写 Decision Ledger |
| **C-M5-16** | **ReplayNarrative ≠ Decision**：只解释历史事实；**不**重新生成 Risk Verdict / Approval / Order 决策 |
| **C-M5-17** | `ReplayRequest` 含版本溯源：`correlation_id`、event range、`schema_version`、model/plugin/config references；缺失标 **`unavailable`**，**不允许推断** |
| **C-M5-18** | **Replay**（事实回放）与 **Simulation**（假设分析）**接口隔离** |
| **C-M5-19** | Replay 权限：只读 EventStore/Ledger/OMS Projection；**禁止** CommandBus、Execution、Broker、Config Mutation |

---

## 7. 与现有 L4 / L6 / L7 映射与迁移

### 7.0 设计摘要与范围锁定

#### 7.0.1 目标

给出 M5 目标组件与现网包的**双叙事映射**及**分阶段迁移切片**，使实现可按 flag 渐进落地，而不一次搬迁 `layer*` → `engines/*`。

#### 7.0.2 原则

1. **先语义边界与门面，后改默认路径**（对齐 M1–M4）  
2. Legacy 包可长期并存；Target 名称为逻辑引擎/组件名  
3. 单 PR 不横跨无关核心模块；每切片可回滚  
4. 遵守已锁定 C-M5-1…23；不削弱 M1–M4  

#### 7.0.3 范围锁定（§7）

| 决策 | 选择 |
|------|------|
| 物理 `engines/ai` 大搬迁 | **不做**（M5 Exit 非条件） |
| L5 Policy/OMS | **只消费**；本阶段不重做 M3 |
| Workflow live OrderCommand | 继续禁止未 parity |

---

### 7.1 总映射表

| Target（M5） | Legacy 主路径 | 迁移姿态 |
|--------------|---------------|----------|
| **Orchestrator（Control）** | `application/*` + `layer4_decision/orchestrator.py` 用例入口 | 保留编排权威；AI 段委托 Runtime |
| **AgentRuntime** | （缺失）嵌在 orchestrator 同步调用 | **新建** `layer4_decision/runtime/` |
| **Legacy Decision Pipeline** | `layer4_decision/agents/*`、`json_agents/*`、debate/regime/dual_brain | **保留**为 Implementation Layer（C-M5-4） |
| **Supervisor** | `layer4_decision/agents/supervisor.py` | 增强：L3 Candidate 校验（§3） |
| **TradeIntentBuilder** | `layer4_decision/intent_builder.py` | 增强：强制 governance_level；唯一创建 TradeIntent |
| **AI Output Governance** | `contracts/ai_output.py`（legacy enum） | Adapter → Target L0–L3；治理不认 raw enum |
| **ToolGateway** | `intelligence/tools/registry.py` | flag0 legacy / flag1 M4 Host（C-M5-3） |
| **MemoryFacade** | `layer6_memory/*`（MemoryKind） | 三层门面 + Write/Read Policy（§4 / §7.3） |
| **Agent Evaluator** | `layer7_evolution/evaluator.py` | 扩展 EvaluationRecord / 指标集 |
| **Reflector** | `layer7_evolution/reflection.py` | 写 Episodic（唯一生产者集之一） |
| **Evolution Planner / Registry** | `layer7_evolution/service.py`、`optimizer.py`、`ConfigPatch` | 版本化 Proposal；Research/Production 隔离 |
| **Controlled Config Pipeline** | 部分隐含于 optimizer_auto_apply | **新建/收口**；禁 Evolution 直写 live |
| **Outcome** | `TradeOutcome` + `contracts/outcome.py` | 继续桥接；多维质量填实 |
| **EvaluationLedger** | `layer7_evolution/ledger.py` | 过渡后端；权威审计链仍 Decision Ledger |
| **ReplayEngine** | EventStore `by_trace` / 无叙事引擎 | **新建** persistence 或 bus 下 replay 包 |
| **Decision Ledger** | `persistence/decision_ledger*` | Replay/Evaluation **只读消费**；Replay 不写 |

---

### 7.2 `layer4_decision` 映射与迁移

#### 7.2.1 目标结构（逻辑）

```
layer4_decision/
  orchestrator.py          # 用例编排：调用 Runtime，不替代之
  runtime/                 # NEW: AgentRuntime（§2）
  agents/                  # Legacy pipeline 步骤实现
  intent_builder.py        # 唯一 TradeIntent 工厂（C-M5-5）
  schema.py                # TradeDecision 等兼容
```

#### 7.2.2 切片

| 切片 | 内容 | Flag | 回滚 |
|------|------|------|------|
| **L4-a** | `runtime/` 壳 + Session/SM/Cost/Trace；orchestrator 可选委托 | `SIGFORGE_AGENT_RUNTIME` | flag=0 直调旧路径 |
| **L4-b** | OutputLevelGate + Supervisor/Builder L3 强制 | `SIGFORGE_AI_OUTPUT_GOVERNANCE` | 恢复 M1 ignore level |
| **L4-c** | ToolGateway 接 Host | `SIGFORGE_PLUGIN_HOST` | legacy tools |
| **L4-d** | 埋点：认知事件（Candidate/Supervisor 结果）供 Replay | 随 M2 envelope flags | 停发新类型 |

#### 7.2.3 L4 关系边界（确认锁定）

| 角色 | 关系 |
|------|------|
| **AI Runtime** | **不替代** Legacy L4 Pipeline；只治理 Agent 生命周期与安全门禁 |
| **Legacy L4 Pipeline** | 作为 Runtime 调度下的**输入/实现来源**（Analysts…PM 等步骤产出） |
| **Target Governance** | 以 **Runtime Contract + AI Output L0–L3** 为准；不以管道步骤名或 legacy enum 为准（C-M5-4/6） |

```
Orchestrator
  → AgentRuntime（治理壳，不替代管道）
       → Legacy L4 Pipeline（输入来源 / 实现步骤）
       → Runtime Contract 标注 + L0–L3 Gate
       → Supervisor → Builder → TradeIntent → Policy
```

**禁止：** 将 pipeline 步骤重命名为「L0–L3」；用「跑完 L4」代替 governance_level；Agent 直写 Semantic；Runtime 做 Risk/Portfolio/Approval。

---

### 7.3 `layer6_memory` 映射与迁移

| 切片 | 内容 | Flag | 回滚 |
|------|------|------|------|
| **L6-a** | `MemoryFacade` + Kind↔Layer 映射表 | `SIGFORGE_MEMORY_LAYERS` | 直用 MemoryKind |
| **L6-b** | Write Policy：caller_role 强制（C-M5-10） | 随 L6-a | 关闭门面写校验（登记债务） |
| **L6-c** | **Read Policy**（§7.3.1）+ Orchestrator 召回经 Facade | 随 L6-a | 旧 query 路径 flag0 |
| **L6-d** | 去掉 Agent 直写 Episodic/Semantic | 随 Runtime | 旧 write 仅 flag0 |

**映射提醒：** `MemoryKind.RESEARCH` ≠ 合同 `ResearchEvidence`（C-M5-8）。

#### 7.3.1 Memory Read Policy（确认锁定）

| 层 | 读策略 |
|----|--------|
| **Working** | **仅当前 Session** 使用；跨 Session 读取视为违规或空 |
| **Episodic** | **按权限检索**（符号/角色/correlation 范围）；非授权调用拒绝或空结果 |
| **Semantic** | **仅提供 Context**；**不作为事实来源**（不替代 ResearchEvidence/Prediction；不进 Risk 权威输入） |

Read Policy 与 Write Policy（C-M5-10）同时由 Facade 强制；召回失败 → 空上下文，**不**放宽 L3/Policy。

---

### 7.4 `layer7_evolution` 映射与迁移

| 切片 | 内容 | Flag | 回滚 |
|------|------|------|------|
| **L7-a** | EvaluationRecord 对齐 §5.3；接 Outcome 多维字段 | `SIGFORGE_AGENT_EVALUATION` | 旧 Evaluation 最小路径 |
| **L7-b** | Reflector → Episodic only | 随 L7-a / Memory | 停写 Memory |
| **L7-c** | EvolutionUpdate 版本化 + Registry；ConfigPatch Adapter | `SIGFORGE_EVOLUTION_PROPOSE` | 仅报告 |
| **L7-d** | Research/Production 分 lane | 随 L7-c | 仅 Research |
| **L7-e** | Production：**Proposal → Validation → Approval → Apply**（§7.4.1） | `SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE` | 停在 Proposal |

**禁止：** optimizer 直写 live 配置绕过 version（C-M5-11/12）；Evolution 拥有 Risk/OMS 真相（C-M5-14）；**Proposal 直接修改线上行为**（C-M5-21）。

#### 7.4.1 Production Evolution 强制流水线（确认锁定）

```
Proposal → Validation → Approval → Apply
```

| 阶段 | 含义 |
|------|------|
| **Proposal** | 版本化 `EvolutionUpdate` / `EvolutionProposal`（唯一产出形状） |
| **Validation** | schema、白名单、touches_*、Research/Production class、证据 refs |
| **Approval** | 额外人工/门禁审批（Production 强制） |
| **Apply** | Controlled Config Pipeline 激活新 config version（可 rollback） |

**禁止：** `Proposal → Apply` 短路；`auto_apply` 跳过 Validation/Approval。

---

### 7.5 Replay 与 persistence 映射

| 切片 | 内容 | Flag | 回滚 |
|------|------|------|------|
| **RP-a** | ReplayEngine + EventStore loader | `SIGFORGE_REPLAY_ENGINE` | 模块下线 |
| **RP-b** | 版本溯源字段 + unavailable | 随 RP-a | — |
| **RP-c** | CLI/API `replay` 用例经 Orchestrator | 随 RP-a | 隐藏命令 |
| **RP-d** | 与 Simulation/OHLCV 入口隔离（文档+API） | 随 RP-a | — |

#### 7.5.1 Replay 依赖边界（确认锁定）

| 依赖（允许） | 不依赖（禁止） |
|--------------|----------------|
| **EventStore** | **Execution Engine** |
| **Schema Registry** | **Broker** / Exchange 客户端 |
| **Policy Events**（及脊柱事件流） | CommandBus 写路径 |
| **Runtime Trace**（只读，若有） | Config Mutation / Production Apply |
| Ledger / OMS **Projection**（只读） | 重跑 Risk/Approval 决策 |

Replay **只读**消费上述允许依赖（C-M5-15/19/22）。
---

### 7.6 推荐迁移总序（Small Changes First）

```
L4-a Runtime 壳
  → L6-a/b Memory 门面 + Write Policy
  → L4-b AI Output 强制
  → L4-c ToolGateway（可与 M4 flag 并行）
  → L7-a/b Evaluation + Reflector→Episodic
  → L7-c/d/e Evolution 版本化与受控激活
  → RP-a/b/c Replay
  → L4-d 认知事件埋点补齐（可与 RP 穿插）
```

依赖约束：

- Replay 审计级完整叙事依赖 M2 事件覆盖 + L4-d/M3 埋点  
- Production Evolution 激活不得先于 Controlled Pipeline  
- Memory Write Policy 须在 Reflector 写 Episodic 前或同切片落地  

---

### 7.7 兼容与「完成」定义

| 状态 | 含义 |
|------|------|
| M5 Design Exit | 本文 §1–§9 设计闭合（含实现交接） |
| M5 Implementation Exit | Migration Phase 5 验收项 + 本映射切片测试通过 |
| 包名 Target 终态 | **不**要求本阶段完成 `engines/*` 重命名 |

Legacy 直写 MemoryKind / 忽略 governance_level / optimizer_auto_apply 等，一律视为**迁移债务**，挂看板并设废弃条件（类似 M4 §6.4）。

---

### 7.8 §7 验收对照（设计层）

- [ ] L4/L6/L7/Replay 均有映射表与可回滚切片  
- [ ] Runtime 不替代 Legacy L4；治理以 Runtime Contract + L0–L3 为准（C-M5-20）  
- [ ] Memory Read Policy 落地（C-M5-20 配套 / §7.3.1）  
- [ ] Production Evolution 四段流水线（C-M5-21）  
- [ ] Replay 依赖边界无 Execution/Broker（C-M5-22）  
- [ ] 无「L4 = AI Output Level」混淆（C-M5-4）  
- [ ] 未要求物理大搬迁作为 Exit  

---

### 7.9 确认约束补丁（评审锁定）

> 2026-07-18 确认 §7 基本通过后追加；与上文冲突时以本表为准。**§7 至此锁定。**

| ID | 约束 |
|----|------|
| **C-M5-20** | **L4：** AI Runtime **不替代** Legacy L4 Pipeline；Legacy L4 为**输入来源**；Target Governance 以 **Runtime Contract + L0–L3** 为准 |
| **C-M5-20b** | **Memory Read Policy：** Working = 当前 Session；Episodic = 按权限检索；Semantic = 仅 Context，**不作为事实来源** |
| **C-M5-21** | **Production Evolution** 必须 `Proposal → Validation → Approval → Apply`；**禁止** Proposal 直接修改线上行为 |
| **C-M5-22** | **Replay** 依赖 EventStore / Schema Registry / Policy Events / Runtime Trace；**不依赖** Execution / Broker |

---

## 8. Feature Flags / 回滚 / 风险汇总

### 8.0 目的

汇总 M5 全部行为开关、回滚矩阵与风险登记，作为实现 Plan 与发布门禁的单一索引。默认：**全部增强能力关闭**；`analyze` / `trade --paper` 默认路径保持现网兼容。

---

### 8.1 Feature Flags 总表

| Flag | 默认 | 开启效果 | 关闭（回滚）效果 | 主章节 |
|------|------|----------|------------------|--------|
| `SIGFORGE_AGENT_RUNTIME` | **false** | Orchestrator 经 AgentRuntime 壳调度 | 直调 Legacy L4 Agents | §2 / L4-a |
| `SIGFORGE_AI_OUTPUT_GOVERNANCE` | **false** | L0–L3 强制；Builder 校验 governance_level | M1：忽略 level（兼容） | §3 / L4-b |
| `SIGFORGE_PLUGIN_HOST` | **false**（M4） | ToolGateway → Host 唯一权威 | legacy tools registry | §2.6 / L4-c |
| `SIGFORGE_MEMORY_LAYERS` | **false** | MemoryFacade + Read/Write Policy | 直用 MemoryKind | §4 / L6-* |
| `SIGFORGE_AGENT_EVALUATION` | **false** | EvaluationRecord 管道 | 旧 Evaluation 最小路径 | §5 / L7-a |
| `SIGFORGE_EVOLUTION_PROPOSE` | **false** | 版本化 EvolutionUpdate / Proposal | 无结构化提案 | §5 / L7-c |
| `SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE` | **false** | 允许 Production 走 Validation→Approval→Apply | 永不激活生产；最多 Research/提案 | §5 / L7-e；C-M5-21 |
| `SIGFORGE_REPLAY_ENGINE` | **false** | Decision Flow Replay API/CLI | 模块下线 | §6 / RP-* |

**兼容/废弃语义（不得当 Target 开关）：**

| 旧设置 | 处理 |
|--------|------|
| `optimizer_auto_apply` / `optimizer_dry_run` | 映射到 Propose + Production Activate；**禁止**绕过 C-M5-21 |
| M1 `use_order_command` / M3 `policy_spine_v1` | **非 M5 开关**；保持 M1–M3 纪律 |
| `event_envelope_v2` 等 M2 flags | Replay/埋点依赖；不在此重新定义 |

**解析纪律：** 每 flag 单一解析函数（env + settings）；启动期生效（v0 不要求热切换多实例）；开启前校验 **§8.1.1 依赖图**。

#### 8.1.1 Flag 依赖图（确认锁定）

```
SIGFORGE_AGENT_RUNTIME          ← 基础 Runtime（认知增强根）
    ├── SIGFORGE_AI_OUTPUT_GOVERNANCE
    ├── SIGFORGE_MEMORY_LAYERS
    ├── SIGFORGE_AGENT_EVALUATION
    │       └── SIGFORGE_EVOLUTION_PROPOSE
    │               └── SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE
    └── （可选并行）Tool 经 Host：SIGFORGE_PLUGIN_HOST
            └── 建议：AGENT_RUNTIME=1 时 ToolGateway 才走 Host 增强路径

SIGFORGE_REPLAY_ENGINE          ← 可独立于 Runtime（只读审计）
    └── 软依赖：M2 EventStore / Schema Registry / Policy Events
        （无则降级多 gaps，不得伪造完整叙事）
```

| 规则 | 说明 |
|------|------|
| **依赖声明** | 子 flag 的 `requires` 必须在 settings/文档中显式列出 |
| **禁止绕过** | **禁止**子能力在 `AGENT_RUNTIME=0` 时独立开启并改变 AI 主路径行为（Governance / Memory 门面主路径 / Evaluation→Evolution） |
| **校验失败** | 依赖未满足 → 子 flag **强制视为 OFF** + 启动警告（不半开） |
| **Replay 例外** | Replay 可不依赖 Runtime（C-M5-22）；但**禁止**依赖 Execution/Broker |
| **Activate 例外** | `PRODUCTION_ACTIVATE` **硬依赖** `EVOLUTION_PROPOSE=1`；且**永不**因 Propose 自动打开（C-M5-23） |

非法组合示例（必须拒绝）：

- `AI_OUTPUT_GOVERNANCE=1` 且 `AGENT_RUNTIME=0`（主路径）  
- `AGENT_EVALUATION=1` 或 `EVOLUTION_PROPOSE=1` 且 `AGENT_RUNTIME=0`  
- `EVOLUTION_PRODUCTION_ACTIVATE=1` 且 `EVOLUTION_PROPOSE=0`  

---

#### 8.1.2 Proposal vs Activate 权限隔离（确认锁定）

| 能力 | Flag | 含义 |
|------|------|------|
| **Propose** | `EVOLUTION_PROPOSE` | 仅产生**候选变更**（versioned Proposal）；**不**上线 |
| **Activate** | `EVOLUTION_PRODUCTION_ACTIVATE` | 仅允许对**已批准版本**走 Validation→Approval→Apply |
| **自动 Activate** | — | **禁止**（无 flag、无钩子、无 optimizer 捷径） |

- Propose 权限 ≠ Activate 权限（角色/CI 门禁可分）  
- Activate=1 仅表示「允许进入受控流水线」，**仍须**人工/门禁 Approval（C-M5-21）  
- `optimizer_auto_apply` **不得**映射为自动 Activate  

---

### 8.2 回滚矩阵

| 场景 | 动作 | 数据影响 | 红线是否保持 |
|------|------|----------|--------------|
| Runtime 异常 | `AGENT_RUNTIME=0` | 无；恢复 Legacy L4 直调 | 是 |
| 治理误伤 Intent | `AI_OUTPUT_GOVERNANCE=0` | 无 | 是（登记债务） |
| Memory 门面故障 | `MEMORY_LAYERS=0` | Kind 数据仍在；Legacy Path | 是 |
| Evaluation 噪声 | `AGENT_EVALUATION=0` | 评估段可停写 | 是 |
| 提案质量差 | `EVOLUTION_PROPOSE=0` | 历史 version 保留 | 是 |
| 误激生产配置 | `PRODUCTION_ACTIVATE=0` + `rollback(to_version)` | 指针回退；不删谱系 | 是 |
| Replay 缺陷 | `REPLAY_ENGINE=0` | 无写事实 → 无污染 | 是 |
| Host 问题 | `PLUGIN_HOST=0` | 回 legacy tools | 是 |

#### 8.2.1 回滚三不变式（确认锁定）

Flag OFF / version rollback 时必须同时成立：

| # | 不变式 |
|---|--------|
| **R1** | **不修改** EventStore / Decision Ledger / OMS **历史事实**（指针回退 ≠ 改写历史行） |
| **R2** | **不破坏** Contract / Schema（已注册 schema_version 与合同字段语义保持可读；禁止静默改同版本语义） |
| **R3** | Flag OFF 后恢复对应 **Legacy Path**（Orchestrator 直调 L4；MemoryKind；legacy tools 等），且**不**留下半开的第三条路径 |

另保留：不得削弱 Hard Risk / AI→Broker 禁令；Production 回滚用 version 指针。

---

### 8.3 风险汇总登记

| ID | 域 | 风险 | 缓解（设计已锁） |
|----|-----|------|------------------|
| RT-1…6 | Runtime | God Object；超时；双调度 | C-M5-1/2/7；§2.10 |
| G-* | Output | 伪 L3；legacy enum 当治理 | C-M5-5/6；§3.9 |
| MEM-* | Memory | 当事实；Agent 写 Semantic；Semantic 替 Research | C-M5-8/9/10/20b |
| EVO-* | Evolution | 直写 live；自动 Activate；宣称真相所有权 | C-M5-11…14/21/23 |
| RP-* | Replay | 当 Decision；推断版本；写事实；碰 Broker | C-M5-15…19/22 |
| MIG-1 | 迁移 | 大 PR 横跨 L4+L5+L7 | §7.6 分片 |
| MIG-2 | 迁移 | flag 语义漂移 / 绕过依赖图 | §8.1.1；C-M5-24 |
| MIG-3 | 迁移 | Legacy 债务无限期 | 看板废弃条件 |
| **DRIFT-*** | **AI Drift** | 见 §8.3.1 | Runtime Trace / Version Pinning / Evaluation Gate / Replay Validation |

#### 8.3.1 M5 AI Drift 风险（确认锁定）

| ID | Drift 模式 | 缓解控制 |
|----|------------|----------|
| **DRIFT-1** | Agent/模型行为相对训练或上次评估漂移，静默改变 Intent 质量 | **Runtime Trace** 必开（session/agent/tool/cost）；异常率进 Evaluation |
| **DRIFT-2** | 未钉扎 model/plugin/config version，结果不可复现 | **Version Pinning**：会话与 Proposal/Replay 记录 refs；缺失=`unavailable`（C-M5-17） |
| **DRIFT-3** | 低质量持续进 Evolution / 误激 Production | **Evaluation Gate**：无最低 Evaluation 指标/窗口则禁止 `EVOLUTION_PROPOSE` 升 Production；Activate 仍须审批 |
| **DRIFT-4** | 叙事与当时决策不一致却被当「新真相」 | **Replay Validation**：spine_coverage/gaps；Narrative≠Decision（C-M5-16）；禁止用 Replay 激活配置 |

---

### 8.4 发布与测试门禁（设计层）

#### 8.4.1 正向门禁

1. Flag 依赖图校验（非法组合拒绝启动增强路径）  
2. 治理：非 L3 不进 Policy；仅 Builder 创建 TradeIntent  
3. Memory Read/Write Policy；Semantic 非事实源  
4. Evolution：Propose≠Activate；无自动 Activate；Production 四段完整  
5. Replay：不写事实；unavailable；无 Execution/Broker 依赖  
6. 回归：全 flag=0 下 `analyze` / `trade --paper`  
7. 单 flag（及合法依赖闭包）垂直切片测试  

#### 8.4.2 Negative Path 门禁（确认锁定）

必须有测试/静态检查证明**不存在**下列边：

| 禁止边 | 说明 |
|--------|------|
| **Agent → Broker** | 无直连交易所/密钥路径 |
| **Agent → OrderCommand** | 无跳过 Builder/Policy 的命令构造 |
| **Plugin → Risk Override** | 无 Hard Reject 覆盖 / 永久禁止权 |
| **Evolution → Live Config** | 无 Proposal 直写线上配置（须 Activate 流水线） |
| **Replay → CommandBus** | 无回放 dispatch |

CI：上述任一边出现 ⇒ **阻断合并**。

---

### 8.5 与 M1–M4 Flags 共存

```
M1/M2/M3/M4 flags ──────────── 保持其文档与默认策略
M5 flags ───────────────────── 叠加在认知/演进/回放面
冲突时 ─────────────────────── Accepted ADR > 既有平面红线 > 本文
```

M5 **不得**为图方便默认打开 `policy_spine_v1` / live `use_order_command` / `EVOLUTION_PRODUCTION_ACTIVATE`。

---

### 8.6 §8 验收对照

- [ ] 全部 M5 flags 默认 false；依赖图可机读校验  
- [ ] 子能力不可绕过 Runtime 独立开主路径（C-M5-24）  
- [ ] Propose / Activate 权限隔离；禁止自动 Activate（C-M5-23）  
- [ ] 回滚三不变式 R1–R3（C-M5-25）  
- [ ] AI Drift 四控制（C-M5-26）  
- [ ] Negative Path 五边阻断（C-M5-27）  

---

### 8.7 确认约束补丁（评审锁定）

> 2026-07-18 确认 §8 基本通过后追加；与上文冲突时以本表为准。**§8 至此锁定。**

| ID | 约束 |
|----|------|
| **C-M5-23** | **Propose** = 候选变更；**Activate** = 已批准版本上线；二者权限隔离；**禁止自动 Activate** |
| **C-M5-24** | 声明 **flag dependency graph**；**禁止**子能力绕过基础 `AGENT_RUNTIME` 独立开启（Replay 只读例外见 §8.1.1） |
| **C-M5-25** | 回滚三不变式：不改 EventStore/Ledger/OMS 历史事实；不破坏 Contract/Schema；Flag OFF 恢复 Legacy Path |
| **C-M5-26** | 管理 **AI Drift**：Runtime Trace、Version Pinning、Evaluation Gate、Replay Validation |
| **C-M5-27** | Negative Path 门禁：不存在 Agent→Broker、Agent→OrderCommand、Plugin→Risk Override、Evolution→Live Config、Replay→CommandBus |

---

## 9. Implementation Handoff（实现交接）

### 9.0 状态声明

| 项 | 状态 |
|----|------|
| 本文 | **Design Ready** |
| 代码 | **未修改**（设计阶段约束） |
| 下一阶段 | 编写 `docs/implementation/M5_AI_Runtime_Implementation_Plan.md` → TDD → 按 §7.6 切片编码 |

---

### 9.1 权威输入（实现时只读）

| 文档 | 角色 |
|------|------|
| **本文** `M5_AI_Runtime_Design.md` | M5 设计权威（含 C-M5-1…27） |
| `SigForge_Migration_Plan.md` Phase 5 | 阶段目标与 Gap 验收 |
| `SigForge_Implementation_Plan.md` WP-M5.* | 总控 WP 骨架（若需同步） |
| `M2_Event_Design.md` §8 | Replay 契约源头 |
| `M1`–`M4` 设计文 | **不改**其已确认边界 |
| ADR-0205（及 0002/0008 等） | AI 权限宪法 |

冲突裁决：Accepted ADR > Constitution / spine > Target > **本文** > 旧 docs。

---

### 9.2 推荐工作包（WP）→ 对应切片

| WP | 主题 | 切片 | Flags（合法闭包） | 可验证交付 |
|----|------|------|-------------------|------------|
| **WP0** | 设计对照 + settings 骨架 + 依赖图校验 + Negative Path 钩子 | — | 全 0 | board=IN PROGRESS；非法 flag 组合测试 |
| **WP-M5.1** | AgentRuntime 壳 + SM + Timeout/Retry/Cost/Trace | L4-a | `AGENT_RUNTIME` | session 可观测；可回滚 Legacy |
| **WP-M5.2** | MemoryFacade + Read/Write Policy | L6-a/b/c | Runtime+`MEMORY_LAYERS` | C-M5-10/20b 测试 |
| **WP-M5.3** | AI Output L0–L3 强制 + Builder/Supervisor | L4-b | Runtime+`AI_OUTPUT_GOVERNANCE` | C-M5-5/6；G-1…G-10 |
| **WP-M5.4** | ToolGateway ↔ Host | L4-c | Runtime+`PLUGIN_HOST` | 无第三路径；无 Risk Override |
| **WP-M5.5** | EvaluationRecord + Reflector→Episodic | L7-a/b | Runtime+Evaluation（+Memory） | 输入集指标；Write Policy |
| **WP-M5.6** | Evolution 版本化 Proposal + Registry | L7-c/d | +`EVOLUTION_PROPOSE` | C-M5-11…14；无 Live Config 直写 |
| **WP-M5.7** | Controlled Pipeline：Validation→Approval→Apply | L7-e | +`PRODUCTION_ACTIVATE`（人工审批） | C-M5-21/23；无自动 Activate |
| **WP-M5.8** | ReplayEngine + 版本溯源 + CLI | RP-* | `REPLAY_ENGINE`（可独立） | C-M5-15…19/22；无 CommandBus |
| **WP-M5.9** | 认知事件埋点 + Drift 控制接线 | L4-d + DRIFT | 随 envelope | Trace/Pinning/Eval Gate/Replay Validation |
| **WP-EXIT** | Gap/board/Negative Path/全绿回归 | — | 按验收矩阵 | Migration Phase 5 Exit |

**顺序约束：** WP0 → 5.1 → 5.2 → 5.3 →（5.4 可与 5.3 后并行）→ 5.5 → 5.6 → 5.7 → 5.8（5.8 可在 M2 就绪后与 5.5+ 部分并行）→ 5.9 → EXIT。

**禁止：** 单 PR 同时改 Runtime + Policy spine + EventBus 拓扑；禁止实现期削弱 C-M5。

---

### 9.3 TDD / 验证焦点（交接清单）

| 焦点 | 最小断言 |
|------|----------|
| Runtime | ABORTED ⇒ 无 TradeIntent；cost/trace 字段存在 |
| Governance | L2 不得进 Policy；非 Builder 不得创建 TradeIntent |
| Memory | Agent 写 Semantic → 拒绝；Semantic 召回不进 Risk 权威输入 |
| Evolution | Propose 不改 live；Activate 无 Approval → 不 Apply；rollback 不改历史 Event |
| Replay | 无 EventStore 写；版本缺失=`unavailable`；无 Broker 依赖注入 |
| Negative Path | §8.4.2 五边静态+测试为 0 |
| Flag graph | 非法组合强制 OFF |
| 回归 | 全 flag=0：`analyze` / `trade --paper` |

---

### 9.4 文档与看板回写

实现期更新：

- `docs/architecture/migration-board.md`：M5 `READY` → `IN PROGRESS` → `DONE`  
- Gap：`P0-06`、`P1-09`、`P2-03`、`P2-11`  
- 若有行为级细化：补充/修订 ADR（不得静默弱化 ADR-0205）  
- Language Pack / boundary map：新增 Runtime/MemoryLayer/EvolutionUpdate/Replay 术语  

---

### 9.5 明确不在实现交接范围

- `layer*` → `engines/*` 物理大搬迁  
- Simulation 引擎 / OHLCV 与 Replay 合并  
- 无人值守 Production Activate  
- 完整 Aggregate ES Runtime  
- 默认打开 live Policy spine / OrderCommand  

---

### 9.6 Design Ready 检查单

- [x] §1 Scope  
- [x] §2 Agent Runtime（C-M5-1…4）  
- [x] §3 AI Output L0–L3（C-M5-5…7）  
- [x] §4 Memory（C-M5-8…10）  
- [x] §5 Evaluation→Evolution（C-M5-11…14）  
- [x] §6 Replay（C-M5-15…19）  
- [x] §7 映射迁移（C-M5-20…22）  
- [x] §8 Flags/回滚/风险（C-M5-23…27）  
- [x] §9 Implementation Handoff  
- [x] 附录 B 约束索引完整  
- [x] **未修改业务代码**  

**结论：M5 AI Runtime Design = Design Ready。允许启动 Implementation Plan。**

---

## 附录 A：设计过程记录

- 输入：M5 架构上下文摘要（Target + Migration + M1–M4）  
- §1–§7 逐节确认并锁定 C-M5-1…22  
- §8 确认后锁定 C-M5-23…27（flag 依赖图；Propose/Activate；回滚三不变式；AI Drift；Negative Path）  
- §9 Implementation Handoff；全文标记 **Design Ready**  
- **未修改任何业务代码**  

---

## 附录 B：约束索引（C-M5）

| ID | 摘要 |
|----|------|
| C-M5-1 | Runtime SM ≠ 交易 SM |
| C-M5-2 | Orchestrator 编排；Runtime 不替代 |
| C-M5-3 | Plugin Host Target 唯一权威；legacy 迁移 Adapter |
| C-M5-4 | Legacy L4 ≠ AI Output Level |
| C-M5-5 | L3 Candidate ≠ TradeIntent；仅 Builder 创建 Intent |
| C-M5-6 | Legacy AiOutputLevel enum 非治理依据 |
| C-M5-7 | Runtime Gate 不含 Risk/Portfolio/Approval |
| C-M5-8 | Semantic ≠ 实时事实 / ≠ ResearchEvidence；不直接影响 Risk |
| C-M5-9 | Ledger=已发生事实；Memory=上下文；Memory≠交易事实源 |
| C-M5-10 | Memory Write Policy |
| C-M5-11 | Evolution 版本化 + rollback；不覆盖生产 |
| C-M5-12 | Evolution 只产 Proposal；配置经受控流程 |
| C-M5-13 | Research / Production Evolution 隔离 |
| C-M5-14 | Evolution 无 Alpha/Risk/Portfolio/OMS 真相所有权 |
| C-M5-15 | Replay 不产生事实 |
| C-M5-16 | ReplayNarrative ≠ Decision |
| C-M5-17 | Replay 版本溯源；unavailable；禁止推断 |
| C-M5-18 | Replay ≠ Simulation |
| C-M5-19 | Replay 禁 CommandBus/Execution/Broker/Config Mutation |
| C-M5-20 | Runtime 不替代 L4；L4 为输入；治理=Runtime Contract+L0–L3 |
| C-M5-20b | Memory Read Policy |
| C-M5-21 | Production：Proposal→Validation→Approval→Apply |
| C-M5-22 | Replay 依赖 EventStore/Schema/Policy Events/Trace；不依赖 Execution/Broker |
| C-M5-23 | Propose ≠ Activate；禁止自动 Activate |
| C-M5-24 | Flag dependency graph；禁绕过 Runtime 开子能力 |
| C-M5-25 | 回滚三不变式（历史事实 / Contract·Schema / Legacy Path） |
| C-M5-26 | AI Drift：Trace / Version Pinning / Evaluation Gate / Replay Validation |
| C-M5-27 | Negative Path 五边阻断 |  
