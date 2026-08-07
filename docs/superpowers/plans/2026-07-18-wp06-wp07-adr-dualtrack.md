# WP-0.6 Remaining ADR + WP-0.7 Dual-Track / Provenance Plan

> **Status: HISTORICAL / SUPERSEDED（2026-08-07 标注）**
> 本计划描述 2026-07-18 的 ADR / Dual-Track 收尾工作，已完成使命。
> 当前架构事实以 `docs/architecture/`、`docs/audit/2026-08-06-recon-audit-3commas-feishu-runtime.md`
> 与 `docs/superpowers/specs/2026-08-06-sigforge-post-audit-gap-closure-design.md` 为准。
> 保留本文件仅为历史记录；内容未被改写。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Accept ADR-0008–0012；发布 Dual-Track 与 Data Provenance 政策；更新指针。

**Architecture:** 政策文件承载细则；ADR 裁决；不改 `src/`。

**Spec:** `docs/superpowers/specs/2026-07-18-wp06-wp07-adr-dualtrack-design.md`

## Global Constraints

- 仅 markdown；禁止 `src/` 变更  
- ADR 六节齐全；0008–0012 最终 Accepted  
- 中文为主，术语英文  
- Analyze 主路径；Workflow 旁路；未 parity 禁 live OrderCommand  

---

### Task 1: Dual-Track Policy

**Files:** Create `docs/architecture/dual-track-policy.md`

- [ ] **Step 1: 创建文件**

```markdown
# Dual-Track Policy（Analyze vs Workflow）

> **日期:** 2026-07-18  
> **相关 ADR:** ADR-0009  
> **裁决:** Accepted ADR > 本政策 > Language Pack > Blueprint

## 1. 定义

| 轨道 | 角色 | 现状锚点 |
|---|---|---|
| **Analyze 主路径** | 生产主路径 | `AnalyzeService` / CLI analyze·trade 等用例 |
| **Workflow 旁路** | 实验 / 镜像编排 | `workflow/` YAML DAG |

## 2. 规则

1. **生产结论与可交易意图以 Analyze 主路径为准。**  
2. Workflow 用于实验、对照与工程探索，**不得**在未达 parity 前替代主路径成为唯一生产入口。  
3. **未达 parity 前，Workflow 不得写 live `OrderCommand` / 触发 live 开仓执行。**  
4. 发布或扩大 Workflow 能力前，须有与 Analyze 的对照（compare）检查项。  
5. 旁路产出若进入交易，仍必须经 TradeIntent → Policy（不得 Adapter 直达）。  

## 3. Parity（概念）

Parity = 同输入下主路径与旁路在 Intent/Risk/关键副作用上的可接受一致性。阈值与场景集见后续 Phase 2；本政策冻结**纪律**而非数值。

## 4. 禁止

- 宣称「Workflow 已是生产主路径」而未完成 Exit/parity 门禁  
- 用 Workflow 绕过 Hard Risk / Approval  
- 未标记降级数据的旁路结果当作完整生产结论（见 Data Provenance）  

## 5. 差距

- compare 流程产品化程度不一 → Phase 2  
- live 禁止点需对照代码路径登记（Phase 0 只原则）  
```

- [ ] **Step 2: Commit** `docs(architecture): add Analyze vs Workflow dual-track policy`

---

### Task 2: Data Provenance Rules

**Files:** Create `docs/architecture/data-provenance-rules.md`

- [ ] **Step 1: 创建文件**

