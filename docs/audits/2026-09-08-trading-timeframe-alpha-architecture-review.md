# SigForge Trading Timeframe & Alpha Architecture Review

- Date (UTC): 2026-09-08
- HEAD: `c18d5fa`
- Phase: 8.2 — RESEARCH / ARCHITECTURE REVIEW ONLY
- Status: REVIEW COMPLETE — NO IMPLEMENTATION

---

## 1. Executive Summary

SigForge 的目标是**日内、小时级交易**，不是秒级/分钟级微观交易。当前 Experiment 0
（`SOLUSDT 5m / MA5/MA20 / 30s polling / 30min max-hold`）是一次成功的
**infrastructure validation**，不是系统级 trading/alpha timeframe 的最终答案。

推荐架构（阶段性目标）：

```text
Core Regime Timeframe   = 4H
Core Alpha Timeframe    = 1H
Entry Timing Timeframe  = 15m
Monitoring / Polling    = event-driven near candle close (+ low-frequency heartbeat / status poll)
Strategy Evaluation     = 1 per new 1H closed candle（不随 30s poll 重复评估）
Expected Holding Period = 数小时至日内（约 2–12 小时，含 funding boundary 管理）
Execution Frequency     = 低频（目标每天 0–4 次方向性 entry/exit）
```

这不是“把 5m 改成 1H”的机械替换，而是先回答“目标持仓周期需要什么时间尺度的信息”，
再让 4H（regime）、1H（core alpha）、15m（entry timing）各司其职。

关键结论：

1. `5m MA5/MA20` 表达的是 ~25min/100min 均线关系，介于 micro-trend 与 short-term
   momentum 之间，噪声敏感；它适合验证基础设施，不适合作为 SigForge core alpha。
2. `30s polling` 对 5m 已是“高频观察”，对 1H+ alpha 是**过度轮询**；应改为
   “candle-close 附近的 event-driven/scheduled evaluation + 低频 heartbeat”。
3. Experiment 0 证据必须保持不可变；5m listener 不应成为长期生产模式。
4. 建议 **HOLD PHASE 8.1C**（不启动 5m/30s real continuous listener），先把
   1H+4H 时间尺度问题研究/验证清楚。

---

## 2. Current State

已完成：

- `8.1B-1` root cause：shared `binance_futures_ohlcv` fallback 容器内 spot-vision
  排第一，导致实际 source 为 spot。
- `8.1B-2` Experiment-0-local futures-only override：actual source =
  `binance_futures_ohlcv`。
- `8.1B-3` 一次 REAL MAINNET `--once` observation：HOLD，evidence persisted，
  zero execution side effect。

当前 Experiment 0 定义（frozen）：

```text
symbol            = SOLUSDT
timeframe         = 5m
strategy          = ma-cross-5-20 / v1
ma_fast/slow      = 5 / 20（5m bar → 25min / 100min）
max_holding       = 1800s（30min）
polling           = 30s（watch CLI）
source            = Binance USDT-M Futures OHLCV（override 后）
```

仓库当前不存在“5m 是正确交易 horizon”的正式验证依据（见 §12/§18）。

---

## 3. First-Principles Model

因果链：

```text
Trading Objective
  → Expected Holding Period
  → Market Regime
  → Alpha Horizon
  → Signal Frequency
  → Entry Timing
  → Execution Timing
  → Monitoring Frequency
  → Data Requirements
```

每一层：

1. **Trading Objective**：日内/小时级，持有数十分钟至数小时，日内完成；不为
   秒级价差、微观结构 alpha 服务。
2. **Expected Holding Period**：2–12 小时。这决定了“信号需要预测未来多久”，
   而不是“K 线多快更新”。
3. **Market Regime**：日内/数日尺度 regime（trend/range/vol regime）应使用比
   holding period 更慢的观测尺度（4H–1D），避免把 noise 当 regime。
4. **Alpha Horizon**：若 hold 2–12h，alpha 的预测 horizon 应约等于
   1H–4H forward return；candle timeframe 只是 observation clock，不一定要等于
   horizon。
5. **Signal Frequency**：一天 6–24 个决策点（1H = 24/day；4H = 6/day）足够；
   不需要每 5 分钟产生决策。
