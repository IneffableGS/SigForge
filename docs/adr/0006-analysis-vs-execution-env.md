# ADR-0006: 分析行情与执行环境分离

- Status: Accepted
- Date: 2026-07-18
- Phase: 0

## Context

若用 testnet 或纸面环境行情驱动 analyze/research 结论，再拿到 live 执行，会造成系统性偏差。分析用市场真相与执行资金/venue 环境必须分离。

## Decision

1. **分析与研究默认使用主网市场真相**（Data Engine / MarketSnapshot 语义）。
2. paper / testnet / live **只改变执行路径与资金环境**，不替换分析用的主网语义。
3. **默认无例外**；若未来需要例外，必须新开 ADR 明示，不得静默。
4. `docs/architecture/engine-boundary-map.md` 中 Data 与 Execution 行必须保持此分离。
5. 配置与观测应能区分「分析数据源」与「执行 venue」。

## Consequences

- 正面：研究结论不被执行环境污染；与 Constitution 硬边界 #3 对齐
- 负面：不能图省事让 analyze 默认走 testnet 行情
- Phase 0 只固化原则，不改数据管道代码

## Alternatives Rejected

| 选项 | 原因 |
|---|---|
| 默认用 testnet 行情做 analyze | 系统性偏差 |
| 执行环境行情静默污染 Research/Signal | 不可审计 |
| 为方便取消分析/执行分离 | 违反宪法硬边界 |

## Phase Applicability

Phase 0 起全阶段有效。

## Review Trigger

- 新数据源绑定执行 venue
- 提议 analyze 使用 testnet 行情
- 多 venue 研究设计启动时
