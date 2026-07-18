# M2 事件骨干实现计划（M2 Event Backbone Implementation Plan）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans，按工作包逐个实现。步骤使用 `- [ ]` 跟踪。  
> **前提:** `docs/architecture/M2_Event_Design.md` 已确认；编码须遵守本文 Global Constraints 与设计红线。  
> **本文性质:** 实现计划（文件级）；**当前会话可开始编码仅当用户明确要求执行本计划**。

**Goal:** 落地 Quant OS 级事件驱动骨干：可插拔 EventBus Protocol + InProcess 实现、CommandBus/Event 分离、Envelope/Registry/Store、Ledger Projector、脊柱薄埋点与旧 Bus 兼容；**不**实现 ReplayEngine（M5）与完整 Aggregate/ES Runtime。

**Architecture:** CommandBus.dispatch → Handler（调用现有引擎）→ EventBus.publish(EventEnvelope) → Schema 校验 → EventStore.append（不可变）→ Subscribers + DecisionLedgerProjector。旧 `Event`/`InProcessEventBus` 经 Compatibility Adapter 双轨并存；feature flag 可回滚。

**Tech Stack:** Python 3.11+、Pydantic v2、pytest / pytest-asyncio、SQLite（EventStore + Ledger）、现有 `src/sigforge`。

## Global Constraints

- 权威：Accepted ADR-0203 > Target §9 > `M2_Event_Design.md` > 本文 > 旧 docs。
- Small Changes First；单 PR 不横跨无关核心模块（`development.mdc`）。
- **不**实现 ReplayEngine / 完整 Aggregate Runtime / 完整 DLQ / 外部消息中间件。
- Command **永不**写入 EventStore 或 Decision Ledger 事实表。
- Event 写入 Store 后不可修改；更正靠新 Event。
- EventStore = 领域事实日志；Ledger = 投影；OMS = Order/Position/Fill 唯一交易真相；Execution 不存交易状态。
- 发布前 Schema Registry 校验（新路径强制；旧 Adapter 路径可 legacy flag）。
- 同一 `aggregate_id` 事件因果序（`sequence` 单调）。
- flag 默认关闭新行为切换点；旧 `test_event_bus` 路径保持绿。
- 无 Policy 的事件/命令不得直达可执行下单。
- 完成定义：代码 + 测试通过 + 架构一致 + 无明显回归 + migration-board/Gap 更新。

---

## 0. 设计强制约束（实现时必须遵守）

摘自 `M2_Event_Design.md`：

| ID | 约束 |
|----|------|
| E-P1-1 | CommandBus / EventBus **分离**；共享 correlation 等元数据规范 |
| E-P1-2 | `CommandEnvelope` 必含：`command_id`, `command_type`, `idempotency_key`, `issuer`, `correlation_id`, `schema_version` |
| E-P1-3 | CommandHandler M2 只做接口 + 薄适配现有服务；无 Aggregate/ES Runtime |
| E-P1-4 | Event 生命周期：Created → Validated → Stored → Published → Projected |
| E-P1-5 | Command 生命周期：Created → Dispatched → Accepted\|Rejected → Completed |
| E-P1-6 | Registry：`validate_event` / `validate_command` 失败则拒绝 publish/dispatch |
| E-P1-7 | Aggregate 仅 `AggregateTransitionCatalog` 契约；不替换 OMS 内部 SM |
| E-P1-8 | ReplayEngine：**本阶段不实现**（接口契约已在设计 §8；M5） |
| E-P1-9 | 兼容：旧 `trace_id`/`source`/`timestamp` 映射；`by_trace` ≡ correlation 别名 |

---

## 1. 文件级修改计划

### 1.1 新增文件