6. **Entry Timing**：在 core signal 决定方向后，用 15m–30m 找“可接受的价格窗口/
   确认”，而不是用 5m 微观抖动。
7. **Execution Timing**：market/limit 在低频下执行即可；无需秒级抢占。
8. **Monitoring Frequency**：只在“新 closed candle 可能改变状态”时评估；
   其余时间做 heartbeat/status，不是 full strategy scan。
9. **Data Requirements**：1H/4H OHLCV + funding + volatility/regime proxies；
   15m 用于 entry confirmation。Microstructure/order-flow 可作为未来附加因子，
   但不应成为 core clock。

推论：**Core Alpha Clock 应选择能匹配预期持有周期的观测尺度，而不是数据
更新的最小尺度。**

---

## 4. Timeframe Comparison

### 4.1 仓库实际支持（reality）

```text
application/timeframe.py VALID_TIMEFRAMES = 1m, 5m, 15m, 1h, 4h, 1d
public_binance _INTERVAL_MAP           = 1m, 5m, 15m, 1h, 4h, 1d
experiments/data_adapter INTERVAL_MS_BY_TIMEFRAME = 5m only
settings.ui.timeframes                  = 1m, 5m, 15m, 1h, 4h, 1d
```

30m、2H 目前不是 repo 原生 REST map 的 first-class timeframe（ccxt fallback
可支持更多，但主要路径需要扩展）。因此 30m/2H 候选在实施前需要加 map/validation
（只读结论；本阶段不改）。

### 4.2 定性比较

| Timeframe | Market noise | Signal stability | False signal | Trend persistence | Alpha half-life | Expected holding |
| --- | --- | --- | --- | --- | --- | --- |
| 1m | 极高 | 低 | 高 | 低 | 分钟级 | 不适合目标 |
| 5m | 高 | 中低 | 高 | 低–中 | ~30–60min | micro/short |
| 15m | 中高 | 中 | 中 | 中 | ~1–3h | entry timing |
| 30m | 中 | 中 | 中低 | 中 | ~2–4h | 可用但非最优 |
| 1H | 中 | 高 | 中低 | 中高 | ~3–12h | 日内核心 |
| 2H | 中低 | 高 | 低–中 | 高 | ~6–24h | 日级 |
| 4H | 低–中 | 很高 | 低 | 很高 | ~12–48h | regime/trend |
| 1D | 低 | 很高 | 低 | 很高 | 天级 | 不适合日内 |

### 4.3 操作/成本维度

| Dimension | 1m | 5m | 15m | 30m | 1H | 2H | 4H | 1D |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Observations/day | 1440 | 288 | 96 | 48 | 24 | 12 | 6 | 1 |
| Backtest samples（60d） | 86400 | 17280 | 5760 | 2880 | 1440 | 720 | 360 | 60 |
| Overfitting risk | 极高 | 高 | 中 | 中 | 中低 | 中低 | 低 | 低（样本少） |
| Fee/slippage sensitivity | 极高 | 高 | 中 | 中 | 低 | 低 | 低 | 低 |
| Execution urgency | 秒级 | 分钟 | 分钟–15m | ≤30m | ≤1H | ≤2H | ≤4H | 低 |
| Evidence volume (1yr) | 525k | 105k | 35k | 17.5k | 8.7k | 4.4k | 2.2k | 365 |
| Microstructure sensitivity | 极高 | 高 | 中 | 中 | 低 | 低 | 低 | 低 |
| ML/AI suitability | 高（噪声大） | 中 | 中 | 中 | 高 | 中 | 中（样本少） | 低 |
| Rule-based interpretability | 低 | 中低 | 中 | 中 | 高 | 高 | 很高 | 很高 |

注：sample 数量用“过去 N 天 × 每天 bar 数”示意，不代表有效独立样本
（需按 horizon/overlap purge 后计算）。

---

## 5. Polling Frequency Analysis

### 5.1 四种 Frequency 必须先区分

```text
DATA POLLING FREQUENCY        = 我们多久向数据源请求一次（当前 watch loop 30s）
CANDLE / MARKET DATA FREQUENCY= K 线本身的时间尺度（5m/15m/1H/4H）
STRATEGY EVALUATION FREQUENCY = 策略多久产生一次新 decision
EXECUTION FREQUENCY           = 实际下单频率
```