```markdown
# Data Provenance Rules

> **日期:** 2026-07-18  
> **相关:** ADR-0006、DataGate、Language Pack  
> **裁决:** Accepted ADR > 本规则 > Blueprint

## 1. 目的

保证数据降级与缺失可观测，禁止静默污染研究/信号/可交易结论。

## 2. 规则

1. **降级必须标记**：质量不足、源失败、占位/合成数据须在 Snapshot/metadata 或等价通道可见（如 data_gate）。  
2. **禁止静默**：不得在无标记情况下把降级数据当作完整主网真相输出高置信研究或可交易 Intent。  
3. **分析 vs 执行**：分析数据语义遵循 ADR-0006（默认主网）；执行环境数据不得冒充分析结论。  
4. **引用义务（认知侧）**：Agent/研究引用数据时应能追溯源或质量状态；缺失时降权或拒绝高置信。  
5. **回测/重放**：使用的数据切片与降级状态应可记录，禁止不可审计的未来函数（原则级）。  

## 3. 与 Soft Gate

DataGate 等属于 Soft Gate 实例；阻断开仓提升规则见 Policy Charter。血统规则不取代 Hard Risk。

## 4. 差距

- 全路径 metadata 一致性 → Phase 1  
- AI Evidence Contract 强化 → Phase 3 / ADR-0301  
```

- [ ] **Step 2: Commit** `docs(architecture): add data provenance rules`

---

### Task 3: ADR-0008 & ADR-0009

**Files:** Create both ADRs；README 更新 0008、0009

- [ ] **Step 1: ADR-0008**

```markdown
# ADR-0008: 中心化 Orchestrator，拒绝默认 Swarm

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

多 Agent 系统易滑向无边界 A2A Swarm，削弱交易域约束与审计。

## Decision

1. 默认架构为 **中心化 Orchestrator**（用例/决策编排），不是分布式 Agent Swarm。  
2. 拒绝默认 A2A 自由协作网作为产品形态。  
3. 扩展 Agent 的合法方式：受控角色/插件注册，输出仍经 Signal/合议 → TradeIntent → Policy。  
4. 与 ADR-0001/0002 同向：AI 无执行权；不为 Swarm 便利绕过 Policy。  

## Consequences

- 正面：编排可审计；扩展点清晰  
- 负面：拒绝「先上 Swarm 再说」的捷径  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 默认 Agent Swarm / A2A | 无边界、难审计 |
| Agent 自由互调并下单 | 违反 ADR-0002 |

## Phase Applicability

Phase 0+；Phase 3/4 Agent 插件化不得削弱本决策。

## Review Trigger

- 引入多 Agent 总线或 A2A  
- Agent 间直接触发执行  
```

- [ ] **Step 2: ADR-0009**

```markdown
# ADR-0009: Analyze 主路径 vs Workflow 旁路

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

YAML Workflow 与 Analyze 主路径并存，存在旁路漂移与 live 误用风险。

## Decision

1. **Analyze 是生产主路径**；Workflow 是实验旁路。  
2. 双轨纪律以 `docs/architecture/dual-track-policy.md` 为准。  
3. **未达 parity 前，Workflow 不得写 live OrderCommand / live 开仓。**  
4. 扩大 Workflow 生产权重前须有对照（compare）检查。  
5. 任何轨道进入交易仍经 TradeIntent → Policy。  

## Consequences

- 正面：主旁关系可执行；支撑 E0.5  
- 负面：不能把实验 DAG 直接当生产脑  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Workflow 默认唯一生产路径 | 未 parity |
| 旁路直连 Broker | 绕过 Policy |

## Phase Applicability

Phase 0+；Phase 2 强化 parity 抽检。

## Review Trigger

- Workflow 申请写 live  
- 取消 Analyze 主路径地位  
```

- [ ] **Step 3: README 0008、0009 → Accepted；Commit**  
  `docs(adr): accept ADR-0008 orchestrator and ADR-0009 dual-track`

---

### Task 4: ADR-0010, 0011, 0012

- [ ] **Step 1: ADR-0010**

