# WP-0.3 TradeIntent 脊柱与执行生命周期设计

**日期:** 2026-07-18  
**状态:** 已批准  
**工作流:** Superpowers brainstorming → writing-plans（计划已写）→ 待执行  
**输入:** `SigForge_Evolution_Roadmap.md` WP-0.3 / ADR-0003 / ADR-0004；`docs/architecture/constitution.md`；`docs/architecture/ubiquitous-language.md`；`src/sigforge/contracts/intent.py`  
**用户确认:** 范围 B + 文档拆分 A + 字段策略 A（对照 intent.py）+ 落地结构方案 1

---

## 1. 背景与目标

Phase 0 最小治理闭环已落地（Constitution、Language Pack、ADR-0001/0002）。Language Pack 仅含生命周期**指针**，缺少：

- TradeIntent 字段主权与创建/失效规则的硬化说明  
- 六段生命周期的完整定义与反例集（E0.3）  
- ADR-0003 / ADR-0004 Accepted 裁决记录  

**本设计范围（完整 WP-0.3）：**

| 交付物 | 路径 |
|---|---|
| TradeIntent 合同脊柱规范 | `docs/architecture/trade-intent-spine.md` |
| 执行生命周期词典 | `docs/architecture/execution-lifecycle.md` |
| ADR-0003 | `docs/adr/0003-trade-intent-boundary.md` |
| ADR-0004 | `docs/adr/0004-execution-lifecycle-semantics.md` |
| ADR 索引更新 | `docs/adr/README.md`（0003/0004 → Accepted） |
| Language Pack 指针升级 | `docs/architecture/ubiquitous-language.md` §2 |

**非目标：**

- ADR-0005、Policy Charter、Engine Boundary Map、Dual-Track 全文、Phase 0 Exit  
- 任何 `src/` 修改（含重命名 `OrderResult.success`）

**成功标准：**

1. Intent 创建/失效权与「≠ Order」可被非作者复述  
2. 六段均有定义，且每段 ≥2 条反例；禁止笼统 success  
3. ADR-0003/0004 Status=Accepted；README 索引同步  
4. 与 `intent.py` 字段对照表完整；冲突入差距附录  
5. `git diff -- src` 为空  

---

## 2. 权威关系

Accepted ADR > spine / lifecycle 规范 > Language Pack > Blueprint > 旧 docs  

与 Constitution / ADR-0001/0002 同向；若冲突，改规范对齐 Accepted ADR。

---

## 3. `trade-intent-spine.md` 设计

### 3.1 章节结构

1. 定义与边界（Intent ≠ Order / Fill / Outcome）  
2. 唯一合法入口：`TradeIntent → Policy → OrderCommand → OMS/Execution`  
3. 创建权（目标语义 + 现状映射点）  
4. 失效权（过期 / 拒绝 / 撤回目标态 / 已成交不可抹真相）  
5. 字段主权表（对照 `intent.py`）  
6. 与 OrderCommand / OrderResult / PendingApproval 关系  
7. 差距附录（E0.7）  

### 3.2 创建权（目标）

| 角色 | 可否提出 TradeIntent |
|---|---|
| Supervisor / Intent Builder（经校验决策映射） | 是 |
| Research / Signal / 普通 Agent Tool | 否 |
| Execution / Broker Adapter | 否（不得自造 Intent 并成交） |
| CLI | 仅可触发用例；不得绕过 Policy 直达 Broker |

**现状映射：** `ExecutionSupervisorAgent.to_trade_intent` 为当前主映射点；其他旁路若存在只登记。

### 3.3 失效权（目标）

- `valid_until` 过期 → 不得再授权/执行（现状：risk/approval/store 已有过期检查，规范中引用）  
- Approval `rejected` / `expired` → 不得进入 OrderCommand  
- 显式撤回：目标态；若无统一 API → 差距附录  
- 已 Filled：撤回不抹掉 OMS 成交真相  

### 3.4 字段主权表（必须覆盖）

`intent_id`, `symbol`, `intent_type`, `confidence`, `entry`, `exit`, `valid_until`, `agent_votes`, `dissent`, `thesis_summary`, `leverage`, `margin_mode`  

每行：字段 | 含义 | 谁写入 | 谁只读 | 备注  

### 3.5 差距附录最低项

