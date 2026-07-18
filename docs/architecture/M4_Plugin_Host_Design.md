# M4 Plugin Host 设计（Plugin Host Design）

> **阶段:** M4 Plugin Host  
> **日期:** 2026-07-18  
> **状态:** **实现已落地（WP0–WP4.5 + Exit DONE）** — Host/SDK/Resolver/Tier + Research·Forecast facade + Catalog placeholder；flag 默认关；见 `docs/implementation/M4_Plugin_Host_Implementation_Plan.md`  
> **依据:** `SigForge_Target_Architecture.md` §8、`SigForge_Migration_Plan.md` Phase 4、`SigForge_Implementation_Plan.md` WP-M4.*、ADR-0204（Accepted）、`M1_Contract_Design.md`、`M2_Event_Design.md`、`M3_Engine_Boundary_Design.md`、GAP-013 / P1-08 / P2-09/10  
> **代码变更:** WP0–WP4.5 已按 Implementation Plan 落地；WP-EXIT 验收全绿（30 passed）  
> **裁决顺序:** Accepted ADR > Constitution / spine / lifecycle > Target > 本文 > 旧 docs  
> **首迁 Registry:** Research Cognition + Forecast Model（方案锁定）

---

## 0. 设计摘要与范围锁定

### 0.1 目标

落实 Target Architecture **Plugin Everything 的治理中枢**：统一 Plugin Host + SDK 起步，将分散的 `*registry*` 收敛为**单一权威**，并在不削弱 M1 合同、M2 Event、M3 Policy/OMS 边界的前提下，支持渐进迁移与完整回滚。

M4 Exit 时必须成立：

1. Host 可列出 `plugin_id` / `version` / `binds_engine` / `permissions` / `tier`  
2. Research + Forecast 经 Host 激活（旧 API 仅为门面）  
3. 环依赖无法激活；不合规 Manifest 拒绝  
4. 无 Plugin→Broker 旁路；不能覆盖 Hard Reject / 伪造 Approval / 写入 OMS 真相  
5. factory/Profile 在 Host 开启时仅通过 Host 绑定插件集合  
6. `SIGFORGE_PLUGIN_HOST=0` 可完整回滚到旧 registry 路径  

### 0.2 总体方案（已锁定）

**方案 2 — Host 权威 + 旧 Registry 门面（Compatibility Adapter）**

| 方案 | 描述 | 结论 |
|------|------|------|
| 1. 大一统重写 | 立刻废掉旧 registry，一次切 API | **拒绝** — 难回滚；违 Small Changes First |
| **2. Host 权威 + 旧门面** | 新建 `plugins/`；flag 开时 Host 唯一权威；旧 `register_*` 委托 Host；flag 关时恢复旧路径 | **采纳** |
| 3. 双写双权威 | Host 与旧 registry 同时持有状态并可独立激活 | **拒绝** — 违「唯一权威」；权限/环检测分裂 |

```
Profile / factory
       │
       ▼
┌──────────────────┐     flag=1      ┌─────────────────────────────┐
│ Legacy register_*│ ───────────────►│ Plugin Host (sole authority) │
│ Compatibility    │   delegate only │  Manifest · Tier · Resolver  │
│ Adapter (facade) │                 │  activate / invoke / audit   │
└──────────────────┘                 └──────────────┬──────────────┘
       ▲ flag=0                                      │
       │ 独立旧路径（回滚）                            ▼
       │                              Engine.bind(plugin instance)
```

### 0.3 三项强制约束（用户锁定）

#### C1 — Registry 权威迁移

| 规则 | 说明 |
|------|------|
| **唯一权威** | M4 之后（flag 开启时）Plugin Host 是**唯一** Registry 权威 |
| **无独立状态** | 旧 registry **仅**作为 Compatibility Adapter；**不允许**继续维护独立插件状态表 |
| **禁止双写/双读/双激活** | 旧 `register` / `discover` / `activate` API **必须委托** Host；禁止 Host 与旧 registry 各写一份、各读一份、各激活一次 |
| **Deprecate 路径** | 旧模块路径保留一个迁移窗口；见 §6.4 废弃条件 |

#### C2 — Plugin 权限模型

