# OI-11 — Plan for L2 predictive skill

> Status: plan + exploratory evidence, 2026-10-25 (HG-BATCH-1025B item 10). Nothing here changes the default fusion: ml-direction stays at weight 0 until a candidate passes `scripts/research/l2_long_history_eval.py`.

## Where L2 stands (FACT)

- ml-direction (LightGBM direction classifier on OHLCV features) showed no skill: BTC and ETH × 6/12/24 h, none significantly better than the best baseline (McNemar p ≥ 0.31), Brier worse than climatology in all six (`data/research/l2_eval_20261024/`).
- Its fusion weight is 0 (HG-AUDIT-1025-03); heuristic and structural models are not qualified either.

## Exploratory scan on the universe v2 bars (not governed evidence)

`scripts/research/l2_skill_scan.py` → `data/research/l2_skill_scan_20261025.json`, point-in-time, fully closed Binance spot bars, 20 symbols:

| Question | Result |
| --- | --- |
| Does trailing 24 h realized volatility predict the next 24 h? (1h returns, non-overlapping blocks, fit on first half, score on second) | median Spearman 0.46, median out-of-sample R² 0.27 across 20 symbols |
| Cross-sectional rank IC of the 4h panel factors vs the next 4h return (2188 timestamps ≈ 1 year) | `ret_4h` −0.041 (t −6.4), `ret_24h` −0.031 (t −4.9), `vol_24h` −0.031 (t −4.4): short-horizon reversal |

Caveats: before costs; three factors scanned (multiplicity); the reversal needs high turnover, and round-trip cost (17–18 bps) may consume it; a single year.

## Diagnosis (inference)

1. **Wrong target.** Next-6–24 h direction of BTC/ETH is close to a coin flip at these horizons; a classifier on price-only features has little to find, and an uncalibrated one adds noise (Brier worse than climatology).
2. **Wrong frame.** Time-series direction mixes the market move (unpredictable) with relative moves (where the scan finds structure).
3. **Information set.** Price-only features; the new perishable series (OI, taker ratio, long/short, funding, liquidations, per-second order flow, Hyperliquid positioning) were not yet available historically.

## Plan (ordered; each step uses walk-forward evaluation against baselines and a preregistration before any claim)

| # | Work | Why | Output |
| --- | --- | --- | --- |
| 1 | **Volatility model** (HAR-RV style: 1 d / 1 w / 1 m realized vol from 1h bars, later from stream_1s) predicting next-24 h realized vol | The scan shows real skill; volatility drives position sizing, stops and the risk gate, where a better forecast pays without needing direction | `layer2_forecast` volatility model, evaluated vs the trailing-vol baseline (QLIKE / MSE on log vol); feeds sizing only after qualification |
| 2 | **Calibrate or abstain** | A direction model that is not better than climatology must say so: output the base rate (or abstain) instead of a confident wrong probability | Isotonic / Platt calibration on walk-forward folds; reliability report; models failing Brier vs climatology marked `NO_SKILL` in model health |
| 3 | **Cross-sectional ranking** on the v2 4h panel: preregister the short-horizon reversal (one variant, cost-aware via `factor_long_short_q30_v1`), then a multi-factor ranker if it survives | The only directional structure the scan found is relative, not absolute | Preregistration + validation through the existing claim chain (the v2 4h panel now exists) |
| 4 | **New information** once history accrues: funding / OI change / taker imbalance (derivatives_history, since 2026-10-24), stream order-flow features at minute–hour horizons, Hyperliquid positioning (H-HLPOS-24H, preregistered) | Plausible edge comes from data the price series does not contain | One hypothesis per source, preregistered before its data window closes |
| 5 | **Retire or replace ml-direction** | Keep the identity rules (manifest-bound promotion); a successor enters research only with a manifest and an evaluation record | Owner decision after steps 1–3 report |

## Progress

| Step | Status (2026-10-26) |
| --- | --- |
| 1 Volatility model | Implemented (`layer2_forecast/volatility.py`, HAR-RV). Walk-forward on 2 years of v2 1h bars, 579 out-of-sample daily forecasts per symbol: beats the trailing-24h and trailing-30-day baselines on all 20 symbols on QLIKE and MSE-on-log, Diebold-Mariano significant on all 20 (median QLIKE 0.341 vs 0.485 / 0.422). Qualification (owner-approved 2026-10-26): `model_182d97fc78b49df8` (manifest `43b5a55c…`, coefficients frozen at 2026-10-25T15:00Z) promoted through the canonical gate to **research** and **backtest** (receipts in `data/promotion/promotion_registry.db`); **paper** is refused until prospective evidence exists: the single prospective evaluation runs automatically (task `SigForge-Vol-Paper-Advance`, daily from 2026-11-24; HG-VOL-PAPER-1026): the first run with ≥ 30 post-cutoff days records the final verdict and on PASS promotes to paper through the gate; a FAIL is final. Sizing: pre-approved conditionally (HG-VOL-SIZING-1026) — the forecast becomes `risk_budget_v0`'s volatility input automatically once the model is at paper with a PASS verdict; until then, and forever on FAIL, sizing is unchanged. |
| 3 Cross-sectional reversal | Preregistered as H-XREV-4H (`docs/research/2026-10-26-h-xrev-4h-preregistration.md`), frozen 2026-10-25T20:00Z; prospective only; single evaluation at 360 periods (≈ 60 days). |
| 2 Calibrate or abstain | Done (HG-BATCH-1026): `ensemble.direction_qualified_models` (empty) - the fused direction probability abstains unless a qualified model exists; reports say "P(up) 弃权". `l2_long_history_eval.py` adds a prequential (live-feasible) isotonic calibration. |
| 4 New information | Preregistered H-NEWINFO family (`docs/research/2026-10-26-h-newinfo-family-preregistration.md`, frozen 2026-10-26T00:00Z): taker ratio, OI-confirmed move, funding (contrarian), 1h stream order flow; panels built twice a day; single evaluation per unit. |
| 5 ml-direction | Retired from the default ensemble (owner-delegated): with prequential calibration its Brier is still at or above climatology in 6/6 (`data/research/l2_eval_20261026_calibrated/report.json`). |
| 3b 多因子排序器 | 2026-10-26（HG-BATCH-1026B）探索性扫描，非治理证据：`scripts/research/l2_xs_ranker_scan.py` → `data/research/l2_xs_ranker_scan_20261026.json`。横截面秩特征做岭回归，扩展窗口每 30 天重拟合，多空各 30%，全换手成本 34 bps/期。4h 面板（1 年）排序器毛收益 −3.4 bps/期、反转 +0.8；1d 面板（4 年）排序器 +2.6、反转 −1.7；扣成本后全部显著为负，1d 排序器样本外 IC 翻号（−0.030，t −3.7）。结论：仅用价格因子没有可交易优势，不预注册；方向能力的希望在第 4 步的新信息（H-NEWINFO、H-HLPOS）。推断：H-XREV-4H 历史毛优势远低于成本，前瞻评估大概率 FAIL（预注册不变）。 |

## Not proposed

- Larger models or deep TSFMs on the same price-only inputs (Kronos was ~30% of analyze latency with no qualified skill).
- Tuning ml-direction hyperparameters to chase the 2026-10-24 baselines (that would be fitting to the evaluation).
