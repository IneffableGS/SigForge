> `DRAFT — NOT APPROVED`

# HD Verification Matrix

## HD-07

| 维度 | 状态 | 证据 |
|---|---|---|
| R1 regime 派生 | ✓ | `build_market_context` + RegimeEngineV3 |
| 空 snapshot fail-closed | ✓ | ENGINE_MARKET_REGIME_UNDETERMINED |
| 真实引擎消费 | ✓ | ranging → OPEN_LONG → persist |
| 不支持 regime | ✓ | REGIME_UNSUPPORTED fail-closed |
| 正式签署 | 待填 | 草案 1 |

## HD-08

| 维度 | 状态 | 证据 |
|---|---|---|
| available 透传 | ✓ | `build_risk_context_from_account` |
| total 接口 | ✓ | `fetch_total_balance_usdt` |
| free ≠ total | ✓ | 分离测试 |
| UNKNOWN fail-closed | ✓ | ENGINE_RISK_TOTAL_EQUITY_UNKNOWN |
| 正式签署 | 待填 | 草案 2 |

## HD-09

| 维度 | 状态 | 证据 |
|---|---|---|
| 唯一编排入口 | ✓ | rg 全仓核验无第二入口 |
| 幂等 | ✓ | 重复编排→同 ID |
| 拒绝零持久化 | ✓ | 测试断言 |
| 正式签署 | 待填 | 草案 3 |

## HD-04b

| 维度 | 状态 | 证据 |
|---|---|---|
| pre-OMS 接线 | ✓ | trade_service.py:368-378 |
| 八项谓词 | ✓ | D8 映射表 |
| fail-closed | ✓ | 缺省 False |

## HD-04c

| 维度 | 状态 | 证据 |
|---|---|---|
| 权威来源识别 | ✓ `run_venue_readiness()` | 三层探测×3轮 |
| 既有测试 | ✓ 5 passed | tests/test_venue_readiness.py |
| 真实连接 | 未执行 | 需授权 |

## HD-04d

| 维度 | 状态 | 证据 |
|---|---|---|
| 33 字段契约 | ✓ 完整 | small_live_readiness.py:15-48 |
| evaluator | ✓ | :60-69 |
| 组装者 | ✗ 未实现 | 全 False 默认态 |
| 阻塞 | 33 字段逐项权威映射需 owner | — |
