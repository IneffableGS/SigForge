# Experiment 1B — Multi-Symbol 1H Alpha Generalization Results

- Date (UTC): 2026-09-08
- HEAD: `c18d5fa`
- Phase: 9.1B — 1B-1 Multi-Symbol Replication + 1B-2 Cross-Symbol Analysis
- Status: **INCONCLUSIVE / NO ROBUST EDGE**（简单 1H families 未跨 BTC/ETH/SOL 泛化）

Pre-registration: `docs/research/2026-09-08-experiment-1b-multisymbol-preregistration.md`
Results JSON: `data/experiment1b_research/results.json`

## 1. Data & Quality

```text
BTCUSDT / ETHUSDT：FAPI 1H klines + funding（research download）
SOLUSDT：production_alpha artifact（复用，未改写）
Common window: 2020-09-14T07:00Z .. 2026-08-16T10:00Z

Rows per symbol: 51,892
Missing / duplicates / OHLC invalid / non-interval duration: 0 per symbol
Funding duplicates: 0 per symbol
BTCUSDT DATA QUALITY = PASS
ETHUSDT DATA QUALITY = PASS
SOLUSDT DATA QUALITY = PASS
```

## 2. Exact Replication

参数与 Experiment 1 完全一致：Momentum L∈{6,24,48,96}；Trend pairs；Z-score
τ=0.5；Breakout L∈{24,48,96}；Horizons {1,4,12}；non-overlap；fixed calendar
TRAIN/VALIDATION/OOS；cost = 14bps round trip + realized funding。

## 3. Cross-Symbol Summary（net of costs）

代表性矩阵（mean net/trade，V=Validation 2025，O=OOS 2026-01..08）：

| Family | H | BTC V / O | ETH V / O | SOL V / O |
| --- | --- | --- | --- | --- |
| momentum_24 | 4 | -0.16% / -0.13% | -0.14% / -0.14% | -0.18% / -0.14% |
| trend_24_96 | 4 | -0.18% / -0.13% | -0.18% / -0.13% | -0.15% / -0.14% |
| zscore_24 | 12 | +0.01% / -0.11% | -0.08% / -0.01% | +0.03% / +0.06% |
| zscore_48 | 12 | -0.06% / -0.11% | +0.01% / -0.04% | +0.05% / +0.03% |
| zscore_96 | 12 | -0.00% / -0.09% | -0.10% / -0.09% | -0.02% / -0.01% |
| breakout_48 | 4 | -0.15% / -0.09% | +0.04% / +0.15% | -0.08% / +0.03% |
| breakout_96 | 4 | -0.13% / -0.13% | +0.16% / -0.30% | +0.02% / -0.33% |

Positive cells are isolated and never replicated across ≥2 symbols with both
Validation>0 and OOS>0:

- `zscore_24@12`：SOL both positive；BTC VAL positive/OOS negative；ETH both negative
- `zscore_48@12`：SOL both positive；ETH VAL positive/OOS negative；BTC both negative
- `breakout_48@4`：ETH both positive；SOL VAL negative/OOS positive；BTC both negative

结论：**没有任何 family×horizon 达到 ≥2 symbol 的 VAL+OOS 双正**。

## 4. Parameter Stability

唯一看似可持续的 SOL `zscore_24/48/96 @12H` neighborhood：

```text
VAL: +0.00031 / +0.00050 / -0.00024
OOS: +0.00064 / +0.00035 / -0.00015
```

neighborhood 不单调、96 lookback 转负 → 单点性/不稳健。

## 5. Regime / Time Stability（OOS halves）

| Family/H | Symbol | 2026 H1 net | 2026 H2 net |
| --- | --- | --- | --- |
| zscore_48@12 | SOL | +0.085% | -0.132% |
| zscore_48@12 | ETH | +0.037% | -0.129% |
| zscore_48@12 | BTC | -0.106% | -0.188% |
| breakout_48@4 | ETH | -0.284% | +0.614% |

正结果集中在某一半期；无跨 regime 稳定信号。

## 6. Beta Diagnostic

1H log-return correlation（common 51,891 obs）：

```text
BTC–ETH 0.836
BTC–SOL 0.641
ETH–SOL 0.679
```

结论：symbols 高度相关；任何 symbol-specific 正 cell 无法由 beta attribution
解释为可泛化 edge。

## 7. Multiple Testing Disclosure

Tested cells = 3 symbols × 14 family-params × 3 horizons × 3 periods。Full grid
在 `results.json` 中。Positive-VAL+OOS cell count 为个位数且不 cross-symbol；
positive cell rate 不高于 multiple-testing 偶然预期。不做 best-of 声明。

## 8. Conclusion

```text
EXPERIMENT 1B STATUS: INCONCLUSIVE / NO ROBUST EDGE
UNIVERSE: BTCUSDT / ETHUSDT / SOLUSDT（Binance USDT-M Futures 1H）
DATA QUALITY: PASS（all three）
CROSS-SYMBOL GENERALIZATION: NONE
BEST FAMILY: NONE
BEST HORIZON: NONE
NET OF COSTS: NOT POSITIVE
OUT-OF-SAMPLE: NOT ROBUST
PARAMETER STABILITY: NOT ESTABLISHED
REGIME STABILITY: NOT ESTABLISHED
4H REGIME: DEFER
15m ENTRY: DEFER
ML/AI: DEFER
RECOMMENDED NEXT RESEARCH: 1B-3 broader features only after new Human Gate
EXPERIMENT 0: KEEP / IMMUTABLE
PHASE 8.1C: HOLD
```

### Answers

- Q1 replication：**无**
- Q2 consistent family：**无**
- Q3 stable horizon：**无**
- Q4 symbol-specific alpha：仅 SOL zscore@12H 具弱单 symbol 迹象，但 neighborhood
  与 regime 不稳 → 不足以 claim
- Q5 generalized crypto alpha：**否**
- Q6 net of costs：**否**
- Q7 OOS：**否**
- Q8 parameter stability：**否**
- Q9 regime stability：**否**
- Q10 broader feature research：是，值得作为 1B-3 候选，但需新 Human Gate

## 9. Future Research Candidates（仅列，不实施）

```text
1B-3 Broader features: volume/volatility/funding/OI/basis/regime
1B-4 Cross-sectional: relative momentum / strength / beta-adjusted ranking
1B-5 ML/AI: only after sufficient universe + strict OOS + multiple-testing control
```

## 10. Artifacts / Verification

```text
research-only:
  docs/research/2026-09-08-experiment-1b-multisymbol-preregistration.md
  docs/research/2026-09-08-experiment-1b-multisymbol-results.md
  scripts/research/experiment1b_multisymbol.py
  data/experiment1b_research/raw/*.csv
  data/experiment1b_research/audit.json
  data/experiment1b_research/results.json

Production code changed: NO
Experiment 0 / evidence / source binding changed: NO
Layer5 / OMS / execution / governance / registry changed: NO
Mainnet listener / --once / trading / propose / confirm / order / execute / submit: NO
Push/PR: NO
```

立即 STOP。NEXT HUMAN GATE：

```text
AUTHORIZE EXPERIMENT 1B-3 BROADER FEATURE RESEARCH
或 AUTHORIZE CLOSE 1H RULE-BASED LINE
```