| 规则 | 说明 |
|------|------|
| **申请 ≠ 拥有** | Manifest 中的 `permissions` 只是**申请**；不代表运行时拥有 |
| **双阶段校验** | Host 必须在 **activation** 与 **invoke** 两阶段校验权限（granted ⊆ requested ∩ policy） |
| **永久禁止权** | Plugin **永远没有**：Hard Reject 覆盖权；Approval 放行权；Order/Position 真相写入权；Broker 直连权 |
| **Execution Adapter** | Execution Adapter 类 Plugin **只能**被 Execution Engine 调用（不得被 Research/Forecast/Agent/CLI 直接 invoke） |

#### C3 — Feature Flag 与迁移

| 规则 | 说明 |
|------|------|
| **完整回滚** | M4 必须支持完整回滚 |
| **回滚开关** | `SIGFORGE_PLUGIN_HOST=0`（或等价 settings）时，系统恢复**旧 registry 路径** |
| **开启后唯一入口** | Flag 开启后，Host 成为**唯一激活入口** |
| **禁止第三条路径** | 迁移过程中禁止出现第三条插件加载路径（不得 factory 直 new、不得旁路 discover） |

### 0.4 范围锁定

| 决策 | 选择 |
|------|------|
| M4 Exit 收敛 Registry | **Research + Forecast** |
| Data / Tools / Workflow | 契约预留；**不**强制切权威；**禁止**新增互不相认第三套权威 |
| 物理 `engines/*` 搬迁 | **不做** |
| OS 级进程沙箱 / 远程热加载 | **不做**（Tier = 权限声明强制，非隔离运行时） |
| Plugin Catalog 运营后台 | **不做**；仅预留文档或表结构草稿 |
| Agent Runtime / L0–L3 / Replay / Evolution | **M5，禁止提前** |
| 修改 M1 / M2 / M3 已确认设计 | **禁止** |

### 0.5 与 M1 / M2 / M3 的关系（不破坏）

| 资产 | M4 立场 |
|------|---------|
| M1 合同脊柱 | **不改**字段语义；插件输出仍须经既有合同进入下游 |
| M2 EventBus / CommandBus / Envelope / Schema Registry | **消费**；SDK Event Publisher 仅为经 Host 门禁的薄封装；**不**另建事件基础设施 |
| M3 Policy / Portfolio / OMS / Execution 边界 | **不改**；插件不得获得 Policy 放行权或 OMS 真相权；Execution Adapter Plugin 仅由 Execution Engine 调用 |
| ADR-0204 | 实现对照；本文细化权威迁移与权限双阶段校验 |

### 0.6 永久红线（M4 不可削弱）

- AI / Agent / CLI / Plugin **不得**覆盖 Hard Reject  
- Plugin **不得**直连 Broker  
- Plugin **不得**写入 Order / Position / Fill 真相  
- Plugin **不得**伪造或自批 Approval  
- Execution Adapter 成功 **≠** Filled（OMS 仍唯一真相）  
- 无 Policy 的事件/命令 **不得**直达可执行下单  

---

## 1. M4 做什么 / 不做什么 / 属 M5 禁止提前

### 1.1 M4 做什么

1. **Plugin Host（v0）** — 发现、注册、激活/禁用、列出、健康探针、审计钩子  
2. **Plugin SDK（v0）** — `BasePlugin`、Manifest Schema、Contract Validator、Lifecycle Hook、Config / Logger / Metrics、经 Host 的 Event Publisher  
3. **Compatibility（v0）** — Plugin / Engine / Contract / Dependency 版本兼容矩阵  
4. **Dependency Resolver（v0）** — 依赖图、拓扑加载序、环检测（环 → 拒绝激活）  
5. **Sandbox Tier 0–3** — Manifest 声明 + activation/invoke 强制执行  
6. **Registry 收敛** — Research + Forecast 切到 Host 权威；旧 API 变为无状态门面  
7. **factory / Profile** — flag 开时仅经 Host 绑定插件集合  
8. **Feature Flag + Rollback** — `SIGFORGE_PLUGIN_HOST` 完整回滚；`plugins/` 包可整体停用  
9. **Catalog 预留** — `docs/plugins/CATALOG.md` 和/或 persistence 表结构草稿  

### 1.2 M4 不做什么

