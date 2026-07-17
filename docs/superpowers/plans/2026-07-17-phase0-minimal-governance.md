# Phase 0 Minimal Governance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地 Phase 0 最小治理闭环：Constitution、Ubiquitous Language Pack、ADR 目录约定、ADR-0001、ADR-0002（纯文档，无代码）。

**Architecture:** Blueprint 仍为总册；新增硬化摘录置于 `docs/architecture/` 与 `docs/adr/`；冲突裁决顺序为 Accepted ADR > Constitution / Language Pack > Blueprint > 旧 docs。

**Tech Stack:** Markdown 治理文档；无运行时依赖；参考 `SigForge_Architecture_Blueprint.md`、`SigForge_Evolution_Roadmap.md`、`SigForge_Gap_Analysis.md`。

**Spec:** `docs/superpowers/specs/2026-07-17-phase0-minimal-governance-design.md`

## Global Constraints

- 仅新增本计划列出的 markdown 文件；**禁止**修改 `src/` 或做包搬迁
- 语言：简体中文为主，关键术语保留英文（TradeIntent、Policy、OMS 等）
- 内容从 Blueprint / Roadmap / Gap **摘录硬化**，不发明与 Blueprint 矛盾的新身份叙事（ADR Decision 明确裁定除外）
- ADR 最低六节：Context / Decision / Consequences / Alternatives Rejected / Phase Applicability / Review Trigger
- 权威顺序必须在 README、Constitution、Language Pack 中表述一致
- Language Pack「全量」按 spec §5 完成定义验收；核心合同词不得标「待补」

---

## File Structure

| 文件 | 职责 |
|---|---|
| `docs/adr/README.md` | ADR 编号、状态机、模板、Bootstrap 索引 |
| `docs/architecture/constitution.md` | 身份一页纸 + 三条硬边界 + 红线 |
| `docs/architecture/ubiquitous-language.md` | 全量词汇表 + 禁止同义词 + 差距附录 |
| `docs/adr/0001-product-identity.md` | 产品身份裁决（路径 A） |
| `docs/adr/0002-ai-no-execution.md` | AI 无直接执行权 |

---

### Task 1: ADR 目录与 README

**Files:**
- Create: `docs/adr/README.md`
- Test: 人工检查（见 Step 3）

**Interfaces:**
- Consumes: Roadmap §4 ADR 列表与 §4.6 写作要求
- Produces: 后续 ADR 文件的命名/状态/六节约定

- [ ] **Step 1: 创建 `docs/adr/README.md`**

写入完整内容：

```markdown
# Architecture Decision Records (ADR)

> SigForge 架构决策记录。Accepted ADR 是文档冲突的最高裁决源（高于 Constitution / Language Pack / Blueprint / 旧 docs）。

## 何时必须新建 ADR

- 改变产品身份、硬边界、合同脊柱或 Policy 权威
- 引入新执行后端 / Agent Tool / Workflow 触达执行面的能力
- Roadmap 标明触发条件的决策点（见 Bootstrap 与 Phase 1+ 列表）
- 发现「对标 Plus」倾向或身份漂移争议

## 文件命名

`NNNN-kebab-title.md`

- Phase 0 Bootstrap：`0001`–`0012`
- Phase 1：`0101`+
- Phase 2：`0201`+
- Phase 3：`0301`+
- Phase 4：`0401`+

## 状态机

`Proposed` → `Accepted` → `Deprecated` | `Superseded`

- 以文件头部 **Status** 字段为准
- 架构负责人审阅通过后改为 `Accepted`
- 被替代时改为 `Superseded`，并在文首链接新 ADR

## 必含章节（每个 ADR）

1. Context
2. Decision
3. Consequences（含负面）
4. Alternatives Rejected
5. Phase Applicability
6. Review Trigger

## 权威顺序

Accepted ADR > Constitution / Language Pack > Blueprint > 旧 docs

Phase 0 发现文档与代码冲突时：登记差距，不偷偷改代码。

## Bootstrap 索引（ADR-0001–0012）

| ID | 标题 | 状态 |
|---|---|---|
| 0001 | 产品身份：Alpha OS / Quant OS | Accepted（本闭环落地后） |
| 0002 | AI 权限宪法：无直接执行权 | Accepted（本闭环落地后） |
| 0003 | TradeIntent 作为决策—执行边界合同 | Planned |
| 0004 | 执行生命周期分段语义 | Planned |
| 0005 | 外部执行适配器定位（含 Freqtrade 等） | Planned |
| 0006 | 分析行情与执行环境分离 | Planned |
| 0007 | Policy Plane 分层：软门禁 / 硬风控 / Approval | Planned |
| 0008 | 中心化 Orchestrator，拒绝默认 Swarm | Planned |
| 0009 | Analyze 主路径 vs Workflow 旁路 | Planned |
| 0010 | 统一语言：Risk / Portfolio / Signal / Strategy | Planned |
| 0011 | Benchmark 使用政策 | Planned |
| 0012 | ADR 与阶段门禁流程 | Planned |

## 模板

```text
# ADR-NNNN: Title

