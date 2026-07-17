# TradeIntent Contract Spine

> **类型:** 合同脊柱规范  
> **日期:** 2026-07-18  
> **裁决:** Accepted ADR > Constitution / trade-intent-spine & execution-lifecycle > Language Pack > Blueprint > 旧 docs  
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
| margin_mode | isolated/cross | Supervisor/Builder | Policy/OMS | 默认 isolated |

## 6. 与 Order / Approval 的关系

| 对象 | 关系 |
|---|---|
| OrderCommand | 从 Policy 授权后产生；≠ Intent |
| PendingApproval | 可携带 Intent 等待 HITL；pending ≠ Authorized 完成 |
| OrderResult | 执行结果对象；其 `success` **不得**叙述为 Intent 成功或 Filled |

## 7. 差距附录（E0.7）

| 项目 | 说明 | 建议阶段 |
|---|---|---|
| OrderResult.success | 命名易混淆生命周期语义 | Phase 1 |
| OrderCommand 独立合同 | 现状无独立代码合同；ExecutionPipeline 直接 TradeIntent → OrderResult；Phase 1 裁决是否物化 OrderCommand | Phase 1 |
| Intent 统一撤回 API | 目标态；需确认是否缺失 | Phase 1 |
| Workflow publish_intent | 与 Analyze 主路径关系 | ADR-0009 / Phase 2 |
