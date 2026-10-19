# Integration Test Evidence — 2026-10-13

## 本轮新增定向测试(4 项,全绿)

文件:`tests/test_real_context_integration.py`

| 测试 | 证据等级 | 验证内容 |
|---|---|---|
| test_real_contract_context_reaches_persistence | B(本地隔离集成;真实合同类型+合成值) | 真实 MarketSnapshot 合同 + 账户余额接口 → 适配 → coordinator → 真实引擎 → M06 gate → producer 持久化 → find_by_id 回读;OPEN_LONG |
| test_account_equity_unknown_fails_closed | A/B | 权益 UNKNOWN → ENGINE_RISK_EQUITY_MISSING fail-closed;缺 RiskContext → ENGINE_CONTEXT_MISSING;零持久化 |
| test_symbol_mismatch_rejected_by_real_engine | A/B | 真实引擎 scope 不匹配拒绝(symbol 不一致),零持久化 |
| test_regime_authority_source_blocked_is_documented | A/B | HD-07 regime 来源未决:适配器不发明 regime → 真实引擎 REGIME_UNSUPPORTED 拒绝,零持久化 |

## 全量回归

```
python -m pytest <16 个 A/B 测试文件> -q --no-header → 149 passed / 0 failed(11.65s)
```

## 证据等级声明

- 全部为 **A(单元)/ B(本地隔离集成)**;无 C(真实来源数据)、D(生产)验证。
- MarketSnapshot/账户接口为**真实合同类型**;数值为合成——不声称真实来源数据验证。
