# WP-0.3 Intent Spine & Lifecycle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地 WP-0.3：TradeIntent 合同脊柱规范、执行生命周期词典（含反例）、ADR-0003/0004 Accepted，并升级 Language Pack 指针。

**Architecture:** 规范文件承载细节；ADR 作裁决；对照 `intent.py` 登记差距；不改 `src/`。

**Tech Stack:** Markdown 治理文档；参考 Constitution、Language Pack、`contracts/intent.py`、`contracts/execution.py`。

**Spec:** `docs/superpowers/specs/2026-07-18-wp03-intent-lifecycle-design.md`

## Global Constraints

- 仅新增/修改本计划列出的 markdown；**禁止**修改 `src/`
- 简体中文为主，术语保留英文
- 权威顺序：Accepted ADR > spine/lifecycle 规范 > Language Pack > Blueprint > 旧 docs
- 字段表必须对照 `intent.py`；不得把未实现能力写成已落地
- 生命周期每段 ≥2 条反例；禁止 TBD
- ADR 必含六节；0003/0004 最终 Status=Accepted

---

## File Structure

| 文件 | 职责 |
|---|---|
| `docs/architecture/trade-intent-spine.md` | Intent 脊柱规范 |
| `docs/architecture/execution-lifecycle.md` | 六段词典 + 反例 |
| `docs/adr/0003-trade-intent-boundary.md` | Intent 边界裁决 |
| `docs/adr/0004-execution-lifecycle-semantics.md` | 生命周期裁决 |
| `docs/adr/README.md` | 索引 0003/0004 → Accepted |
| `docs/architecture/ubiquitous-language.md` | §1/§2 指针升级 |

---

### Task 1: TradeIntent Spine

**Files:**
- Create: `docs/architecture/trade-intent-spine.md`
- Test: 人工清单（Step 3）

**Interfaces:**
- Consumes: `src/sigforge/contracts/intent.py`；Constitution §3；spec §3
- Produces: ADR-0003 引用的规范正文

- [ ] **Step 1: 创建 `docs/architecture/trade-intent-spine.md`**

写入：

```markdown
# TradeIntent Contract Spine

> **类型:** 合同脊柱规范  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > 本规范 > Language Pack > Blueprint  
> **相关 ADR:** ADR-0003  
> **代码对照:** `src/sigforge/contracts/intent.py`

## 1. 定义

**TradeIntent** 是决策—执行边界合同：认知侧最高可提交产物。

它**不是**：Order、OrderCommand、Fill、Position、Outcome，也不是评级文本或 Signal 散文。

## 2. 唯一合法入口

所有可交易路径必须经过：

`TradeIntent → Policy → OrderCommand → OMS / Execution`

禁止用以下对象冒充 Intent 或绕过本链：评级/聊天结论、SignalBundle 原文、ResearchReport、CLI 直连 Broker。

## 3. 创建权（目标语义）

| 角色 | 可否提出 TradeIntent |
|---|---|
| Supervisor / Intent Builder（经校验决策映射） | 是 |
| Research / Signal / 普通 Agent Tool | 否 |
| Execution / Broker Adapter | 否 |
| CLI | 仅触发用例，不得绕过 Policy |

**现状主映射点：** `ExecutionSupervisorAgent.to_trade_intent`（`layer4_decision/agents/supervisor.py`）。

## 4. 失效权（目标语义）

1. `valid_until` 过期 → 不得再授权或执行  
2. Approval 为 `rejected` / `expired` → 不得进入 OrderCommand  
3. 显式撤回（目标态）→ Intent 失效；若无统一 API 见差距附录  
4. 已进入 **Filled** 的成交真相以 OMS 为准，撤回**不**抹掉 Fill/Position  

**现状：** risk / approval / store 路径已检查 `valid_until` 过期。

## 5. 字段主权表（对照 intent.py）

| 字段 | 含义 | 谁写入 | 谁只读 | 备注 |
|---|---|---|---|---|
| intent_id | 意图唯一 ID | Supervisor/Builder | 全链路 | 现状 uuid |
| symbol | 标的 | Supervisor/Builder | Policy/OMS | |
| intent_type | 意图类型枚举 | Supervisor/Builder | Policy/OMS | 见 IntentType |
| confidence | 置信度 0–1 | Supervisor/Builder | Policy/审计 | |
| entry | 入场规格 | Supervisor/Builder | Policy/OMS | 可为 None |
| exit | 出场规格 | Supervisor/Builder | Policy/OMS | 必填 |
| valid_until | 失效时刻 | Supervisor/Builder | Policy/Approval | 过期即失效 |
| agent_votes | 席位投票摘要 | Supervisor/Builder | 审计 | |
| dissent | 异议列表 | Supervisor/Builder | 审计 | |
| thesis_summary | 论点摘要 | Supervisor/Builder | 审计 | |
| leverage | 杠杆 | Supervisor/Builder | Policy/OMS | 默认 1 |
| margin_mode | isolated/cross | Supervisor/Builder | Policy/OMS | |

## 6. 与 Order / Approval 的关系

| 对象 | 关系 |
|---|---|
| OrderCommand | 仅 Policy 授权后产生；≠ Intent |
| PendingApproval | 可携带 Intent 等待 HITL；pending ≠ Authorized 完成 |
| OrderResult | 执行结果对象；其 `success` **不得**叙述为 Intent 成功或 Filled |

## 7. 差距附录（E0.7）

| 项目 | 说明 | 建议阶段 |
|---|---|---|
| OrderResult.success | 命名易污染生命周期语义 | Phase 1 |
| Intent 统一撤回 API | 目标态；需确认是否缺失 | Phase 1 |
| Workflow publish_intent | 与 Analyze 主路径关系 | ADR-0009 / Phase 2 |
```

