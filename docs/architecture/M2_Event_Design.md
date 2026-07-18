# M2 事件架构设计（Event Architecture Design）

> **阶段:** M2 Event Backbone（设计已确认 — 实现完成 WP0–WP10）  
> **日期:** 2026-07-18  
> **状态:** 设计已确认；实现验收通过（2026-07-18）— ReplayEngine / Aggregate Runtime / Policy 全序仍延后  

> **实现:** 见 Implementation Plan；本文仍不含业务代码 diff  
> **评审补充:** CommandEnvelope 必含字段、Handler/Aggregate 契约边界、Event 不可变、Store vs Ledger、OMS 边界、双生命周期、发布前 Schema 校验、同 aggregate 因果序（均已并入正文）
> **依据:** `SigForge_Target_Architecture.md` §9、`SigForge_Migration_Plan.md` Phase 2、`M1_Contract_Design.md`、ADR-0203（Accepted）、现状 `core/event_bus` + `persistence/event_store`  
> **代码变更:** 本文**不修改代码**；实现须另走 ADR 细化（若需）→ Implementation Plan → TDD  
> **裁决顺序:** Accepted ADR > Constitution / spine / lifecycle > Target > 本文 > 旧 docs  

---

## 0. 设计摘要与已锁定决策

### 0.1 目标

让 SigForge 具备 **Quant OS 级事件驱动基础**：

- 跨平面事实经 EventBus 投递与可审计持久化  
- Command / Event 严格分离  
- 合同脊柱事件可投影到 Decision Ledger  
- 为 M5 Replay Engine 与 M3 引擎边界预留契约  

### 0.2 总体方案（已确认）

**方案 2 — 双轨骨干（Protocol 分层 + 兼容适配）**

```
Orchestrator
  → CommandBus.dispatch(CommandEnvelope) → Handler → Aggregate 状态变更（契约层）
  → EventBus.publish(EventEnvelope) → EventStore + Projectors + Subscribers
旧 Event / InProcessEventBus ← Compatibility Adapter ← 新 Envelope
```

### 0.3 范围锁定（评审确认）

| 决策 | 选择 |
|------|------|
| Replay Engine | 本文**完整设计**；**实现与验收在 M5** |
| EventBus 运行时 | Protocol **可插拔**；M2 仅实现 InProcess；分布式后端仅扩展点 |
| Aggregate | 定义**状态迁移契约**；**不**实现完整 Aggregate Runtime / ES 框架 |
| Command 拓扑 | **CommandBus / EventBus 分离**；共享元数据规范；Ledger 只认 Event |
| 事件溯源 | **Hybrid ES**（Order/Fill/Position/Decision 偏 ES；Feature/Cache/Metrics 偏 Snapshot） |
| 不扩大到 | M3 引擎边界接线、M5 Replay 实现、完整 DLQ、分布式总线实现 |

### 0.4 存储与真相源（总原则）

| 组件 | 职责 |
|------|------|
| **EventStore** | 领域**事实源**（append-only）；Event 写入后**不可修改** |
| **Decision Ledger** | 基于 Event 的**投影**；**不是**真相源；可重建、可停写 |
| **OMS** | Order / Position / Fill 的**唯一交易状态事实源** |
| **Execution** | 只消费 OMS 指令并返回事件；**禁止**保存交易状态（第二本账） |

---

## 1. EventBus 架构

### 1.1 定位

- Cross-cutting：投递 / 订阅 / 审计持久化 / 为 Replay 供流  
- **不做**业务决策、风控、下单  
- 跨平面：必须经 EventBus（或等价 Message 边界）  
- 平面内：Orchestrator 可同步调度；**完成必发领域 Event**

### 1.2 分层拓扑

```
┌─────────────────────────────────────────────────────────┐
│ Control: Orchestrator / CLI / API                       │
└─────────────┬───────────────────────────┬───────────────┘
              │ CommandBus.dispatch       │ await / subscribe
              ▼                           │
┌─────────────────────────┐               │
│ CommandBus (进程内)      │               │
│ · 路由 Command → Handler │               │
│ · 不入 EventStore/Ledger │               │
└─────────────┬───────────┘               │
              │ Handler → 状态变更（契约） │
              ▼                           │
┌─────────────────────────┐               │
│ Engines (按平面)         │───────────────┤
└─────────────┬───────────┘               │
              │ EventBus.publish          │
              ▼                           ▼
┌─────────────────────────────────────────────────────────┐
│ EventBus Protocol（可插拔后端）                          │
│ M2 实现: InProcessEventBus（增强）                       │
│ 远期: Kafka/NATS/...（仅扩展点，本阶段不实现）            │
└───────┬─────────────────┬─────────────────┬─────────────┘
        ▼                 ▼                 ▼
  EventStore        Projectors         Live Subscribers
  (append-only)   (Ledger/Obs/…)      (OMS handler 等)
        │                 │
        │                 └── Ledger = 投影，非真相源
        └── 领域事实源；不可变
```