- 不修改 M1 合同字段语义 / Builder 红线  
- 不重新设计 M2 Bus 拓扑、完整 DLQ、分布式 EventBus  
- 不改写 M3 Policy 全序、Risk 三件套、OMS 唯一真相、TradingState 语义  
- 不物理大搬迁 `layer*` → `engines/*`  
- 不强制迁移 Data Sources / Tools / Workflow / Symbols registry（仅禁止新权威）  
- 不实现 OS 级沙箱、远程插件市场、任意代码热加载  
- 不把 Risk / Portfolio / Approval 规则做成完整插件生态  
- 不做运营级 Catalog UI / usage metrics 平台  

### 1.3 属于 M5、不允许提前实现

| 能力 | 归属 |
|------|------|
| Agent Runtime（生命周期 / timeout / retry / cost / trace） | M5 |
| AI Output L0–L3 **强制**治理 | M5 |
| Memory Working / Episodic / Semantic 对齐 | M5 |
| Agent Evaluation → Evolution 闭环 | M5 |
| Evolution 受控调权 / 重训自动化 | M5 |
| Replay Engine（决策叙事重建） | M5 |
| Tools registry 权限等级与 Agent Runtime 深度耦合 | M5（M4 最多预留 Host 挂载点） |
| Risk What-if / 完整 Risk Hierarchy 插件生态 | M5 可选 |

---

## 2. 当前代码映射

### 2.1 分散 Registry → Host 目标

| 现状模块 | 路径 | M4 动作 | Exit 是否切权威 |
|----------|------|---------|-----------------|
| Research cognition | `layer3_research/plugin_registry.py` + `plugins/` | Compatibility Adapter → Host | **是** |
| Forecast models | `layer2_forecast/registry.py` | Compatibility Adapter → Host | **是** |
| Data sources | `layer1_data/sources/registry.py` | 契约预留；不切权威 | 否 |
| Tools | `intelligence/tools/registry.py` | 契约预留；挂载点文档化 | 否 |
| Workflow nodes | `workflow/registry.py` | 观察；禁止新权威 | 否 |
| Symbols | `application/symbols/registry.py` | **非 Plugin Host 范围**（应用符号表） | 否 |
| Schema Registry | `core/events/schema_registry.py` | **保持 M2**；与 Plugin Host 正交 | 否 |
| Factor registry | `layer2_factor/registry.py` | 观察；禁止新权威 | 否 |

### 2.2 factory 装配点

| 现状 | 位置 | flag=1 | flag=0 |
|------|------|--------|--------|
| `register_forecast_models(...)` | `application/factory.py` | 经 Host `activate` 绑定 ForecastEngine | 旧函数体路径（无 Host） |
| `register_research_plugins(...)` | `application/factory.py` | 经 Host `activate` 绑定 ResearchEngine | 旧函数体路径（无 Host） |

**禁止：** factory 在 flag=1 时直接 `engine.register(...)` 绕过 Host；禁止第三条 `load_plugins_from_*` 路径。

### 2.3 目标包布局（新建，不搬迁引擎）

```
src/sigforge/plugins/
├── __init__.py
├── host.py              # PluginHost：register / activate / disable / list / invoke_gate
├── resolver.py          # DependencyResolver：graph / topo / cycle
├── compatibility.py     # version matrix
├── tiers.py             # SandboxTier 0–3 + enforcement
├── permissions.py       # request vs grant；永久禁止权
├── catalog.py           # 可选 list 占位 API
└── sdk/
    ├── base.py          # BasePlugin
    ├── manifest.py      # Manifest schema
    ├── validator.py     # Contract / Manifest validator
    ├── lifecycle.py     # hooks: on_load / on_activate / on_deactivate / on_unload
    ├── events.py        # EventPublisher（经 Host → M2 EventBus）
    ├── config.py
    ├── logging.py
    └── metrics.py
```

旧路径保留：

```
layer3_research/plugin_registry.py   → facade（flag=1 委托 Host；无本地状态）
layer2_forecast/registry.py          → facade（同上）
```

---

## 3. Plugin Host 架构

### 3.1 职责

| 职责 | v0 要求 |
|------|---------|
| 发现 / 注册 | 接受 Manifest + 工厂；写入 Host 内部 catalog（唯一状态） |
| 生命周期 | `registered → validated → activated → disabled → unloaded` |
| 权限 | activation + invoke 校验；申请≠拥有 |
| 健康 | `health()` 探针字段（ok / degraded / failed + reason） |
| 审计 | 激活/拒绝/禁用/权限拒绝写审计记录或 Event（类型须先经 M2 Schema Registry 若走新路径） |
| 列出 | `list()` 返回 plugin_id、version、binds_engine、permissions(granted)、tier、state |