- [ ] **Step 2: 对照 intent.py 核对字段表 12 列齐全**

- [ ] **Step 3: 验收** — 读者能回答：谁可创建？如何失效？Intent≠Order？

- [ ] **Step 4: Commit**

```powershell
git add docs/architecture/trade-intent-spine.md
git commit -m "docs(architecture): add TradeIntent contract spine"
```

---

### Task 2: Execution Lifecycle Glossary

**Files:**
- Create: `docs/architecture/execution-lifecycle.md`

**Interfaces:**
- Consumes: Language Pack §2；spec §4；ADR-0004 将引用本文件
- Produces: E0.3 反例集

- [ ] **Step 1: 创建文件**

写入（每段 ≥2 反例，保持下列内容）：

```markdown
# Execution Lifecycle Glossary

> **类型:** 执行生命周期词典  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > 本规范 > Language Pack > Blueprint  
> **相关 ADR:** ADR-0004

## 1. 目的

硬化 Intent → 授权 → 入队 → 提交 → 成交 → Outcome 分段，禁止用笼统 success 覆盖任一段。

## 2. 六段定义

| 段 | 定义 | 进入条件（概念） | 所有者 |
|---|---|---|---|
| IntentProposed | Intent 已提出，尚未获 Policy 授权 | 有效 TradeIntent 产出 | AI / Supervisor |
| Authorized | Policy 已放行（硬风控 ± 审批） | Risk/Approval 通过 | Policy |
| Enqueued | 执行队列或适配器已接收 OrderCommand | 命令被接收 | OMS / Adapter 边界 |
| Submitted | 已向 venue/经纪提交（或纸面等价提交） | 提交 ack / 纸面提交记录 | Execution |
| Filled | 成交事实发生（可部分）并写入 OMS | Fill 事件入 OMS | OMS |
| Outcome | 结果进入进化/评估面 | 基于成交/持仓变化生成 Outcome | Evolution |

## 3. 反例集（什么不算）

### IntentProposed
1. 不算已下单（尚无 OrderCommand）  
2. 不算已成交（无 Fill）  

### Authorized
1. 不算 Enqueued（授权后仍可能未入队）  
2. 不算 Filled  

### Enqueued
1. 不算 Submitted（适配器收下 ≠ venue 已挂单）  
2. 不算 Filled  

### Submitted
1. 不算 Filled（挂单可完全未成交）  
2. 不算 Outcome  

### Filled
1. 不算 Outcome（成交后归因可能尚未生成）  
2. 不算「Intent 成功」的充分条件（Intent 只是上游合同）  

### Outcome
1. 不算再次下单的授权凭证  
2. 不算可替代 OMS Fill 真相的来源  

## 4. 禁止混用词

| 禁止说法 | 正确做法 |
|---|---|
| 「成功了 / success」 | 点名生命周期段 |
| 「FT 下单成功 = Filled」 | 映射到 OMS Fill 语义后再称 Filled |
| 「pending 审批 = Authorized」 | pending 仍属未完成授权 |
| 「Intent 已提出 = 已执行」 | 仅为 IntentProposed |

## 5. 差距附录

| 项目 | 说明 | 阶段 |
|---|---|---|
| OrderResult.success | 单布尔无法表达六段 | Phase 1 |
| 样例审计叙述 | 任意纸面/实盘样例按六段讲述（E1.3） | Phase 1 |
```

- [ ] **Step 2: 数反例** — 每段恰好或超过 2 条

- [ ] **Step 3: Commit**

```powershell
git add docs/architecture/execution-lifecycle.md
git commit -m "docs(architecture): add execution lifecycle glossary with counterexamples"
```

---

### Task 3: ADR-0003

**Files:**
- Create: `docs/adr/0003-trade-intent-boundary.md`
- Modify: `docs/adr/README.md`（0003 → Accepted）

- [ ] **Step 1: 创建 ADR-0003**

