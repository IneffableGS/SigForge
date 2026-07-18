# SigForge 目标架构迁移计划（Migration Plan）

> **类型:** 分阶段迁移规划（非实现步骤清单）  
> **日期:** 2026-07-18  
> **依据:** `SigForge_Target_Architecture.md`、`docs/architecture/SigForge_Gap_Analysis.md`  
> **纪律:** `development.mdc` — ADR → Plan → TDD → 小步演进；禁止一次改多核心模块  
> **约束:** 本文只规划；不修改业务代码  
> **裁决:** Accepted ADR > Constitution / spine > 本文 > Blueprint  

---

## 0. 命名与关系说明

### 0.1 本计划的「Migration Phase」

| Migration Phase | 名称 |
|-----------------|------|
| **M0** | Architecture Foundation |
| **M1** | Contract Layer |
| **M2** | Event Backbone |
| **M3** | Engine Boundary |
| **M4** | Plugin Host |
| **M5** | AI Evolution |

下文标题使用用户指定名称；编号前缀 **M** 用于与历史 Roadmap 区分。

### 0.2 与既有阶段文档的关系

| 既有文档 | 关系 |
|----------|------|
| Governance Phase 0（已 Exit） | **已完成**；本计划 **M0 不是** 重复治理 Phase 0 |
| `Phase1_Runtime_Citizens_Plan.md`（ADR-0101–0106） | 与 **M1/M3** 重叠：Portfolio / OrderCommand / TradingState / OMS 生命周期须协同，不另开冲突叙事 |
| ADR-0201–0206（Proposed） | **M0** 优先推动 Accepted；其后各阶段实现不得削弱 |
| `phase0-gap-backlog.md` | 差距关闭时回写；本计划按 Gap P0→P2 排序落地 |

### 0.3 全局原则

1. **先合同与边界，后搬目录**（双叙事允许长期并存）。  
2. **Small Changes First / Incremental Evolution**。  
3. 每阶段结束必须：**可回滚、可验证、文档与架构一致**。  
4. 永久红线：AI→Broker 旁路、Execution 第二本账冒充真相、无 Orchestrator 的 Event Swarm 下单。

### 0.4 Gap → Migration 映射（摘要）

| Gap 优先级 | 主要落入 |
|------------|----------|
| P0-01…P0-08 | M1 + M3（Ledger 起步在 M1，OMS 真相在 M3） |
| P1-05/06/10 | M2 |
| P1-01…04, P1-07, P1-11/12 | M1 + M3 |
| P1-08 | M4 |
| P1-09；P2-03/11 | M5 |
| P2 其余 | M2 尾部 / M4 尾部 / M5 |

---

## Phase 0 — Architecture Foundation

### 目标

把 Target Architecture 与 Gap 变成 **可裁决的迁移基线**：ADR 状态、映射表、门禁清单冻结；**不**大规模改运行时行为。

1. 推动 ADR-0201–0206 审阅至 **Accepted**（或登记 Supersede/修订决议）。  
2. 冻结双叙事：逻辑引擎 ↔ `layer*` 映射表（以 Gap §3 / Target §2.4 为准）。  
3. 明确 M1–M5 入口条件与「禁止事项」（不大拆包、不一次改多核心）。  
4. 对齐 Runtime Citizens 计划：列出 ADR-0101–0106 与 M1/M3 的依赖序。  
5. 建立迁移看板：Gap ID ↔ Migration Phase ↔ ADR ↔ 验收状态。

### 涉及模块

| 类型 | 路径/产物 |
|------|-----------|
| 文档 | Target、Gap、本计划、Constitution、spine、engine-boundary-map |
| ADR | `docs/adr/0201`–`0206`；联动 `0101`–`0106`（规划） |
| 代码 | **原则上不改**（仅允许文档/注释/非行为配置，若需仍单独 ADR） |

### 风险

