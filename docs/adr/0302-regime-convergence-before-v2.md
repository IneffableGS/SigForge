# ADR-0302: Regime 检测收敛先于概率化升级

- Status: Accepted (prerequisite satisfied via ADR-0308, Implemented 2026-08-02)
- Date: 2026-07-29
- Phase: 3 (Adaptive Alpha Engine)

## Context

regime 检测目前有三处独立实现：`layer2_forecast/regime_router.py::detect_regime_from_snapshot`、
`layer4_decision/regime.py::detect_regime`、`layer2_forecast/training/regime.py::detect_training_regime`。
标签集三处一致（event_risk/high_volatility/trending/ranging），但逻辑重复、均为硬阈值、输出单一字符串。
下游 `layer7_evolution/optimizer.py::RegimeWeightOptimizer` 与 config 权重/模型路由表按单标签查表。

## Decision

1. AAE Phase 内三处 regime 实现**不得各自独立升级**。
2. Regime v2（HMM/GMM 概率化）降级到 3C，且**前置条件是先将三处检测收敛为单一真相源**。
3. 概率化输出接口变更须另行评估对下游查表逻辑的影响。

## Consequences

- 正面：避免三处漂移；概率化前有单一可控入口
- 负面：Regime v2 推迟；收敛本身是一次结构治理成本

## Alternatives Rejected

- 3A 直接上 HMM：训练依赖 + 下游改造 + 三处漂移，风险最高
- 只重构不概率化即声称完成：未兑现 v2 价值