- Status: Proposed | Accepted | Deprecated | Superseded
- Date: YYYY-MM-DD
- Phase: 0 | 1 | 2 | 3 | 4

## Context
## Decision
## Consequences
## Alternatives Rejected
## Phase Applicability
## Review Trigger
```

## 参考

- `SigForge_Evolution_Roadmap.md` §4
- `docs/architecture/constitution.md`
- `docs/architecture/ubiquitous-language.md`
- `SigForge_Architecture_Blueprint.md`
```

注意：外层用四级标题时，内嵌模板代码块勿破坏 Markdown；若嵌套冲突，模板用缩进代码块或单独 `### 模板` 下的 fenced block。

- [ ] **Step 2: 确认无 `src/` 变更**

Run:

```powershell
git status --short
git diff --name-only -- src
```

Expected: 仅出现 `docs/adr/README.md`（或尚未 staged）；`git diff --name-only -- src` 无输出。

- [ ] **Step 3: 文档验收**

检查清单：

- [ ] 含状态机、命名规则、六节、权威顺序
- [ ] Bootstrap 索引 12 行齐全
- [ ] 0001/0002 标注将为 Accepted，其余 Planned

- [ ] **Step 4: Commit**

```powershell
git add docs/adr/README.md
git commit -m @"
docs(adr): add ADR directory convention and bootstrap index

"@
```

（若用户未授权 commit，跳过本步，保留工作区变更。）

---

### Task 2: Architecture Constitution

**Files:**
- Create: `docs/architecture/constitution.md`
- Test: 人工复述清单（Step 3）

**Interfaces:**
- Consumes: Blueprint 第一部分与三条硬边界；spec §4
- Produces: 可独立引用的身份与红线；被 ADR-0001/0002 对齐

- [ ] **Step 1: 创建 `docs/architecture/constitution.md`**

写入完整内容（保持约一屏正文 + 半页红线）：