| 风险 | 缓解 |
|------|------|
| ADR 长期 Proposed 导致实现漂移 | M0 Exit 前至少核心 0201/0202/0205/0206 Accepted |
| 与 Runtime Citizens Phase1 命名冲突 | 统一用「Governance / Runtime Citizens / Migration」三套标签 |
| 「先搬包再设计」诱惑 | M0 明文禁止物理 `engines/*` 大迁移 |

### 回滚方案

- 文档回退至上一 git tag/commit；ADR 状态退回 Proposed。  
- 无运行时行为变更则 **无需代码回滚**。

### 验收标准

- [ ] ADR-0201、0202、0205、0206 至少为 Accepted（0203/0204 可为 Accepted 或明确排期）  
- [ ] 存在冻结的 layer↔Engine 映射表（本仓库文档内可引用）  
- [ ] Gap P0 清单已逐条挂到 M1/M3，无孤儿项  
- [ ] 书面确认：M1 开始前禁止多核心模块并行大改  
- [ ] 与 `Phase1_Runtime_Citizens_Plan` 的冲突点已登记消解或明确优先级  

**Exit → 进入 Phase 1。**

---

## Phase 1 — Contract Layer

### 目标

物化 **合同脊柱** 的关键类型与最小持久化投影，使主路径在类型层可表达 Target 链（实现可仍兼容旧类型）。

目标脊柱：

```
MarketSnapshot → ResearchEvidence → Prediction → AlphaAssessment
  → SignalBundle → TradeIntent → PolicyVerdict → OrderCommand
  → Order/Fill/Position → Outcome → EvolutionUpdate
```

本阶段交付重点：

1. 在 `contracts/`（或兼容层）引入/对齐：  
   `ResearchEvidence`、`Prediction`（可由 Forecast 适配）、`AlphaAssessment`、`SignalBundle`、`PolicyVerdict`、`OrderCommand`、增强 `Outcome`。  
2. **TradeIntent Builder** 抽为强制标准化点（多源：Signal/AI/Human/External）。  
3. **Decision Ledger v0**：能按 `correlation_id`/`trace_id` 串联 Intent→Policy→Order/Fill→Outcome（可先投影现有 EventStore/Repository）。  
4. AI Output **L0–L3** 类型或等价枚举（即使 Runtime 未完备）。  
5. 相关实现 ADR Accepted：至少覆盖 OrderCommand、Portfolio 边界、OMS 生命周期语义（联动 ADR-0101/0103 等）。

### 涉及模块

| 模块 | 变更性质 |
|------|----------|
| `contracts/` | 新增/演进合同（主战场） |
| `layer4_decision`（Supervisor/Builder） | 适配 Builder；不改执行权红线 |
| `layer5_execution`（pipeline/oms） | **适配器式**接受 OrderCommand（可双路径：旧 Intent 适配→新 Command） |
| `layer2_forecast` / `layer3_research` | 适配器映射到 Prediction/ResearchEvidence（可先不改包名） |
| `layer7_evolution` | Outcome 字段扩展；Ledger 投影消费 |
| `persistence/` | Decision Ledger v0 存储/查询 |
| `application/` | 用例出口改为产出新合同（薄适配） |
| 测试 | 合同单测 + 脊柱黄金样例 |

### 风险

| 风险 | 缓解 |
|------|------|
| 大爆炸替换所有调用点 | 双写/适配器：旧 Forecast/Research 映射到新合同 |
| OrderCommand 引入导致交易路径中断 | feature flag；paper 先、live 后 |
| Outcome 字段破坏旧 EvaluationLedger | 扩展字段可选；迁移脚本/默认值 |
| 一次改 contracts+L4+L5 | **禁止**；按「先类型→再适配一条路径→再扩」切片 |

### 回滚方案

1. Feature flag 关闭 OrderCommand 路径，回退 `TradeIntent` 直达（仅应急，须记债务）。  
2. 新合同模块可整包 revert；保留 DB 新表则停止写入、只读旧路径。  
3. Ledger v0 表可废弃（不影响成交真相以 OMS/Repository 为准）。  
4. 每一切片独立 PR/提交，支持 `git revert`。

### 验收标准