| 文件 | 职责 |
|------|------|
| `src/sigforge/core/events/envelope.py` | `EventEnvelope`（含兼容属性/`to_legacy_event`） |
| `src/sigforge/core/events/commands.py` | `CommandEnvelope`, `CommandResult`, `CommandStatus` |
| `src/sigforge/core/events/command_bus.py` | `InProcessCommandBus` + `CommandHandler` Protocol |
| `src/sigforge/core/events/schema_registry.py` | Registry v0：register/get/validate/list_versions |
| `src/sigforge/core/events/aggregate_transitions.py` | `AggregateTransitionCatalog`（表驱动契约，非 Runtime） |
| `src/sigforge/core/event_bus/compat.py` | 旧 `Event` ↔ `EventEnvelope` Adapter |
| `src/sigforge/persistence/decision_ledger_projector.py` | Bus 事件 → Ledger.append（幂等） |
| `tests/test_event_catalog_spine.py` | 脊柱 EventType 存在性 |
| `tests/test_event_envelope.py` | Envelope 字段与 legacy 映射 |
| `tests/test_event_store_envelope.py` | Store 新列 / sequence / 不可变 |
| `tests/test_schema_registry.py` | 校验拒绝未注册/错误版本 |
| `tests/test_command_event_separation.py` | Command 不入 Store/Ledger |
| `tests/test_command_bus.py` | dispatch / 幂等 / Rejected |
| `tests/test_aggregate_transitions.py` | 合法/非法迁移表 |
| `tests/test_ledger_projector.py` | 投影幂等与 stage 映射 |
| `tests/test_spine_events_emitted.py` | paper 路径事件集合 |
| `tests/test_event_bus_compat.py` | Adapter 双轨 |

### 1.2 修改文件（最小触点）

| 文件 | 修改内容 |
|------|----------|
| `src/sigforge/core/events/base.py` | 保留 `Event`；可选委托 Envelope；或标记 legacy |
| `src/sigforge/core/events/catalog.py` | 扩展脊柱 `EventType`（保留旧字符串值） |
| `src/sigforge/core/event_bus/protocol.py` | Protocol 演进：`publish` 接受 Envelope；保留 `replay(trace_id)`；增 `replay_stream` 可选 |
| `src/sigforge/core/event_bus/inprocess.py` | Validate→Store→handlers；接入 Registry（可注入） |
| `src/sigforge/persistence/event_store.py` | 新列可空；`append`/`read`/`last_sequence`；兼容旧行 |
| `src/sigforge/core/config/settings.py` | `event_envelope_v2`, `command_bus_v1`, `ledger_projector_v1`, `schema_registry_strict`（默认保守） |
| `src/sigforge/application/factory.py` | 装配 Registry、CommandBus、Projector 订阅（flag） |
| `src/sigforge/application/decision_pipeline.py` | 薄埋点：预测/研究完成发事件（flag） |
| `src/sigforge/application/outcome.py` | Outcome 事件对齐 Envelope/类型名（兼容旧） |
| `src/sigforge/application/execution_handler.py` | 仍订 `TRADE_INTENT`；可同时认新类型（过渡） |
| `src/sigforge/layer5_execution/pipeline.py` | risk/approval/command 完成补发事件（薄） |
| `src/sigforge/persistence/decision_ledger.py` | 可选：`event_id` 幂等列（或投影侧去重表） |
| `docs/architecture/migration-board.md` | M2 IN PROGRESS → 完成时 READY/DONE；Gap 状态 |
| `docs/architecture/SigForge_Gap_Analysis.md` | P1-05/06/10、P2-01 状态（实现末） |

### 1.3 明确不改（M2）

| 区域 | 原因 |
|------|------|
| ReplayEngine 实现 / CLI `replay` 决策流 | **M5** |
| 完整 Policy Pre→Portfolio→Post 接线 | **M3** |
| OMS/Execution 账本模型重写 | 边界已定；不借 M2 重构 |
| Kafka/NATS 后端 | 仅 Protocol 扩展点 |
| 删除 `InProcessEventBus` 或强制全库改调用点 | 兼容双轨 |
| 完整 DLQ 平台 | 最小隔离日志即可 |

