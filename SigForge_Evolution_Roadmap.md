# SigForge Evolution Roadmap

> **文档类型**：架构落地演进规划（Architecture Evolution Plan）  
> **工作流**：Superpowers — writing-plans（规划阶段，非实现）  
> **日期**：2026-07-17  
> **输入文档**：  
> - `NautilusTrader-architecture-zh.md` / `TradingAgents-zh.md`（Benchmark only）  
> - `SigForge_Architecture_Audit.md`  
> - `SigForge_Gap_Analysis.md`  
> - `SigForge_Architecture_Blueprint.md`  
> **约束**：不修改代码；不生成代码；不进行重构；只做分析与规划。  
> **战略路径**：Gap Analysis **路径 A** — 坚持 AI Native Alpha OS / Quant Operating System。

---

## 规划摘要

本 Roadmap 把 Blueprint 的 Phase 0–4 细化为可治理的落地计划：明确阶段目标、**Phase 0 最优先建设模块**、模块依赖、ADR 清单、以及每阶段验收标准。

**核心原则：**

1. SigForge 永远是主体，不做 Nautilus / TradingAgents / Freqtrade Plus。  
2. 先冻结宪法与合同，再补齐运行时一等公民，再追求同构与平台化。  
3. Phase 0 以 **治理与语义硬化** 为主，不以新功能堆叠为主。  
4. 每个阶段必须可验收；未通过不得宣称进入下一阶段。

```mermaid
flowchart LR
  P0[Phase 0\n身份与合同] --> P1[Phase 1\n运行时一等公民]
  P1 --> P2[Phase 2\nR2E 同构]
  P2 --> P3[Phase 3\nAI 工业化]
  P3 --> P4[Phase 4\n平台与生态]
  P0 -.-> ADR[ADR 门禁]
  ADR -.-> P1
  ADR -.-> P2
  ADR -.-> P3
  ADR -.-> P4
```

---

# 1. 演进总览（Evolution Roadmap）

## 1.1 阶段地图

| Phase | 名称 | 时间盒（建议） | 一句话目标 | 主交付物类型 |
|---|---|---|---|---|
| **0** | 身份冻结与合同硬化 | 2–4 周 | 宪法、词汇、生命周期语义、ADR 基线就绪 | 治理文档 + 语义规范 |
| **1** | 运行时一等公民 | 1–2 个季度 | Portfolio / Cache / OMS 生命周期 / TradingState 边界清晰 | 架构边界 + 最小可运行语义 |
| **2** | Research-to-Execution 同构 | 1–2 个季度 | Backtest/Paper/Live 共享合同脊柱 | 同构契约 + 对齐验收 |
| **3** | AI 编排工业化 | 1 个季度+ | 证据契约、成本分层、可恢复、可评估 | AI 运营能力 |
| **4** | 平台化与生态 | 持续 | 多账户、调度、插件生态、组合级风险 | 平台能力 |

> 时间盒为规划建议，以验收标准为准，不以日历强行切阶段。

## 1.2 北极星指标（跨阶段）

| 指标 | 定义 | 用途 |
|---|---|---|
| **Intent Integrity** | 所有可交易路径均经 TradeIntent → Policy → OMS | 防 AI 直达下单 |
| **Semantic Clarity** | Intent / Enqueued / Submitted / Filled / Outcome 不可混称 success | 防执行语义污染 |
| **R2E Parity Score** | 同合同在回测/纸面/实盘的行为一致性抽检通过率 | Phase 2 核心 |
| **Policy Bypass Count** | 绕过硬风控的路径数（目标=0） | 机构级底线 |
| **Identity Drift Flags** | ADR 违规或“对标 Plus”倾向决策数（目标=0） | 防身份漂移 |

## 1.3 全局不做什么（全阶段有效）

- 不把 Freqtrade/外部执行器升格为决策中枢  
- 不引入分布式 Agent Swarm 作为默认架构  
- 不以超低延迟撮合内核为产品中心  
- 不以评级文本替代 TradeIntent  
- 不在 Phase 0/1 进行大规模模块搬迁式重构（本文件禁止实现；落地时亦应先边界后搬迁）  
- 不把 Workflow 在未达 parity 前定为唯一生产主路径  

---

# 2. Phase 0：最优先建设模块

## 2.1 Phase 0 定位

Phase 0 **不是**功能冲刺，而是：

