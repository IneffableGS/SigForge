> `DRAFT — NOT APPROVED`

# venue_valid Contract - 权威来源与消费方案

## 权威来源：run_venue_readiness()

文件：application/venue_readiness.py
既有测试：tests/test_venue_readiness.py(5 passed)

## 探测层次(3 consecutive rounds)

| Layer | 检查内容 | 数据来源 | 失败语义 |
|---|---|---|---|
| 1. public_exchange_info | exchange.market_filters(symbol) | ccxt markets | 不可重试->hard fail |
| 2. authenticated_account | exchange.fetch_balance_usdt() | ccxt balance | 不可重试->hard fail |
| 3. position_mode + position_risk | fetch_position_mode() + fetch_position_size() | ccxt positions | 不可重试->hard fail |

- Transient(ExchangeNotAvailable/network)-> retry up to budget rounds
- ready=True 仅当 3 consecutive full rounds 全部通过
- ready=False + probes 记录失败原因

## 与 D8 venue_valid 的映射

D8 venue_valid = run_venue_readiness(exchange, symbols).ready

接线方案(已可在 coordinator 实现)：

```python
from sigforge.application.venue_readiness import run_venue_readiness
_vr = run_venue_readiness(exchange, [symbol])
venue_valid = _vr.ready
```

## 与 runtime_readiness_valid 的边界

- venue_valid = venue 连接+规则+持仓模式可达(仅 venue 层面)
- runtime_readiness_valid = 系统整体就绪(33 字段 readiness state)
- 两者不重叠：venue_valid 是外部可达性，runtime_readiness 是内部能力
- 两者缺一不可：D8 要求全部 8 项为 True

## 未覆盖条件(需 owner 确认)

- D8 要求 venue 可执行——但 run_venue_readiness() 只验证可连接+可读取
- 差额：订单可执行性(min notional 满足、保证金充足、杠杆允许)由下游 RiskGuard 和 venue_gate 独立检查
- 结论：venue_valid 应仅表达 venue 可达性(非订单可执行性)，由 D8 其他谓词补充
- 需 owner 确认此语义分解
