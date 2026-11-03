# 20 — Production Authority & StrategyDecision

> VERIFIED_AT_HEAD · HEAD `6068a87`

## Authority（§14）

- `ProductionStrategyAuthority.grant`（candidate + CERTIFIED + definition + window + 人类 granted_by）→ ACTIVE；registry exact-one version。
- 生产执行授权（D7）`ProductionExecutionAuthorization`（Model A 1:1 decision；human-only approved_by + provenance；全图经决策→意图适配器（C06）重验；append-only，APPROVED→REVOKED 唯一合法遷移；attempt_cap 默认 1）。
- Verifier：精确匹配（decision/authority/cert/candidate/identity/version/symbol）+ 派生状态（VALID/EXPIRED/NOT_YET/RREVOKED）+ 消费计数 + venue 锁定 BINANCE_FUTURES。
- Ledger：store 管允许、ledger 管消费；RESERVED 不消费；SUBMITTING/SUBMITTED/ABORTED/COMPLETE 消费。
- 生产执行资格 REAL_TRADING_ELIGIBLE（D8）：派生合取（8 条件），无 setter，默认 FALSE；demo 不需要它为 TRUE。

## StrategyDecision（§15/§19 VS-01A）

- Contract（strategy_engine/contract.py）：confidence identity-bearing；5 经济字段 Research 语义。
- 唯一 Research-input 入口 `produce_canonical_strategy_decision_from_evidence`（confidence HG-D-1 + econ STOP-7/HG-C1-1；validate-before-persist；VS-01A PASS）。
- grant 语义：谁可 grant（人类经既有机制）、window/venue/identity/expiry（见上）。