### 1.3 EventBus Protocol（可插拔）

```text
publish(event: EventEnvelope) -> None
subscribe(event_type: str, handler: EventHandler) -> Subscription
unsubscribe(subscription) -> None
replay_stream(query: EventQuery) -> AsyncIterator[EventEnvelope]
  # M2: by correlation_id / trace_id / aggregate_id
  # 顺序: 同 aggregate_id 内因果序；同 correlation 内 sequence / occurred_at
```

约束：

- 后端可换，**语义不换**  
- 发布前须经 **Schema Registry 校验**（见 §4；与 Command 对称）  
- M2 可靠性分层：认知面 best-effort + 可审计；Policy/OMS 关键订阅失败 → **安全拒绝 / 隔离日志**（完整 DLQ 可延后）  
- 禁止：Bus 上 Swarm 下单；未知 EventType 直达 Execution  

### 1.4 顺序保证

| 范围 | 规则 |
|------|------|
| 同一 `aggregate_id` | 事件必须保持**因果顺序**（causation 链 / 单调 `sequence`） |
| 同一 `correlation_id` | 支持按 `sequence`（优先）或 `occurred_at` + store 次序回放 |
| 跨聚合 | 不保证全局全序；靠 `causation_id` / 新 Command 协作 |

### 1.5 OMS / Execution 边界（事件面）

| 角色 | 允许 | 禁止 |
|------|------|------|
| **OMS** | 作为 Order / Position / Fill **唯一事实源**；发布订单/成交/仓位领域事件 | 被 Execution 旁路改账 |
| **Execution** | 消费 OMS 发出的执行指令事件/命令结果；回报 Fill/Reject 等事件 | **保存**交易状态；维护第二本持仓/订单账 |
| **EventBus** | 投递上述事件 | 替 OMS 做状态合并决策 |

与投影冲突时：**OMS 事实优先**；Ledger/读模型以 OMS 事件为准纠正。

### 1.6 与现状关系

- 演进现有 `core/event_bus/protocol.py`  
- 现有 `InProcessEventBus` 经 **Compatibility Adapter** 继续服务旧 `Event`（见后续兼容章）  
- 新路径只发 `EventEnvelope`  

---

## 2. Command / Event 分离

### 2.1 语义

| | Command | Event |
|--|---------|-------|
| 含义 | 请求做某事 | 已发生的事实 |
| 时态 | 祈使 | 过去式 |
| 可否入 Ledger | **否** | **是**（经投影） |
| 可否入 EventStore | **否** | **是** |
| 失败语义 | 拒绝 / 校验失败（可无领域 Event） | 已发生不可撤回；更正靠**新增 Event** |

流：

```
Command → CommandHandler → (契约层) 状态迁移意图 → Event(+s)
```

### 2.2 CommandEnvelope（M2 必含字段）

| 字段 | 说明 |
|------|------|
| `command_id` | 全局唯一命令 ID |
| `command_type` | 命令类型（如 `SubmitTradeIntent`） |
| `idempotency_key` | 幂等键；相同 key 的重复 dispatch 不得产生重复副作用 |
| `issuer` | 发起方（orchestrator / engine / cli / api / plugin-host…） |
| `correlation_id` | 用例关联 ID（与 Event 共用；兼容旧 `trace_id`） |
| `schema_version` | 命令 schema 版本；**新路径必填**；发布前 Registry 校验 |
| （建议）`causation_id` | 触发本命令的上游 message id（可选） |
| （建议）`issued_at` | 发起时间 |
| （建议）`payload` / `payload_ref` | 命令体或载荷引用 |

### 2.3 CommandBus

```text
dispatch(command: CommandEnvelope) -> CommandResult
  # CommandResult: accepted | rejected | completed(refs)
register(command_type: str, handler: CommandHandler) -> None
```

- M2：进程内、同步 await Handler  
- Orchestrator 是主要 `dispatch` 调用方  
- **不入** EventStore / Ledger  
- 过渡期允许：旧同步函数调用 + 补发 Event  

### 2.4 CommandHandler 边界（M2）

M2 **只定义**接口与职责，**不**实现完整领域运行时：

