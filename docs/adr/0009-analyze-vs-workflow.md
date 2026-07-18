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