- [ ] `OrderCommand`、`PolicyVerdict`、`AlphaAssessment`、`SignalBundle` 类型存在且有单测  
- [ ] Prediction/ResearchEvidence 至少有正式合同或稳定适配类型（命名写入 Language Pack）  
- [ ] Outcome 含：PnL + Prediction Accuracy + Alpha Quality + Risk Decision Quality + Execution Quality + Market Regime（允许部分字段先占位但 schema 齐全）  
- [ ] 任意 paper 成交样例可从 Ledger v0 追溯到 Intent（及可得的上游引用）  
- [ ] AI→OrderCommand / AI→Broker 静态检查仍为 0 合法边  
- [ ] 现有 `analyze`/`trade --paper` 主路径无明显回归（测试通过）  
- [ ] Gap：P0-01、P0-05、P0-07、P0-08（v0）、P1-01/02/03/04（合同层）状态更新  

**Exit → 进入 Phase 2。**

---

## Phase 2 — Event Backbone

### 目标

落实 **Contract + Event + Orchestrator**：跨平面以事件为事实投递；Command/Event 分离；补齐脊柱事件与 Ledger 投影。

1. 扩展 `EventType` 覆盖：Alpha、Signal、Risk Pre/Post、Portfolio、Approval、OrderCommand、Outcome 等。  
2. Envelope 增强：`correlation_id`、`causation_id`、`schema_version`、`plane`（兼容旧 `trace_id`）。  
3. **Command** 模型：请求不入 Ledger 当事实；`Command → Handler → State Change → Event`。  
4. Decision Ledger **投影器**消费领域事件（替代纯手工拼装）。  
5. Event Schema Registry v0 + 失败策略起步（至少：可重试消费者分类；毒消息可隔离日志）。  
6. 保持中心 Orchestrator；**禁止** Event Swarm 下单。

### 涉及模块

| 模块 | 变更性质 |
|------|----------|
| `core/events`、`core/event_bus` | 目录、信封、Command、可选 Registry |
| `persistence/event_store` | schema/查询；与 Ledger 投影对接 |
| `application`（Orchestrator） | await 关键事件；发布 Command |
| `layer2`–`layer5`、`layer7` | 阶段完成点补发事件（薄埋点） |
| Decision Ledger | Projector |
| 测试 | 事件契约测试、幂等、顺序（同 correlation） |

### 风险

| 风险 | 缓解 |
|------|------|
| 漏发事件导致 Ledger 空洞 | 契约测试：脊柱关键节点必须有事件 |
| 同步+事件双路径混乱 | 文档固化：平面内可同步，完成必发事件 |
| 性能回退 | 先进程内 Bus；载荷用 ref |
| DLQ 过度工程 | M2 仅最小隔离；完整 DLQ 可延后到本阶段尾或 M5 前 |

### 回滚方案

1. 新事件类型消费者 feature flag；关闭后旧订阅者忽略未知类型。  
2. Envelope 新字段可选；旧 Event 仍可反序列化。  
3. Command 层可旁路回「直接函数调用 + 补发事件」过渡。  
4. Projector 停止写入不影响 OMS 真相。

### 验收标准

- [ ] 脊柱关键节点均有对应 `EventType`（见 Target §9.5 摘要）  
- [ ] Event 信封含 correlation/causation/schema_version（或等价兼容映射）  
- [ ] Command 与 Event 类型分离；Ledger **只**以 Event/状态投影为事实  
- [ ] Orchestrator 用例可 await 关键事件完成 trade paper 路径  
- [ ] 无「无 Policy 的事件直达下单」路径（审查+测试）  
- [ ] Schema Registry v0 可查询 event_type→schema_version  
- [ ] Gap：P1-05、P1-06、P1-10；P2-01（v0）状态更新  

**Exit → 进入 Phase 3。**

---

## Phase 3 — Engine Boundary

### 目标

硬化 **引擎边界与 Policy 序**，使运行时行为接近 Target 四平面职责（目录可仍为 layer）。

强制 Policy 序：

```
TradeIntent → Risk Pre-check → Portfolio Sizing → Risk Post-check
  → Approval → OrderCommand → OMS → Execution Adapter
```

