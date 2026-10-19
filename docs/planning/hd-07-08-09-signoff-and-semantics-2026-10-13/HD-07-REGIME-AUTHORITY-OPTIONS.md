# HD-07 Regime Authority — 候选来源调查(DRAFT — NOT APPROVED)

## 1. 当前真实调用链(源码证据)

- 决策时 regime 由 **layer2 `regime_engine_v2.detect_regime(snapshot)` / `detect_regime_with_probability(snapshot)`** 从同一 `MarketSnapshot` 确定性计算(`regime_engine_v2.py:132-143`),内部委托 **`RegimeEngineV3().assess(snapshot)`**(`regime_engine_v3.py:72+`)。
- RegimeEngineV3:"what is the market structure: trending / ranging / high_volatility from OHLCV(and optionally funding/OI). It NEVER..."(state-only,news/FGI-free);`dominant` 缺省 "ranging"(:37);输出含 probability 分布(:90-96)。
- 该 regime 经 forecast/orchestrator 流入决策 state 与 AnalyzeResult(factory.py:1086,1598,1702-1711;metadata regime_v2)。
- 策略引擎消费:`MarketContext.regime` ∈ 引擎 `supported_regimes = {trending, ranging}`(`engine.py:31`);high_volatility → REGIME_UNSUPPORTED 拒绝(真实拒绝路径已测试)。
- 另一来源:layer7 `regime_label.py` 持久化标签存储(`label_regime_from_bars`)——独立生命周期,非决策时来源。

## 2. 候选方案

| 候选 | 证据 | as-of/新鲜度 | 缺失/冲突 | 评估 |
|---|---|---|---|---|
| **R1:RegimeEngineV3(由同一 MarketSnapshot 决策时计算)** | `detect_regime_with_probability(snapshot)`;与 MarketContext 同源同 as-of(captured_at);确定性;带概率分布 | as-of = snapshot.captured_at;无时效规则(引擎 evidence-age 另有 3600s 检查,作用对象不同) | dominant=high_volatility → 引擎 REGIME_UNSUPPORTED(fail-closed 现状) | **推荐候选**:同源、确定性、measured 管线内、零新语义;probability 阈值策略需 owner 裁决(当前无阈值——直接用 dominant) |
| R2:AnalyzeResult.regime(即 R1 经 state 传递的结果) | factory.py:1086 | 同 R1 | 多经一层 state 透传 | 与 R1 等价,R1 为直接形式 |
| R3:layer7 regime_label 持久化标签 | regime_label.py(独立存储) | 标签写入时点 | 与决策时快照解耦;生命周期不同 | 不推荐作为决策时权威(时间绑定不匹配) |
| R4:UNKNOWN/保持 fail-closed | — | — | — | regime 未裁决前的现状;引擎 REGIME_UNSUPPORTED 已固化 |

## 3. 尚缺证据 / 需用户裁决的具体问题

1. 是否接受 R1(RegimeEngineV3 dominant)为权威 regime 来源?
2. `regime_probability` 是否需要阈值策略(当前:无阈值,直接取 dominant)?
3. high_volatility 的处理:维持 REGIME_UNSUPPORTED fail-closed,还是定义映射(属策略语义,建议维持现状)?
4. MarketContext.regime 与 MarketContext.timestamp 的绑定声明(as-of = captured_at)是否认可?

## 4. 未裁决前

- 允许:coordinator/producer/gate 全部既有测试与实现(不消费 regime 权威声明);显式传入 regime 的测试(标注 test-input)。
- 禁止:把任何来源标记为权威;启用真实数据流的 regime 消费。
