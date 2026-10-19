# HD-08 Completion — Risk provider(方案 A / E1 现状 + E2 阻塞)

## 实现

- `build_risk_context_from_account(*, equity_usdt, available_balance_usdt=None, existing_exposure_usdt=None)`:由既有账户权威事实(exchange.fetch_balance_usdt + repo 持仓)透传构造 RiskContext;**equity UNKNOWN fail-closed**(ENGINE_RISK_EQUITY_MISSING);**available_balance_usdt 同源透传**(本轮新增,既有契约字段)。
- **语义诚实化(docstring):** 现有 `fetch_balance_usdt` 返回 **free USDT**(`binance.py:229-232`),非 total equity——sizing base 语义待 HD-08 签署裁决(E1 free-as-base 保守 / E2 total 接口)。

## E2(Frozen Zone)状态:阻塞

- 最小方案:`layer5_execution/exchange/binance.py` 新增 `fetch_total_balance_usdt()`(读取 `balance["total"]["USDT"]`,底层 ccxt fetch_balance 已含 total)+ base 协议声明 + coordinator `total_equity_usdt` 入参。
- **需 Frozen Zone 授权,未获前不修改、不伪造 E2 已完成。**

## 状态

- provider 适配:IMPLEMENTED + TESTED;equity 语义:待签署(E1/E2);Frozen Zone 变更:BLOCKED。