本阶段交付重点：

1. **Portfolio Engine v0**（一等边界：负责 sizing；非 PM Agent 软建议）。  
2. **Risk**：Pre/Post 语义对齐脊柱；启动内部拆分（Exposure / Rule / Decision）与 Explainability 最小字段。  
3. **OMS = 唯一事实源**：Bridge/Adapter 回执必须映射入 OMS；禁止第二本账对外称真相。  
4. **OMS / Execution 逻辑分离**（可同包）：接口边界清晰；Execution 不存 Position 真相。  
5. **TradingState**（NORMAL/REDUCING/HALTED）影响 Risk。  
6. Alpha Engine 边界：只 Assessment；Generation 留在 Prediction。  
7. 可选：逻辑模块目录别名/包重导出（**非**强制大搬迁）。

### 涉及模块

| 模块 | 变更性质 |
|------|----------|
| 新建或划分 `portfolio` 边界（可暂存 layer 下） | Portfolio Engine v0 |
| `layer5_execution/risk` | Pre/Post、拆分、Explainability |
| `layer5_execution/oms` + `bridge` + `exchange` | 真相归一；Adapter 契约 |
| `layer5_execution/pipeline` / `approval` | Policy 序编排 |
| `layer7_evolution/alpha` | 评估迁入 Alpha 边界；门禁与 Hard Risk 分层 |
| `layer4_decision` agents | PM/Risk Agent 降为软顾问 |
| `application` | 调用 Policy 序；去掉旁路 |
| ADR | 0101/0103/0104/0106、0206 实现对照 |

### 风险

| 风险 | 缓解 |
|------|------|
| live/freqtrade 路径回归 | paper → testnet → live；对照 fill-ingest |
| Portfolio sizing 与旧 PM 冲突 | 明确：Agent 建议可输入，最终 size 以 Portfolio Engine 为准 |
| Bridge 双写过渡期 | 单一写入者策略；对账任务 |
| Risk 拆分过大 | 先语义拆分（模块/文件），再物理包 |

### 回滚方案

1. Policy 序 feature flag：回退「Risk+Approval 旧序」（登记债务）。  
2. Portfolio Engine 可 disabled，临时回退 `compute_order_amount`（仅应急）。  
3. Bridge 映射层保留旧读路径只读一个版本。  
4. 按垂直切片回滚（Risk / Portfolio / OMS 分 PR）。

### 验收标准

- [ ] trade paper 路径日志/Ledger 可见完整 Pre→Size→Post→Approval→OrderCommand  
- [ ] Portfolio Engine 有 Responsible/Forbidden 文档与代码边界测试  
- [ ] Hard Reject 不可被 Agent/CLI 覆盖（保持）  
- [ ] RiskVerdict/Explainability 至少含 rule_id 或等价稳定原因码体系  
- [ ] Freqtrade/Adapter 成功 ≠ Filled；Filled 仅 OMS 收录后  
- [ ] Execution 模块无独立 Position 真相 API  
- [ ] TradingState 三态有行为差异测试  
- [ ] Gap：P0-02、P0-03、P0-04、P1-07、P1-11、P1-12 状态更新  

**Exit → 进入 Phase 4。**

---

## Phase 4 — Plugin Host

### 目标

落实 **Plugin Everything 的治理中枢**：统一 Host + SDK 起步，收敛多 Registry。

1. Plugin Host：注册、生命周期、权限、健康、审计。  
2. Plugin SDK：BasePlugin、Manifest、Contract Validator、Event Publisher、Logger/Metrics、Config、Lifecycle Hook。  
3. Compatibility（版本）+ Dependency Resolver（图/拓扑/环检测）v0。  
4. Sandbox Tier 0–3 声明强制执行（Tier3 无交易决策权）。  
5. 迁移适配：Data / Forecast Model / Research Cognition / Tools 至少一类切到 Host。  
6. Plugin Catalog 预留表结构或文档目录。

### 涉及模块

