# Microstructure Alpha Research — Pre-Registration (PREPARATION ONLY)

- Date (UTC): 2026-09-11
- Status: PREPARATION ONLY — NO RESULT COMPUTATION

## Economic Mechanism

L1 quote dynamics (BBO) and aggressive trade flow may contain short-horizon
information not present in OHLCV; the question is whether that information
predicts future price/return after realistic costs.

## Inputs (fixed)

```text
Dataset: microstructure-v1（future）
Universe: BTCUSDT, ETHUSDT, SOLUSDT（USDT-M futures）
Streams: @bookTicker + @trade
```

## Fixed Features

```text
mid_price
spread / spread_bps
microprice
bid/ask imbalance
trade signed volume（maker_flag-derived）
trade count
short-horizon trade intensity
quote change intensity
```

No additional features may be added in the future run without a new
pre-registration.

## Fixed Horizons / Cells

```text
Forward horizons: 1m / 5m / 15m
Non-overlap sampling per horizon
Per-symbol and pooled reporting
```

## Splits & Acceptance

```text
TRAIN / VALIDATION / untouched OOS (defined at run time from frozen data)
Acceptance requires: direction consistency; >=2 symbols; parameter
neighborhood; cost-surviving net edge; no leakage; no single-event dependence
```

## Explicit Limits

```text
3-day collection = data readiness only, NOT alpha validation
No ML / AI in first research round
No multi-timeframe overlay（4H regime / 1H core / 15m entry）until a
microstructure mechanism is validated
NO RESULTS / NO BACKTEST / NO SIGNAL COMPUTATION performed in this phase
```

## Next Human Gate

Final data audit + dataset freeze after the 72h window, then:

```text
AUTHORIZE MICROSTRUCTURE ALPHA RESEARCH
```
