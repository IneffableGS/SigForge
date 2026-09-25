# Experiment 1 — 1H Core Alpha Research Results

- Date (UTC): 2026-09-08
- HEAD: `c18d5fa`
- Phase: 9 — RESEARCH / DESIGN / OFFLINE VALIDATION ONLY
- Status: **INCONCLUSIVE — no robust net edge demonstrated for pre-registered
  simple 1H rule-based families on SOLUSDT**

Pre-registration: `docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md`
Results data: `data/experiment1_research/results.json`
Research-only code: `scripts/research/experiment1_1h_alpha.py`

---

## 1. Research Objective

确定 1H clock 上是否存在扣除 fee/slippage/funding 后仍稳健的规则型 Alpha。

## 2. Current Hypothesis

H1/H2/H3（1H alpha 存在、4H/12H horizon 更优、4H regime 有增量）均为候选假设，
允许被拒绝。

## 3. Data Universe

```text
SOL/USDT 1H Binance USDT-M Futures (FAPI)
51,892 hourly bars: 2020-09-14T07:00Z .. 2026-08-16T10:00Z
6,564 funding rows（8H grid）
```

Universe limitation：仅 SOL 有 6 年 1H futures；BTC/ETH 1H 无本地同长度数据；
单 symbol survivorship/selection bias 无法在本轮排除。

## 4. Data Quality

```text
expected rows           = 51892
actual rows             = 51892
missing bars            = 0
duplicates              = 0
max gap                 = 1h（连续）
OHLC invalid            = 0
non-interval durations  = 0（Binance close_time = end-1ms 已正确判定）
funding duplicates      = 0
```

数据质量 PASS。

## 5–7. Pre-registration / Taxonomy / Horizons

按 pre-registration 锁定执行：

- Families：momentum（6/24/48/96）、trend（MA pairs）、z-score mean reversion
  （24/48/96, τ=0.5）、breakout（24/48/96）
- Horizons：1H / 4H / 12H（non-overlap sampling）
- Splits：TRAIN 2020–2024、VALIDATION 2025、OOS 2026-01..08

## 8. Baselines

- B0 buy-and-hold：SOL 同期正收益，但与 directional per-trade 成本结构不可比
- B1 random reference（10,000 paths）：per-trade mean net ≈ **-0.14%**，
  positive-path fraction ≈ 0（1H/4H），12H 少数正路径（~9–13%）
- B2–B5 即 momentum/trend/mean-reversion/breakout 简单配置，作为本表

结论：任何策略必须显著超过“随机方向 + 成本”的 ~-0.14%/trade 基线。

## 9. Cost Model

```text
fee 5bps/side + slippage 2bps/side = 14bps round trip
funding: realized 8h rates per position
```

## 10–12. Results Summary（net of costs）

代表性结果（mean net per-trade；T/V/O = TRAIN/VALIDATION/OOS）：

| family | H | T n | T net | V n | V net | V acc | O n | O net | O sharpe |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| momentum_24 | 4 | 9413 | -0.16% | 2190 | -0.18% | 50.0% | 1364 | -0.14% | -5.0 |
| trend_24_96 | 4 | 9395 | -0.09% | 2190 | -0.15% | 50.0% | 1364 | -0.14% | -5.0 |
| zscore_24 | 12 | 3140 | -0.16% | 730 | +0.03% | 48.7% | 454 | +0.06% | 0.84 |
| zscore_48 | 12 | 3140 | -0.21% | 730 | +0.05% | 50.8% | 454 | +0.03% | 0.46 |
| zscore_96 | 12 | 3140 | -0.19% | 730 | -0.02% | 50.4% | 454 | -0.01% | -0.19 |
| breakout_48 | 4 | 9419 | -0.40% | 2190 | -0.08% | 59.8% | 1364 | +0.03% | 0.65 |
| breakout_48 | 12 | 3140 | -0.01% | 730 | -0.17% | 64.7% | 454 | -0.41% | -3.7 |
| momentum_24_4hregime_gated | 12 | 3140 | -0.02% | 730 | -0.17% | 50.7% | 454 | -0.05% | -0.58 |
| trend_24_96_4hregime_gated | 12 | 3136 | +0.07% | 730 | -0.16% | 50.4% | 454 | -0.14% | -1.7 |

观察：

- Momentum/trend 在所有 horizon 基本全为净负。
- Z-score 12H 在 VAL/OOS 出现极小正值，但 neighborhood 面不单调
  （zscore_24/48/96 交替），directional accuracy ≤ ~51%，且仅略高于随机
  baseline 的 95% 区间上沿；不满足参数稳定性与效应量要求。
