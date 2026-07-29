# ADR-0304: 组合优化只产软建议，不改硬 Sizing 真相面

- Status: Accepted
- Date: 2026-07-29
- Phase: 3 (Adaptive Alpha Engine)

## Context

组合优化零实现，但相关矩阵基建已在（`layer2_graph/panel_graph.py::correlation_matrix`、
`layer2_factor/research.py::factor_correlation_matrix`）。
`layer5_execution/portfolio/engine.py::PortfolioEngine.size()` 是**单标的硬 sizing 权威**（Policy 段），
逐个 TradeIntent 处理 equity-pct。组合优化需同时看多标的，抽象层级不同，且逼近冻结区边界。

## Decision

1. Multi-Asset Portfolio Optimizer 在 3C **只做软建议层**（L4）。
2. 用现有相关矩阵产出建议权重，写入 decision 元数据 / Prediction.extensions。
3. **绝不修改 PortfolioEngine 硬 sizing**；每个 intent 仍逐个流经 L5 单标的硬 sizing。

## Consequences

- 正面：保住 sizing 真相面（不碰冻结区边界）；软建议可先回测证伪
- 负面：分散效应不直接改变授权仓位，需人工/后续阶段升格

## Alternatives Rejected

- 让组合权重真正改授权仓位：改硬 sizing 真相面，逼近冻结区
- 移出至 Phase 4：放弃高价值的分散化 Sharpe 提升