> **让后续所有建设有裁判标准的治理与合同硬化阶段。**

若跳过 Phase 0 直接“补 Portfolio / 改回测”，将重复 Audit 中的同名概念歧义与身份漂移风险。

## 2.2 Phase 0 最优先模块（按优先级）

| 优先级 | 模块 / 工作包 | 性质 | 为什么是 P0 |
|---|---|---|---|
| **P0-1** | **Architecture Constitution（架构宪法）** | 治理 | 冻结 AI 无执行权、执行器非大脑、主网分析等硬边界 |
| **P0-2** | **Ubiquitous Language Pack（统一语言包）** | 合同/词汇 | 消除 Risk/Portfolio/Signal/Intent/Order/Fill/Outcome 歧义 |
| **P0-3** | **TradeIntent Contract Spine（意图合同脊柱）** | 合同 | 确认 Intent 为认知最高产物、执行唯一入口语义 |
| **P0-4** | **Execution Lifecycle Glossary（执行生命周期词典）** | 语义 | 硬化 Intent→授权→入队/提交→成交→持仓→Outcome 分段 |
| **P0-5** | **Policy Plane Charter（治理面宪章）** | 边界 | 明确软门禁 vs 硬风控 vs Approval 权威 |
| **P0-6** | **Engine Boundary Map（引擎边界图）** | 模块边界 | 将 Blueprint 十一引擎映射到现状包，标 Responsible/Forbidden |
| **P0-7** | **ADR Bootstrap Set（ADR 启动集）** | 治理 | 落地必须先决的架构决策记录 |
| **P0-8** | **Parity & Dual-Track Policy（双轨纪律）** | 编排治理 | Analyze 主路径 vs Workflow 旁路关系冻结 |
| **P0-9** | **Data Provenance Rules（数据血统规则）** | 数据治理 | 降级可观测、禁止静默污染研究结论 |
| **P0-10** | **Phase Gate Checklist（阶段门禁清单）** | 过程 | 进入 Phase 1 的硬性检查表 |

### 明确：Phase 0 不优先建设的模块

| 模块 | 原因 |
|---|---|
| 完整 Portfolio Optimizer | 依赖统一语言与 OMS/Cache 边界（Phase 1） |
| 新一代 Backtest 引擎重写 | 依赖同构合同（Phase 2） |
| Agent Swarm / 新辩论框架大改 | 依赖证据契约（Phase 3） |
| 多租户 / 插件市场 | Phase 4 |
| 超低延迟总线内核 | 非产品定位 |

## 2.3 Phase 0 建设顺序（依赖敏感）

```text
1. Architecture Constitution
2. Ubiquitous Language Pack
3. TradeIntent Contract Spine + Execution Lifecycle Glossary（可并行，但词汇先冻结）
4. Policy Plane Charter
5. Engine Boundary Map（依赖词汇与宪章）
6. ADR Bootstrap Set（把上述决策固化）
7. Parity & Dual-Track Policy + Data Provenance Rules
8. Phase Gate Checklist → 申请进入 Phase 1
```

## 2.4 Phase 0 与现有能力的关系

Phase 0 **承认并保留**现有护城河（Gap「必须保留」清单），只做：

- 命名对齐  
- 边界写清  
- 歧义消除  
- 决策留痕（ADR）  

不要求在本阶段改变运行时行为；若发现文档与现状冲突，以 **「记录差距 + 纳入 Phase 1/2  backlog」** 处理，而不是在 Phase 0 偷偷重构。

---

# 3. 模块依赖关系

## 3.1 目标引擎依赖图（允许方向）

```mermaid
flowchart TB
  CLI[CLI Engine] --> ORCH[Application Orchestration - thin]
  ORCH --> DATA[Data Engine]
  ORCH --> RES[Research Engine]
  ORCH --> AI[AI Engine]
  ORCH --> SIG[Signal Engine]
  DATA --> RES
  DATA --> SIG
  DATA --> AI
  RES --> AI
  SIG --> AI
  AI -->|TradeIntent| RISK[Risk Engine]
  RISK --> PF[Portfolio Engine]
  PF --> APPR[Approval]
  APPR -->|OrderCommand| OMS[OMS Engine]
  OMS --> EX[Execution Engine]
  EX --> OMS
  OMS --> EVO[Evolution / Evaluation]
  EVO -->|governed feedback| SIG
  EVO -->|governed feedback| AI
  BT[Backtest Engine] -.-> DATA
  BT -.-> SIG
  BT -.-> AI
  BT -.-> RISK
  BT -.-> OMS
  PLUG[Plugin Engine] --- DATA
  PLUG --- SIG
  PLUG --- AI
  PLUG --- RISK
  PLUG --- EX
  BUS[EventBus / Cache / Clock] --- DATA
  BUS --- OMS
  BUS --- EX
  BUS --- BT
```