```markdown
# SigForge Architecture Constitution

> **类型:** 架构宪法（硬化摘录）  
> **日期:** 2026-07-17  
> **总册:** `SigForge_Architecture_Blueprint.md`  
> **裁决:** 冲突时以 Accepted ADR 为准

## 1. 身份声明

SigForge 是 **AI Native 的加密量化操作系统**（Crypto Quant Operating System / Alpha OS）。

它编排：感知 → 研究 → 信号 → 决策（TradeIntent）→ 治理（Policy）→ 受控执行 → 进化 → CLI 操作面。

一句话：会研究、会评分、会门控、会执行、会学习的量化操作系统——不是单一策略脚本，也不是「LLM 自动交易按钮」。

主体永远是 SigForge，不是任何外部引擎或框架的 Plus 版。

## 2. 三条硬边界

1. **AI 永不直达下单**
2. **外部执行器永不成为大脑**（含 Freqtrade 等；仅为可替换执行适配器）
3. **研究/分析行情与执行环境分离**（分析默认主网市场真相；paper / testnet / live 只改变执行路径）

## 3. 合同脊柱

所有可交易路径必须经过：

`TradeIntent → Policy → OMS / Execution`

- TradeIntent 是认知侧可提交的最高决策合同，**不是** Order
- 禁止用评级文本、聊天结论或 Signal 散文替代 TradeIntent

## 4. 双轨纪律（摘要）

- **Analyze** 路径是生产主路径
- **Workflow** 是实验旁路
- 未达 parity 前，Workflow **不得**写 live `OrderCommand`
- 细则见后续 Dual-Track Policy / ADR-0009

## 5. 权威与修订

裁决顺序：**Accepted ADR > Constitution / Language Pack > Blueprint > 旧 docs**

- 每年对照 ADR-0001 做 Identity Review
- 出现身份漂移（对标 Plus、AI 直达下单等）时立即复审
- Phase 0 发现与代码冲突：只登记差距，不偷偷重构

## 附录 A：红线（Forbidden）

| 红线 | 说明 |
|---|---|
| AI / Research / Signal → Broker（绕过 Policy） | 宪法禁止 |
| CLI → Broker（绕过 Policy） | 控制面不可旁路 |
| 以评级文本替代 TradeIntent | 决策合同不可降级 |
| 默认分布式 Agent Swarm | 拒绝无边界协作网 |
| 超低延迟撮合内核为产品中心 | 非产品定位 |
| Phase 0 大规模模块搬迁式重构 | 本阶段禁止 |
| 外部执行器拥有 alpha 决策权 | 适配器不是大脑 |

## 附录 B：SigForge 不是什么（摘要）

不是 NautilusTrader Plus、TradingAgents Plus、Lean/Zipline Plus、Freqtrade Plus、通用多 Agent 平台、券商/交易所、LLM 自动交易按钮。详见 Blueprint §2 与 ADR-0001。
```

- [ ] **Step 2: 权威顺序交叉检查**

确认文中裁决顺序与 `docs/adr/README.md` 字面一致。

- [ ] **Step 3: 复述验收清单**

读者应能回答：

1. SigForge 是什么？（Alpha OS / Quant OS）
2. 三条硬边界是什么？
3. 可交易路径的最短合同链是什么？

- [ ] **Step 4: Commit**

```powershell
git add docs/architecture/constitution.md
git commit -m @"
docs(architecture): add Phase 0 architecture constitution

"@
```

---

### Task 3: Ubiquitous Language Pack

**Files:**
- Create: `docs/architecture/ubiquitous-language.md`
- Test: 核心词唯一义检查（Step 3）

**Interfaces:**
- Consumes: Blueprint §2.2–2.7、十一引擎、Event/Clock/Cache；spec §5 完成定义
- Produces: 全库术语唯一义；差距附录供 E0.7

- [ ] **Step 1: 创建 `docs/architecture/ubiquitous-language.md`**

文件必须包含以下章节与表格（可按列宽微调，**不可删必含词条**）：