### 3.2 非职责

- 不做业务决策、风控、下单  
- 不做 OMS / Broker  
- 不替代 Engine 内核算法（插件是扩展，不是吞并多引擎的超级插件）  
- 不实现 Agent Runtime（M5）  

### 3.3 生命周期状态机（v0）

```
DISCOVERED → REGISTERED → VALIDATED → ACTIVE
                │              │          │
                └──────────────┴──► REJECTED
                ACTIVE → DISABLED → UNLOADED
```

- `VALIDATED`：Manifest + Compatibility + Resolver（无环）+ Tier/权限**可授予集合**通过  
- `ACTIVE`：已绑定目标 Engine；仅 ACTIVE 可被 Engine 调用  
- `REJECTED`：不合规 / 环 / 权限不可授予 / 兼容失败 — **不得**半激活  

### 3.4 与 Event / Command

- 插件若发布领域事实：必须经 SDK `EventPublisher` → Host gate → M2 `EventBus`  
- 插件**不得**直接 `CommandBus.dispatch` 产生可执行下单类 Command  
- 需要动作时：只产出合同允许的认知/预测结果，由既有 Orchestrator / Policy 路径推进（M1–M3 不变）  

---

## 4. Plugin SDK 设计边界

### 4.1 提供

| 组件 | 边界 |
|------|------|
| `BasePlugin` | `plugin_id`、`manifest`、`on_load/activate/deactivate/unload`、`health` |
| Manifest Schema | 见 §4.3；校验失败不得注册 |
| Contract Validator | 校验插件声明的输入/输出合同类型与引擎绑定是否合法 |
| Lifecycle Hook | 仅通知；钩子内抛错 → 激活失败并回滚到非 ACTIVE |
| Config Loader | 只读插件配置切片；不得读密钥后直连 Broker |
| Logger / Metrics | 统一命名空间 `plugin.<id>.*` |
| Event Publisher | **仅**经 Host；无 bus 句柄泄漏给插件 |

### 4.2 不提供（边界外）

- 不提供 `get_oms()` / `get_broker()` / `override_risk()`  
- 不提供 Approval 签发 API  
- 不提供绕过 Host 的 `engine.register` 快捷方式  
- 不提供 Agent Runtime / Tool 编排器（M5）  

### 4.3 Manifest 最小字段（v0）

```yaml
plugin_id: string          # 稳定 ID
version: semver
binds_engine: enum         # research | forecast | data | tools | ...
tier: 0|1|2|3
permissions: [string]      # 申请列表（非授予）
dependencies: [plugin_id@version_range]
contract_version: string   # 与 M1/引擎合同对齐
engine_version_range: string
entry: import_path         # 工厂或类路径
capabilities: [string]     # 可选：model | cognition | ...
```

校验规则（摘要）：

- 未知 `binds_engine` → 拒绝  
- `tier=3` → 不得申请交易决策类 permission（见 §5）  
- `permissions` 含永久禁止权标识 → 拒绝注册  
- Execution Adapter 类型必须 `binds_engine=execution`（或等价）且仅能被 Execution Engine invoke  

---

## 5. Sandbox Tier 与权限模型

### 5.1 Tier 含义（Target §8.5）

| Tier | 含义 | M4 强制 |
|------|------|---------|
| 0 | 计算插件 | 默认可申请纯计算权限 |
| 1 | 只读数据插件 | 可申请只读市场/特征数据；不可写交易状态 |
| 2 | 外部系统 Adapter | 可申请外部 IO；**仍无**交易决策/放行权；Execution Adapter 另受调用方限制 |
| 3 | **禁止交易决策权限** | 策略声明：无决策/放行权；activation 时剥离一切决策类 permission |

> **说明：** M4 Tier 是**声明与强制执行模型**，不是 OS 进程隔离。隔离级沙箱属远期，非 M4。

### 5.2 权限：申请 vs 授予

```
Manifest.permissions  = REQUESTED
Host.policy_grant()   = GRANTED   # ⊆ REQUESTED ∩ AllowList(tier, binds_engine)
Host.deny_forever()   = 永久禁止集合（即使申请也拒绝注册/激活）
```

**activation：** `GRANTED` 为空或校验失败 → 不进入 ACTIVE。  
**invoke：** 每次调用核对 `required_permission ⊆ GRANTED`；失败则拒绝调用并审计。