## 3.2 依赖矩阵（简化）

| 模块 | 依赖 | 被谁依赖 | 关键合同产出 |
|---|---|---|---|
| CLI | Orchestration | 用户/自动化 | Command → UseCase |
| Data | Plugins, Cache, Clock | Research, Signal, AI, Backtest | MarketSnapshot, Quality |
| Research | Data, AI Memory(读) | AI | ResearchReport / Evidence |
| Signal | Data, Model Plugins | AI, Backtest, Evolution | SignalBundle |
| AI | Data, Research, Signal, Memory | Policy（经 Intent） | TradeIntent（草稿→提出） |
| Risk | Portfolio/OMS/Cache 视图 | Approval, OMS 前门 | RiskDecision |
| Portfolio | OMS/Cache 暴露 | Approval, Risk | Allocation / Constraints |
| OMS | Risk/Approval 授权, Execution | Portfolio, Evolution, CLI查询 | Order/Fill/Position |
| Execution | OMS commands, Broker Plugins | OMS | Exchange acks/fills |
| Backtest | Clock, Data replay, 同上合同 | Evolution, Research用户 | Performance Report |
| Plugin | 各平面契约 | 全系统扩展 | Capability registration |
| Evolution | OMS outcomes, Signal/AI 元数据 | Signal/AI（受治理） | Outcome, Reflection, Weights |

## 3.3 禁止的依赖（红线）

| 禁止边 | 原因 |
|---|---|
| AI → Execution / Broker | 宪法：AI 无执行权 |
| Research → OMS | 研究不可下单 |
| Signal → Execution | 信号不可下单 |
| Execution → AI（决策回调改 Intent 并成交） | 防执行器变大脑 |
| CLI → Broker（绕过 Policy） | 防控制面旁路 |
| Backtest 私有成功语义不映射统一合同 | 防 R2E 分叉 |
| Workflow 写 live OrderCommand（在未授权模式） | 旁路纪律 |

## 3.4 Phase 间依赖（阶段门禁依赖）

| 从 | 到 | 必须已具备 |
|---|---|---|
| Phase 0 → 1 | 统一语言、Intent 脊柱、生命周期词典、Policy 宪章、ADR 启动集 |
| Phase 1 → 2 | Portfolio/Cache/OMS/TradingState 边界可描述且可验收 |
| Phase 2 → 3 | R2E 合同同构抽检通过；SignalBundle 稳定 |
| Phase 3 → 4 | AI 证据契约与成本治理可运营；无 Policy bypass |

## 3.5 Phase 0 内部依赖（放大）

```text
Constitution ──┐
               ├──► Language Pack ──► Intent Spine
               │                   └► Lifecycle Glossary
               ├──► Policy Charter
               └──► Engine Boundary Map ──► ADR Bootstrap
                                              ├► Dual-Track Policy
                                              ├► Data Provenance
                                              └► Phase Gate → Phase 1
```

---

# 4. 需要创建的 ADR 列表

> ADR = Architecture Decision Record。  
> Phase 0 必须完成 **Bootstrap Set**；其余按阶段触发创建。  
> 此处只列标题与应回答的问题，不写实现。

## 4.1 Phase 0 — ADR Bootstrap Set（必须先建）