| 模块 | 变更性质 |
|------|----------|
| 新建 `plugins/`（Host+SDK） | 主战场 |
| `layer1_data/sources/registry` | 适配器→Host |
| `layer2_forecast/registry` | 适配器→Host |
| `layer3_research/plugin_registry` | 适配器→Host |
| `intelligence/tools/registry` | 适配器→Host |
| `application/factory` | 经 Host 装载 Profile |
| 配置 | plugin manifest / profile |
| ADR-0204 | Accepted 后的实现对照 |

### 风险

| 风险 | 缓解 |
|------|------|
| 迁移中插件加载失败 | 兼容层保留旧 registry 一个版本 |
| 权限过宽 | 默认最小权限；CI 检查 Manifest |
| 环依赖 | Resolver 拒绝激活 |
| 过度插件化增加间接层 | 内核能力清单：何物必须留引擎 |

### 回滚方案

1. Host feature flag：回退旧 `register_*` 路径。  
2. 单插件 DISABLE 不影响内核 Hard Risk。  
3. 新 `plugins/` 包可整体停用。

### 验收标准

- [ ] Host 可列出 plugin_id、version、binds_engine、permissions、tier  
- [ ] 至少 2 类旧 registry 经 Host 激活（推荐：Research + Forecast 或 Data + Tools）  
- [ ] 环依赖无法激活；不合规 Manifest 拒绝  
- [ ] 不存在 Plugin→Broker 旁路；不能覆盖 Hard Reject  
- [ ] factory/Profile 仅通过 Host 绑定插件集合  
- [ ] Gap：P1-08；P2-09/10（v0）状态更新  

**Exit → 进入 Phase 5。**

---

## Phase 5 — AI Evolution

### 目标

补齐 **AI Runtime / 评估 / 演进闭环** 与事件流 **Replay**，使 Outcome→Evolution 可运营，且永不获得执行权。

1. **Agent Runtime：** 生命周期、Context、Tool、Timeout、Retry、Cost、Trace。  
2. **Agent State Machine** 与 AI Output L0–L3 强制治理（接 M1 类型）。  
3. Memory 对齐 Working / Episodic / Semantic。  
4. **Agent Evaluation** → Evolution 输入。  
5. Evolution / Optimization：消费完整 Outcome；受控调权/重训；**禁止**直接下单。  
6. **Replay Engine v0：** Historical Event Stream → Decision Flow Replay（审计/调试；区别于 OHLCV 重算）。  
7. 可选深化：Risk What-if、Fusion 策略插件、Feature Engine 独立（P2 项按需）。

### 涉及模块

| 模块 | 变更性质 |
|------|----------|
| `layer4_decision` + 新建 runtime | Agent Runtime / SM / 分级执行 |
| `intelligence/tools` | 权限等级挂 Host |
| `layer6_memory` | 三层语义对齐 |
| `layer7_evolution` | Evaluation、EvolutionUpdate、受控优化 |
| `persistence` + Ledger + EventStore | Replay Engine 输入 |
| `application` / CLI | `replay` 决策流命令（审计） |
| Workflow | 持续禁止未 parity 写 live OrderCommand |

### 风险

| 风险 | 缓解 |
|------|------|
| Runtime 复杂拖垮主路径 | 先 paper/analyze；trade 路径超时偏失败安全 |
| Evolution 热改 Hard 规则 | 禁止；仅提案+人工/门禁生效 |
| Replay 被误认为可重放成交 | 文档与 API 明确：叙事重建 ≠ 交易所重放 |
| 成本爆炸 | Cost tracking + profile 限额 |

### 回滚方案

1. Runtime feature flag：回退当前 Council 同步路径。  
2. Evolution 自动调权关闭→只读报告。  
3. Replay Engine 只读，可整模块下线。  
4. Memory 新分层读失败时回退旧 MemoryKind 映射。

### 验收标准