| 做 | 不做 |
|----|------|
| 校验 CommandEnvelope / Schema | 完整 Aggregate Runtime（`apply` 循环、快照装载器等） |
| 幂等（`idempotency_key`） | 完整 Event Sourcing 聚合执行框架 |
| 调用现有引擎/服务完成用例步骤 | 在 Handler 内直连 Broker |
| 成功后发布 0..n 个领域 Event | 把 Command 写入 EventStore 当事实 |
| 返回 `CommandResult` | 静默吞掉 Policy 否决 |

```text
CommandHandler.handle(cmd: CommandEnvelope) -> CommandResult
```

### 2.5 生命周期

**Command**

```
Created → Dispatched → Accepted | Rejected → Completed
```

- `Accepted` / `Rejected`：Handler 业务结论（校验/幂等/业务拒绝走 `Rejected`）  
- `Completed`：dispatch 调用结束的终态（Accepted 与 Rejected **都会**进入 Completed）  
- `Rejected`：通常无成功领域 Event（可有审计告警，仍非 Ledger 事实脊柱）  
- 领域事实仅以已发布 **Event** 为准  

**Event**

```
Created → Validated → Stored → Published → Projected
```

- `Validated`：Schema Registry 校验通过  
- `Stored`：写入 EventStore（此后**不可变**）  
- `Published`：投递给订阅者  
- `Projected`：Ledger / 读模型等投影完成（投影失败可重试；不回写改 Store）  

### 2.6 Event 不可变原则

- Event **一旦写入 EventStore，不允许修改或删除**（运维级物理删除不在 M2 产品语义内）  
- 修正、撤销、补偿一律通过 **新增 Event** 表达（如 `OrderCancelled`、`PolicyVerdictSuperseded`）  
- Decision Ledger 等投影可重建；不得反向“改正” Store 中的历史行  

### 2.7 命名约定

| 种类 | 命名例 |
|------|--------|
| Command | `SubmitTradeIntent`, `IssueOrderCommand` |
| Event | `TradeIntentSubmitted`, `PolicyVerdictRecorded`, `OrderAccepted` |
| 旧 EventType | `trade_intent` 等 → 映射表（兼容章） |

### 2.8 Aggregate 候选与 M2 边界

核心 Aggregate 候选（与 Target §9.4 对齐）：

| Aggregate | 说明 |
|-----------|------|
| `TradeIntent` | 统一交易意图 |
| `PolicyVerdict` | Risk Pre/Post + Portfolio + Approval 聚合裁决 |
| `Order` | 订单（OMS 真相） |
| `Position` | 仓位（OMS 真相） |
| `Prediction` | 预测（认知面；非下单指令） |

**M2 只定义状态迁移契约**（状态枚举、合法迁移、触发 Command/Event）——见后续 Aggregate 章。  
**不实现**完整 Aggregate Runtime；跨聚合协作通过新 Command 或下游订阅，禁止直改他聚合私有状态。

### 2.9 红线

- Command **永不**当作审计事实  
- 无 Policy 的 Command/Event **不得**生成可执行 Order  
- AI/Plugin 不得 `dispatch` 直达 Broker 的 Command  
- Execution 不得保存 Order/Position/Fill 真相  

---

## 3. Event Envelope 设计

### 3.1 目标字段（对齐 Target §9.5 + 顺序保证）

| 字段 | 必填 | 说明 |
|------|------|------|
| `event_id` | 是 | 全局唯一 |
| `event_type` | 是 | 目录中的类型名 |
| `occurred_at` | 是 | 事实发生时间（替代/并存旧 `timestamp`） |
| `correlation_id` | 是 | 用例关联；**兼容映射**旧 `trace_id` |
| `causation_id` | 建议 | 上游 `command_id` 或 `event_id` |
| `producer` | 是 | 生产方；**兼容映射**旧 `source` |
| `plane` | 建议 | Cognition / Policy / Execution / Evolution / Control |
| `schema_version` | 是 | 与 Registry 对齐 |
| `aggregate_type` | 条件 | 绑定聚合时必填（如 `Order` / `TradeIntent`） |
| `aggregate_id` | 条件 | 绑定聚合时必填；同聚合顺序键；OMS 用稳定业务 ID |
| `sequence` | 条件 | 存在 `aggregate_id` 时必填或由 Store 分配；同聚合严格递增 |
| `payload` | 与 ref 二选一 | 小载荷内联 |
| `payload_ref` | 与 payload 二选一 | 大对象/合同快照引用（推荐脊柱合同） |

### 3.2 与旧 `Event` 映射

| 旧字段 | 新字段 |
|--------|--------|
| `trace_id` | `correlation_id`（读旧时填充；写新时可回填 `trace_id` 兼容列） |
| `source` | `producer` |
| `timestamp` | `occurred_at` |
| `payload` | `payload`（无 ref 时） |

