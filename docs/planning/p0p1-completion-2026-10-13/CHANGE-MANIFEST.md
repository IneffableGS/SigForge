> `DRAFT — NOT APPROVED — POST-IMPLEMENTATION AUDIT`

# Change Manifest — 本轮授权变更(2026-10-13)

| 文件 | 授权 | 变更 |
|---|---|---|
| `strategy_decision_coordinator.py` | P0-2(HD-04b/c/d) | D8 上下文适配+equity 语义 rework |
| `trade_service.py` | P0-2(HD-04b/c/d) | D8 消费点接线(pre-OMS fail-closed) |
| `layer5_execution/exchange/base.py` | P0-3(E2) | +`fetch_total_balance_usdt` 协议 |
| `layer5_execution/exchange/binance.py` | P0-3(E2) | +total 实现 |
| `layer5_execution/exchange/fake.py` | P0-3(E2) | +total 测试适配 |
| `tests/test_real_context_integration.py` | P0-2/P0-3 | total/available 分离调用 |
| `tests/test_hd07_regime_integration.py` | P0-2/P0-3 | total/available 分离调用 |
| `tests/test_coordinator_idempotency.py` | 本轮新增 | 幂等测试 |
| `tests/test_evidence_binding.py` | P1-1(HD-01) | 日期越界修复 |
| `tests/test_m06_authority_enforcement.py` | M06 轮 | lineage 语义更新 |
| `tests/test_m07_trade_intent_closure.py` | M06 轮 | lineage 语义更新 |
