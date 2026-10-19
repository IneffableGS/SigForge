# Execution Batch and Tests — 2026-10-13

## 实际执行的测试命令与结果(本轮)

1. E2 Frozen Zone 验证:fake free=1000/total=1200 分离读取 ✓(python -c 直接执行)。
2. `pytest tests/test_hd07_regime_integration.py tests/test_real_context_integration.py tests/test_coordinator_idempotency.py tests/test_strategy_decision_context_integration.py` → 14 passed。
3. 全量 A/B 回归(18 文件)→ **153 passed / 0 failed**(11.08s)。
4. 修正后复跑:153 passed(含 available_balance/total 非替代、幂等)。

## 证据等级

全部 A/B(fixture/隔离集成);真实来源(C)/生产(D)未执行——total 数据能力已核实(ccxt fetch_balance 含 total 段)但未连接真实 venue。