Adapter 保证：旧消费者仍可读扁平 `Event`；新消费者只认 `EventEnvelope`。

### 3.3 不变性与校验点

```
Created → Validated(Schema) → Stored(不可变) → Published → Projected
```

- Store 成功后禁止改字段  
- 更正 = 新 Event + 新 `causation_id` 指向被更正事件  

### 3.4 载荷纪律

- 脊柱合同（Prediction / TradeIntent / …）优先 **`payload_ref` → contracts 对象/ledger 键**，避免 Bus 上巨型重复  
- 执行关键路径可内联最小决策字段，但不得用 Event 替代 OMS 账本  

---

## 4. Event Schema Registry

### 4.1 职责

管理 **Event 与 Command** 的：

- `type` → 当前 / `supported` `schema_version`  
- 兼容策略（backward / forward / none）  
- 可选：JSON Schema / Pydantic 模型注册名  
- Migration 钩子声明（M2 v0：声明 + 校验；复杂迁移可后置）  

### 4.2 发布前强制校验

| 通道 | 规则 |
|------|------|
| `EventBus.publish` | **必须** `Registry.validate_event(envelope)` 通过，否则拒绝发布、**不写入** Store |
| `CommandBus.dispatch` | **必须** `Registry.validate_command(envelope)` 通过，否则 `Rejected`，不进 Handler 副作用 |

M2 v0 允许：未知旧 `EventType` 走 **兼容模式**（feature flag）— 仅旧 Adapter 路径；新类型一律强制注册。

### 4.3 Registry v0 API（设计）

```text
register(type: str, kind: event|command, version: str, schema: SchemaRef, compatibility: Compat) -> None
get(type: str, version: str | None) -> SchemaRegistration
validate_event(env: EventEnvelope) -> ValidationResult
validate_command(env: CommandEnvelope) -> ValidationResult
list_versions(type: str) -> list[str]
```

### 4.4 兼容策略（M2 起步）

| 策略 | 含义 | 默认用于 |
|------|------|----------|
| `backward` | 新消费者可读旧版本载荷 | 多数领域 Event |
| `none` | 版本必须精确匹配 | 破坏性变更窗口 |
| `forward` | 旧消费者可读新版本（慎用） | 极少；需显式声明 |

版本号建议：`v1`、`v2` 整型字符串；**禁止**静默改同版本语义。

### 4.5 与 M1 / 目录关系

- `EventType` 目录扩展覆盖脊柱节点（Alpha、Signal、Risk Pre/Post、Portfolio、Approval、OrderCommand、Outcome…）  
- 每个新类型在 Registry **先注册再发布**  
- 合同字段演进走 M1 contracts + 此处 `schema_version`，不在 Bus 上私加未注册字段  

### 4.6 非目标（M2）

- 多集群 Schema 中心 / Confluent 级平台  
- 自动生成跨语言 SDK  
- 完整 payload 字节级 migration 引擎（只留接口钩子）  

---

## 5. Event Store

### 5.1 定位

| 原则 | 说明 |
|------|------|
| 职责 | 领域 **事实源**（append-only 日志） |
| 不可变 | 写入成功后禁止 UPDATE/逻辑改写；更正 = 追加新 Event |
| 非职责 | 不做业务决策；不是 OMS 账本；不是 Ledger |
| 与 Bus | `publish` 路径：Validate → **Store.append** → Notify subscribers |
| Hybrid ES | Order / Fill / Position / Decision 类事件进 Store；Feature/Cache/Metrics 可用 Snapshot 旁路（不强制每条进 ES） |

### 5.2 接口（M2 设计）

```text
append(event: EventEnvelope) -> AppendResult
  # 分配/校验同 aggregate_id 的 sequence（若缺失则 Store 分配）
  # 冲突：重复 event_id → idempotent ignore；sequence 回退 → reject

read(query: EventQuery) -> list[EventEnvelope] | AsyncIterator
  # EventQuery: correlation_id? | trace_id? | aggregate_type+aggregate_id?
  #            | time_range? | event_types? | after_sequence?

last_sequence(aggregate_type, aggregate_id) -> int | None
```

演进现有 `SQLiteEventStore`：增列（correlation/causation/schema_version/plane/aggregate_*/sequence），保留 `trace_id`/`source`/`timestamp` 兼容读写。

### 5.3 顺序与并发（契约）

- 同一 `aggregate_id`：**因果序**；`sequence` 严格递增  
- `append` 在同聚合上串行化（进程内锁 / DB 约束即可；不引入分布式共识）  
- 跨聚合：无全局全序义务  

### 5.4 明确不做（M2）