- `OrderResult.success` 命名污染（禁叙述为 Intent 成功或 Filled）  
- 统一 Intent 撤回 API 是否缺失  
- Workflow `publish_intent` 与主路径关系（指针 ADR-0009，不展开）  

---

## 4. `execution-lifecycle.md` 设计

### 4.1 六段定义

| 段 | 定义 | 所有者 |
|---|---|---|
| IntentProposed | Intent 已提出，尚未获 Policy 授权 | AI / Supervisor |
| Authorized | Policy（硬风控 ± 审批）已放行 | Policy |
| Enqueued | 执行队列/适配器已接收 OrderCommand | OMS / Adapter 边界 |
| Submitted | 已向 venue/经纪提交（或纸面等价提交） | Execution |
| Filled | 成交事实（可部分）已写入 OMS | OMS |
| Outcome | 结果进入进化/评估面 | Evolution |

### 4.2 反例要求

每段 **≥2** 条「什么不算」；至少覆盖：

- IntentProposed ≠ 已下单 / ≠ 已成交  
- Authorized ≠ Enqueued  
- Enqueued ≠ Submitted  
- Submitted ≠ Filled  
- Filled ≠ Outcome  
- Outcome ≠ 下单凭证  

### 4.3 禁止混用词

- 笼统 success / 「成功了」  
- 适配器「下单成功」= Filled 或 Intent 成功  
- Approval pending = Authorized  

### 4.4 差距附录

- `OrderResult.success` 与六段不对齐  
- 代码路径是否能按六段完整讲述一笔纸面/实盘样例（Phase 1 验收 E1.3，本阶段只登记）  

---

## 5. ADR 设计

### 5.1 ADR-0003 — TradeIntent 作为决策—执行边界合同

| 节 | 要点 |
|---|---|
| Context | 易把评级/Signal/聊天当订单；需冻结边界 |
| Decision | Intent 为边界合同；创建/失效与字段主权以 spine 规范为准；Intent ≠ Order |
| Consequences | 评审以脊柱为准；旁路登记；不改代码 |
| Alternatives Rejected | LLM 直下单；rating 当订单；Adapter 自造 Intent 成交 |
| Phase | 0+ |
| Review Trigger | 改 Intent schema；新 Intent 提出点；Tool 触达执行 |

### 5.2 ADR-0004 — 执行生命周期分段语义

| 节 | 要点 |
|---|---|
| Context | success 混用污染审计与 R2E |
| Decision | 六段强制；禁混用；Fill 真相在 OMS；细节以 lifecycle 规范为准 |
| Consequences | 文档/日志/CLI 措辞须点名段；命名污染登记 Phase 1 |
| Alternatives Rejected | 单布尔 success 覆盖全链路；讨论事件当 Fill |
| Phase | 0+ |
| Review Trigger | 新执行后端；改 OrderResult；对账/回测成功指标 |

### 5.3 README

0003、0004 状态改为 `Accepted`。

### 5.4 Language Pack

§2 生命周期段改为明确链接 `execution-lifecycle.md`；合同脊柱处链接 `trade-intent-spine.md`（短指针，不复制全文）。

---

## 6. 实现约束（供 writing-plans）

1. 仅改/增本设计列出的 markdown；禁止 `src/`  
2. 字段表必须对照 `intent.py` 现状，不发明未实现必填字段为「已落地」  
3. 每生命周期段 ≥2 反例，无 TBD  
4. ADR 六节齐全；中文为主、术语英文  
5. 落地顺序建议：spine → lifecycle → ADR-0003 → ADR-0004 → README → Language Pack 指针  

---

## 7. 验收（文档型）

| 检查 | 方法 |
|---|---|
| E0.3 生命周期 | 六段定义 + 每段 ≥2 反例 |
| Intent 边界 | spine + ADR-0003 可复述创建/失效与 ≠ Order |
| 索引 | README 0003/0004 Accepted |
| 权威一致 | 新文件与 Constitution 权威句一致 |
| Phase 0 合规 | 无 `src/` diff |

---

## 8. 决策记录

| 问题 | 选择 |
|---|---|
| 范围 | B — 完整 WP-0.3 + ADR-0003/0004 |
| 文档拆分 | A — spine 与 lifecycle 两文件 |
| 字段策略 | A — 对照 intent.py + 目标语义 + 差距 |
| 结构 | 方案 1 — 规范为主、ADR 裁决 |
