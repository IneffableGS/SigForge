# Experiment 1B — Multi-Symbol 1H Alpha Generalization Pre-Registration

- Date (UTC): 2026-09-08
- HEAD: `c18d5fa`
- Phase: 9.1B — 1B-1 Multi-Symbol Replication + 1B-2 Cross-Symbol Analysis ONLY
- Status: PRE-REGISTERED BEFORE RESULT COMPUTATION

> 目标不是找参数，而是测试 Experiment 1 的简单 1H families 是否跨
> BTCUSDT / ETHUSDT / SOLUSDT 可重复。参数与 Experiment 1 完全一致，不改。

---

## 1. Universe & Market

```text
Universe: BTCUSDT, ETHUSDT, SOLUSDT
Market:   Binance USDT-M Futures (FAPI)
Timeframe: 1H OHLCV + 8H funding
```

## 2. Data & Common Window

Primary data：

- SOLUSDT：`data/production_alpha/sol_usdt/raw/klines_1h.csv`（已有，不重写）
- BTCUSDT / ETHUSDT：FAPI 1H klines + funding，research-only 下载到
  `data/experiment1b_research/raw/`

Common window（以 SOL 可用区间为准，避免拼接不兼容数据）：

```text
2020-09-14T07:00:00Z .. 2026-08-16T10:00:00Z
```

若 BTC/ETH 有缺失，pooled 使用三方共同存在的 hourly timestamps
（common-universe comparison）；完整各自 history 只作 supplementary。

## 3. Splits（与 Experiment 1 相同 calendar）

```text
TRAIN:      2020-09-14 .. 2024-12-31
VALIDATION: 2025-01-01 .. 2025-12-31
OOS:        2026-01-01 .. 2026-08-16
```

## 4. Exact Replication（参数冻结）

```text
Momentum:     Lm ∈ {6, 24, 48, 96}
Trend:        (fast,slow) ∈ {(12,48),(24,96),(24,168),(48,168)}
Mean Rev:     Lr ∈ {24,48,96}, τ=0.5
Breakout:     Lb ∈ {24,48,96}
Horizons:     H ∈ {1,4,12}（non-overlap sampling）
Cost:         fee 5bps/side + slippage 2bps/side + realized funding
```

Entry/exit：1H close → close(t+H)。Funding：realized 8h funding in interval。

## 5. Data Quality Audit（per symbol）

逐 symbol 检查：ordering、duplicates、missing bars、max gap、OHLC validity、
interval duration、UTC、funding alignment。

任何 symbol audit FAIL → 不进主 comparison（仍列出）。

## 6. Output Metrics & Primary Question

对每个 `symbol × family × horizon × parameter × period`：

```text
mean/median net per trade, accuracy, Sharpe, drawdown, n_trades, turnover,
mean funding cost
```

Primary replication question：同一 family×horizon 是否在 ≥2 symbols 上
Validation net>0 且 OOS net>0、neighborhood median 不依赖单点。

## 7. Cross-Symbol Classification

```text
GENERALIZED          ≥2 symbols 一致且 VAL/OOS 均正，neighborhood 稳定
PARTIALLY GENERALIZED 仅 1 symbol 稳定
SYMBOL-SPECIFIC       单 symbol 强但其他反号
NO ROBUST EDGE        无稳定正 net edge
INCONCLUSIVE          数据/证据不足
```

Pooled 永远与 per-symbol 并列报告；pooled 不掩盖单 symbol failure。

## 8. Multiple Testing Disclosure

Cells = 3 symbols × 14 family-params × 3 horizons × 3 periods。
报告所有 cells 与 positive-cell rates；禁止 best-of 组合声明 Alpha。

## 9. Beta / Regime Diagnostic（不进入 feature）

- 1H return correlation（BTC/ETH/SOL）
- SOL alpha 相对 BTC return 的 attribution 观察（只诊断）
- trend/range/high-vol/low-vol 分段 OOS 观察（只报告，不选 regime）

## 10. Forbidden in this phase

OI/basis/liquidation/order-flow/funding-as-feature/cross-sectional factor/ML
一律禁止进入主结果；仅列 future research plan。

## 11. Acceptance

本阶段成功 = 回答“是否 generalization”；任何 `NO ROBUST EDGE` / `INCONCLUSIVE`
都是有效结论。禁止因结果不佳而修改参数/feature。

## 12. Artifacts

```text
docs/research/2026-09-08-experiment-1b-multisymbol-preregistration.md
docs/research/2026-09-08-experiment-1b-multisymbol-results.md
scripts/research/experiment1b_multisymbol.py
data/experiment1b_research/raw/*.csv
data/experiment1b_research/audit.json
data/experiment1b_research/results.json
```

全部 research-only / non-production / non-execution。

## 13. Experiment 0 / prior artifacts

- exp-0 immutable；Experiment 1 历史结果/脚本不改写。
- PHASE 8.1C remains HOLD。