- [ ] Agent 路径强制 Supervisor + Builder；仅 L3 进 Policy  
- [ ] Runtime 具备 timeout/retry/cost/trace 可观测字段  
- [ ] Agent Evaluation 指标可写入 Evolution 输入集  
- [ ] Outcome 多维质量可驱动至少一种受控优化提案（非自动直播改 Hard Risk）  
- [ ] Replay Engine：给定 correlation_id 可重建决策叙事（Intent→Policy→Order/Outcome）  
- [ ] 静态/测试：AI/RL/Plugin 无 Execution 控制权  
- [ ] Gap：P0-06（闭环）、P1-09、P2-03、P2-11 状态更新  

**Exit = Target Architecture 运行时主路径可达（目录迁移仍可继续渐进）。**

---

## 跨阶段门禁（每阶段通用）

| 门禁 | 要求 |
|------|------|
| ADR | 行为变更前相关 ADR Accepted 或明示例外 |
| 测试 | 单元 + 关键路径集成；paper 优先 |
| 范围 | 单 PR 不横跨无关核心模块 |
| 文档 | 更新 Gap 状态、Language Pack、boundary map |
| 红线审查 | AI→Broker、Policy 旁路、OMS 双真相 = 阻断合并 |
| 完成定义 | 代码完成、测试通过、架构一致、无明显回归、文档更新 |

---

## 阶段依赖总览

```mermaid
flowchart LR
  M0["M0 Foundation"] --> M1["M1 Contract"]
  M1 --> M2["M2 Event"]
  M2 --> M3["M3 Engine Boundary"]
  M3 --> M4["M4 Plugin Host"]
  M4 --> M5["M5 AI Evolution"]
  M1 -.->|ADR-010x 协同| M3
```

硬依赖：

- M1 未完成 OrderCommand/PolicyVerdict/Ledger v0 → **不得** 宣称 M3 Policy 序完成。  
- M2 未完成关键事件 → M5 Replay Engine 仅能做降级方案。  
- M4 未完成 Host → 禁止再新增互不相认的第三套 registry 权威。

---

## 非目标（全迁移期）

- 默认 Agent Swarm 下单  
- 为架构漂亮一次性 `layer*` → `engines/*` 搬迁  
- 超低延迟撮合内核产品化  
- 外部执行器成为 alpha brain  
- 无 ADR 削弱 Hard Risk / AI 权限宪法  

---

## 附录 A：Gap ID 追踪表（初始）

| Gap ID | Migration |
|--------|-----------|
| P0-01 OrderCommand | M1 |
| P0-02 Policy 序 | M3（合同在 M1） |
| P0-03 Portfolio | M3 |
| P0-04 OMS 真相 | M3 |
| P0-05 PolicyVerdict | M1 |
| P0-06 AI 边界 | M1 类型 + M5 Runtime |
| P0-07 Outcome | M1 |
| P0-08 Decision Ledger | M1 v0 + M2 投影 |
| P1-01…04 认知合同 | M1 |
| P1-05/06 事件/Command | M2 |
| P1-07 Risk 拆分 | M3 |
| P1-08 Plugin Host | M4 |
| P1-09 Agent Runtime | M5 |
| P1-10 Persistence 投影 | M2 |
| P1-11 TradingState | M3 |
| P1-12 OMS/Exec 边界 | M3 |
| P2-01/02 Schema/DLQ | M2 尾 |
| P2-03 Replay Engine | M5 |
| P2-05/06 Fusion/Feature | M5 可选 |
| P2-07/08 Risk 模拟/层级 | M5 可选 / M3 部分 |
| P2-09/10 Plugin 成熟度 | M4 |
| P2-11 Agent Evaluation | M5 |
| P2-12/13 包迁移/Orchestrator 瘦身 | M3–M5 渐进 |

---

## 附录 B：文档索引

| 文档 | 用途 |
|------|------|
| `SigForge_Target_Architecture.md` | 目标态 |
| `SigForge_Gap_Analysis.md`（本目录） | 差距与 P0/P1/P2 |
| `SigForge_Current_Architecture.md` | 现状 |
| `Phase1_Runtime_Citizens_Plan.md` | 运行时公民与 ADR-010x |
| `docs/adr/0201`–`0206` | Target 决策 |
| `development.mdc` | 开发纪律 |
