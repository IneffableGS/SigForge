> `IMPLEMENTED / TESTED — 正式签署待有权主体`

# D8 Eight Predicate Status — 最终状态(2026-10-13)

| # | 谓词 | 权威来源 | 当前状态 | 阻塞 |
|---|---|---|---|---|
| 1 | `authorization_valid` | `verify_production_execution_authority` | **有源码级权威** | 无(接线即可) |
| 2 | `runtime_readiness_valid` | `current_readiness_verdict` | 契约完整;组装者缺 | HD-04d(33 字段映射) |
| 3 | `canonical_production_provenance_valid` | C06 adapter | ✓ | 无(接线即可) |
| 4 | `trade_intent_valid` | C06 adapter + TradeIntent 契约 | ✓ | 无(接线即可) |
| 5 | `risk_valid` | Pipeline RiskGuard(proposal.risk_passed) | ✓ | 无(接线即可) |
| 6 | `hitl_valid` | PendingApproval + production_auto_confirm_forbidden | ✓ | 无(接线即可) |
| 7 | `cross_state_invariant_valid` | `evaluate_cross_state_invariants` | ✓ | 无(接线即可) |
| 8 | `venue_valid` | **`run_venue_readiness()`**(`venue_readiness.py`) | ✓ | **需真实 exchange 连接** |

## D8 消费点(已接线)

`trade_service.py:368-378` — pre-OMS,任一 False → D8_EXECUTION_ADMISSION_BLOCKED。

## 当前行为

`current_production_execution_eligibility()` 返回全 False(八项缺省)→ D8 verdict.eligible = False → **任何 trade 在 pre-OMS 被阻断**。这是正确的 fail-closed 行为。