| ID | 标题 | 必须回答的问题 | 状态目标 |
|---|---|---|---|
| **ADR-0001** | SigForge 产品身份：Alpha OS / Quant OS | 我们是什么 / 不是什么？拒绝哪些 Plus 形态？ | Accepted |
| **ADR-0002** | AI 权限宪法：无直接执行权 | AI 可产出什么？不可调用什么？违规如何检测？ | Accepted |
| **ADR-0003** | TradeIntent 作为决策—执行边界合同 | Intent 字段主权？谁可创建/失效？与 Order 关系？ | Accepted |
| **ADR-0004** | 执行生命周期分段语义 | Intent/Authorized/Enqueued/Submitted/Filled/Outcome 定义与禁止混用词 | Accepted |
| **ADR-0005** | 外部执行适配器定位（含 Freqtrade 等） | 适配器边界？何种成功算入队成功？谁拥有成交真相？ | Accepted |
| **ADR-0006** | 分析行情与执行环境分离 | 为何分析固定主网？例外是否存在（默认无）？ | Accepted |
| **ADR-0007** | Policy Plane 分层：软门禁 / 硬风控 / Approval | 各层可否放行/拒绝？HITL 权威在哪？ | Accepted |
| **ADR-0008** | 中心化 Orchestrator，拒绝默认 Swarm | 为何不做 A2A？扩展 Agent 的合法方式？ | Accepted |
| **ADR-0009** | Analyze 主路径 vs Workflow 旁路 | 谁是生产主路径？parity 要求？live 禁止点？ | Accepted |
| **ADR-0010** | 统一语言：Risk / Portfolio / Signal / Strategy | 各词在 SigForge 的唯一定义与禁止别称 | Accepted |
| **ADR-0011** | Benchmark 使用政策 | 允许借鉴原则清单 / 禁止照搬形态清单 | Accepted |
| **ADR-0012** | ADR 与阶段门禁流程 | 谁批准？何时强制新建 ADR？违规升级机制？ | Accepted |

## 4.2 Phase 1 — 运行时一等公民 ADR

| ID | 标题 | 触发条件 |
|---|---|---|
| **ADR-0101** | Portfolio Engine 一等公民边界 | 开始组合约束设计前 |
| **ADR-0102** | Trading Cache 与 Market Snapshot 分层 | 开始缓存语义统一前 |
| **ADR-0103** | OMS 状态机与幂等原则 | 开始生命周期硬化前 |
| **ADR-0104** | TradingState：NORMAL / REDUCING / HALTED | 引入全局熔断语义前 |
| **ADR-0105** | Strategy 资产是否一等公民（及过渡策略） | 多策略需求出现时 |
| **ADR-0106** | 预交易拦截唯一入口 | 收敛 Risk 拦截点前 |

## 4.3 Phase 2 — R2E 同构 ADR

| ID | 标题 | 触发条件 |
|---|---|---|
| **ADR-0201** | Research-to-Execution 同构范围 | 回测治理启动前 |
| **ADR-0202** | Clock 可替换策略（Live/Test/Replay） | Backtest 对齐前 |
| **ADR-0203** | 回测模式分类与禁止私有成功指标 | 合并回测族语义前 |
| **ADR-0204** | Broker Simulator vs Live Adapter 合同对等 | Execution backtest 前 |
| **ADR-0205** | Venue / Bridge 对账原则 | testnet/live 长跑前 |

## 4.4 Phase 3 — AI 工业化 ADR

| ID | 标题 | 触发条件 |
|---|---|---|
| **ADR-0301** | Research/AI 阶段完成契约（Evidence Contract） | 强化角色输出前 |
| **ADR-0302** | AI 成本分层（ask/lite/full, quick/deep） | 成本治理一等化前 |
| **ADR-0303** | 认知作业 Checkpoint / 续跑范围 | 长作业平台化前 |
| **ADR-0304** | Agent Evaluation 与调权治理 | 自动调权扩大前 |
| **ADR-0305** | Tool 权限模型（只读 vs 禁止交易） | 扩展 Agent tools 前 |

## 4.5 Phase 4 — 平台与生态 ADR

| ID | 标题 | 触发条件 |
|---|---|---|
| **ADR-0401** | 多账户 / 多租户模型 | 团队化需求确认后 |
| **ADR-0402** | 统一 Scheduler 职责边界 | 作业平台化前 |
| **ADR-0403** | 跨进程执行可靠性（Outbox 等） | 多进程拆分前 |
| **ADR-0404** | Plugin 生命周期与权限（统一内核 vs 分平面） | 插件生态前 |
| **ADR-0405** | 组合级风险（VaR/相关性）引入范围 | 资金规模上升时 |
| **ADR-0406** | 执行面 EventBus 中枢化是否启动 | 多后端/多消费者压力出现时 |

## 4.6 ADR 写作最低要求（规划约束）

每个 ADR 至少包含：

1. Context（背景）  
2. Decision（决策）  
3. Consequences（后果，含负面）  
4. Alternatives Rejected（明确拒绝项，尤其 Benchmark 形态）  
5. Phase Applicability（适用于哪一阶段）  
6. Review Trigger（何时必须复审）