- Breakout 只在单参数/单 horizon 上 OOS 为正，VAL 为负，属不稳定。
- 4H regime gating 没有提供 incremental value；多数 gated 配置更差或持平。

## 13. Robustness / Overfitting

- 没有任何 family 满足“VAL net > 0 且 OOS net > 0 且 neighborhood median > 0”。
- 参数面以平滑负值为主，个别正 cell 孤立 → overfitting risk 对本轮规则型
  结果的意义有限，因为并没有 claim 任何正 edge。
- 单 symbol 限制意味着跨 symbol 稳健性未测试。

## 14. 4H Regime Incremental Value

```text
4H REGIME INCREMENTAL VALUE: NEGATIVE / NEUTRAL（无一致增益）
```

Model A vs B 对比未显示 4H gating 提升 net Sharpe/return；不保留 4H layer。

## 15. Limitations

- Universe：仅 SOLUSDT 1H futures；BTC/ETH 1H 同长度数据缺失。
- 简单规则型 feature 不包含 order-flow/跨币种/更大 lookback 的多元 alpha。
- OOS 为 2026-01..08 单段；SOL 单币种历史可能含 regime 偏差。
- Cost/slippage 为固定假设；close-based 无 intra-bar execution 模型。

## 16. Conclusion

```text
EXPERIMENT 1 STATUS: INCONCLUSIVE / FAILED
（pre-registered simple 1H rule-based families on SOLUSDT do NOT demonstrate
 robust net-of-cost, out-of-sample alpha）

RECOMMENDED CORE ALPHA TIMEFRAME: 1H（保留为 hypothesis，未验证）
RECOMMENDED PREDICTION HORIZON:   未确定（4H/12H 未显示稳健优势）
RECOMMENDED CORE ALPHA TYPE:       NONE（当前 evidence 不支持 momentum/
                                   trend/mean-reversion/breakout 任一类）
4H REGIME INCREMENTAL VALUE:       NEUTRAL / NEGATIVE
15m ENTRY TIMING:                  DEFER（1H baseline 无净 edge，无 basis 测试 15m）
NET OF COSTS:                      NOT POSITIVE
OUT-OF-SAMPLE:                     NOT ROBUST
ROBUSTNESS:                        NOT ESTABLISHED
OVERFITTING RISK:                  N/A for claims（无正向 claim）；future research 需
                                   multi-symbol + pre-registration
RECOMMENDED NEXT ARCHITECTURE:     1H-only hypothesis remains open;
                                   next research should test broader feature space
                                   & multi-symbol 1H data before any 4H/15m layering
PHASE 8.1C:                        HOLD
EXPERIMENT 0:                      KEEP / IMMUTABLE
```

### Answers

- Q1 1H 是否适合 Core Alpha Clock：**尚未证明；保留 hypothesis**
- Q2 最佳 horizon：**未确定（无稳健证据）**
- Q3 Alpha 类型：**无**
- Q4 Net of costs：**否**
- Q5 OOS：**否**
- Q6 regime stable：**否（且 4H gating 无增益）**
- Q7 4H incremental：**否/中性**
- Q8 15m entry：**DEFER**
- Q9 架构：**当前应保持 1H-only research hypothesis，不实施 4H/15m layer**
- Q10 是否具备进入下一 Human Gate：**不进入 Mainnet/execution；仅可进入下一轮研究**

## 17. Recommendation

```text
1. HOLD 5m/30s listener（同 PHASE 8.1C）。
2. 不推进 4H/15m implementation。
3. 下一步 Human Gate：
   AUTHORIZE EXPERIMENT 1 NEXT RESEARCH ROUND（multi-symbol 1H data acquisition +
   broader/feature/ML study + cross-sectional universe），
   或 AUTHORIZE CLOSE EXPERIMENT 1 1H-HYPOTHESIS LINE
4. Experiment 0 保持 immutable。
```

## 18. Verification

```text
Production code changed:  NO
Experiment 0 changed:     NO（definition/evidence/source binding untouched）
Layer5/OMS/governance/registry changed: NO
Listener / --once:        NO
Trading/propose/confirm/order/execute/submit: NO
Push/PR:                  NO
New research-only artifacts:
  docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md
  docs/research/2026-09-08-experiment-1-1h-core-alpha-results.md
  scripts/research/experiment1_1h_alpha.py
  data/experiment1_research/audit.json
  data/experiment1_research/results.json
```

研究脚本只读写 `data/experiment1_research/`，不 import production runtime，
不写 execution/governance/ledger。