关系：

- Candle frequency 决定“什么时候出现新的信息完整点”（close）。
- Polling 只决定“我们多快发现 close 完成”，不增加信息。
- Strategy evaluation 应在每个新 close 后做一次；同一 close 重复 evaluate
  是无信息量的（应去重）。
- Execution 只在 strategy 状态改变或 exit 条件触发时发生，与 polling 无关。

### 5.2 30s polling 在每根 candle 生命周期内的次数

```text
5m  → 300s/30s  = 10 polls/candle
15m → 900s/30s  = 30 polls/candle
30m → 1800s/30s = 60 polls/candle
1H  → 3600s/30s = 120 polls/candle
2H  → 7200s/30s = 240 polls/candle
4H  → 14400s/30s = 480 polls/candle
```

当前实现有 cache TTL 90s，所以实际 fresh API fetch 约每 90s 一次，不是每 30s；
但“每 30s wakeup”本身仍发生。

### 5.3 每 30s 检查一次对 1H alpha 是否过度轮询？

**是，信息价值很低。**

- 每根 1H candle 只有一次真正新的 close；120 次 polling 中约 119 次拿到的是
  同一根未完成 candle 或 cache 数据。
- API load / rate limit / 网络 failure surface 不必要地放大。
- 对 1H alpha，candle-close detection 不需要 30s 精度；30s 延迟只影响
  “下单时刻与 close 的距离”，而 1H 策略 entry urgency 通常 ≤ 数分钟。
- 若目标是“close 后尽快决定”，可以在每根 candle close 后触发一次 fetch
  （event-driven / 对齐到 boundary），配合低频 heartbeat 状态检查即可。
- 30s polling 的价值上限 = 检测到 close 的延迟从 ~90s（cache TTL）降到 ~30s；
  对 1H–4H alpha，这不构成可交易优势。

结论：**对 1H/4H core alpha，30s polling 是过度轮询；推荐“boundary-triggered
evaluation + ≤1min–5min heartbeat”或低频 scheduled check（如每 15m/1H close
后检查）。**

---

## 6. Strategy Evaluation Frequency

推荐：

```text
Core 1H alpha     → 每根 1H close 评估一次（24/day）
Regime 4H         → 每根 4H close 评估一次（6/day）
Entry timing 15m  → 在 1H signal active 的窗口内，每根 15m close 检查一次
                    （最多 4 次/hour，且只有 active 时才做）
```

关键：

- **Evaluation 与 candle identity 去重**（Experiment 0 已经建立的
  `ledger.is_processed(candle_id)` 模式）直接复用。
- 新 1H close 才允许产生新 decision；15m 只负责 entry window 的 timing，
  不独立产生反向 core signal。
- 避免“每 30s 全策略重算”：同一 candle 只算一次，结果入 ledger。

---

## 7. Alpha Horizon Analysis

必须区分：

```text
Observation timeframe（用什么 K 线观察）
Signal timeframe（信号在什么频率产生）
Prediction horizon（预测未来多远）
Holding period（实际持仓多久）
```

它们不必相等：

- 1H candle 的 alpha 可以预测未来 15m / 1H / 4H / 数小时。
- 4H 观测适合 regime 判断，但 regime 信号仍可作用于 1H decision。
- 1H close 产生的 decision 若预测未来 4–12H，holding 可以是 4–12H，
  并横跨 1–2 个 funding boundary（需费用/资金建模）。

推荐研究语义：

```text
Core signal clock = 1H
Signal horizon    = {1H, 4H, 12H} 三档（先验证哪一档有真实 edge）
Holding           = 与 horizon 一致或略短；先不做跨多日持仓
```

不要默认“1H candle → 只持有 1H”。

---

## 8. 5m MA5/MA20 Assessment

5m MA5/MA20 表达：

- MA5（5m）≈ 25 分钟快均线；
- MA20（5m）≈ 100 分钟慢均线；
- crossover 反应的是 25min 对 100min 的动量翻转 → 本质是
  **short-term / intraday micro-momentum crossover**，接近 micro-trend，
  对单根 5m noise 敏感。

