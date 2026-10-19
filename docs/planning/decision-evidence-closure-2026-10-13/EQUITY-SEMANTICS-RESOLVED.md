> `DRAFT — NOT APPROVED`

# Equity Semantics - Resolved by Existing Code

## 结论：E1(free USDT)为既有生产语义

证据链(Frozen Zone 代码，不可修改)：

```
exchange.fetch_balance_usdt()          <- binance.py:229-232 返回 balance["free"]["USDT"]
    |
pipeline._context()                    <- pipeline.py:348 equity = fetch_balance_usdt()
    |
RiskContext(equity_usdt=equity)        <- pipeline.py:354
    |
RiskGuard / proposal.risk_passed       <- pipeline.py 风控评估
    |
trade_service.py D8 gate               <- 既有消费点
```

结论：整个既有代码库一致使用 free USDT 作为 equity_usdt。
这不是 bug——这是 Frozen Zone 中的 established production behavior。

## E2(total equity)为语义变更

若 owner 决定改用 total equity，需修改：
1. layer5_execution/exchange/binance.py - 新增 fetch_total_balance_usdt()
2. layer5_execution/exchange/base.py - 协议声明
3. layer5_execution/exchange/fake.py - 测试适配器

以上均在 Frozen Zone，需单独授权。在授权前，E1(free USDT)为 established semantics。

## 对 coordinator 的影响

build_risk_context_from_account 的 equity 来源应与 pipeline 一致 = free USDT(即 fetch_balance_usdt())。
无需改用 total equity。当前实现已正确。

## owner 裁决项

仅一项：确认 E1(free USDT)为 accepted sizing base。
若 owner 要求 E2，需 Frozen Zone 写入授权(不在本轮范围)。