---

## 2. 工作包顺序

```text
WP0 文档/看板
  → WP1 EventType 目录
  → WP2 EventEnvelope + legacy 映射
  → WP3 EventStore 演进
  → WP4 Schema Registry v0
  → WP5 EventBus 接入 Registry/Store（+ compat）
  → WP6 CommandEnvelope + CommandBus
  → WP7 AggregateTransitionCatalog
  → WP8 Ledger Projector
  → WP9 脊柱薄埋点 + factory flags
  → WP10 验收/看板/Gap
```

---

### WP0 — 文档与看板对齐（无业务逻辑）

**Files:**
- Modify: `docs/architecture/migration-board.md`
- Modify: `docs/architecture/M2_Event_Design.md`（状态已确认则可只核对）

- [ ] **Step 1:** 将 migration-board 中 M2 标为 `IN PROGRESS`；确认 blocked cleared  
- [ ] **Step 2:** 确认 ADR-0203 仍为 Accepted（`docs/adr/README.md`）  
- [ ] **Step 3:** Commit docs-only

```bash
rtk git add docs/architecture/migration-board.md docs/architecture/M2_Event_Design.md
rtk git commit -m "$(cat <<'EOF'
docs: start M2 Event Backbone (board + design status)

EOF
)"
```

**退出标准:** 看板与设计状态可引用。

---

### WP1 — EventType 目录扩展

**Files:**
- Modify: `src/sigforge/core/events/catalog.py`
- Test: `tests/test_event_catalog_spine.py`

**Interfaces:**
- Produces: 新 `EventType` 成员（字符串稳定）；保留既有值（如 `trade_intent`）

- [ ] **Step 1: 写失败测试**

```python
# tests/test_event_catalog_spine.py
from sigforge.core.events.catalog import EventType

SPINE = [
    "prediction_published",
    "trade_intent_submitted",  # 可与 trade_intent 并存或作别名策略见实现注记
    "policy_verdict_recorded",
    "order_command_issued",
    "outcome_recorded",
    "risk_pre_passed",
    "risk_pre_rejected",
    "portfolio_sized",
    "risk_post_passed",
    "risk_post_rejected",
    "approval_approved",
    "approval_denied",
]

def test_spine_event_types_exist():
    values = {e.value for e in EventType}
    for name in SPINE:
        assert name in values or name.replace("_", "") in {v.replace("_", "") for v in values}
```

实现注记：优先 **新增** 过去式类型；旧 `trade_intent` / `outcome` **保留**。若采用别名，在 catalog 注释写明映射，测试同时断言旧值仍在。

- [ ] **Step 2:** `rtk pytest tests/test_event_catalog_spine.py -v` → FAIL  
- [ ] **Step 3:** 最小扩展 `EventType`  
- [ ] **Step 4:** 测试 PASS  
- [ ] **Step 5:** Commit

**退出标准:** 脊柱关键类型可枚举；旧类型未删。  
**回滚:** 仅删新增枚举成员。

---

### WP2 — EventEnvelope

**Files:**
- Create: `src/sigforge/core/events/envelope.py`
- Modify: `src/sigforge/core/events/base.py`（保持 `Event` 可用；可加 `from_envelope` 助手）
- Test: `tests/test_event_envelope.py`

**Interfaces:**
- Produces: `EventEnvelope` 字段见设计 §3；`to_legacy_event()` / `EventEnvelope.from_legacy(Event)`

- [ ] **Step 1: 写失败测试**