- 完整快照存储引擎与自动 snapshot 调度  
- 多副本复制 / 流式 CDC 平台  
- 从事件流 **物化聚合根运行时**（`rehydrate()` 框架）— 留给需要时的 M3+  
- 删除历史或改写 payload 的运维 API（产品语义禁止）  

### 5.5 与 Ledger / OMS

```
EventStore  = 发生过什么（事实日志）
OMS         = Order/Position/Fill 当前交易真相（可与订单事件互证）
Ledger      = 决策链投影（可丢可重建，以 Store+OMS 事件为准）
```

---

## 6. Aggregate 状态迁移

### 6.1 M2 边界（硬）

| 做 | 不做 |
|----|------|
| 定义候选 Aggregate、状态枚举、合法迁移表 | 完整 Aggregate Runtime（`apply` 循环、仓储、快照） |
| 标明触发 **Command / Event** | 强制所有状态仅由事件回放得出 |
| 约定 `aggregate_id` / 顺序字段用法 | Event Sourcing 执行框架 |
| 契约测试可用（表驱动：from + event → to / illegal） | 替换 OMS 内部状态机实现 |

引擎/OMS **可继续**用现有对象状态；M2 要求对外发出的 Event **声明**迁移后的状态事实，并符合下表。

### 6.2 候选 Aggregate

`TradeIntent` · `PolicyVerdict` · `Order` · `Position` · `Prediction`

### 6.3 状态与迁移契约（v0）

**TradeIntent**

| From → To | 触发（例） |
|-----------|------------|
| `Draft` → `Submitted` | Cmd `SubmitTradeIntent` / Evt `TradeIntentSubmitted` |
| `Submitted` → `UnderPolicy` | Evt `PolicyEvaluationStarted` |
| `UnderPolicy` → `Accepted` \| `Rejected` | Evt `PolicyVerdictRecorded` |
| `Accepted` → `OrderRequested` | Evt `OrderCommandIssued` |
| `*` → `Superseded` | 补偿/更正类 Event |

**PolicyVerdict**

| From → To | 触发（例） |
|-----------|------------|
| `Pending` → `PreChecked` | Risk Pre 结果事件 |
| `PreChecked` → `Sized` | Portfolio sizing 事件 |
| `Sized` → `PostChecked` | Risk Post 事件 |
| `PostChecked` → `Approved` \| `Denied` | Approval 事件 |
| 任一步失败 → `Denied` | 对应否决事件（顺序不可跳，与脊柱一致） |

**Order**（OMS 真相；Execution 不持有）

| From → To | 触发（例） |
|-----------|------------|
| `Created` → `Accepted` \| `Rejected` | OMS 受理事件 |
| `Accepted` → `Submitted` | 发往 Execution 的指令已发出 |
| `Submitted` → `PartiallyFilled` \| `Filled` \| `Cancelled` \| `Rejected` | Fill / 取消 / 拒单事件 |
| 终态不可回退；更正靠新 Event + 新迁移（如 `CancelRequested`→`Cancelled`） |

**Position**

| From → To | 触发（例） |
|-----------|------------|
| `Flat` → `Open` | 首 Fill 导致开仓 |
| `Open` → `Open`（数量变更） | 增仓/减仓 Fill（状态可同，**持仓数量在 payload/OMS**） |
| `Open` → `Flat` | 平仓完成 |
| 冲突以 **OMS** 为准，投影跟随 OMS 事件 |

**Prediction**

| From → To | 触发（例） |
|-----------|------------|
| `Produced` → `Published` | 预测已进入脊柱/Bus |
| `Published` → `Superseded` | 同 symbol/horizon 更新 |
| **禁止**出现下单态（无 `Executable` / `Ordered`） |

### 6.4 契约接口（非 Runtime）

```text
AggregateTransitionCatalog
  legal(aggregate_type, from_state, event_type) -> bool
  next_state(aggregate_type, from_state, event_type) -> state | error

# M2：供校验 / 测试 / 文档；不强制 Handler 内嵌完整状态机引擎
# M3：各引擎边界可选择接入执行器
```

规则：

- Event **只能**声明所属 Aggregate 的状态变化  
- 跨聚合：发 Command 或订阅下游，禁止直改他聚合私有状态  
- 同一 `aggregate_id` 事件因果序（见 §1.4 / §5.3）  

### 6.5 与 Hybrid ES

- Order / Position /（决策相关）偏 **事件陈述状态变迁**  
- Prediction / 中间认知物可快照 + 关键事件  
- **不**要求 M2 用事件流重建全部内存聚合  

---

## 7. Projection 机制

### 7.1 定位