### 5.3 永久禁止权（任何 Tier）

| 禁止权 | 说明 |
|--------|------|
| `risk.hard_reject.override` | 覆盖 Hard Reject |
| `approval.grant` | Approval 放行 |
| `oms.truth.write` | Order/Position/Fill 真相写入 |
| `broker.connect` | Broker / Exchange 直连 |

Manifest 出现上述权限 → **注册拒绝**（不必等到激活）。

### 5.4 Execution Adapter Plugin 调用约束

```
允许:  Execution Engine  →  Host.invoke(adapter_plugin, ...)
禁止:  Research / Forecast / Agent / CLI / factory  →  直接 invoke(adapter_plugin)
```

Host 在 invoke 时检查 `caller_role == execution_engine`（或等价调用上下文）。违反 → 拒绝。

---

## 6. Registry 收敛与 Compatibility Adapter

### 6.1 权威模型

| Flag | 权威状态位置 | 激活入口 |
|------|--------------|----------|
| `SIGFORGE_PLUGIN_HOST=1`（开） | **仅** `PluginHost` 内部 store | **仅** Host.activate / Profile→Host |
| `SIGFORGE_PLUGIN_HOST=0`（关） | 旧 registry 函数内联装载（回滚路径） | 旧 `register_*` 原路径 |

flag=1 时旧模块：

- **不得**持有 `_plugins` / `_models` 等并行状态  
- `register_*` / `discover` / `create_*` **必须**委托 Host  
- 禁止「Host 写一份 + 旧 dict 再写一份」  
- 禁止「有时读 Host、有时读旧 dict」  
- 禁止「Host 激活一次 + 旧 API 再激活一次」  

### 6.2 Research / Forecast 适配模式

```python
# flag=1（示意）
def register_research_plugins(engine, plugin_ids):
    return host.activate_many(
        plugin_ids=plugin_ids,
        binds_engine="research",
        bind_target=engine,
    )

# flag=0：保留迁移前实现（或从 _legacy 模块加载），不经 Host
```

Forecast 同理。

### 6.3 禁止第三条加载路径

迁移期白名单加载入口仅二选一：

1. Host 路径（flag=1）  
2. Legacy 路径（flag=0）  

禁止：

- factory 直接 `HeuristicForecastModel()` + `engine.register`（flag=1 时）  
- 新的 `plugin_loader_v2` / 并行 discover  
- 测试辅助若模拟生产装配，须走同一开关语义  

### 6.4 Deprecate 路径与最终废弃条件

| 阶段 | 旧 API | 状态 |
|------|--------|------|
| M4 实现中 | `layer3_research.plugin_registry` / `layer2_forecast.registry` | Compatibility Adapter；文档标注 `deprecated` |
| M4 Exit | 同上 | 仍可 import；行为=委托 Host（flag=1）或 legacy（flag=0） |
| M4+1（建议） | 发出 DeprecationWarning；README/CHANGELOG 标明移除窗口 | |
| **最终废弃条件**（全部满足才可删门面） | ① Host flag 默认开启且 paper/testnet 稳定 ≥1 迭代；② 无生产调用依赖旧模块内部状态；③ Gap P1-08 Closed；④ ADR-0204 审查无并行权威；⑤ 删除 PR 单独可回滚 | |

**在最终废弃前：** 不得删除门面模块；不得在 flag=0 路径上破坏回滚。

### 6.5 Data / Tools（非 Exit 强制）

- 不切权威，但**禁止**再增强为第二套生命周期权威  
- 新插件能力若落在 Data/Tools，优先设计为未来 Host Manifest，而不是扩展旧 registry 状态机  

---

## 7. Compatibility 与 Dependency Resolver

### 7.1 Compatibility（v0）

检查维度：

| 维度 | 失败策略 |
|------|----------|
| Plugin Version（自身 semver） | 格式非法 → 拒绝 |
| Engine Version Range | 不满足运行时引擎版本 → 拒绝激活 |
| Contract Version | 与声明合同不兼容 → 拒绝 |
| Dependency Compatibility | 依赖未注册 / 版本不满足 → 拒绝 |

不做（非 M4）：完整 semver 自动升级引擎、跨进程兼容协商。

### 7.2 Dependency Resolver（v0）

