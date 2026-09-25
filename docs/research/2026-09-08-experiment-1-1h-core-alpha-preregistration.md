# Experiment 1 — 1H Core Alpha Research Pre-Registration

- Date (UTC): 2026-09-08
- HEAD: `c18d5fa`
- Phase: 9 — RESEARCH / DESIGN / OFFLINE VALIDATION ONLY
- Status: PRE-REGISTERED BEFORE RESULT COMPUTATION

> 规则先于结果。本文件在运行任何 strategy 结果前锁定研究设计。

---

## 1. Research Objective

回答：

> 对 SigForge 日内/小时级目标（expected holding 2–12H），在 Binance USDT-M
> Futures 上，1H OHLCV 是否存在扣除 fee/slippage/funding 后仍成立的、OOS 与
> 参数稳定性检验下可重复的 Alpha？

本阶段不实现 15m entry、不实现 4H layer、不进入 Mainnet。

## 2. Hypothesis (candidate, rejectable)

H1：1H observation clock 上存在 net-positive 的规则型 Alpha（momentum /
trend / mean-reversion / breakout 至少一类）。

H2：预测 horizon 4H 或 12H 比 1H 有更好的 net signal-to-noise。

H3：4H regime conditioning 相对无条件的 1H Alpha 提供 incremental value。

所有 H 可被数据拒绝。

## 3. Data Universe

```text
Primary series: SOL/USDT 1H, Binance USDT-M Futures (FAPI), keyless REST
File: data/production_alpha/sol_usdt/raw/klines_1h.csv
Rows: 51,892 hourly bars
Range: 2020-09-14T07:00Z .. 2026-08-16T10:00Z (bar open time)
Funding: data/production_alpha/sol_usdt/raw/funding.csv
         (8h funding timestamps, 6,564 rows, same range)
Open interest: 500 hourly rows (2026-07-26..2026-08-16) — NOT used in this round
```

Universe limitation：

- 只有 SOLUSDT 有 repo 内 6 年 1H futures 数据。
- BTC/ETH 1H 同长度本地数据不存在；不得伪造扩展 universe。
- 单 symbol survivorship/selection bias 记录为 limitation，不在本轮内消除。
- 4H/19-symbol 面板存在（r3_window / cryptohftdata），但那是另一个 clock；
  本轮只在 SOL 1H 上做 1H core alpha 初筛。

## 4. Data Quality Audit（先于结果）

脚本对 klines 执行并记录：

- timestamp ordering 与 duplicate count
- expected vs actual bar count（1H grid，UTC）
- missing bar count 与 missing 分布（连续 gap 最大长度）
- OHLC validity：high >= max(open,close), low <= min(open,close)
- volume >= 0 & quote_volume >= 0
- close_time - open_time == 3600000ms
- funding timestamp alignment to 8H grid

若 SOL 1H 数据存在无法解释的严重 gap/duplicate/OHLC invalid，研究标记
`DATA_QUALITY_FAIL` 并可拒绝 H1–H3（不伪造、不插值）。

## 5. Timeframe & Split

```text
Observation clock: 1H
Regime clock:      4H（由 1H 聚合，禁止 look-ahead：只使用 <= t 的 bars）
Entry clock:       1H close（close-based execution；本轮不做 15m）

TRAIN:      2020-09-14T07:00Z <= t < 2025-01-01T00:00Z
VALIDATION: 2025-01-01T00:00Z <= t < 2026-01-01T00:00Z
OOS:        2026-01-01T00:00Z <= t <= 2026-08-16T10:00Z
```

TRAIN/VALIDATION 用于观察参数面；OOS 不参与任何选择（只报告）。

## 6. Forward Horizons

固定研究 `H ∈ {1, 4, 12}`（小时）。若 H=1/4/12 均失败，可报告 2/6/24 为
future research candidate，但**不在本轮事后追加**。

Label（close-based）：

```text
ret_H(t) = close[t+H] / close[t] - 1
```

Non-overlap sampling：

- 对 horizon H，entry rows 每隔 H bars 取一个（`step=H`）。
- 每笔 trade 从 bar t close 进入，t+H close 退出。
- 这样 trade returns 近似 non-overlapping；方向性 per-trade 是独立观测的近似。

## 7. Feature Families & Fixed Parameter Grids

所有 feature 只使用 bar close/volume/OHLC up to `t`（无未来信息）。

### A. Momentum

```text
lookback Lm ∈ {6, 24, 48, 96}
signal = sign(close[t]/close[t-Lm] - 1)
```

### B. Trend (moving average)

```text
(fast, slow) ∈ {(12, 48), (24, 96), (24, 168), (48, 168)}
signal = +1 if close[t] > MA_slow(t) else -1
（也记录 MA_fast > MA_slow 的变体作为 surface 辅助信息）
```

### C. Mean Reversion (z-score)

