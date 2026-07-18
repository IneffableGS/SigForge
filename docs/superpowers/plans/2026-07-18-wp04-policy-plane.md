# WP-0.4 Policy Plane Charter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地 Policy Plane Charter、ADR-0007、ADR-0005，并更新 README / Language Pack / Constitution 指针。

**Architecture:** Charter 承载决策权矩阵；ADR-0007/0005 作裁决；对照现有 Soft Gate 模块名登记差距；不改 `src/`。

**Tech Stack:** Markdown；参考 Constitution、Language Pack、spine/lifecycle、Blueprint Policy Shell。

**Spec:** `docs/superpowers/specs/2026-07-18-wp04-policy-plane-design.md`

## Global Constraints

- 仅新增/修改本计划列出的 markdown；禁止修改 `src/`
- 简体中文为主，术语保留英文
- 权威：Accepted ADR > Charter / spine / lifecycle > Language Pack > Blueprint > 旧 docs
- Soft Gate 默认非最终放行；Hard Risk 可一票否决；HITL 权威在 Approval
- Adapter 入队 ≠ Filled；Fill 真相在 OMS
- ADR 六节齐全；0005/0007 最终 Accepted

---

## File Structure

| 文件 | 职责 |
|---|---|
| `docs/architecture/policy-plane-charter.md` | 三层决策权宪章 |
| `docs/adr/0007-policy-plane-layers.md` | Policy 分层裁决 |
| `docs/adr/0005-execution-adapter-boundary.md` | 适配器边界裁决 |
| `docs/adr/README.md` | 索引更新 |
| `docs/architecture/ubiquitous-language.md` | §3 指针 |
| `docs/architecture/constitution.md` | 短指针 |

---

### Task 1: Policy Plane Charter

**Files:**
- Create: `docs/architecture/policy-plane-charter.md`

- [ ] **Step 1: 创建 Charter**

```markdown
# Policy Plane Charter

> **类型:** 治理面宪章  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > Charter / spine / lifecycle > Language Pack > Blueprint > 旧 docs  
> **相关 ADR:** ADR-0007（分层）、ADR-0005（适配器）

## 1. 定义

**Policy Plane** = Soft Gate + Hard Risk + Approval 的总称。  
位于 `TradeIntent` 之后、进入 OMS/Execution 之前；对齐生命周期段 **Authorized**。

## 2. 决策权矩阵

| 层 | 最终放行开仓 | 一票拒绝 | 降权/延迟 | 典型实例（现状） |
|---|---|---|---|---|
| Soft Gate | 否（默认） | 否* | 是 | DataGate、AlphaGate、OpsGate |
| Hard Risk | 否（必须通过本层） | **是** | 可选约束 | RiskEngine.pre_check、circuit breaker |
| Approval / HITL | **是**（当要求 HITL） | **是** | — | PendingApproval |

\* Soft 若配置为阻断开仓，视为**提升为硬门禁行为**的特例，须显式配置并登记；默认不具与 Hard Risk 同等宪法地位。

## 3. 与生命周期

| 状态 | 含义 |
|---|---|
| Soft 失败（默认） | ≠ Authorized 失败；可降权/提示 |
| Hard Risk 拒绝 | 不得 Authorized |
| Approval pending | ≠ Authorized |
| Hard 通过且（若需）Approval confirmed | 可称 Authorized |

## 4. 软门禁实例（清单级）

| 名称 | 角色 | 默认权威 |
|---|---|---|
| DataGate | 数据质量软门禁 | 降权/提示；按配置可提升阻断开仓 |
| AlphaGate | live alpha 样本/门禁 | 软门禁输入 |
| OpsGate | 运营 Go/No-Go | 软门禁；可配置影响开仓 |

细节实现不属于本宪章；新增 Gate 必须声明所属层。

## 5. 禁止

- Soft Gate / CLI `y/N` / Agent 聊天冒充 Approval 权威  
- 调权、Workflow、Tool 绕过 Hard Risk  
- Execution Adapter 内做 Policy 放行或 alpha 决策（见 ADR-0005）  

## 6. 差距附录

| 项目 | 阶段 |
|---|---|
| 多拦截点未收敛为唯一预交易入口 | Phase 1 / ADR-0106 |
| Soft→Hard 提升规则按 mode 核对 | Phase 1 |
| TradingState ↔ Hard Risk | ADR-0104 |
| OrderCommand 未物化 | 见 trade-intent-spine §7 |
```

- [ ] **Step 2: 验收** — 矩阵可回答放行/拒绝/降权三问

- [ ] **Step 3: Commit**

```powershell
git add docs/architecture/policy-plane-charter.md
git commit -m "docs(architecture): add Policy Plane charter"
```

---

### Task 2: ADR-0007

**Files:**
- Create: `docs/adr/0007-policy-plane-layers.md`
- Modify: `docs/adr/README.md`（0007 → Accepted）

- [ ] **Step 1: 创建 ADR-0007**

