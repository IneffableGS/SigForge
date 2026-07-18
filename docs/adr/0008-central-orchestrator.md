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