```python
from sigforge.core.events.envelope import EventEnvelope
from sigforge.core.events.base import Event

def test_envelope_requires_correlation_and_schema():
    env = EventEnvelope(
        event_type="outcome_recorded",
        correlation_id="c1",
        producer="test",
        schema_version="v1",
        payload={"ok": True},
    )
    assert env.correlation_id == "c1"
    legacy = env.to_legacy_event()
    assert legacy.trace_id == "c1"
    assert legacy.source == "test"

def test_from_legacy_maps_trace_to_correlation():
    ev = Event(event_type="order", trace_id="t9", source="l5", payload={})
    env = EventEnvelope.from_legacy(ev)
    assert env.correlation_id == "t9"
    assert env.schema_version == "legacy"
```

- [ ] **Step 2–4:** TDD 实现 Envelope  
- [ ] **Step 5:** Commit

**退出标准:** 新旧映射单测 PASS。  
**回滚:** 删除 `envelope.py`；恢复 `base.py`。

---

### WP3 — EventStore 演进

**Files:**
- Modify: `src/sigforge/persistence/event_store.py`
- Test: `tests/test_event_store_envelope.py`（可扩展现有 persist 测试）

**Interfaces:**
- Produces: `append(EventEnvelope)`、`read(EventQuery)`、`last_sequence(type, id)`；旧 `by_trace` 保留

- [ ] **Step 1: 写失败测试**

```python
import pytest
from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.event_store import SQLiteEventStore

@pytest.mark.asyncio
async def test_append_assigns_sequence_per_aggregate(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    e1 = EventEnvelope(
        event_type="order_accepted",
        correlation_id="c",
        producer="oms",
        schema_version="v1",
        aggregate_type="Order",
        aggregate_id="o1",
        payload={},
    )
    await store.append(e1)
    e2 = e1.model_copy(update={"event_id": "x2"})  # 新 id
    await store.append(e2)
    assert (await store.last_sequence("Order", "o1")) == 2

@pytest.mark.asyncio
async def test_by_trace_reads_correlation_alias(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    await store.append(
        EventEnvelope(
            event_type="market_data",
            correlation_id="tr",
            producer="l1",
            schema_version="v1",
            payload={},
        )
    )
    rows = await store.by_trace("tr")
    assert len(rows) == 1
```

- [ ] **Step 2–4:** 迁移 schema（新列可空；旧 DB 可读）  
- [ ] **Step 5:** 确认 `tests/test_event_bus.py::test_publish_persists_and_replays` 仍 PASS  
- [ ] **Step 6:** Commit

**退出标准:** sequence / correlation 查询可用；旧 replay 绿。  
**回滚:** 新列忽略；API 旁路回仅旧列写入。

---

### WP4 — Schema Registry v0

**Files:**
- Create: `src/sigforge/core/events/schema_registry.py`
- Test: `tests/test_schema_registry.py`

**Interfaces:**
- Produces: `register`, `get`, `validate_event`, `validate_command`, `list_versions`

- [ ] **Step 1: 写失败测试**

```python
from sigforge.core.events.schema_registry import SchemaRegistry
from sigforge.core.events.envelope import EventEnvelope

def test_validate_event_rejects_unregistered_type():
    reg = SchemaRegistry()
    env = EventEnvelope(
        event_type="not_registered_xyz",
        correlation_id="c",
        producer="t",
        schema_version="v1",
        payload={},
    )
    result = reg.validate_event(env)
    assert result.ok is False

def test_register_and_validate_ok():
    reg = SchemaRegistry()
    reg.register("outcome_recorded", kind="event", version="v1", compatibility="backward")
    env = EventEnvelope(
        event_type="outcome_recorded",
        correlation_id="c",
        producer="t",
        schema_version="v1",
        payload={"success": True},
    )
    assert reg.validate_event(env).ok is True
```

- [ ] **Step 2–4:** 最小实现（可用「类型+版本注册表」；payload JSON Schema 可选，M2 v0 至少校验 type/version 已注册）  
- [ ] **Step 5:** Commit

**退出标准:** `list_versions` / validate 单测 PASS。  
**回滚:** 删除模块；Bus 不注入 Registry。

---

### WP5 — EventBus + Compatibility Adapter