```markdown
# SigForge Ubiquitous Language Pack

> **类型:** 统一语言包  
> **日期:** 2026-07-17  
> **总册:** `SigForge_Architecture_Blueprint.md`  
> **裁决:** Accepted ADR > Constitution / Language Pack > Blueprint > 旧 docs

## 0. 使用规则

1. 每个术语仅一义；禁止用口语「success」覆盖生命周期分段
2. 不发明 Blueprint 未有的核心概念；次要别称可进附录「待补」
3. 与代码冲突：写入「差距附录」，Phase 0 不改代码

## 1. 合同脊柱

| 英文 | 中文 | 唯一义 | 不是什么 | 典型产出者/所有者 |
|---|---|---|---|---|
| MarketSnapshot | 市场快照 | 认知面标准化市场/特征视图 | Trading Cache | Data Engine |
| ResearchReport / AgentEvidence | 研究报告/证据 | 角色化投研产物与可引用证据 | 订单或放行凭证 | Research Engine |
| SignalBundle | 信号包 | 可评分信号合同（score/confidence/reason） | 自然语言评级终点 | Signal Engine |
| TradeIntent | 交易意图 | 决策—执行边界合同；AI 认知最高可提交产物 | Order / Fill | AI/Supervisor（提出） |
| RiskDecision | 风控裁决 | 对 Intent 的放行/拒绝/约束结果 | 组合优化建议本身 | Risk Engine |
| PortfolioAllocation | 组合配置 | 约束下的目标暴露或 Intent 调整 | 已成交持仓 | Portfolio Engine |
| OrderCommand | 订单命令 | Policy 授权后的下单/改单/撤单指令 | TradeIntent | Policy → OMS |
| Fill / FillEvent | 成交 | 成交事实事件 | 入队成功、Intent 提出 | OMS / Execution |
| Position / PositionState | 持仓 | OMS 维护的持仓真相 | Agent 口头仓位 | OMS |
| Outcome / Reflection | 结果/反思 | 进化面归因与反思产物 | 下单 success | Evolution |

## 2. 执行生命周期分段（指针）

完整反例集见后续 Lifecycle Glossary（WP-0.3）。此处冻结分段名：

| 段 | 含义 | 禁止 |
|---|---|---|
| IntentProposed | Intent 已提出 | 称作已下单/已成交 |
| Authorized | Policy 已授权 | 称作已成交 |
| Enqueued | 已进入执行队列/适配器接收 | 称作 Filled |
| Submitted | 已向 venue/经纪提交 | 称作 Filled |
| Filled | 成交已发生（可部分） | 与 Enqueued 混用 |
| Outcome | 结果已进入进化/评估 | 用其代替 Fill 真相 |

**禁止**用单一「success」覆盖以上任一段。

## 3. Policy / 控制面

| 英文 | 中文 | 唯一义 | 不是什么 |
|---|---|---|---|
| Policy Plane | 治理面 | 软门禁 + 硬风控 + Approval 的总称 | 单一函数名 |
| Soft Gate | 软门禁 | 可降权/提示/延迟；默认不单独等于硬拒绝权威 | Hard Risk |
| Hard Risk | 硬风控 | 可一票否决交易的硬约束 | 研究建议 |
| Approval / HITL | 审批 | 人工批准权威层 | 自动 soft gate |
| TradingState | 交易状态 | NORMAL / REDUCING / HALTED 全局运行语义 | 单个订单状态 |

## 4. 十一引擎

| Engine | 一句话职责 | Forbidden（一句话） |
|---|---|---|
| CLI Engine | 人机入口与命令编排 | 不拥有业务真相；不直连 Broker 绕过 Policy |
| Data Engine | 市场/另类数据与质量 | 不发布 OrderCommand |
| Research Engine | 角色化投研证据 | 不直达执行 |
| AI Engine | 多 Agent 编排与记忆（无执行权） | 不调用 Broker；最高产物为 TradeIntent |
| Signal Engine | 数值/模型信号融合 | 不用散文替代 SignalBundle；不下单 |
| Risk Engine | 预交易与硬约束 | 不直连交易所 |
| Portfolio Engine | 配置/再平衡/约束 | 自然语言建议 ≠ 已执行配置；不直连交易所 |
| OMS Engine | 订单/成交/持仓真相 | 不做研究推理；不改 Signal 权重 |
| Execution Engine | 路由与经纪适配 | 不做 alpha 决策；不绕过 OMS 真相 |
| Backtest Engine | 历史仿真与重放 | 不发明不可映射的私有成功指标 |
| Plugin Engine | 插件生命周期与契约 | 不拥有策略主权 |

## 5. 基础设施

| 英文 | 中文 | 唯一义 | 不是什么 |
|---|---|---|---|
| EventBus | 事件总线 | 解耦与审计通道；认知面与执行面可靠性分层 | 策略大脑 |
| Clock | 时钟 | Live/Paper 墙钟；Backtest 可控历史钟 | 散落的隐式 now() |
| Cache | 交易缓存 | 订单/持仓/账户等运行时低延迟视图 | MarketSnapshot |
| Scheduler | 调度器 | 触发用例/巡检；不直接下单 | 执行路由器 |
| Plugin | 插件 | 可替换能力注册 | 策略主权或放行权威 |

## 6. 禁止同义词 / 混用表

| 禁止混用 | 裁定 |
|---|---|
| Risk vs Portfolio | Risk=约束/否决；Portfolio=配置与暴露目标 |
| Signal vs Intent | Signal=评分输入；Intent=可提交决策合同 |
| Intent vs Order | Intent ≠ 已下单 |
| Snapshot vs Cache | Snapshot 服务认知；Cache 服务交易运行时 |
| 笼统 success | 必须写明生命周期段 |
| 外部适配器「成交」vs OMS Fill | 成交真相以 OMS 为准（映射细节见后续 ADR-0005） |

## 7. 差距附录（E0.7 预登记）

| 项目 | 文档目标义 | 现状观察 | 建议阶段 |
|---|---|---|---|
| TradeIntent | 决策—执行边界合同 | 已存在 `src/sigforge/contracts/intent.py` | 巩固（Phase 1） |
| Portfolio Engine | 一等公民组合约束 | 审计指出偏单标的 Intent | Phase 1 |
| TradingState | NORMAL/REDUCING/HALTED | 目标语义，需核对代码是否一等 | Phase 1 |
| Cache ≠ Snapshot | 分层 | 需核对命名与消费者是否混淆 | Phase 1 |
| OMS 生命周期分段 | 六段不可用 success 混称 | 需对照执行路径措辞 | Phase 1 |
| 旧路线图 FT=肌肉 | 与路径 A / ADR-0001 张力 | `docs/superpowers/specs/2026-07-05-evolution-roadmap-design.md` | 以 ADR-0001 为准 |

## 附录：待补（仅次要别称）

（落地时若 Blueprint 仍有偶发别称未入主表，列于此；**不得**将本节用于核心合同词。）
```

