> `DRAFT — NOT APPROVED`

# D8 Eight-Predicate Matrix - 最终状态

| # | 谓词 | 权威来源(已核验) | 当前值 | 接线状态 | 测试 |
|---|---|---|---|---|---|
| 1 | authorization_valid | verify_production_execution_authority | False(缺 D7) | 已接线 | OK |
| 2 | runtime_readiness_valid | current_readiness_verdict -> 全 False | False | 已接线 | OK |
| 3 | canonical_production_provenance_valid | C06 adapter foundation check | False(需真实 chain) | 已接线 | OK |
| 4 | trade_intent_valid | C06 adapter TradeIntent 验证 | False(需真实 intent) | 已接线 | OK |
| 5 | risk_valid | Pipeline RiskGuard(proposal.risk_passed) | False(需真实 proposal) | 下游检查 | OK |
| 6 | hitl_valid | PendingApproval + production_auto_confirm_forbidden | False(需真实 approval) | 下游检查 | OK |
| 7 | cross_state_invariant_valid | evaluate_cross_state_invariants | False(需真实 state) | 已接线 | OK |
| 8 | venue_valid | run_venue_readiness()(venue_readiness.py) | False(需真实 exchange) | 本轮接线 | 待测 |

当前 D8 verdict: eligible=False(8 项全部或部分为 False -> 正确 fail-closed)
全 True 需要：真实 D7 授权 + 真实候选 + 真实 proposal + 真实 approval + 真实 venue + readiness 组装
