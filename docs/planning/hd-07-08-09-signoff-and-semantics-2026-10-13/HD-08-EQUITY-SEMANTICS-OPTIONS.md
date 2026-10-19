# HD-08 Equity Semantics — 候选口径调查(DRAFT — NOT APPROVED)

## 1. 当前真实来源(源码证据)

- `_account_equity`(`trade_service.py:946-954`,docstring:"Account equity for strategy decisions; UNKNOWN fails closed")实际调用 **`exchange.fetch_balance_usdt()`**。
- `fetch_balance_usdt`(`layer5_execution/exchange/binance.py:229-232`)返回 **`balance["free"]["USDT"]`** —— 即**可用/free USDT 余额**,不是 total/margin equity。base 协议(`exchange/base.py:17`)仅此一个余额接口。
- 相关既有接口:`fetch_position_size(symbol)`(签名净持仓,单 symbol)、`repo.get_open_position_for_symbol`(持仓查询)。
- RiskContext 契约:`equity_usdt`(必需)、`available_balance_usdt`、`existing_exposure_usdt`、max_* 限额字段(`strategy_engine/contract.py:118-133`)。
- 引擎 sizing:`notional = equity_usdt × risk_budget_pct / stop_distance_pct`(`engine.py:130-147`)。

## 2. 语义区分(不得混同)

- **free USDT balance**(当前接口实际返回)≠ **total/wallet equity**(含占用保证金)≠ **margin balance**。权威合同未定义等同关系。

## 3. 候选口径

| 候选 | 证据 | sizing 影响 | 评估 |
|---|---|---|---|
| **E1:free USDT 余额作为 sizing base(现状接口)** | binance.py:229-232;`_account_equity` 直接消费 | free ≤ total → **保守**(不会超可用仓位);现有接口零新增 | **推荐候选**:无需新接口、语义保守、与 fail-closed 一致;但字段名语义(equity)与实际(free)不符——需 owner 确认接受该口径 |
| E2:total/wallet equity 新接口 | 无既有实现 | sizing 基数更大 | 需新增 exchange 合同方法(合同扩展,需授权)+ 与保证金模式联动定义 |
| E3:维持 UNKNOWN fail-closed | — | 无 sizing | 最保守;阻塞正向路径 |

## 4. 需用户裁决

1. sizing base 采用 E1(free USDT,保守)还是 E2(新增 total equity 接口)?
2. `RiskContext.available_balance_usdt` 是否与 E1 同源填充(当前未填)?
3. exposure 聚合口径(单 symbol `fetch_position_size` vs 组合)——本调查确认单 symbol 来源存在,组合聚合无既有实现。

## 5. 未裁决前

- `build_risk_context_from_account` 维持现状:消费 `_account_equity` 语义(=free USDT)且 UNKNOWN fail-closed;不宣称其为 total equity。