- 构建有向图：`plugin → dependencies`  
- 拓扑序决定激活顺序  
- **环检测：** 发现环 → 整批拒绝激活（不得部分 ACTIVE）  
- 禁用某插件时：依赖它的 ACTIVE 插件按策略级联 DISABLE 或拒绝禁用（v0 推荐：**拒绝禁用仍被依赖者**，避免静默残缺）  

---

## 8. Feature Flag 与 Rollback

### 8.1 开关

| 开关 | 默认 | 语义 |
|------|------|------|
| `SIGFORGE_PLUGIN_HOST` / `settings.plugins.host_enabled` | **false（0）** | `0`=旧路径；`1`=Host 唯一权威 |

与 M1–M3 一致：行为切换默认关；paper 验证后再开。

### 8.2 回滚矩阵

| 动作 | 效果 |
|------|------|
| `SIGFORGE_PLUGIN_HOST=0` | 恢复旧 registry 装载路径；Host 不参与激活 |
| 单插件 `disable` | 不影响内核 Hard Risk；仅卸下该扩展 |
| 停用 `sigforge.plugins` 包 | 等同 flag=0 装配（factory 不导入 Host） |

### 8.3 回滚不变式

- 回滚不得削弱 M3 Policy / OMS 红线  
- 回滚不得引入第三条路径  
- flag 切换应在进程启动装配期生效（v0 不要求运行中热切换多 Host 实例）  

---

## 9. 与 M1 / M2 / M3 的依赖关系

```mermaid
flowchart LR
  M1["M1 Contract"] --> M2["M2 Event"]
  M2 --> M3["M3 Engine Boundary"]
  M3 --> M4["M4 Plugin Host"]
  M4 --> M5["M5 AI Evolution"]
```

| 依赖 | 说明 |
|------|------|
| **依赖 M3 Exit** | Policy/OMS 边界已硬化后，Host 才不会被误用为放行旁路 |
| **依赖 M2** | Event Publisher / 审计事件走既有 Bus + Schema Registry |
| **依赖 M1** | 插件输出仍映射既有合同；不发明平行交易合同 |
| **被 M5 依赖** | Agent/Tools 深度治理与 Evolution 建立在 Host 权限模型之上 |
| **不反向修改** | M4 不得为图方便改写 M1/M2/M3 已确认语义 |

---

## 10. 风险分析

| 风险 | 影响 | 缓解 |
|------|------|------|
| 门面仍偷偷持有状态 | 双权威复发 | 测试断言 flag=1 时旧模块无并行 store；代码审查清单 |
| 权限只校验 Manifest 不校验 invoke | 运行时越权 | C2：activation + invoke 双阶段 |
| 过度插件化导致间接层膨胀 | 可维护性下降 | 内核能力清单：Hard Risk / OMS / Approval 永不插件化主权 |
| 环依赖部分激活 | 运行时残缺 | Resolver 整批拒绝 |
| flag 语义漂移（环境变量 vs settings） | 回滚失败 | 单一解析函数；测试覆盖 0/1 |
| Execution Adapter 被认知层调用 | Broker 旁路风险 | invoke caller_role 强制 |
| 提前做 M5 Runtime | 范围爆炸 | §1.3 禁止清单 + PR 门禁 |
| Research/Forecast 适配遗漏 factory 旁路 | 第三条路径 | factory 单测 + 静态检查白名单 |

---

## 11. 验收标准

### 11.1 功能

- [x] Host `list()` 含 plugin_id、version、binds_engine、permissions(granted)、tier、state  
- [x] Research + Forecast 在 flag=1 时经 Host 激活  
- [x] 环依赖无法激活；劣质 Manifest 拒绝  
- [x] Manifest 申请永久禁止权 → 注册失败  
- [x] invoke 缺少 granted permission → 拒绝  
- [x] Execution Adapter 非 Execution Engine 调用 → 拒绝  
- [x] 无 Plugin→Broker；不能覆盖 Hard Reject；不能写 OMS 真相；不能批 Approval  

### 11.2 权威与迁移

- [x] flag=1：旧 registry **无**独立状态；API 仅委托 Host  
- [x] 不存在双写 / 双读 / 双激活  
- [x] 不存在第三条加载路径  
- [x] flag=0：旧路径可完整装载 Research + Forecast（回滚验证）  
- [x] Deprecate 路径与最终废弃条件已文档化（本文 §6.4）  

### 11.3 工程纪律

