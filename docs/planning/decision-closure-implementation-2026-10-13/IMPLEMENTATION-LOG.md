# Implementation Log — 本轮实际修改(2026-10-13)

1. `strategy_decision_coordinator.py`:
   - `build_risk_context_from_account` 增加 `available_balance_usdt` 同源透传(既有 RiskContext 契约字段,零新语义)。
2. `tests/test_coordinator_idempotency.py`(新增):重复编排 → 相同 `strategy_decision_id`、存储单行(幂等)。
3. `tests/test_real_context_integration.py`(上轮)维持 4 passed。

授权来源:用户本轮指令(授权范围内的连续实施);HD-08 签署前的最小契约忠实化。