- [ ] **Step 2: 对照 spec「全量完成定义」勾选**

- [ ] 合同脊柱 10 词齐全  
- [ ] 生命周期 6 段齐全  
- [ ] Policy 5 词齐全  
- [ ] 十一引擎 11 行齐全  
- [ ] 基础设施 5 词齐全  
- [ ] 禁止同义词 ≥ 6 组  
- [ ] 无核心词标「待补」

- [ ] **Step 3: 唯一义抽检**

在文件内搜索 `TradeIntent`、`Risk`、`Portfolio`、`success`：确认无第二定义与笼统 success 鼓励用法。

- [ ] **Step 4: Commit**

```powershell
git add docs/architecture/ubiquitous-language.md
git commit -m @"
docs(architecture): add ubiquitous language pack for Phase 0

"@
```

---

### Task 4: ADR-0001 产品身份

**Files:**
- Create: `docs/adr/0001-product-identity.md`
- Modify: `docs/adr/README.md`（确认索引 Status=Accepted）
- Test: 与 Constitution / 旧路线图张力处理检查

**Interfaces:**
- Consumes: Gap 路径 A；Blueprint §1–2；旧 `2026-07-05-evolution-roadmap-design.md`
- Produces: 身份裁决；压过「FT=肌肉」类表述

- [ ] **Step 1: 创建 `docs/adr/0001-product-identity.md`**