```text
lookback Lr ∈ {24, 48, 96}
z = (log(close[t]/close[t-Lr]) - mean_lr) / std_lr   # rolling mean/std over Lr
threshold τ = 0.5
signal = -1 if z > τ else (+1 if z < -τ else 0)
```

### D. Breakout

```text
lookback Lb ∈ {24, 48, 96}
ref_high = max(high[t-Lb+1 .. t-1]); ref_low = min(low[...])
signal = +1 if close[t] > ref_high else (-1 if close[t] < ref_low else 0)
```

### E. Volatility condition（应用于 A–D 后再检查一次）

```text
RV = std of log returns over trailing 24H or 168H
vol regime = RV > rolling median of RV over 1008H ?
```

本轮只做探索性报告：对每一候选 family 的 `best-by-validation` 配置，报告
high/low vol 分组 net per-trade；不把 vol filter 加入 acceptance 主判据。

## 8. Baselines

```text
B0 Buy & Hold（同期 SOLUSDT 总收益/年化）
B1 Random reference：方向随机、频率匹配（bootstrap 10,000 paths，per horizon）
B2 Momentum（Lm=24）
B3 Trend（fast=24, slow=96）
B4 Mean reversion（Lr=48, τ=0.5）
B5 Breakout（Lb=48）
```

## 9. Cost Model

```text
Taker fee:   5 bps / side（0.0005 × notional）
Slippage:    2 bps / side（0.0002；保守 close-based 预估）
Round trip: 14 bps
Funding:     使用真实 funding series；位置每跨越一个 8h funding timestamp
             计一次：long 支付 funding_rate，short 收取（符号随 convention）。
             funding cost 逐 trade 累加并计入 net。
```

成本阶梯报告：

```text
Gross → Fee → Fee+Slippage → Fee+Slippage+Funding
```

## 10. Evaluation Metrics

Per family/parameter/period/horizon：

```text
n_trades
trades/day
mean & median net per-trade return
directional accuracy（sign match）
total net return
annualized net return（按 horizon 每年 bar 数折算）
Sharpe（non-overlap trade returns 年化）
max drawdown（cumulative net）
profit factor
avg/median gross funding cost per trade
parameter surface（全部网格，不只 best）
```

## 11. Statistical & Robustness Protocol

- OOS 数据不参与选择；主判据为 VALIDATION。
- Parameter stability：只报告“neighborhood-median”，不把单个峰值当作 edge。
- Time stability：把 OOS（2026）再按市场阶段分段报告（分段不用于选择）。
- Random reference B1 bootstrap 提供 p-like bound（per horizon）。
- Overlap/serial correlation：用 non-overlap sampling 为主；重叠 horizon 只做
  supplementary（不用于 acceptance）。

## 12. 4H Regime Incremental Value

Model A = 1H Alpha（B2/B3 代表）

Model B = 1H Alpha gated by 4H trend regime：

```text
4H bars 由 1H 聚合（open first / high max / low min / close last，时间戳=4H open）
regime = sign(close4h[t4] / close4h[t4-24] - 1)   # 24×4H = 4 天趋势
entry allowed only when regime sign == signal sign；否则 flat
```

比较 net Sharpe/return/turnover/drawdown/OOS；要求：

- incremental value 必须在 VALIDATION 与 OOS 都为正且可解释；
- 否则不保留 4H layer（结论 `NEUTRAL/NEGATIVE`）。

## 13. Acceptance / Failure Criteria

候选 Alpha 进入“可推荐”的条件（全部满足）：

1. VALIDATION mean net per-trade > 0（fee+slippage+funding 后）
2. OOS mean net per-trade > 0
3. Parameter neighborhood（±1 grid step）median net > 0
4. Directional accuracy > 50%（VAL）
5. Trades >= 200（TRAIN+VAL 合计）
6. 无 known look-ahead / data leakage
7. 与 B1 random bootstrap 相比非平凡

不满足 → `EXPERIMENT 1 = FAILED / INCONCLUSIVE`（有效结论）。

## 14. Research-Only Artifacts

新增（本文件先声明范围）：

```text
scripts/research/experiment1_1h_alpha.py
    purpose: 只读 SOL 1H futures + funding，执行 pre-registered grids/backtest
    why research-only: 不 import sigforge production runtime；不写 execution/
    governance/ledger；只读写 data/experiment1_research/
    isolated: scripts/research/ + data/experiment1_research/ + docs/research/

data/experiment1_research/audit.json
data/experiment1_research/results.json
```

不新增 production runtime path。

## 15. Experiment 0 Immutability

- exp-0 definition/evidence/fingerprint/source binding 不读取为可写、不修改。
- exp-0 ledger 保持原样。
- 本研究使用新 namespace `experiment1_research`。

## 16. Decision Tree

```text
1H robust net edge?
  ├─ YES → 4H regime incremental test
  │         ├─ positive → Architecture A candidate
  │         └─ neutral  → 1H-only candidate
  └─ NO  → 1H hypothesis rejected/inconclusive
```

15m entry timing 不在本轮实现/研究。
