# Basis / Spot-Perp Historical Dataset — Data Readiness

- Date (UTC): 2026-09-09
- HEAD: `c18d5fa`
- Phase: 11 — DATA READINESS ONLY（NO ALPHA）
- Status: **READY（DATA-READY；不含任何 Alpha/strategy 结论）**

## Dataset Contract (basis-v1)

```text
Spot:       Binance Spot, official API (api.binance.com; fallback
            data-api.binance.vision), 1H klines
Perp:       Binance USDT-M Futures, official FAPI (fapi.binance.com), 1H klines
Symbols:    BTCUSDT, ETHUSDT, SOLUSDT
Timeframe:  1H UTC; row timestamp = candle open_time_ms
Price:      OHLC close of each candle (spot_close / perp_close)
Basis:      basis_abs = perp_close - spot_close
            basis_pct = perp_close / spot_close - 1
Missing:    no forward-fill / imputation; inner join on open_time_ms
Funding:    kept separate, recorded availability only (not merged into basis)
Normalization version: basis-normalize-v1
```

## Data Availability Matrix

| Symbol | Spot rows | Perp rows | Spot start | Spot end | Perp start | Perp end | Common rows | Missing spot | Source |
| --- | ---: | ---: | --- | --- | --- | --- | ---: | ---: | --- |
| BTCUSDT | 51,872 | 51,892 | 2020-09-14T07:00Z | 2026-08-16T10:00Z | same | same | 51,872 | 20 | Binance Spot / FAPI |
| ETHUSDT | 51,872 | 51,892 | 2020-09-14T07:00Z | 2026-08-16T10:00Z | same | same | 51,872 | 20 | Binance Spot / FAPI |
| SOLUSDT | 51,872 | 51,892 | 2020-09-14T07:00Z | 2026-08-16T10:00Z | same | same | 51,872 | 20 | Binance Spot / FAPI |

Common researchable window per symbol = `2020-09-14T07:00:00Z .. 2026-08-16T10:00:00Z`.

## Data Quality Audit

```text
Duplicates (spot/perp/aligned): 0
Out-of-order / sorted: PASS
OHLC validity / positive prices: PASS
Spot-only vs perp-only rows: reported separately
  - perp-only rows: 20 per symbol（official spot lacks these timestamps; no fill）
Non-standard spot candle close durations: BTC 6 / ETH 6 / SOL 5 rows
  - official Binance Spot closeTime irregular during maintenance windows;
    recorded, not repaired
Basis reproducibility: max abs delta = 0.0
Look-ahead audit: PASS
  - inner join on identical open_time_ms grid; no forward-fill, no imputation,
    no future row usage
```

## Alignment Semantics

- Both spot and perp 1H candles use Binance UTC candle boundaries.
- Normalized rows carry `open_time_ms` and `close_time_ms`.
- `close_price` belongs to the candle whose interval starts at `open_time_ms`;
  no future candle is used to fill any row.
- Basis is computed only on rows where both spot and perp exist.

## Reproducibility

```text
Raw preserved: data/basis_research/raw/{spot,perp}/
Normalized:    data/basis_research/normalized_basis_1h_common.csv
Manifest:      data/basis_research/manifest.json
Audit:         data/basis_research/audit.json
Fingerprint:   data/basis_research/dataset_fingerprint.json

dataset_fingerprint = 070aa1d3000e20bae244538a93bf0fa34243e355c100e65e45621f039cb5b7c2

Note: fingerprint uses canonical 12-decimal rounding so in-memory and
CSV-roundtrip hashes agree; dataset content is unchanged from basis-v1.
```

Same source + parameters + normalization → same fingerprint.

## Funding Availability (separate; not merged into basis)

```text
SOLUSDT:  production_alpha funding.csv（same window）
BTC/ETH:  experiment1b funding downloads（same window）
Funding remains in original research locations; recorded as available.
```

Note: funding is a separate series, not basis; no carry PnL was computed.

## Answers

- Q1 Spot source: Binance Spot official API (api.binance.com; vision fallback)
- Q2 Perp source: Binance USDT-M Futures FAPI
- Q3 Coverage: BTC/ETH/SOL ≈ 2020-09-14 .. 2026-08-16 (51,872 common 1H rows each)
- Q4 Common window: 2020-09-14T07:00Z .. 2026-08-16T10:00Z
- Q5 Gaps/duplicates: no duplicates; 20 spot-missing timestamps per symbol (documented, unfilled); small closeTime anomalies documented
- Q6 Alignment: deterministic inner join on `open_time_ms`
- Q7 Basis: `perp_close - spot_close`; `perp_close / spot_close - 1`
- Q8 Rebuild: yes (raw spot/perp prices preserved; reproducibility delta = 0)
- Q9 Look-ahead: PASS (no fill/leak)
- Q10 Reproducible: yes (fingerprint + manifest)
- Q11 Fingerprint: `070aa1d3000e20bae244538a93bf0fa34243e355c100e65e45621f039cb5b7c2`
- Q12 DATA READY: **READY (data-only)** with documented caveats

```text
BASIS DATA READINESS: READY

READY means DATA READY only.
It does NOT mean ALPHA EXISTS, STRATEGY EXISTS, or CANDIDATE READY.
```

## Research-Only Artifacts

```text
scripts/research/basis_dataset.py
tests/test_research_basis_dataset.py
data/basis_research/raw/spot/{BTC,ETH,SOL}USDT-1h.csv
data/basis_research/raw/perp/{BTC,ETH,SOL}USDT-1h.csv
data/basis_research/normalized_basis_1h_common.csv
data/basis_research/manifest.json
data/basis_research/audit.json
data/basis_research/dataset_fingerprint.json
```

All are research-only; no production runtime imports.

## Verification

```text
Production code changed: NO
Experiment 0 changed: NO
Experiment 1/1B changed: NO
Layer5/OMS/execution/governance/registry: NO
Listener / --once / trading / proposal / approval / order: NO
Push/PR: NO
Research tests: tests/test_research_basis_dataset.py — 4 passed
```

```text
NEXT HUMAN GATE:
AUTHORIZE BASIS / CARRY ALPHA RESEARCH
```

STOP. WAIT FOR NEXT HUMAN GATE.