```markdown
# ADR-0010: 统一语言 — Risk / Portfolio / Signal / Strategy

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

同名多义导致评审与实现漂移。

## Decision

1. Risk / Portfolio / Signal / Strategy（及 Intent/Order/Fill 等）**唯一义**以 `docs/architecture/ubiquitous-language.md` 为准。  
2. Language Pack 禁止混用表具有约束力。  
3. 新文档与代码命名冲突时：登记差距，Accepted ADR / Language Pack 优先于口语。  
4. Strategy 是否一等公民的过渡决议见未来 ADR-0105；在此之前禁止把策略脚本等同 TradeIntent。  

## Consequences

- 正面：E0.2 可引用本 ADR  
- 负面：旧文档别称需逐步清理  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 允许多文档各自定义 | 歧义回归 |
| Strategy ≡ Intent | 降级合同 |

## Phase Applicability

Phase 0+。

## Review Trigger

- 大幅修订 Language Pack  
- Strategy 一等公民决议（ADR-0105）  
```

- [ ] **Step 2: ADR-0011**

```markdown
# ADR-0011: Benchmark 使用政策

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

Nautilus / TradingAgents 等易被整形态照搬，导致身份漂移。

## Decision

1. Benchmark **只允许借鉴原则**（严谨生命周期、角色分工、可恢复编排等）。  
2. **禁止照搬产品形态** 做成 XX Plus（与 ADR-0001 同向）。  
3. 允许清单（原则级）：执行语义分段、预交易风控分层、Agent 角色边界、证据/状态交接。  
4. 禁止清单（形态级）：超低延迟撮合内核为中心；五档评级为终点；FT/外部引擎当 alpha brain；默认 Swarm。  
5. 季度可复审原则清单，但不得无 ADR 放宽禁止形态。  

## Consequences

- 正面：Identity Drift Flags 可裁决  
- 负面：拒绝快捷「抄库改造」  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 整库对齐某 Benchmark | 身份漂移 |
| 无清单随意借鉴 | 不可治理 |

## Phase Applicability

Phase 0+；年度 Identity Review 对照。

## Review Trigger

- 引入新 Benchmark 依赖或大段结构抄袭提案  
```

- [ ] **Step 3: ADR-0012**

```markdown
# ADR-0012: ADR 与阶段门禁流程

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

无流程则 ADR 停留 Draft，阶段可被口头宣称进入。

## Decision

1. 仅 **Accepted** ADR 具备冲突裁决力。  
2. 架构负责人（仓库维护者）审阅后更新 Status；聊天确认可作信号，**以文件 Status 为准**。  
3. **强制新建 ADR** 的情形：改变产品身份、硬边界、Intent/生命周期语义、Policy 权威、执行适配器定位、主旁路径、Benchmark 政策、阶段门禁本身。  
4. **阶段门禁**：未满足该 Phase Exit Criteria 并完成 Exit 记录前，不得宣称进入下一 Phase。  
5. 违规（绕过 ADR / 伪称 Exit）：升级为架构缺陷，须补 ADR 或回退宣称。  

## Consequences

- 正面：E0.6/E0.8 可操作  
- 负面：增加文档门禁成本（可接受）  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Draft 即可约束实现 | 无裁决力 |
| 口头宣布进入 Phase N | 不可审计 |

## Phase Applicability

Phase 0+ 全阶段。

## Review Trigger

- 变更 ADR 流程本身  
- Phase Exit 争议  
```

- [ ] **Step 4: README 0010–0012 Accepted；Commit**  
  `docs(adr): accept ADR-0010 0011 0012 language benchmark and gates`

---

### Task 5: 指针 + Bootstrap 验收

- [ ] **Step 1:** Language Pack 增加 Dual-Track / Provenance 指针；Constitution 双轨一句（若尚未有）。  
- [ ] **Step 2:** 确认 README **0001–0012 全部 Accepted**。  
- [ ] **Step 3:** `git diff --name-only -- src` 为空。  
- [ ] **Step 4:** design spec → 已落地；Commit  
  `docs(architecture): link dual-track and provenance policies; complete ADR bootstrap index`

---

## Execution Handoff

Plan: `docs/superpowers/plans/2026-07-18-wp06-wp07-adr-dualtrack.md`

**1. Subagent-Driven (recommended)**  
**2. Inline Execution**  

**Which approach?**