当前 Experiment 0 又用 30min max-hold，与 MA20(100min) 的时间尺度并不匹配：
cross 的“慢侧”描述的是 ~100min 结构，却要求 30min 内退出 → 信号与退出
horizon 不自洽。这是把 5m 作为冻结验证策略时可以接受的简化，但不是
system-level alpha 设计。

分类答案：

```text
A. SigForge final Alpha          → NO
B. Experiment 0 Minimal/Frozen   → 已完成
C. Infrastructure validation     → YES（这是它真实完成的角色）
D. Future entry-timing component → 仅当 5m 被用于 1H/15m signal 的确认时，才可能；
                                   不建议作为 core entry
```

---

## 9. Multi-Timeframe Architecture Comparison

### ARCHITECTURE A — 4H Regime + 1H Core Alpha + 15m Entry

- Signal stability：高（core 1H）
- Complexity：中高（三个时钟 + 状态协调）
- Overfitting：中（需要每个 layer 独立验证）
- Data：1H/4H/15m OHLCV + funding + volatility
- Explainability：中高（每层可单独解释）
- Expected holding：2–12H
- Execution：低频、entry window 15m
- Suitability：**推荐（target）**，但应分阶段：先 1H core 验证，再叠 4H regime，
  最后加 15m timing

### ARCHITECTURE B — 1H Core Alpha + 30m Entry

- 比 A 少一层 regime；30m 目前 repo 不原生支持；
- Complexity：中
- Signal stability：高
- Suitability：可接受，但 30m 相对 15m 在 repo 支持与信息增益上无优势；
  若想更低复杂度可选用 A 的“1H-only stage”而不是 30m。

### ARCHITECTURE C — 4H Regime + 1H Alpha + 5m Entry

- Entry 更早/更精确，但 5m 引入微观噪声；
- Execution/slippage sensitivity 上升；
- 若未来有 order-flow 等微观因子，5m 可作为 entry confirm；
- 现阶段不推荐作为默认 entry clock。

### ARCHITECTURE D — Single-Timeframe 1H

- 最低复杂度、最强可解释性；适合作为 Experiment 1 第一步；
- 缺点：无独立 regime filter，无 entry timing；
- Suitability：非常适合作为“验证 1H alpha 是否存在”的 baseline stage。

### ARCHITECTURE E — Single-Timeframe 30m

- 30m 在 repo 原生支持缺失；相对 1H 没有显著架构优势；
- 若未来证据支持 30m alpha，可以再引入；
- Suitability：低优先。

结论：**D → A** 作为推荐路径：先用 D（1H-only）验证 edge，再演进到 A
（4H regime + 1H alpha + 15m timing）。

---

## 10. Crypto Market Considerations

- 24/7：没有传统 overnight gap，但仍有 session/时段波动差异；需要按
  小时/时段做风险与 regime 分析。
- Funding：USDT-M perp 每 8h 结算；若 holding 2–12H，可能跨越 funding；
  选 timeframe/horizon 时必须把 funding cost 纳入 edge 计算。
- Spread/slippage：1H/4H 交易下影响显著低于 5m；15m entry 已足够精细。
- Volatility clustering：4H regime/vol 分桶更适合；1m/5m 会把 clustering
  与 noise 混在一起。
- Liquidation cascades / regime shifts：需要 4H–1D 级别的 regime 状态，
  不是 5m 信号能表达的。
- Weekend/session effects：低流动时段会放大 5m 假信号；1H/4H 信号更稳健。

---

## 11. Future Alpha Compatibility

未来 alpha 类型与推荐 clock：

| Alpha type | Best observation clock | 1H/4H/15m role |
| --- | --- | --- |
| Momentum / trend | 1H–4H | 4H regime + 1H signal |
| Mean reversion | 1H（对日内过度回归） | 1H signal + 15m entry |
| Volatility regime | 4H–1D | 4H regime gating |
| Breakout | 1H–4H | 1H/4H breakout + 15m entry confirm |
| Order-flow / microstructure | 1m–5m tick | 仅 entry timing / confirm，不驱动 core direction |
| Cross-sectional | 1H–4H panel | 与 repo 既有 4H/1H research 一致 |
| ML/AI alpha | 1H–4H features | core clock 1H；避免高频 label 噪声 |
| Ensemble | 1H signals + 4H regime weight | 汇总层 |