```markdown
# ADR-0007: Policy Plane 分层 — 软门禁 / 硬风控 / Approval

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

Soft Gate、Hard Risk、Approval 易被混用；CLI 交互或 Agent 对话可能被误认为 HITL 权威；紧急绕过 Hard Risk 的诱惑会制造 Policy bypass。

## Decision

1. Policy 分三层，决策权以 `docs/architecture/policy-plane-charter.md` 矩阵为准。  
2. Soft Gate 默认仅降权/提示/延迟，**不**单独构成最终放行；配置阻断开仓须显式视为提升特例。  
3. Hard Risk 可一票否决交易；未通过不得 Authorized。  
4. HITL 权威在 Approval，不在聊天或临时 `y/N` 交互前台。  
5. 任何自动调权、Workflow、Tool 不得绕过 Hard Risk。  

## Consequences

- 正面：门禁评审有层级语言；Policy Bypass Count 可审计  
- 负面：部分「软拒绝即硬拒绝」的口语需改写  
- Phase 0 不收敛代码拦截点，只登记差距  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Soft 默认等于硬拒绝 | 混淆降级与否决 |
| 交互 y/N 取代 Approval | 权威错位 |
| 紧急时 AI/Tool 绕过 Hard Risk | 旁路永久化 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 新增 Gate 或改变 Soft→Hard 提升规则  
- 修改 Approval 流程  
- 提议绕过 Hard Risk 的「紧急通道」  
```

- [ ] **Step 2: README 0007 → Accepted**

- [ ] **Step 3: Commit**

```powershell
git add docs/adr/0007-policy-plane-layers.md docs/adr/README.md
git commit -m "docs(adr): accept ADR-0007 Policy Plane layers"
```

---

### Task 3: ADR-0005

**Files:**
- Create: `docs/adr/0005-execution-adapter-boundary.md`
- Modify: `docs/adr/README.md`（0005 → Accepted）

- [ ] **Step 1: 创建 ADR-0005**

```markdown
# ADR-0005: 外部执行适配器定位（含 Freqtrade 等）

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

Freqtrade 等外部执行系统易被叙述为产品中枢；适配器「下单/入队成功」易与 Authorized、Filled 或 Intent 成功混用，污染生命周期语义（ADR-0004）与身份（ADR-0001）。

## Decision

1. 外部执行系统（含 Freqtrade）仅为 **可替换 Execution Adapter**，不是 alpha brain，也不是决策中枢。  
2. Adapter 只接受 **已授权** 后的执行命令（目标态为 OrderCommand；现状 Pipeline 多为 TradeIntent 直达，差距见 spine §7）。  
3. Adapter「接收/入队成功」最多映射生命周期 **Enqueued**，不得称为 Filled，也不得称为 Intent 成功。  
4. **Fill / Position 真相以 OMS 为准**；外部回报必须映射入 OMS 后才可称 Filled。  
5. Dual-Engine / Fallback 必须更保守，默认偏向减仓/平仓能力，而非扩大开仓。  

## Consequences

- 正面：与 ADR-0001/0004 对齐；对账与运维叙述可分段  
- 负面：不能再用「FT success」一笔带过全链路  
- Phase 0 不修改 bridge / fill-ingest 代码  

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| Freqtrade Plus / FT 当大脑 | 身份漂移 |
| Adapter 内做 alpha 决策 | 执行器变大脑 |
| FT/适配器 success = Filled 或 Intent 成功 | 语义污染 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 引入新执行后端  
- 修改 bridge / fill-ingest / 对账  
- 定义「入队成功」或外部成功指标  
```

- [ ] **Step 2: README 0005 → Accepted**

- [ ] **Step 3: Commit**

```powershell
git add docs/adr/0005-execution-adapter-boundary.md docs/adr/README.md
git commit -m "docs(adr): accept ADR-0005 execution adapter boundary"
```

---

### Task 4: 指针升级 + 闭环验收

**Files:**
- Modify: `docs/architecture/ubiquitous-language.md`
- Modify: `docs/architecture/constitution.md`
- Optional: design spec status → 已落地

- [ ] **Step 1: Language Pack §3**

在 §3 表后增加：

```markdown
> 决策权矩阵与层级权威：`docs/architecture/policy-plane-charter.md`（ADR-0007）。  
> 外部执行适配器边界：ADR-0005。
```

- [ ] **Step 2: Constitution 短指针**

在 §3 合同脊柱后或附录 B 前增加 2–3 句：Policy 三层见 Charter/ADR-0007；外部执行器见 ADR-0005；保持一页纸篇幅。

- [ ] **Step 3: 闭环验收**

```powershell
git diff --name-only -- src
```

清单：Charter、0005、0007 存在；README Accepted；矩阵三问可答；无 src。

- [ ] **Step 4: Commit**

```powershell
git add docs/architecture/ubiquitous-language.md docs/architecture/constitution.md docs/superpowers/specs/2026-07-18-wp04-policy-plane-design.md
git commit -m "docs(architecture): link Policy charter and adapter ADR pointers"
```

---

## Self-Review

| Spec | Task |
|---|---|
| Charter + 矩阵 | 1 |
| ADR-0007 | 2 |
| ADR-0005 | 3 |
| 指针 + 验收 | 4 |
| 无 src/ | 各 Task |

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-18-wp04-policy-plane.md`.

**Two execution options:**

**1. Subagent-Driven (recommended)**  
**2. Inline Execution**  

**Which approach?**