Projector = 订阅（或读）EventStore/Bus 上的领域 Event，**派生读模型**；不产生新的交易真相。

| 投影 | M2 目标 | 真相关系 |
|------|---------|----------|
| **Decision Ledger** | 消费脊柱事件，补齐 M1「决策–执行最小投影」→ 朝 Research→Outcome 链扩展 | **投影**；可停写、可重建 |
| Observability / 指标 | 可选薄投影 | 非事实源 |
| Evolution 输入 | 预留订阅 Outcome / 质量字段 | 不获执行权 |

### 7.2 接口（契约）

```text
Projector
  name: str
  interested_types: list[event_type]
  project(event: EventEnvelope) -> ProjectResult  # applied | skipped | retryable_fail | poison

ProjectionRunner
  register(projector: Projector) -> None
  # 实时：挂 EventBus.subscribe
  # 重建：EventStore.read(query) 按序 replay → project（幂等）
```

纪律：

- **幂等**：同一 `event_id` 重复投影不得双记  
- **只读 Store**：禁止 Projector 改写 EventStore  
- **失败**：可重试分类 + 毒消息隔离日志（完整 DLQ 可延后）  
- 与 OMS 冲突：**OMS 事件优先**；Ledger 跟 OMS，不发明第二持仓  

### 7.3 Decision Ledger 投影范围（M2）

| 阶段节点 | 事件（例） | Ledger 动作 |
|----------|------------|-------------|
| Prediction | `PredictionPublished` | 写/链上 prediction_ref |
| TradeIntent | `TradeIntentSubmitted` | 链上 intent |
| Policy | `PolicyVerdictRecorded` | 链上 verdict（含 deny） |
| OrderCommand | `OrderCommandIssued` | 链上 command refs |
| Order/Fill | OMS 领域事件 | 链上执行结果（不替代 OMS） |
| Outcome | `OutcomeRecorded` | 链上 outcome（满足 M1 R-P2-1 最低字段） |

M1 手工拼装路径可并存；flag 切换到 Projector 后，以事件投影为准。  
Alpha/Signal 等若 M1 仍为债务类型：有事件则投影，无则允许链上空洞并挂账（不虚构 Signal）。

### 7.4 明确不做（M2）

- 通用 CQRS 查询总线 / 多读模型平台  
- Projector 内做风控或下单  
- 用 Ledger 覆盖 OMS 余额/仓位  

---

## 8. Replay Engine 设计

> **实现与验收：M5**（Migration Plan）。本节只定 **接口与契约**，M2 不实现引擎本体。  
> M2 交付的是其输入面：Envelope、Store 查询、顺序、脊柱事件覆盖。

### 8.1 目标与非目标

| 目标 | 非目标 |
|------|--------|
| Historical Event Stream → **Decision Flow Replay**（审计/调试叙事） | 比特级重放外部交易所成交 |
| 给定 `correlation_id` 重建 Intent→Policy→Order/Outcome 叙事 | 等同 OHLCV `replay_backtest` 重算 |
| 只读；可整模块下线 | 回放时自动向 Broker 再下单 |
| 区分三种“replay”词汇 | 替换 Aggregate Runtime / 完整 ES rehydrate |

三种 replay 词汇（文档必须分开）：

1. **Bus/Store 读回放** — 已有 `by_trace`；M2 增强查询  
2. **OHLCV 回测重算** — Evolution/backtest；非本引擎  
3. **Decision Flow Replay（本引擎）** — 事件流决策叙事；**M5 实现**  

### 8.2 契约接口（M5 实现）

```text
ReplayRequest
  correlation_id: str
  # 可选: from_occurred_at, to_occurred_at, event_types, include_commands: false

ReplayNarrative
  correlation_id: str
  steps: list[ReplayStep]   # 有序：envelope 摘要 + 合同 ref + aggregate 状态声明（若有）
  gaps: list[GapMarker]     # 脊柱缺失节点（不静默填假）
  warnings: list[str]       # 如旧 trace 映射、schema 降级

ReplayEngine  # M5
  replay(request: ReplayRequest) -> ReplayNarrative
  # 输入: EventStore.read(correlation_id) 按 sequence/occurred_at
  # 禁止: dispatch Command 到 live CommandBus；禁止触达 Broker
  # 可选只读: 展示 OMS 当时快照 ref（若有），不修改 OMS
```

### 8.3 与 Aggregate / Projector

- Replay **可展示** Event 上声明的 aggregate 状态（契约字段），**不**运行 Aggregate Runtime  
- 可选择对 Narrative 跑只读 Projector 重建 Ledger 视图；默认不写生产 Ledger  
- 不要求 `rehydrate(Order)` 完整 ES 聚合  