- [x] 未修改 M1 合同语义 / M2 Bus 拓扑 / M3 Policy·OMS 边界  
- [x] 未实现 M5 清单能力  
- [x] Gap：P1-08；P2-09/10（v0）状态更新；migration-board M4 = **DONE**  
- [x] `analyze` / `trade --paper` 默认（flag=0）无明显回归（`test_research_plugin_registry` + Host 套件 30 passed）  

---

## 12. 后续 Implementation Plan 拆分建议

> 详细 TDD 步骤写入 `docs/implementation/M4_Plugin_Host_Implementation_Plan.md`（设计确认后另开）；总控骨架同步 `SigForge_Implementation_Plan.md` WP-M4.*。

推荐切片（Small Changes First；一 WP 一 PR）：

| WP | 主题 | 可验证交付 | Rollback |
|----|------|------------|----------|
| **WP0** | 设计对照 + settings 开关骨架 + 禁止清单测试钩子 | `host_enabled` 默认 false；文档/board 置 IN PROGRESS | n/a |
| **WP-M4.1** | SDK + Manifest + Validator + Lifecycle | 单测：合法/非法 Manifest；永久禁止权拒绝 | 仅新包 |
| **WP-M4.2** | Host core + Tier + Permissions（activation/invoke） | list/activate/disable；invoke 鉴权 | flag 关则不装配 |
| **WP-M4.3** | Compatibility + Dependency Resolver | 环拒绝；版本不兼容拒绝 | 同上 |
| **WP-M4.4** | Research + Forecast 门面委托 + factory | flag=1 唯一 Host 激活；flag=0 旧路径；无双写断言 | `SIGFORGE_PLUGIN_HOST=0` |
| **WP-M4.5** | Catalog 预留 + Gap/board 更新 + Exit 清单 | CATALOG.md 或表草稿；验收全绿 | 文档可逆 |

**顺序约束：** WP-M4.1 → 4.2 → 4.3 → 4.4（4.5 可并行文档）。  
**禁止：** 单 PR 同时改 Host + Policy spine + EventBus 拓扑。

---

## 13. 实现交接

### 13.1 下一步

1. ~~评审本文~~ — 已确认方案 2 + C1/C2/C3  
2. ~~编写~~ `docs/implementation/M4_Plugin_Host_Implementation_Plan.md`  
3. ~~同步~~ `SigForge_Implementation_Plan.md` M4 节  
4. ~~执行~~ — WP0–WP4.5 landed on `feat/m4-plugin-host`  
5. ~~更新~~ migration-board：M4 `READY` → `IN PROGRESS` → **`DONE`**（WP-EXIT）  

### 13.2 权威输入（实现时）

| 文档 | 角色 |
|------|------|
| 本文 | M4 Host 设计 |
| ADR-0204 | Plugin Host Architecture |
| `SigForge_Implementation_Plan.md` WP-M4.* | 总控 WP 骨架 |
| `SigForge_Migration_Plan.md` Phase 4 | 阶段目标与验收 |
| M1 / M2 / M3 设计文 | **只读**；不得改其已确认边界 |

### 13.3 设计过程记录

- 首迁 Registry：**Research + Forecast**（用户确认 A）  
- 总体方案：**方案 2 Host 权威 + 旧门面**（拒绝大一统与双权威）  
- 增补锁定：C1 唯一权威无双写；C2 申请≠拥有 + 永久禁止权；C3 完整回滚无第三路径  
- **本文阶段不修改业务代码**  

---

## 附录 A：权限与 Tier 速查

| Tier | 可申请（例） | 不可 |
|------|--------------|------|
| 0 | `compute.run` | 交易决策、Broker、OMS 写 |
| 1 | `data.read.market` | 写交易状态、放行 |
| 2 | `adapter.external_io`（非 broker 交易通道） | Hard override、Approval、OMS 写、Broker 直连 |
| 3 | 无决策类 | 一切交易决策/放行相关 |

## 附录 B：术语

| 术语 | 含义 |
|------|------|
| Plugin Host | 唯一插件权威（flag=1） |
| Compatibility Adapter | 旧 registry 门面；无独立状态 |
| REQUESTED / GRANTED | Manifest 申请 vs Host 授予 |
| Sandbox Tier | 权限声明强制层级（非 OS sandbox） |
| 第三条路径 | 既非 Host 亦非 flag=0 legacy 的加载通道（禁止） |