---

# 5. 各阶段目标与验收标准

## Phase 0 — 身份冻结与合同硬化

### 目标

- 冻结产品身份与三条硬边界  
- 发布统一语言与执行生命周期词典  
- 固化 Intent / Policy / Dual-Track / Provenance 纪律  
- 建立 ADR Bootstrap 并全部 Accepted  
- 形成进入 Phase 1 的门禁清单

### 关键产出（文档/治理，非代码）

- Architecture Constitution  
- Ubiquitous Language Pack  
- Contract Spine 说明（Intent + Lifecycle）  
- Policy Plane Charter  
- Engine Boundary Map（现状映射 + Responsible/Forbidden）  
- ADR-0001 … ADR-0012  
- Phase 0 Exit Report

### 验收标准（Exit Criteria）

| # | 标准 | 通过条件 |
|---|---|---|
| E0.1 | 身份声明可被非作者复述 | 抽测 3 人能正确说出「是/不是什么」 |
| E0.2 | 统一语言无关键冲突 | Language Pack 中 Risk/Portfolio/Signal/Intent/Order/Fill 各仅一义 |
| E0.3 | 生命周期分段完整 | 六段语义均有定义与反例（什么不算 Filled） |
| E0.4 | AI 无执行权可检查 | 边界图中不存在 AI→Broker 合法边 |
| E0.5 | 双轨关系明确 | 主路径/旁路/禁止 live 点写成可执行政策 |
| E0.6 | ADR Bootstrap 完成 | ADR-0001–0012 均为 Accepted，无 Draft 堵塞 |
| E0.7 | 差距已登记 | 文档与现状冲突项全部进入 Phase 1/2 backlog，无静默忽略 |
| E0.8 | Phase Gate 签字 | 架构负责人确认可进入 Phase 1 |

### 风险与缓解

| 风险 | 缓解 |
|---|---|
| 被认为“只写文档没产出” | 将 Exit Report 与后续 Phase 1 范围绑定，强调防漂移 ROI |
| 词汇争议久拖 | 设争议升级：48h 内 ADR 裁定 |
| 偷偷开始重构 | 本阶段明确禁止；冲突只登记 |

---

## Phase 1 — 运行时一等公民补齐

### 目标

- Portfolio / Cache / OMS 生命周期 / TradingState 成为一等架构叙事与边界  
- 预交易拦截点收敛原则落地（概念与边界先于大规模改造）  
- Strategy 一等公民给出过渡决议（做或不做、如何过渡）

### 依赖

- Phase 0 全部 Exit Criteria 通过  
- ADR-0101–0106 按触发创建并 Accepted（至少 0101–0104）

### 验收标准

| # | 标准 | 通过条件 |
|---|---|---|
| E1.1 | Portfolio 边界可读 | Responsible/Forbidden 清单完整；与 PM Agent / 因子组合回测语义区分写清 |
| E1.2 | Cache ≠ Snapshot | 两套对象的消费者与更新源不混淆 |
| E1.3 | OMS 生命周期可审计叙述 | 任意一笔纸面/实盘样例能按分段语义讲述，无 success 混用 |
| E1.4 | TradingState 可用 | NORMAL/REDUCING/HALTED 的行为差异有规范 |
| E1.5 | 无新的 Policy bypass | 新增路径审查清单为零绕过 |
| E1.6 | 依赖红线无回归 | AI/Research/Signal 仍不可达 Execution |

### 非目标（本阶段不做）

- 完整组合优化器产品化  
- 回测引擎大一统（属 Phase 2）  
- 多租户（属 Phase 4）

---

## Phase 2 — Research-to-Execution 同构

### 目标

- Signal → Intent → Risk → Portfolio → OMS 合同在 Backtest / Paper / Live 共享  
- Clock / Data Replay / Broker Simulator 可替换原则确立  
- 回测模式分类，禁止不可映射的私有成功指标  
- 对账原则成为 testnet/live 长跑前提

### 依赖

- Phase 1 Exit；ADR-0201–0205

### 验收标准

