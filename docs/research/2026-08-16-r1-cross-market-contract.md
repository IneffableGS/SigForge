# R1 — SOL 6h BTC/ETH Cross-Market Context Research Contract

Status: Phase 1 — frozen research specification; no training performed
Date: 2026-08-16
HEAD: 59d7041

## Frozen Production Contract

```text
PRODUCTION_MIN_EDGE_BPS = 22.0
PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0
certification = locked-OOS 95% CI lower >= 22.0 bps
horizon = 6h
purge = 26 bars
embargo = 6 bars
research = 60%
calibration = 20%
locked OOS = 20%
locked OOS minimum samples = 1000
24h excluded
```

## Data Contract

Symbols:

```text
SOLUSDT
BTCUSDT
ETHUSDT
```

Source:

```text
Binance FAPI 1h klines
closed candles only
```

Labels:

```text
SOL/USDT next 6h close-to-close return only
```

BTC/ETH are explanatory features only. They never become labels, execution
evidence, or SOL outcomes.

## 6h Reconstruction

```text
common synchronized 1h index -> 6h bins
complete bins only
observed complete synchronized 6h bars = 8647
```

## Pre-Registered Feature Contract

SOL-specific:

```text
momentum
volatility
volume
range
```

BTC context:

```text
BTC return lag 1
BTC return lag 3
BTC return lag 6
BTC return lag 12
BTC realized volatility
```

ETH context:

```text
ETH return lag 1
ETH return lag 3
ETH return lag 6
ETH return lag 12
ETH realized volatility
```

Cross-market:

```text
SOL/BTC relative return
BTC/ETH relative return
cross-asset lead/lag correlation
```

No additional indicators or arbitrary feature families.

## Pre-Registered Hypothesis Groups

```text
H0: SOL-only baseline
H1: SOL + BTC context
H2: SOL + ETH context
H3: SOL + BTC + ETH context
H4: SOL + BTC/ETH cross-market features
H5: SOL + BTC + ETH + cross-market features
```

## Pre-Registered Model Contract

Models:

```text
logistic
logistic L2
gradient boosting
extra trees
```

No large hyperparameter sweep. Parameters/seeds fixed before training.

## Hypothesis Count

```text
feature groups = 6
models = 4
total combinations = 24
threshold set = {0.50, 0.55, 0.60, 0.65, 0.70}
```

## OOS Protocol

```text
chronological split only
locked OOS evaluated once
calibration/threshold selection never touches locked OOS
```

## STOP Conditions

```text
Any Frozen Zone / contract threshold / TCA change -> STOP.
Any locked-OOS leakage -> STOP.
Any BTC/ETH label substitution -> STOP.
No certified candidate -> negative result and STOP.
```
