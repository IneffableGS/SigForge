# PHASE 10C — Wave 2C: Cross-Sectional Funding-Rank Carry (audit + pre-registration)

Date: 2026-08-21
Baseline HEAD: 5fd9d54 (Wave 2B closed NO_PROFITABLE_STRATEGY_FOUND)

## 1. Read-only audit

### 1.1 Funding data

- Source: Binance FAPI `fapi/v1/fundingRate` (public, read-only), fetched with
  the repo's existing `acquisition.fetch_binance_funding` primitive.
- Coverage: 19 symbols x 426 records each, 2026-04-01 .. 2026-08-20, 8h
  cadence. Provenance manifest at `data/phase10c/funding/manifest.json`.
- Alignment: funding_rate known at `funding_time` is merged to 4h bars with
  `merge_asof(..., direction="backward")` on bar START time. Measured missing
  rate at bar start = 0.0% for all 19 symbols.
- Causality: a rate settled at or before bar `t` start is knowable at bar `t`
  close and therefore at the `open[t+1]` entry. No future funding is used.

### 1.2 Universe / survivorship

19 currently-listed large-cap USDT-M symbols (ADA APT ARB ATOM AVAX BCH BNB BTC
DOGE DOT ETH LINK LTC NEAR OP SOL SUI UNI XRP), 4h bars, 793 bars/symbol
(live-updated by the Phase 13 accumulator; snapshot-dependent). This is a
survivor universe: delisted symbols are absent. Cross-sectional results are
therefore upper-bound-ish for listed-only carry and must not be generalized to
the full historical cross-section.

### 1.3 Cost

- fee 5 bps/leg, spread 2 bps/leg (HYPOTHETICAL - venue spread unavailable,
  see Wave 2B DATA_INSUFFICIENT), slippage 2 bps/leg (HYPOTHETICAL), impact 0
  (small-notional assumption), precision 0.1 bps -> base round trip 18.1 bps.
- funding: DATA_VERIFIED per-symbol rate at entry; long pays, short receives.
- UNKNOWN funding at a rebalance -> that rebalance fails closed (skipped).
- `DATA_VERIFIED != HYPOTHETICAL`: certification requires venue-verified spread,
  so no cell in this wave can certify while spread remains hypothetical.

## 2. Pre-registered design (frozen before OOS)

### 2.1 Signal and portfolio construction

- Rank construction: at decision bar `t`, rank the 19 symbols by funding rate
  known at bar `t` start (backward merge-asof). Rank 1 = most negative.
- Extreme buckets: LONG = K most negative funding symbols; SHORT = K most
  positive funding symbols. **K = 3** (fixed).
- Portfolio: dollar-neutral long-short, equal weight 1/K per symbol per leg.
- LONG / SHORT definitions: long leg holds the negative-funding bucket (expects
  to receive funding), short leg holds the positive-funding bucket (expects to
  receive funding while short).
- Holding horizon / rebalance: enter at `open[t+1]`, exit at
  `close[t+1+horizon]`, rebalance every `horizon` bars (non-overlapping).
- Horizons: h6 / h12 / h24 (4h bars = 24h / 48h / 96h).
- Turnover: positions are fully re-formed each rebalance -> 2K entries + 2K
  exits per rebalance; reported as trades per bar and round trips per rebalance.

### 2.2 Metrics (per leg and portfolio, per horizon)

gross alpha (mean PnL per rebalance), funding contribution (realized carry at
entry rate x holding fraction), trading cost (canonical base + funding),
net alpha, CI (time-block bootstrap over rebalance timestamps), sample count
(independent rebalance timestamps), turnover, PnL, tail loss, max drawdown,
per-symbol contribution.

### 2.3 Leakage / statistics protocol

- funding(t) only from rates settled <= bar t start.
- Next-bar execution (open[t+1]).
- No labels in the signal; ex-post returns only.
- CI: block bootstrap over rebalance timestamps (blocks = 6 timestamps for 4h,
  adaptive shrink), preserving cross-sectional + temporal dependence.
- Multiple testing: 3 horizons x (long, short, long-short) = 9 reported cells;
  all pre-registered, all reported.

### 2.4 Anticipated data limitation (declared)

The panel OOS window is ~130 days. Non-overlapping rebalances at h6/h12/h24
yield far fewer than 50 independent OBS timestamps per cell. Even if the
portfolio shows positive net point estimates, the `>= 50 independent samples`
gate is expected to fail -> DATA_INSUFFICIENT for certification (not a
strategy verdict).

### 2.5 Certification gate (unchanged)

net CI lower >= 22 bps + >= 50 independent samples + positive net alpha +
complete venue-verified cost + cross-symbol evidence + direction evidence +
regime stability + no leakage + multiplicity accounted for. Otherwise
NO_PROFITABLE_STRATEGY_FOUND.

### 2.6 Code (research layer only)

- New `wave2c.py`: rank construction, funding-carry portfolio evaluator,
  time-block CI, runner -> `data/phase10c/wave2c_results.json`.
- `__main__.py`: `--wave2c` entrypoint.
- Reuses `align_funding`, funding cache, canonical cost, evaluator primitives.

Frozen Zone untouched.