| # | 标准 | 通过条件 |
|---|---|---|
| E2.1 | 同构范围成文 | ADR-0201 明确 in/out of scope |
| E2.2 | 合同脊柱一致 | 三类模式均能指出同一 Intent/Risk/OMS 语义 |
| E2.3 | R2E Parity 抽检 | 预定义场景集抽检通过率达约定阈值（建议 ≥90% 关键路径） |
| E2.4 | 回测分类清晰 | Signal/Intent/Execution/Portfolio backtest 各有定义与指标映射 |
| E2.5 | 双轨 parity 政策执行 | Workflow 与 Analyze 对照流程成为发布检查项之一 |
| E2.6 | 对账原则就位 | live/testnet 启动 checklist 含 reconciliation 要求 |

### 非目标

- 追求与高频引擎数值级微观成交完全一致  
- 删除纸面或外部适配器（可替换 ≠ 唯一）

---

## Phase 3 — AI 编排工业化

### 目标

- Evidence Contract（阶段完成字段）  
- 成本分层一等化  
- 长作业可恢复（checkpoint 范围明确）  
- Agent Evaluation + 调权治理  
- Tool 权限模型硬化

### 依赖

- Phase 2 合同稳定；Data Provenance 已执行；ADR-0301–0305

### 验收标准

| # | 标准 | 通过条件 |
|---|---|---|
| E3.1 | 无证据高置信被拒 | 规范要求：缺 Evidence 不得出高置信可交易 Intent |
| E3.2 | 成本策略可配置且可观测 | ask/lite/full 与 quick/deep 有统一策略说明与度量 |
| E3.3 | 长作业恢复范围明确 | 可恢复/不可恢复边界成文；关键路径演练通过 |
| E3.4 | 调权不可绕过 Policy | 任何自动权重变更不改变硬风控 |
| E3.5 | Tool 无法下单 | 权限矩阵证明无交易类工具对 Agent 开放 |
| E3.6 | 幻觉治理可抽检 | 引用强制与 degraded 降权规则可演示 |

### 非目标

- 用流程消灭一切探索性实验  
- 分布式多 Agent 自由协作网络

---

## Phase 4 — 平台化与生态

### 目标

- 多账户/团队协作模型  
- 统一 Scheduler  
- 跨进程执行可靠性  
- Plugin 生命周期统一治理  
- 组合级风险能力（按资金规模触发）  
- 视需要评估执行面总线中枢化（ADR-0406）

### 依赖

- Phase 1–3 Exit；平台需求真实存在（非空想扩张）

### 验收标准

| # | 标准 | 通过条件 |
|---|---|---|
| E4.1 | 多账户边界清晰 | 账户级权限/风控/账本隔离规则成文且可测 |
| E4.2 | Scheduler 不直连下单 | 调度只触发用例，成交仍经 Policy |
| E4.3 | 跨进程语义不弱于单机 | 至少一次投递/幂等/对账要求被定义并验收 |
| E4.4 | Plugin 权限最小化 | Broker 插件仍只消费授权命令 |
| E4.5 | 身份未漂移 | 年度 Identity Review 通过（对照 ADR-0001/0011） |
| E4.6 | 组合风险按触发启用 | VaR/相关性等有范围 ADR，未触发不强行堆叠 |

---

# 6. 阶段—模块优先矩阵

| 模块 | Ph0 | Ph1 | Ph2 | Ph3 | Ph4 |
|---|---|---|---|---|---|
| Constitution / Language / ADR | **主建** | 维护 | 维护 | 维护 | 年度复审 |
| TradeIntent Spine | **硬化** | 巩固 | 同构核心 | 输入契约 | 多账户扩展 |
| Policy / Risk | **宪章** | TradingState + 拦截收敛 | 同构 | 防 AI 绕过 | 组合级风险 |
| Portfolio | 词汇冻结 | **一等公民** | 同构参与 | — | 优化/多账户 |
| OMS / Execution | 生命周期词典 | **状态机边界** | 同构 + 对账 | — | 跨进程 |
| Cache / Clock | 原则 | **分层落地** | 可替换 Clock | — | 平台缓存 |
| Data Provenance | **规则** | 执行 | 回测血统 | 供 AI 引用 | — |
| Signal | 词汇 | 边界 | **同构核心** | 评估输入 | — |
| Research / AI | 权限冻结 | — | 合同输入 | **工业化** | 生态 Agent 插件 |
| Backtest | 禁止私有乱增 | 登记分叉 | **主建同构** | — | — |
| CLI | 入口纪律 | 语义对齐 | 模式表达审慎 | 成本命令可见 | 平台运维命令 |
| Workflow | **旁路纪律** | — | parity 门禁 | — | — |
| Plugin Engine | 平面分类 | — | — | 权限模型 | **统一生命周期** |
| Scheduler | — | — | — | 作业恢复协同 | **统一调度** |
| Evolution | 保留闭环 | 反馈治理原则 | 指标映射 | 调权治理 | 平台化归因 |