### 8.4 依赖（M2 必须先满足，供 M5）

- Envelope：`correlation_id` / `causation_id` / `schema_version`  
- Store：按 correlation / aggregate 有序读取  
- 脊柱关键节点有 EventType + 实际埋点（Migration M2 验收）  
- Command **默认不入** Replay 事实流（`include_commands=false`）；叙事以 Event 为准  

### 8.5 安全红线

- Replay ≠ 交易重放  
- AI/Evolution 消费 Replay 输出不得获得执行权  
- 缺失事件 → `gaps`，禁止脑补 OrderCommand  

---

## 9. 与 M1 Contracts 集成

### 9.1 原则

- M1 合同 = **语义脊柱**；M2 事件 = **事实投递与审计载体**  
- Event / Command 的 `payload` 或 `payload_ref` 指向 M1 合同实例（或稳定 ref），**不在 Bus 上另造平行业务模型**  
- 遵守 M1 评审约束（R-P1-* / R-P2-*）：Projection 与事件不得用 Prediction 冒充 Signal/Intent；OrderCommand 保持 requested vs authorized 分离等  

### 9.2 合同 → 事件映射（v0）

| M1 合同 | 典型 Event（过去式） | 典型 Command（祈使） | 备注 |
|---------|----------------------|----------------------|------|
| `Prediction` | `PredictionPublished` | （引擎内生产，可选 `PublishPrediction`） | 无下单字段 |
| `AlphaAssessment` / `SignalBundle` | 有则发对应 Event | — | M1 债务类型：不虚构 |
| `TradeIntent` | `TradeIntentSubmitted` | `SubmitTradeIntent` | 经 Builder；多源 |
| `PolicyVerdict` / Partial | `PolicyVerdictRecorded` | `EvaluatePolicy` | Deny 也必须有 Event |
| `OrderCommand` | `OrderCommandIssued` | `IssueOrderCommand` | 仅 Policy 通过后 |
| Order / Fill / Position（OMS） | `OrderAccepted` / `FillReceived` / … | OMS 内部命令不入 Ledger | OMS 真相 |
| `Outcome` | `OutcomeRecorded` | `RecordOutcome` | 满足 R-P2-1 最低字段 |

`correlation_id` 贯穿合同 ref 与 Envelope，与 M1 Intent/Ledger 字段对齐。

### 9.3 载荷

- 优先：`payload_ref = { contract_type, contract_id | storage_key }`  
- 小事件可内联合同摘要字段，但以 contracts 模块类型为准  
- Schema Registry 的 schema 绑定 **合同版本或 envelope.schema_version**，避免 drift  

### 9.4 Ledger

- M1 Ledger v0 手工路径保留  
- M2 Projector 消费上表事件做链上投影；flag 控制切换  
- Ledger **仍是投影**；合同对象权威在生产者 + EventStore 事实 + OMS（交易态）  

### 9.5 非目标（M2）

- 重写 M1 合同字段  
- 完整 Policy Pre→Portfolio→Post 接线（**M3**）  
- 用事件绕过 Builder / Policy 生成 OrderCommand  

---

## 10. 与现有 EventBus 兼容方案

### 10.1 现状锚点

- `Event(event_id, event_type, trace_id, source, timestamp, payload)`  
- `InProcessEventBus.publish/subscribe/replay(trace_id)`  
- `SQLiteEventStore` 按 `trace_id` 存储  
- 消费者例：`ExecutionIntentHandler` ← `TRADE_INTENT`  

### 10.2 策略：Adapter 双轨（非大爆炸）

```
新路径: CommandBus / EventEnvelope / Registry / Store(新列)
                    │
                    ▼
            Compatibility Adapter
               ┌────┴────┐
               ▼         ▼
        旧 Event 视图   新 EventEnvelope
        (旧 subscribe)  (新 subscribe)
```

| 机制 | 行为 |
|------|------|
| **写出兼容** | 发 `EventEnvelope` 时 Adapter 可投影为旧 `Event`（`correlation_id→trace_id`, `producer→source`, …）供旧 handler |
| **读入兼容** | 旧 `publish(Event)` 经 Adapter 升格为 Envelope（缺省字段：`schema_version=legacy`, `plane` 可空） |
| **Store** | 新列可空；旧行可读；`by_trace` ≡ `correlation_id` 查询别名 |
| **Feature flag** | `event_envelope_v2` / `command_bus_v1` / `ledger_projector_v1`；关闭则回退旧路径 |
| **Registry** | 旧类型兼容模式仅限 Adapter；新类型强制注册 |

### 10.3 EventType 演进

