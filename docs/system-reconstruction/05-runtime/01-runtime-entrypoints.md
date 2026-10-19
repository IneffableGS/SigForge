# Runtime Reality

## 入口（证据：src/sigforge/cli/*.py， README）

- `sig-forge serve`：API/observation runtime（/health /metrics /ui，心跳，alert watch 只发消息，fill-ingest 回灌）。不产生 TradeIntent，不下单，不启动 trading loop。
- `sig-forge serve-trading --env demo/mainnet`：Trading runtime（DEMO=fapi demo，mainnet 需 confirm-live）。testnet 已退役 fail-closed。
- `sig-forge analyze/brief/ask`：L1->L4 决策仪表盘（不执行）。`trade --confirm/--paper`：分析+L5 门控执行（paper 经 FakeExchange）。
- `workflow`：实验性 YAML DAG 双轨（不替代 analyze/trade）；bridge_paper 仅 shadow/paper，禁 live。
- `admin`：alpha-report / fill-ingest / freqtrade-* / forecast-* / doctor / outcomes / leaderboard。

## 脊柱调用链（代码事实）

- C06 `StrategyDecisionToTradeIntentAdapter.adapt(strategy_decision_id, symbol)`：load->validate(id/fingerprint/required/expiry/action)->resolve foundation/definition->validate 10 元组->symbol scope->D7 authorization（含 attempt 消费）->build intent。
- C07 `production_canonical_gate.admit`：需 C06 reverse resolver，否则 C06_REVERSE_RESOLVER_MISSING。
- C08 `production_execution_authority`：pending intent 可解析 + identity 不变 + pipeline configured，否则 C08_* 拒绝；`c08_execution_classification.classify_c08_path` 归类 alternate seams。
- OMS `OrderManagementSystem.execute_intent/execute_command`：sizer 用 risk_budget/stop（fixed-notional），reduce-only close 路径独立。

## Legacy 并存（GRAY，易误认）

- `strategy_engine/legacy_adapter.LegacyPortfolioDecisionAdapter`（LEGACY_UNVALIDATED）。
- `strategy_engine/intent_adapter.strategy_decision_to_intent`（legacy helper，非 C06 producer，含 confidence or 0.5）。
- 旧 L1->L5 analyze/trade + freqtrade + paper/shadow + workflow bridge：功能完整、文档多，最易被新人当 canonical。