推荐 **Core Alpha Clock = 1H**：它兼容 momentum/mean-rev/vol/breakout/ML，
样本量足够（~8.7k/year/symbol），噪声可控，且与 repo 现有 1H/4H research
语言一致。

---

## 12. Repository Reality Check

### Timeframe 定义位置

```text
settings.default_timeframe        = config（experiment0 profile 设 1h）
ExperimentalStrategyDefinition.timeframe = experiments/contracts.py（默认 "5m"）
DataQuery / SnapshotQuery.timeframe = layer1_data/models.py
application/timeframe.py           = VALID_TIMEFRAMES + horizon scaling
```

### Strategy 是否假定 5m？

- `experiments/strategy.py` 本身是 timeframe-agnostic（使用 definition.timeframe +
  snapshot.timeframe 校验，MA period 是参数）。
- 但：
  - `experiments/data_adapter.py` 只支持 5m interval（`INTERVAL_MS_BY_TIMEFRAME`）。
  - `experiments/live_readiness.py` 硬编码 `definition.timeframe != "5m"` → invalid。
  - Experiment 0 definition/CLI/watch 全部绑死 SOLUSDT 5m。

→ 结论：**Experiment 0 是 5m-frozen；strategy producer 本身不是 5m-dependent。**

### DataQuery / MarketDataHub 是否支持多 timeframe？

- DataQuery.timeframe 是自由字符串；MarketDataHub cache topic 含 timeframe。
- 但 Binance REST map / VALID_TIMEFRAMES 只覆盖 1m/5m/15m/1H/4H/1D，
  缺 30m/2H。
- Hub 不限制同一进程对不同 timeframe 分别 fetch；ccxt fallback 可支持更多。

→ L1 已具备 MTF 基础，只缺 interval map 扩展（未来实施项）。

### Snapshot/evidence 是否包含 timeframe？

是：`ExperimentalMarketDataSnapshot.timeframe`、`candle_id(symbol, timeframe,
close_time)`、evidence record.timeframe 均存在 → MTF evidence 天然隔离。

### Strategy interface 是否 timeframe-agnostic？

- Experimental producer：基本 agnostic（参数化 MA & timeframe）。
- 完整 StrategyEngine/decision layer：有 horizon/expiry/max_holding_seconds，
  以小时/秒表达；不硬绑 K 线频率。

### 哪些层已经支持 MTF？哪些会阻碍？

支持：

- L1 hub/DataQuery/cache（subset）
- evidence schema（含 timeframe）
- strategy decision/intent（含 horizon & max_holding_seconds）
- settings/UI timeframe list
- factor/research 面板（已有 1m/4h/1h datasets）

阻碍：

- `experiments/data_adapter.py` 5m-only interval map
- `experiments/live_readiness.py` 5m hardcode
- `experiment0` CLI/definition/ledger 全部 5m/SOLUSDT frozen
- `VALID_TIMEFRAMES` 缺 30m/2H
- Watcher loop 的 30s polling 假设与 5m candle 配套

未来 MTF 不需要新 abstraction：用新的 Experiment definition +
按 candle_id/timeframe 隔离的 evidence + event-driven evaluation 即可。

---

## 13. Recommended Architecture

```text
CORE REGIME TIMEFRAME: 4H
CORE ALPHA TIMEFRAME:  1H
ENTRY TIMING TIMEFRAME: 15m
MONITORING / POLLING:   event-driven near 1H close（boundary + ε）；
                        heartbeat/status 每 1–5min，不跑 full strategy
STRATEGY EVALUATION:    每根新 1H closed candle 一次（4H regime 更新时重算 gating）
EXECUTION:              低频（signal active 时在 15m window 内执行）
```

### 每个 timeframe 负责什么

- **4H**：regime / volatility / funding-window 方向过滤（“这个 regime 下是否
  允许做多/做空/不做”）。
- **1H**：core alpha decision（momentum/trend/mean-rev 的最终 signal）。
- **15m**：entry timing（在 1H signal 有效窗口内选择入场确认/改善价格），
  不产生独立反向 core decision。

### 为什么不是 5m？

5m 噪声高、假信号多、spread/fee 敏感；它的信息半衰期远短于目标持有周期；
仅适合未来 order-flow entry confirm，不适合 core direction。

