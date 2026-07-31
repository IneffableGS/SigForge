# Strategy Bandit + Online Learning 设计（Batch 2, observe-only）

- Date: 2026-07-31
- Phase: Adaptive Alpha Engine — Batch 2
- Status: Approved (brainstorming) → 转 writing-plans
- 关联 ADR: 0303 (Online Learning 延后/复用 dry_run 闸), 0301/0302 (Prediction v2 / Regime 收敛)

## 1. 目标与一句话

在 `layer7_evolution/bandit/` 实现 shadow 形态的 contextual bandit，学习「当前市场状态下哪个策略专家更可能产生最佳风险调整收益」。全程 observe-only，不接决策/执行，只写 Ledger / Projection / StrategyScorecard，默认 OFF。

## 2. 硬约束

- observe-only，默认 OFF（flag/profile 控制）。
- 不接 TradeIntent / Council fusion / Execution path。
- 不碰冻结区：Execution Truth / OMS Contract / RiskGate / Safety State Machine / Fill-Outcome 数据链路。
- 只写 Ledger / Projection / StrategyScorecard。
- 不引入 river / Deep RL / LLM 直接决策 / 分布式复杂架构。
- 可回测、可离线验证、可撤销。
- 遵守 ADR-0303：不自动改策略权重、不碰硬风控；在线更新只更新 Bandit 自身状态。

## 3. 归属与边界

- 全部代码在 `layer7_evolution/bandit/`，复用现有 outcome / ledger / leaderboard 基础设施。
- 与 `RegimeWeightOptimizer`（连续因子权重优化）职责正交，不替代、不混淆 credit assignment。
- 预留 `layer4_decision` adapter interface（未来升级软加权接决策时用），本次不实现。

## 4. 核心组件

### 4.1 StrategyScorecard（Bandit 专用）

- 聚合每个 arm（策略流派）的：反事实 reward、命中率、风险调整表现、样本数、decay。
- 作为 reward 聚合与 Online Learning 判定的单一真相面。
- 不实现完整 3A AlphaScorecard（IC / IC_IR / Sharpe / MaxDD / Calmar / Stability 全套）。
- 保留未来演进为通用 Scorecard 的接口。

### 4.2 Discounted / Sliding-window LinUCB（主算法）

- arm = Strategy School（school_livermore / school_turtle / school_mean_reversion / school_macro 等，来自 layer4_decision/agents/schools.py）。
- context = ContextProvider 提供的数值向量。
- 支持遗忘因子 gamma（应对 crypto 非平稳、Alpha 衰减快）。
- 抽象出可替换 policy interface，未来支持 Bayesian Thompson Sampling。
- 输出：推荐策略流派 + 选择概率 + 置信 + 预期 reward estimate。

### 4.3 Online Learning Update

- reward 到期后增量更新 LinUCB（秩一更新 A/b + gamma 折扣）。
- 状态通过现有 Ledger Snapshot 机制（EvaluationLedger）持久化，重启可恢复。
- 不自动改变策略权重或交易行为。

## 5. Context v1（精简就绪集 + 可插拔 provider 接口）

使用（已合并、稳定、数值化清晰）：
- Regime v2：regime_probability 分布 + dominant_regime + confidence。
- Orderbook Alpha：5 个 factor（imbalance 等）。
- 基础 volatility / liquidity。

暂不接（经 ContextProvider 接口后续注册扩展）：
- Funding / Liquidation。
- Portfolio Risk State（未来接入时只读，绝不触碰冻结区）。

## 6. Reward

Batch 2 使用 Counterfactual Reward（复用 signal_outcome 的 horizon-到期回看价格模式）：

```
reward = lambda_return * return
       - lambda_drawdown * drawdown
       - lambda_volatility * volatility
       - lambda_cost * execution_cost
```

- 真实 outcome reward：只留接口，本次不填实现。
- horizon：以 Prediction v2 的 horizon 为主尺度，支持多 horizon 评估。

### 默认配置（需 config 化，挂 ForecastSettings 或新建 BanditSettings）

```
lambda_return    = 1.0
lambda_drawdown  = 0.5
lambda_volatility= 0.3
lambda_cost      = 0.2
gamma            = 0.98
bandit_enabled   = False   # 默认 OFF
```

初值不追求最优，shadow 阶段用数据校准。

## 7. 运行模式（双模式）

### Online（生产 shadow 主链路）

- decision_pipeline 增加 shadow stash hook（复用 Regime v2 的 maybe_stash_* 挂载点）：
  context → recommendation → pending。flag OFF 时零开销。
- horizon 到期：pending → reward evaluation → LinUCB update → StrategyScorecard → Ledger Snapshot。

### Offline（研究 / 回测 / 冷启动辅助链路）

- 提供 replay CLI，从历史 ledger / OHLCV 回放 context 序列做 Bandit 学习。

## 8. 验收（最小端到端闭环 A）

```
ContextProvider
  → LinUCB recommendation
  → pending stash
  → counterfactual reward
  → online update
  → StrategyScorecard
  → Ledger Snapshot
```

要求：
- online / offline 双模式跑通。
- 全默认 OFF。
- 单测覆盖每个环节。
- 已知序列对拍：LinUCB 秩一更新、reward 公式、gamma 折扣。
- 真实 outcome reward 校准链路留接口、不实现。

## 9. 开发组织

- 单 feature branch 顺序实现（分支名沿用 feature/ 习惯）。

## 10. 明确不做（YAGNI）

- 不接决策 / 执行 / 融合；不自动改权重；不碰硬风控。
- 不引入 river / Deep RL / LLM 直接决策 / 分布式。
- 不建完整 3A 因子记分牌（IC_IR / Calmar 那条线）。
- 真实 outcome reward 本次只留接口。

## 11. 接线锚点（已核实）

- Flag：core/config/settings.py:274 ForecastSettings（regime_v2_enabled 在 286），新增 bandit_* 或新建 BanditSettings。
- Stash hook：application/decision_pipeline.py 的 maybe_stash_regime_v2 同构位置。
- 持久化：layer7_evolution/ledger.py EvaluationLedger（append / by_trace / count）。
- reward 结算模式：layer7_evolution/signal_outcome.py evaluate_pending(horizon_bars) 前向价格回看。
- arm 来源：layer4_decision/agents/schools.py 现有 school agents。

## 12. 转交

本 spec 评审通过后，invoke writing-plans skill 生成实现计划。writing-plans 是唯一后继 skill。
