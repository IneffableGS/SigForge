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