**Files:**
- Modify: `src/sigforge/core/event_bus/protocol.py`
- Modify: `src/sigforge/core/event_bus/inprocess.py`
- Create: `src/sigforge/core/event_bus/compat.py`
- Test: `tests/test_event_bus_compat.py`；保持 `tests/test_event_bus.py`

**Interfaces:**
- Consumes: Registry（可选）、EventStore  
- Produces: publish 路径 Validate→Store→handlers；`Event` 入参经 Adapter 升格

- [ ] **Step 1: 写失败测试**

```python
@pytest.mark.asyncio
async def test_publish_rejects_when_registry_strict_and_unregistered():
    reg = SchemaRegistry()  # empty
    bus = InProcessEventBus(store=None, registry=reg, strict_registry=True)
    with pytest.raises(Exception):  # 约定具体异常类型如 SchemaValidationError
        await bus.publish(
            EventEnvelope(
                event_type="nope",
                correlation_id="c",
                producer="t",
                schema_version="v1",
                payload={},
            )
        )

@pytest.mark.asyncio
async def test_legacy_event_still_delivers_to_subscribers():
    bus = InProcessEventBus()
    got = []
    async def h(e):
        got.append(e)
    bus.subscribe("order", h)
    await bus.publish(Event(event_type="order", trace_id="t", source="l5"))
    assert len(got) == 1
```

- [ ] **Step 2–4:** 实现；默认 `strict_registry=False` 直至 factory 打开 flag  
- [ ] **Step 5:** 全量 `rtk pytest tests/test_event_bus.py tests/test_event_bus_compat.py -v`  
- [ ] **Step 6:** Commit

**退出标准:** 旧测试绿；strict 路径拒绝未注册。  
**回滚:** 去掉 registry 参数；行为同 M1 末。

---

### WP6 — CommandEnvelope + CommandBus

**Files:**
- Create: `src/sigforge/core/events/commands.py`
- Create: `src/sigforge/core/events/command_bus.py`
- Test: `tests/test_command_bus.py`, `tests/test_command_event_separation.py`

**Interfaces:**
- Produces: `InProcessCommandBus.dispatch` → `CommandResult`  
- 禁止：Command 调用 `EventStore.append` / `DecisionLedger.append` 作为事实

- [ ] **Step 1: 写失败测试**

```python
@pytest.mark.asyncio
async def test_command_not_appended_to_event_store(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    bus = InProcessEventBus(store=store)
    reg = SchemaRegistry()
    reg.register("SubmitTradeIntent", kind="command", version="v1", compatibility="none")
    cbus = InProcessCommandBus(registry=reg, event_bus=bus)

    async def handler(cmd):
        return CommandResult.accepted()

    cbus.register("SubmitTradeIntent", handler)
    await cbus.dispatch(
        CommandEnvelope(
            command_type="SubmitTradeIntent",
            idempotency_key="k1",
            issuer="test",
            correlation_id="c",
            schema_version="v1",
            payload={},
        )
    )
    assert await store.by_trace("c") == []

@pytest.mark.asyncio
async def test_idempotency_key_suppresses_duplicate_side_effects():
    calls = {"n": 0}
    # register handler that increments calls; dispatch twice same key → calls==1
    ...
```

- [ ] **Step 2–4:** 实现 CommandBus（进程内）；Registry 校验失败 → Rejected→Completed  
- [ ] **Step 5:** Commit

**退出标准:** 分离测试 + 幂等测试 PASS。  
**回滚:** 删除 Command 模块；调用方恢复直接函数。

---

### WP7 — AggregateTransitionCatalog（契约 only）

**Files:**
- Create: `src/sigforge/core/events/aggregate_transitions.py`
- Test: `tests/test_aggregate_transitions.py`

**Interfaces:**
- Produces: `legal(...)`, `next_state(...)`  
- 不产生运行时 `apply` / rehydrate

- [ ] **Step 1: 写失败测试**

