# E2 Implementation Report — total-equity 合同(2026-10-13)

## 实际修改(Frozen Zone,用户明确授权)

1. `src/sigforge/layer5_execution/exchange/base.py` — 协议新增 `fetch_total_balance_usdt(self) -> Decimal`。
2. `src/sigforge/layer5_execution/exchange/binance.py` — 实现:读取 ccxt `fetch_balance()` 的 `balance["total"]["USDT"]`(与 free 同一底层调用,无新外部请求)。
3. `src/sigforge/layer5_execution/exchange/fake.py` — `_total_balance`(缺省=balance)+ `fetch_total_balance_usdt()`。

## 合同语义

- `fetch_balance_usdt` = **free USDT**(语义不变);
- `fetch_total_balance_usdt` = **wallet/collateral total USDT**(新,distinct);
- `build_risk_context_from_account(*, total_equity_usdt, available_balance_usdt=None, existing_exposure_usdt=None)` — equity=total;available=free **独立携带,绝不替代**;total UNKNOWN/None/非正 → fail-closed(ENGINE_RISK_TOTAL_EQUITY_UNKNOWN / _INVALID)。

## 测试

- fake 适配器:free 1000 / total 1200 分离读取 ✓;
- `test_real_context_integration.py`:total=12000 / available=10000 → RiskContext.equity=12000、available=10000(非替代证明);total None → ENGINE_RISK_TOTAL_EQUITY_UNKNOWN ✓;全量回归 153 passed。

## 未验证

- 真实 Binance total 数据(需 venue 连接,未授权);
- total vs free 在杠杆/保证金模式下的差异语义(owner 裁决项)。

## 冻结区影响声明

修改范围严格限于上述 3 文件 4 处新增方法/字段;未改任何既有方法语义;未触 OMS/Risk/HITL/Reconciliation 逻辑。
