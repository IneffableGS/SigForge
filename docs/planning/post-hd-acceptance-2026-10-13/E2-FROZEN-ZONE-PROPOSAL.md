# E2 Frozen Zone Proposal — total-equity 接口(等待授权,未实施)

> 授权状态:**BLOCKED — 需 Frozen Zone 写入授权**。本提案未实施;`fetch_total_balance_usdt` 未存在于任何文件(本轮只读核验)。

## 1. 精确文件/符号清单

| 文件 | 符号 | 变更 |
|---|---|---|
| `src/sigforge/layer5_execution/exchange/base.py`(:17 fetch_balance_usdt 之后) | 新增 `fetch_total_balance_usdt(self) -> Decimal: ...` 协议声明 | +2 行 |
| `src/sigforge/layer5_execution/exchange/binance.py`(:232 fetch_balance_usdt 之后) | 新增实现:`balance = self._exchange.fetch_balance(); total = balance.get("total", {}).get("USDT", 0); return Decimal(str(total))` | +4 行 |
| `src/sigforge/layer5_execution/exchange/fake.py`(:56 之后) | 新增 `fetch_total_balance_usdt` 返回可配置 total | +2 行 |

## 2. 底层数据来源(已核实)

ccxt `fetch_balance()` 原始结构含 `free`/`used`/`total` 三段;现有 `fetch_balance_usdt` 仅取 `free`(:231)。E2 取 `total` 段 = **wallet/collateral 总额**,同一底层调用,无新外部请求。

## 3. 合同与传递路径

- `build_risk_context_from_account` 增加 `total_equity_usdt` 可选入参 → `RiskContext.equity_usdt = total`(若 HD-08 裁决 equity=total)、`available_balance_usdt = free`(已有)。
- 现有调用者影响:`_account_equity`(trade_service)与测试 fake 需同步提供 total——**均在 application/tests 层,非 Frozen Zone**。

## 4. 风险与缓解

- 只读查询,无下单/写操作;
- 不改变现有 `fetch_balance_usdt` 语义(free 语义保留);
- fail-closed:total 缺失/None → 沿用 UNKNOWN 语义(E3),不静默降级。

## 5. 测试计划(授权后)

1. fake/binance 适配器单测(total 读取与缺字段 fail-closed);
2. `build_risk_context_from_account` total/free/缺失三分支;
3. coordinator 正向路径回归(153 套件)。

## 6. 替代方案

不修改 Frozen Zone:E2 保持 BLOCKED,RiskContext.equity 语义维持 UNKNOWN/fail-closed(coordinator 现状),DEV-09 正向路径维持 fixture 级。