### 为什么不是 30m？

仓库不原生支持 30m；相对 1H 它不提供独立的 regime 信息，且引入 2× 决策数；
若未来证据支持 30m alpha，再单独验证（不预设）。

### 为什么不是 2H？

2H 比 1H 粗、比 4H 细，落在“无独立角色”的中间地带；repo 也不原生支持；
4H regime + 1H core 已经覆盖 2H 的信息区间。若未来需要减少决策次数，
应直接选 4H core 而不是 2H。

---

## 14. Experiment 0 Disposition

```text
EXPERIMENT 0: KEEP（作为已完成、不可变的 Infrastructure Validation）
```

- 证据 ledger/records 保持 immutable。
- 不 repurpose、不 rewrite、不删除。
- 5m MA5/MA20 保留为“infrastructure validation strategy”历史记录。
- 若未来需要 5m，应新建独立实验（如 order-flow entry timing），
  不修改 exp-0 定义。

---

## 15. PHASE 8.1C Decision

```text
PHASE 8.1C: HOLD
```

不建议现在启动 5m/30s REAL CONTINUOUS OBSERVATION LISTENER：

- 5m MA5/MA20 已被评估为 infrastructure validation，不是 core alpha；
- 30s polling 对目标 1H/4H alpha 是过度轮询；
- 在 1H alpha 未定义/验证前，继续运行 5m listener 只会积累非核心证据。

---

## 16. Risks / Trade-offs

- 推荐 4H+1H+15m 会增加架构复杂度 → 用“分阶段：先 1H-only（D），再演进 A”
  控制风险。
- 1H/4H 样本量小 → 需要独立研究单元、pre-registration、non-overlap 评估。
- 15m entry 可能不带来额外 edge → 先用数据验证；若无增益，退回 close-based
  execution。
- Funding 与 holding 跨 funding boundary → edge 计算必须含 funding。
- 30m/2H 缺失是 repo 能力约束，不是理论障碍。
- 不能仅凭理论选 1H → 下一步是 1H alpha 离线研究（使用 repo 已有 1H/4H
  datasets 或预注册研究单元），以证据确认。

---

## 17. Open Questions

1. 1H core alpha 的预测 horizon 哪一档（1H/4H/12H）有真实 edge？
2. 4H regime 是否提供独立增益（相对无条件 1H signal）？
3. 15m entry timing 相对 1H close market execution 是否有正净收益（扣除
   spread/fee）？
4. 是否应引入 30m/2H 到 `VALID_TIMEFRAMES` 与 Binance REST map？
5. Experiment 1 的 symbol/capital/risk 参数是什么？（另需 Human 决策）

---

## 18. Proposed Next Human Gate

```text
AUTHORIZE EXPERIMENT 1 RESEARCH/DESIGN（1H core alpha, first principle study）
```

建议顺序：

```text
1H alpha 离线/预注册研究（使用 1H/4H datasets + repo research infra）
→ 4H regime gating 验证
→ 15m entry timing 验证
→ 新 Experiment 1 definition & paper E2E
→ 新 Human Gate（real Mainnet observation/execution）
```

---

## Final Conclusions

```text
RECOMMENDED CORE REGIME TIMEFRAME:    4H
RECOMMENDED CORE ALPHA TIMEFRAME:     1H
RECOMMENDED ENTRY TIMING TIMEFRAME:   15m
RECOMMENDED MONITORING / POLLING:     event-driven near 1H close;
                                      heartbeat/status 1–5min; NO 30s full scan
RECOMMENDED STRATEGY EVALUATION:      1 × per new 1H closed candle
RECOMMENDED EXPECTED HOLDING PERIOD:  2–12H（日内）
EXPERIMENT 0:                         KEEP（immutable infrastructure validation）
PHASE 8.1C:                           HOLD
```

> 5m is an experimental choice, not a validated system-level trading horizon.

---

## Verification

```text
Production code changed:  NO
Config changed:           NO
Registry changed:         NO
Governance changed:       NO
Experiment 0 evidence changed: NO
Listener started:         NO
Trading:                  NO
propose/confirm/order/execute: NO
Push/PR:                  NO
Only file added:          docs/audits/2026-09-08-trading-timeframe-alpha-architecture-review.md
```
