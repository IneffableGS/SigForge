# HD-08 Equity Investigation — free/total 语义与 E2 最小方案(DRAFT — NOT APPROVED)

## 1. 事实

- `fetch_balance_usdt`(`layer5_execution/exchange/binance.py:229-232`)返回 `balance["free"]["USDT"]` —— **free/可用 USDT**,非 total equity。
- `_account_equity` docstring 称 "Account equity" —— 字段名语义与实际返回不一致(遗留)。
- ccxt `fetch_balance()` 原始结构含 `total`/`used`/`free` —— **total 数据能力已存在**于同一底层调用。
- RiskContext 契约含 `available_balance_usdt` 字段(当前由本会话实现同源透传)。

## 2. E2 最小实现方案(技术建议,需 Frozen Zone 授权)

- 在 `layer5_execution/exchange/binance.py` 新增 `fetch_total_balance_usdt()`(读取 `balance["total"]["USDT"]`)+ base 协议声明 —— **两行级 Frozen Zone 变更**。
- `build_risk_context_from_account` 增加 `total_equity_usdt` 可选入参 → RiskContext 语义映射:equity=total(如 owner 确认)、available_balance=free(已实现)。
- 影响分析:仅新增只读查询,不改现有方法;引擎 sizing 基数语义由 HD-08 签署确定。

## 3. 现状保持

- 权益 UNKNOWN → fail-closed;free USDT **不被**当作 total equity;无 invented limits。