- 保留现有枚举值字符串（如 `trade_intent`）以免旧订阅断裂  
- 新增脊柱类型用新名字；文档给出 **旧名 → 新名** 映射表（实现计划细化）  
- 逐步让 `TRADE_INTENT` 载荷与 `TradeIntentSubmitted` 对齐（可双发过渡，短期后单发）  

### 10.4 回滚（对齐 Migration）

1. 关 flag → 旧订阅忽略未知类型  
2. Envelope 新字段可选；旧反序列化仍成功  
3. CommandBus 旁路回「直接调用 + 补发 Event」  
4. Projector 停写不影响 OMS  

### 10.5 验收相关（兼容面）

- 旧 `test_event_bus` 类用例在 Adapter 下仍绿  
- 新 Envelope 路径契约测试独立  
- 无「无 Policy 事件直达下单」回归  

### 10.6 明确不做（M2）

- 删除 `InProcessEventBus` 或强制全库改调用点  
- 引入 Kafka 等外部总线实现  
- 一次迁移所有 `layer*` 发布点（薄埋点增量即可）  

---

## 11. M2 验收对照

对照 `SigForge_Migration_Plan.md` Phase 2（设计层承诺；实现另开 Plan）：

| Migration 验收项 | 本文落点 |
|------------------|----------|
| 脊柱关键节点均有对应 EventType | §4.5、§9.2 |
| Envelope 含 correlation/causation/schema_version（或兼容映射） | §3、§10.2 |
| Command 与 Event 分离；Ledger 只以 Event/投影为事实 | §2、§5.5、§7 |
| Orchestrator 可 await 关键事件完成 trade paper 路径 | §1.2、§2.3（实现期） |
| 无「无 Policy 的事件直达下单」 | §1.5、§2.9、§9.5、§10.5 |
| Schema Registry v0：event_type→schema_version 可查询 | §4 |
| Gap P1-05 / P1-06 / P1-10；P2-01（v0） | 全文；看板实现期更新 |

**明确延后（不阻塞 M2 设计，不计入 M2 实现验收除非 Plan 另定）：**

| 项 | 阶段 |
|----|------|
| Decision Flow Replay Engine 实现 | **M5**（§8 仅契约） |
| 完整 Aggregate / ES Runtime | **非 M2**（§6 仅契约） |
| 完整 Policy 接线 | **M3** |
| 完整 DLQ / 分布式 Bus | M2 尾或更后；本文仅最小失败隔离 |

---

## 12. 非目标与后续

### 12.1 M2 非目标

- Agent Swarm 经 Bus 下单  
- AI/Plugin 直连 Broker  
- 完整 Event Sourcing 聚合执行框架  
- 默认引入外部消息中间件  
- 为架构漂亮一次性搬迁全部 `layer*`  
- 将 OHLCV 回测重算等同于 Decision Replay  

### 12.2 后续阶段

| 阶段 | 事件相关焦点 |
|------|----------------|
| M3 | 引擎边界；CommandHandler 接入真实 Policy 链；可选接入迁移契约执行器 |
| M4 | Plugin Host；插件只经 Host 发 Command/Event |
| M5 | ReplayEngine 实现与审计用例；Outcome→Evolution 运营闭环（无执行权） |

### 12.3 实现纪律

需求 → 架构（本文）→ ADR 细化（若需）→ Implementation Plan → TDD → 小步编码 → 测试 → Review  

原则：Small Changes First；flag 可回滚；先 Adapter 后切默认路径。

---

## 附录 A：术语

| 术语 | 含义 |
|------|------|
| CommandEnvelope | 命令信封（含 command_id / idempotency_key / issuer / correlation_id 等） |
| EventEnvelope | 领域事件信封（事实；可入 Store） |
| CommandBus | 命令投递；不入 EventStore/Ledger |
| EventBus | 事件投递；可插拔后端；M2=InProcess |
| EventStore | 领域事实源（append-only，不可变） |
| Decision Ledger | 事件投影；非真相源 |
| AggregateTransitionCatalog | 状态迁移契约表；非 Runtime |
| ReplayEngine | 决策流叙事回放（M5 实现） |
| Compatibility Adapter | 旧 Event ↔ 新 Envelope 双轨桥 |

## 附录 B：设计过程记录

- 方案选定：双轨骨干（Protocol 可插拔 + InProcess 实现 + Adapter 兼容）  
- Replay：本文完整契约；实现/验收 = M5  
- Aggregate：契约级状态迁移；无完整 ES Runtime  
- Command：独立 CommandBus；与 EventBus 分离  
- 评审补充：§0.3–0.4 及 §1–§2 并入字段/边界/生命周期/OMS/校验/顺序  