---

# 7. Phase 0 详细工作分解（规划级，非实现任务）

> 下列为规划工作包，供后续 writing-plans / 实施计划拆解；**本文件不包含代码步骤**。

## WP-0.1 Architecture Constitution

- 输出：宪法一页纸 + 附录红线  
- 验收：E0.1、E0.4

## WP-0.2 Ubiquitous Language Pack

- 输出：核心术语表（中英可选）+ 禁止同义词表  
- 验收：E0.2

## WP-0.3 Contract Spine & Lifecycle Glossary

- 输出：Intent 合同说明；六段生命周期；反例集  
- 验收：E0.3

## WP-0.4 Policy Plane Charter

- 输出：软门禁 / 硬风控 / Approval 决策权表  
- 验收：纳入 E0.4/E0.6（ADR-0007）

## WP-0.5 Engine Boundary Map

- 输出：十一引擎 ↔ 现状包映射；Responsible/Forbidden  
- 验收：E0.4、E0.7

## WP-0.6 ADR Bootstrap

- 输出：ADR-0001–0012 Accepted  
- 验收：E0.6

## WP-0.7 Dual-Track & Provenance Policies

- 输出：Analyze vs Workflow 政策；数据降级标记规则  
- 验收：E0.5

## WP-0.8 Phase Gate & Exit Report

- 输出：差距 backlog、Phase 1 范围建议、签字页  
- 验收：E0.7、E0.8

---

# 8. 治理节奏（建议）

| 节奏 | 活动 |
|---|---|
| 每周 | Phase 当前工作包进度；新歧义是否触发 ADR |
| 阶段结束 | Exit Criteria 评审；Identity Drift 检查 |
| 每季度 | Benchmark 原则复审（只借原则，不借形态） |
| 每年 | ADR-0001 身份复审；五年路径是否仍为「路径 A」 |

---

# 9. 成功定义（Roadmap 级）

本 Roadmap 成功，当且仅当：

1. **Phase 0 完成且未跳过**，后续争论可引用 ADR 裁决。  
2. 系统在演进中仍可被识别为 **SigForge Alpha OS**，而非任何 Plus。  
3. Intent → Policy → Execution → Outcome 脊柱保持完整。  
4. 进入 Phase 2 后，回测/纸面/实盘讨论使用同一套合同语言。  
5. AI 能力增强的同时，**Policy Bypass Count 保持为 0**。

---

# 10. 下一步（仍属规划，非实现）

Phase 0 Exit 通过后，建议单独输出：

1. `docs/adr/` 目录结构约定（若尚未有）  
2. `Phase1_Runtime_Citizens_Plan.md`（仍可先规划后实现）  
3. 差距 backlog 优先级排序（来自 E0.7）

**当前阶段停留在：分析与规划。不进入编码。**

---

## 附录 A：文档追溯

| 输入 | 本 Roadmap 使用方式 |
|---|---|
| Architecture Audit | 技术债、模块问题、评分短板 → 阶段动机 |
| Gap Analysis | 路径 A、必须保留、建议演进、5 年风险 → 约束 |
| Architecture Blueprint | Phase 0–4、十一引擎、宪法 → 结构骨架 |
| Nautilus / TradingAgents | 仅原则参照；列入 ADR-0011 拒绝照搬 |

## 附录 B：Phase 0 一页检查表（可打印）

- [ ] Constitution 已发布  
- [ ] Language Pack 已发布且无冲突  
- [ ] Lifecycle Glossary 含反例  
- [ ] Policy Charter 已发布  
- [ ] Engine Boundary Map 已发布  
- [ ] ADR-0001–0012 全部 Accepted  
- [ ] Dual-Track Policy 已发布  
- [ ] Data Provenance Rules 已发布  
- [ ] 差距 backlog 已建  
- [ ] Phase 0 Exit Report 已签字  
- [ ] **未进行代码重构/实现（本阶段合规）**

---

**文档结束。**  
交付物：`SigForge_Evolution_Roadmap.md`
