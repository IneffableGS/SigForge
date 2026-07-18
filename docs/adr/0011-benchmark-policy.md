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