```markdown
# ADR-0003: TradeIntent 作为决策—执行边界合同

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

系统易把评级文本、Signal、Agent 聊天或执行适配器回报误当作「已经可以交易/已经交易」。需要冻结 TradeIntent 作为认知与执行之间的唯一边界合同，并明确创建/失效与字段主权。

## Decision

1. TradeIntent 是决策—执行边界合同，是 AI 认知侧最高可提交产物，**不是** Order。  
2. 创建权、失效权、字段主权以 `docs/architecture/trade-intent-spine.md` 为准。  
3. 可交易路径必须经 `TradeIntent → Policy → OrderCommand → OMS/Execution`。  
4. Execution/Adapter 不得自造 Intent 并成交以绕过 Policy。  

## Consequences

- 正面：审计与评审有统一边界；与 ADR-0002 同向强化  
- 负面：演示型「一键成交」叙事必须改写  
- Phase 0 与代码冲突只登记差距，不改 `src/`  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| LLM/Agent 直接下单 | 破坏边界与 ADR-0002 |
| 用 rating/decision 文本当订单 | 降级合同 |
| Adapter 自造 Intent 并成交 | 执行器变大脑 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 修改 TradeIntent schema  
- 新增 Intent 提出点（含 Tool/MCP/Workflow）  
- 执行适配器回调试图改写 Intent 语义  
```

- [ ] **Step 2: README 0003 → Accepted**

- [ ] **Step 3: Commit**

```powershell
git add docs/adr/0003-trade-intent-boundary.md docs/adr/README.md
git commit -m "docs(adr): accept ADR-0003 TradeIntent boundary contract"
```

---

### Task 4: ADR-0004

**Files:**
- Create: `docs/adr/0004-execution-lifecycle-semantics.md`
- Modify: `docs/adr/README.md`（0004 → Accepted）

- [ ] **Step 1: 创建 ADR-0004**

```markdown
# ADR-0004: 执行生命周期分段语义

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

若用单一 success 覆盖 Intent/授权/入队/提交/成交/归因，将污染审计、对账与 Research-to-Execution 对齐讨论。

## Decision

1. 强制使用六段：IntentProposed → Authorized → Enqueued → Submitted → Filled → Outcome。  
2. 分段定义、反例与禁止混用词以 `docs/architecture/execution-lifecycle.md` 为准。  
3. 成交真相以 OMS 的 Fill/Position 为准，不以讨论事件或适配器口语「成功」为准。  
4. 文档、日志、CLI 叙述必须点名生命周期段，禁止笼统 success。  

## Consequences

- 正面：语义可审计；为 Phase 1 OMS/E1.3 与 Phase 2 R2E 奠基  
- 负面：现有 `OrderResult.success` 等命名需在 Phase 1 治理（本阶段只登记）  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 单布尔 success 覆盖全链路 | 不可审计 |
| 用辩论/研究事件当 Fill | 真相错位 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 引入新执行后端或改 OrderResult 语义  
- 定义回测/纸面「成功」指标  
- 对账与 bridge 回报映射变更  
```

- [ ] **Step 2: README 0004 → Accepted**

- [ ] **Step 3: Commit**

```powershell
git add docs/adr/0004-execution-lifecycle-semantics.md docs/adr/README.md
git commit -m "docs(adr): accept ADR-0004 execution lifecycle semantics"
```

---

### Task 5: Language Pack 指针 + 闭环验收

**Files:**
- Modify: `docs/architecture/ubiquitous-language.md`
- Optional: update design spec status to 已落地

- [ ] **Step 1: 升级 Language Pack 指针**

在 §1 TradeIntent 行的备注或表下增加指向 `trade-intent-spine.md` 的一句。

将 §2 开头改为：

```markdown
## 2. 执行生命周期分段（指针）

完整定义与反例集见 `docs/architecture/execution-lifecycle.md`（WP-0.3 / ADR-0004）。此处保留分段名速查：
```

（保留原六段速查表。）

在 §1 合同脊柱表后或 TradeIntent 相关处增加：

```markdown
> 字段主权与创建/失效细则：`docs/architecture/trade-intent-spine.md`（ADR-0003）。
```

- [ ] **Step 2: 全闭环验收**

```powershell
git diff --name-only -- src
```

清单：

- [ ] spine / lifecycle / 0003 / 0004 存在  
- [ ] README 0003/0004 = Accepted  
- [ ] 每段 ≥2 反例  
- [ ] 权威顺序一致  
- [ ] 无 src 变更  

- [ ] **Step 3: Commit**

```powershell
git add docs/architecture/ubiquitous-language.md docs/superpowers/specs/2026-07-18-wp03-intent-lifecycle-design.md
git commit -m "docs(architecture): link Language Pack to Intent spine and lifecycle"
```

---

## Self-Review (plan vs spec)

| Spec 要求 | Task |
|---|---|
| trade-intent-spine.md | 1 |
| execution-lifecycle.md + 反例 | 2 |
| ADR-0003 + README | 3 |
| ADR-0004 + README | 4 |
| Language Pack 指针 | 5 |
| 无 src/ | 各 Task 验收 |

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-18-wp03-intent-lifecycle.md`.

**Two execution options:**

**1. Subagent-Driven (recommended)** — 每 Task 新 subagent + 审查  

**2. Inline Execution** — 本会话连续落地  

**Which approach?**
