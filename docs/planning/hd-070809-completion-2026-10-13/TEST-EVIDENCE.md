# Test Evidence — 2026-10-13(最终回归)

```
python -m pytest <18 个 A/B 测试文件> -q --no-header
→ 153 passed / 0 failed / 0 skipped(9.57s)
```

新增/变更覆盖:

- HD-07 R1:`test_hd07_regime_integration.py`(3):派生 regime→持久化+回读;空 snapshot fail-closed;unsupported regime→引擎拒绝零持久化。
- HD-08:`test_real_context_integration.py`(4):真实合同上下文→持久化;equity UNKNOWN fail-closed;symbol 不匹配真实引擎拒绝;regime 未决 fail-closed。
- HD-09:`test_coordinator_idempotency.py`(1):重复编排幂等。
- 既有回归:coordinator 5、持久化整合 3、上下文 6(更新后)、lineage gate 6、m06 5、m07 13、B 线 27、producer/decision/economics 45、consumer 31。

证据等级:全部 A(单元)/B(本地隔离集成,真实合同类型+合成值);C/D 未执行。历史 149→本轮 153(+4:R1 三项与幂等)。
