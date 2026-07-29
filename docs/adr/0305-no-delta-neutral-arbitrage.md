# ADR-0305: AAE Phase 不引入 delta-neutral 双腿套利

- Status: Accepted
- Date: 2026-07-29
- Phase: 3 (Adaptive Alpha Engine)

## Context

套利逻辑零实现。funding 数据齐全（`funding_zscore`、`funding_history.py`）。
真 funding arbitrage = delta-neutral 双腿（现货+永续对冲）。
SigForge Execution Spine 是 Binance 永续**单腿且已冻结**，OMS 处理单标的 intent。
funding 信号的单腿 Alpha 已由假设 H01（funding 极端均值回归）覆盖。

## Decision

1. AAE Phase 不建 Funding Arbitrage Agent，不引入双腿 delta-neutral 结构。
2. 理由：双腿对冲与冻结的永续单腿执行脊柱不兼容，做它即碰冻结区（违反核心约束）；
   单腿 funding 择时与 H01 语义重复。
3. funding Alpha 经 H01 单腿假设验证即可。真双腿套利须放 Phase 4+，先做执行脊柱重大扩展独立设计。

## Consequences

- 正面：保护冻结的执行脊柱；避免与 H01 重复
- 负面：暂不捕获双腿基差套利收益

## Alternatives Rejected

- 单腿 funding 择时 Agent：与 H01 重复，价值可疑
- 3C 直接做双腿套利：碰冻结区，违反约束