```python
from sigforge.core.events.aggregate_transitions import AggregateTransitionCatalog

def test_prediction_has_no_executable_state():
    cat = AggregateTransitionCatalog.default()
    assert cat.legal("Prediction", "Published", "order_accepted") is False

def test_order_accepted_from_created():
    cat = AggregateTransitionCatalog.default()
    assert cat.next_state("Order", "Created", "order_accepted") == "Accepted"
```

- [ ] **Step 2–4:** 按设计 §6.3 填表（允许最小子集，注释标明完整表演进）  
- [ ] **Step 5:** Commit

**退出标准:** 契约表测试 PASS；无 Runtime 类。  
**回滚:** 删除文件。

---

### WP8 — Decision Ledger Projector

**Files:**
- Create: `src/sigforge/persistence/decision_ledger_projector.py`
- Modify: `src/sigforge/persistence/decision_ledger.py`（如需 `event_id` 去重）
- Test: `tests/test_ledger_projector.py`

**Interfaces:**
- Consumes: `EventEnvelope`  
- Produces: `project(event) -> ProjectResult`；映射设计 §7.3 stages

- [ ] **Step 1: 写失败测试**

```python
@pytest.mark.asyncio
async def test_projector_is_idempotent_on_event_id(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)
    env = EventEnvelope(
        event_type="trade_intent_submitted",  # 或兼容 trade_intent
        correlation_id="c",
        producer="app",
        schema_version="v1",
        payload={"symbol": "BTCUSDT"},
        event_id="fixed-id",
    )
    assert (await proj.project(env)).status == "applied"
    assert (await proj.project(env)).status in {"skipped", "applied"}  # 第二次不双记
    chain = ledger.get_chain("c")
    assert len([x for x in chain if x["stage"] in {"TRADE_INTENT", "INTENT"}]) == 1
```

- [ ] **Step 2–4:** 实现；**禁止**投影 Order 数量覆盖 OMS  
- [ ] **Step 5:** Commit

**退出标准:** 幂等投影 PASS。  
**回滚:** 停订阅；Ledger 手工路径仍可用。

---

### WP9 — 脊柱薄埋点 + factory flags

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/decision_pipeline.py`
- Modify: `src/sigforge/layer5_execution/pipeline.py`
- Modify: `src/sigforge/application/outcome.py`（按需）
- Test: `tests/test_spine_events_emitted.py`

**Settings（默认保守）:**

```python
event_envelope_v2: bool = False
command_bus_v1: bool = False
ledger_projector_v1: bool = False
schema_registry_strict: bool = False
```

- [ ] **Step 1: 写失败测试**（paper 路径收集 event_type；flag 打开时断言超集）

```python
REQUIRED_WHEN_FLAGS_ON = {
    "trade_intent",  # 或 trade_intent_submitted
    # 至少 intent + 一条 policy/outcome 相关（视现网 paper 能走到的深度）
}

@pytest.mark.asyncio
async def test_paper_path_emits_spine_events(monkeypatch):
    # 装配最小 App / 假 exchange；打开 event_envelope_v2 + 埋点
    # 跑一笔 paper；assert REQUIRED_WHEN_FLAGS_ON ⊆ collected_types
    ...
```

- [ ] **Step 2:** flag=false 时行为与基线一致（回归抽样 `tests/test_event_bus.py` + 既有 paper 相关）  
- [ ] **Step 3:** flag=true 时埋点发事件；factory 注册 Projector  
- [ ] **Step 4:** 审查：无「跳过 Policy 的事件下单」新路径  
- [ ] **Step 5:** Commit

**退出标准:** 契约测试在 flag on 下 PASS；默认 off 无行为回归。  
**回滚:** 全部 flag false。

---

### WP10 — 验收、Gap、看板

**Files:**
- Modify: `docs/architecture/migration-board.md`
- Modify: `docs/architecture/SigForge_Gap_Analysis.md`（P1-05/06/10、P2-01）
- 可选：`docs/architecture/SigForge_Implementation_Plan.md` M2 勾选注记

- [ ] **Step 1:** 跑验收测试集合：

```bash
rtk pytest tests/test_event_catalog_spine.py tests/test_event_envelope.py \
  tests/test_event_store_envelope.py tests/test_schema_registry.py \
  tests/test_command_bus.py tests/test_command_event_separation.py \
  tests/test_aggregate_transitions.py tests/test_ledger_projector.py \
  tests/test_event_bus.py tests/test_event_bus_compat.py \
  tests/test_spine_events_emitted.py -v