```markdown
# ADR-0001: 产品身份 — Alpha OS / Quant OS

- Status: Accepted
- Date: 2026-07-17
- Phase: 0

## Context

SigForge 同时邻近多类参照物（NautilusTrader、TradingAgents、Freqtrade 等），评审与文档中容易滑向「做成 XX Plus」。  
旧文档 `docs/superpowers/specs/2026-07-05-evolution-roadmap-design.md` 曾出现「Freqtrade = 肌肉 / SigForge = 大脑」式分工表述，与 Gap Analysis **路径 A**（坚持 AI Native Alpha OS，执行器仅为适配）存在张力，需要明确裁决。

## Decision

1. SigForge 的产品身份是 **AI Native Crypto Quant Operating System（Alpha OS）**，不是任何现有平台的 Plus 版。  
2. 坚持 Gap Analysis **路径 A**：以 SigForge 既有护城河（TradeIntent 门控、双脑、Policy Shell、进化闭环、CLI First）为主体演进。  
3. 外部执行系统（含 Freqtrade）定位为 **可替换执行适配器**，不是 alpha brain，也不是产品中枢。  
4. Benchmark（Nautilus / TradingAgents 等）只允许借鉴**原则**，禁止照搬产品形态。  
5. 身份检查是文档与功能评审的门禁项；Identity Drift Flags 目标为 0。

## Consequences

- 正面：后续 ADR、Constitution、功能提案有统一裁判；减少架构争吵成本  
- 负面：部分「快速做成机器人 Plus」的捷径被显式拒绝，短期功能叙事需改写  
- 旧文档冲突：以本 ADR 为准；冲突点登记在 Language Pack 差距附录，不在 Phase 0 改代码

## Alternatives Rejected

| 选项 | 拒绝原因 |
|---|---|
| NautilusTrader Plus | 不以超低延迟撮合内核为产品中心 |
| TradingAgents Plus | 不以五档评级文本为终点 |
| Freqtrade Plus | FT 不可成为大脑或决策中枢 |
| 通用多 Agent / Swarm 平台 | 交易域约束优先，拒绝无边界 Swarm |
| 放弃路径 A 转向纯执行引擎 | 丢掉 SigForge 护城河 |

## Phase Applicability

Phase 0 起全阶段有效；每年 Identity Review；Phase 4 仍须对照本 ADR。

## Review Trigger

- 引入新执行后端或「托管策略市场」类能力  
- 多租户 / 团队化可能改变产品叙事时  
- 任何提案出现「先做成 XX Plus 再回来」  
- 年度 Identity Review
```

- [ ] **Step 2: 更新 README 索引**

确认 `docs/adr/README.md` 中 0001 状态为 `Accepted`（若仍写「落地后」则改为 `Accepted`）。

- [ ] **Step 3: 交叉验收**

- [ ] Constitution「不是什么」与本 ADR Alternatives Rejected 同向  
- [ ] 明确否定 FT 作为大脑  
- [ ] Status=Accepted

- [ ] **Step 4: Commit**

```powershell
git add docs/adr/0001-product-identity.md docs/adr/README.md
git commit -m @"
docs(adr): accept ADR-0001 product identity (Alpha OS path A)

"@
```

---

### Task 5: ADR-0002 AI 无执行权

**Files:**
- Create: `docs/adr/0002-ai-no-execution.md`
- Modify: `docs/adr/README.md`（0002 → Accepted）
- Test: 与 Constitution 硬边界 #1 交叉检查；确认无 `src/` 变更

**Interfaces:**
- Consumes: Blueprint AI Engine 边界；Constitution 硬边界；Roadmap ADR-0002 问题清单
- Produces: AI 权限裁决；后续 Tool/MCP 审查依据

- [ ] **Step 1: 创建 `docs/adr/0002-ai-no-execution.md`**

