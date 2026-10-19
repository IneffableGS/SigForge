# VS-01B Implementation Record — Decision -> D7 -> TradeIntent

> Status: VS-01B = PASS（focused 范围）. No commit, no push.

## D7 语义核验（以代码为准，非文件名）

| 问题 | 答案 | 证据 |
|---|---|---|
| 唯一 producer | `produce_production_execution_authorization`（human-only：approved_by + provenance 必填；C06 全图重验；store.append 收尾） | `production_execution_authorization_producer.py:55-122` |
| Identity | authorization_id = scope 内容寻址；fingerprint 保护全记录含 status；Model A 1:1 decision | `contracts/production_execution_authorization.py:17-36` |
| Binding | decision/authority/cert/candidate/identity/version/definition fp/symbol 精确匹配 | `verifier.py:exact` 元组 |
| Scope | symbol + venue（恒 BINANCE_FUTURES）+ account + notional/capital + RiskScope | contract scope 段 |
| Expiry | 派生状态 VALID/EXPIRED/NOT_YET_EFFECTIVE/REVOKED；producer 建不出已过期窗口（APPROVED_AFTER_EXPIRY） | contract `_consistency`；`evaluate_authorization_state` |
| Replay | store 管允许、ledger 管消费；RESERVED 不消费，SUBMITTED 等消费；consumed>=cap 即拒 | `attempt_ledger.py`；verifier `ATTEMPT_EXHAUSTED` |
| Intent 唯一 producer | `StrategyDecisionToTradeIntentAdapter.adapt`（sole owner）；legacy helper 遇 STRATEGY_DECISION 即返 None | `strategy_decision_to_intent.py:31`；`intent_adapter.py` |
| Intent 携带 | DecisionProvenance v2（decision/authority/candidate/cert/identity/version）+ authorization_id；strategy_source=None | `_build_intent` |

## What changed

| Area | Change | Owner |
|---|---|---|
| D7 path | NEW `application/authorized_trade_intent.py`（`produce_authorized_trade_intent`：authorize → adapt → binding 对账；零新规则，消费不归本函数，提交缝属 VS-01C） | D7/Adapter 复用 |
| Tests | NEW `tests/test_vs01b_d7_to_intent.py`（T1-T10，13 tests） | - |

## §10/§12/§13 结论

- D7 producer 已是 produce→validate→persist，无需重构。
- canonical adapter 不依赖 legacy `strategy_source`（置 None），无需改其语义。
- C06 仅作消费侧兼容（adapt 内校验 + resolver 逆解析），零修改。

## Tests

- Focused（NEW）：13 passed（T1 全链 + resolver 逆解析；T2 过期；T3 错 decision；T4 跨 strategy；T5 错 authority（verifier 层）；T6 消费后重放；T7 撤销/缺审批；T8 未知 decision；T9 无 store/无 fallback 语法；T10 legacy 非 canonical + linkage）。
- Regression：VS-01A + D7 现有 60 passed；producer + C06 + binding 51 passed。
- Full pytest：NOT RUN（超出单命令窗口的不取结果，不声称）。

## Boundary

Frozen Zone ZERO-DIFF；C06/C07/C08/OMS/Certification/REAL_TRADING_ELIGIBLE unchanged；无新 namespace/Human Gate；legacy untouched。

## Remaining blocker（VS-01C）

`TradeIntent CANONICALLY PRODUCED`；下一步 C06→C07→C08→OMS（含 attempt 消费的提交缝）。