```

- [ ] **Step 2:** 对照设计 §11 / Migration Phase 2 checklist 逐项勾选  
- [ ] **Step 3:** 更新 Gap + board：M2 Exit 条件满足则标完成 / 进入 M3 blocked 解除  
- [ ] **Step 4:** Commit docs

**退出标准:** Migration M2 验收项设计承诺已有测试证据；Replay **未**声称完成。

---

## 3. 风险 / 回滚 / 验收总表

| 风险 | 缓解 |
|------|------|
| 漏发事件 → Ledger 空洞 | `test_spine_events_emitted` 锁集合 |
| 同步+事件双路径混乱 | 文档：平面内可同步，完成必发；flag 控制 |
| 性能回退 | 进程内 Bus；大载荷 `payload_ref` |
| Registry 过严打断旧路径 | 默认 `schema_registry_strict=false`；legacy 兼容 |
| 误把 Replay 做进 M2 | WP 列表无 Replay 实现任务 |

| 回滚开关 | 作用 |
|----------|------|
| `event_envelope_v2=false` | 旧 Event 路径 |
| `command_bus_v1=false` | 直接调用 + 可选补发事件 |
| `ledger_projector_v1=false` | 停投影；OMS 不受影响 |
| `schema_registry_strict=false` | 不阻断未注册旧类型 |

| 验收 | 证据 |
|------|------|
| Envelope correlation/causation/schema_version | WP2/WP3 测试 |
| Command ≠ 事实 | WP6 |
| Registry v0 可查询 | WP4 |
| Projector 消费事件 | WP8 |
| 旧 Bus 兼容 | WP5 + `test_event_bus.py` |
| 无 Policy 直达下单 | WP9 审查 + 测试 |
| ReplayEngine | **不在 M2 验收** |

---

## 4. 与高层计划对齐

对应 `SigForge_Implementation_Plan.md`：

| 高层 WP | 本计划 |
|---------|--------|
| WP-M2.1 catalog | WP1 |
| WP-M2.2 envelope | WP2 + WP3 |
| WP-M2.3 Command | WP6 |
| WP-M2.4 spine emit | WP9 |
| WP-M2.5 projector + registry | WP4 + WP8 |
| （设计增量）compat / aggregate catalog / flags | WP5 / WP7 / WP9–10 |

---

## 5. Self-Review（计划作者）

| 检查 | 结果 |
|------|------|
| Spec 覆盖 | 设计 §1–§10 均有 WP；§8 Replay 显式排除实现 |
| Placeholder | 无 TBD 实现空洞；spine 测试中 `...` 仅表示装配细节由执行者按现有 factory 补全 |
| 类型一致 | EventEnvelope / CommandEnvelope / Registry / Projector 命名与设计一致 |
| 范围 | 无 M3 Policy 接线、无 M5 Replay 实现任务 |

---

**Plan complete and saved to `docs/implementation/M2_Event_Implementation_Plan.md`.**

**执行方式（需你选择后再改代码）：**

1. **Subagent-Driven（推荐）** — 每 WP 新开子代理，WP 间审查  
2. **Inline Execution** — 本会话按 `executing-plans` 批量推进并设检查点  

回复 **1** 或 **2** 开始实现；若只要计划不要编码，说「先不实现」即可。