```markdown
# ADR-0002: AI 权限宪法 — 无直接执行权

- Status: Accepted
- Date: 2026-07-17
- Phase: 0

## Context

SigForge 以 AI Native 为卖点，Agent、Tool、MCP、Workflow 节点会持续增强。若缺少硬权限宪法，会出现：LLM 直连 Broker、Tool 下单、或「紧急情况绕过风控」等机构级不可接受路径。

## Decision

1. AI（含 Research/Agent/LLM Tool）**没有**直接执行权。  
2. AI **可以**产出：ResearchReport / AgentEvidence、Signal 输入特征、辩论与合议材料、经 Supervisor 校验的 **TradeIntent**。  
3. AI **不可以**：调用 Broker/Exchange API、发布 `OrderCommand`、修改 OMS 真相、绕过 Policy（Soft Gate / Hard Risk / Approval）。  
4. Agent Tool 默认**无交易类权限**；若未来扩展，必须另开 ADR（如 ADR-0305）并保持本决策不被削弱。  
5. 违规路径视为**架构缺陷**，不是可配置「功能开关」。

## Consequences

- 正面：Intent Integrity 与 Policy Bypass Count=0 有裁决依据；边界图不得出现 AI→Broker 合法边  
- 负面：某些「全自动一键成交」演示不可作为默认架构；HITL/Policy 成本保留  
- 检测：新增 Tool、MCP、Workflow 触达执行面时，必须做权限审查（对照本 ADR）

## Alternatives Rejected

| 选项 | 拒绝原因 |
|---|---|
| LLM / Agent 直接下单 | 破坏机构级门禁与审计 |
| Agent 持有交易所密钥 | 执行权泄漏到认知面 |
| 「紧急时 AI 可绕过 Hard Risk」 | 紧急通道会变成默认旁路 |
| 用聊天/评级结果当作已授权订单 | 降级 TradeIntent 合同 |

## Phase Applicability

Phase 0 起全阶段有效；Phase 3 Tool 权限模型细化时不得与本 ADR 矛盾。

## Review Trigger

- 新增 Agent Tool / MCP 工具可能下单或改仓  
- Workflow 节点拟写 live OrderCommand  
- 提议「自动驾驶」或关闭 Hard Risk  
- 执行适配器回调试图改写 Intent 并成交
```

- [ ] **Step 2: README 索引 0002 → Accepted**

- [ ] **Step 3: 全闭环验收**

Run:

```powershell
git status --short
git diff --name-only -- src
```

Expected: 仅 `docs/**` 变更；`src` 无 diff。

人工清单：

- [ ] 5 个计划文件均存在  
- [ ] 0001/0002 Status=Accepted  
- [ ] 权威顺序三处一致（README、Constitution、Language Pack）  
- [ ] Constitution 硬边界 #1 与 ADR-0002 同向  

- [ ] **Step 4: Commit**

```powershell
git add docs/adr/0002-ai-no-execution.md docs/adr/README.md
git commit -m @"
docs(adr): accept ADR-0002 AI has no direct execution rights

"@
```

- [ ] **Step 5: 更新 design spec 状态（可选）**

将 `docs/superpowers/specs/2026-07-17-phase0-minimal-governance-design.md` 头部状态改为 `已批准并实施中` 或 `已落地`（若本计划已执行完毕则用「已落地」）。

---

## Self-Review (plan vs spec)

| Spec 要求 | 对应 Task |
|---|---|
| `docs/adr/README.md` | Task 1 |
| `constitution.md` | Task 2 |
| `ubiquitous-language.md` + 全量完成定义 | Task 3 |
| ADR-0001（含旧路线图张力） | Task 4 |
| ADR-0002 | Task 5 |
| 无 `src/` 变更 | Task 1/5 检查步骤 |
| 权威顺序一致 | Task 2 Step 2、Task 5 Step 3 |

Placeholder scan: 无 TBD；Language Pack「待补」附录仅允许次要别称。  
Type/name consistency: TradeIntent / OrderCommand / Policy / OMS 用语跨 Task 一致。

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-17-phase0-minimal-governance.md`.

**Two execution options:**

**1. Subagent-Driven (recommended)** — 每个 Task 派一个新 subagent，Task 间审查，迭代快  

**2. Inline Execution** — 本会话用 executing-plans 按 Task 推进，设检查点  

**Which approach?**
