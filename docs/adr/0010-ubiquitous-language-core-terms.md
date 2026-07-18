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
