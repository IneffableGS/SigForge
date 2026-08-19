# Production Alpha Contract Amendment Proposal

Status: **PROPOSAL - requires human approval before implementation**
Date: 2026-08-16
Branch: `codex/production-alpha-first-order`
Parent spec: `docs/superpowers/specs/2026-08-16-production-alpha-contract-design.md`
Evidence basis: Gate A / A.1 / A.2 audits + fresh Binance official-API acquisition

## 1. Original Contract (summary of the parts being amended)

1. **Feature contract**: production ML artifact trains with
   `prediction.feature_set: extended` =
   `OHLCV_FEATURE_NAMES + [funding_rate, funding_ma_3, funding_zscore, oi_change_5, oi_change_20]`
   (config/small_live/sigforge.yaml line 134).
2. **Horizon contract**: 6/12/24h are all listed as supported training
   horizons; no single-horizon authorization precedence.
3. **Sample evidence**: OOS evaluation, purge/embargo, calibration, measured
   edge, direction consistency, Alpha Authority, OpsGate, HITL (unchanged by
   this amendment).

## 2. Current Real Runtime (verified)

- Active SOL L2 models: `heuristic` + `structural` only; `ml-direction` has no
  SOL artifact; `kronos-small` filtered (no artifact/fallback).
- `prediction.feature_set: extended` is configured, but no SOL training
  history for OI exists.
- Runtime inference (`build_ml_features`) natively supports the `ohlcv` set
  (no funding/OI required); `feature_names_for("ohlcv")` exists and is used by
  training (`build_training_rows` default `feature_set="ohlcv"`).

## 3. New Evidence (Gate A / A.1 / A.2 + fresh acquisition)

### 3.1 Data availability (Binance official API, read-only, 2026-08-16)

| Series | Official API | Earliest available | Coverage | Verdict |
|---|---|---|---|---|
| SOL 1h OHLCV | `fapi/v1/klines` | 2020-09-14 | **5.9 years (51,892 bars)** | AVAILABLE |
| SOL funding | `fapi/v1/fundingRate` (positive startTime) | 2020-09-13 | **5.9 years (6,564 points)** | AVAILABLE |
| SOL open interest 1h | `futures/data/openInterestHist` | rolling 30d | **~20 days (500 points)** | **FEATURE_UNAVAILABLE** (`-1130: startTime invalid` for earlier dates) |

### 3.2 Sample capacity (6h horizon, independent non-overlapping samples, 60/20/20, purge=L+h, embargo=h)

| Feature set | Coverage | Independent | OOS (6h) | Edge-test need (>=800) |
|---|---|---|---|---|
| OHLCV only | 5.9 y | 8,644 | **1,724** | PASS |
| OHLCV + funding | 166 d (old snapshot) | 664 | 128 | FAIL (6x short) |
| OHLCV + funding + OI | 20 d | 82 | 12 | FAIL (67x short) |

With full funding history (5.9 y) the OHLCV+funding capacity would match the
OHLCV-only row, but requires a new `ohlcv_funding` feature set code path.
OHLCV-only requires zero training-code change and is the minimal amendment.

### 3.3 24h horizon

OOS = 431 independent samples < 2,900 needed to detect an 8 bps edge at 6%
volatility/horizon. 24h is statistically unattainable on available history and
is removed from first-order authorization scope.

## 4. Why the amendment is required

1. `open_interest` history is **unavailable** from the official free API
   (only ~30d retained). The `extended` feature contract cannot be
   reconstructed for a statistically sufficient window.
2. Gate A.2 proved the previously available data (50d 4h + 42d 1h cache)
   cannot support any Production Alpha evidence; fresh acquisition proves the
   **only** statistically viable production feature set is OHLCV-based
   (optionally + funding, both 5.9y).
3. 24h horizon cannot reach the Contract's own edge-test statistical
   requirement within Binance's SOL contract history.

## 5. Amended minimal contract (if approved)

### 5.1 Feature contract

```text
Production ML artifact feature set = "ohlcv"
  momentum_5, momentum_20, volatility, rsi_14, volume_change, hl_range
```

- funding / OI remain advisory inputs for the *structural* heuristic model;
  they are NOT inputs to the production ML alpha artifact.
- `oi_change_*` and `funding_*` training features are excluded because their
  history is unavailable (`FEATURE_UNAVAILABLE`), not because the design
  tolerates missing data.

### 5.2 Horizon contract

```text
authorization_horizons = [6]        # primary, OOS 1,724 independent samples
secondary_horizons     = [12]       # may be certified later, OOS 862
not_authorized         = [24]       # statistical capacity unattainable
```

### 5.3 Unchanged (no safety reduction)

- measured edge must come from aligned OOS forward returns only;
- no heuristic/confidence edge in production live;
- calibration + reliability + Brier on OOS only;
- direction consistency (L4 vs edge) mandatory;
- Alpha Authority ENHANCE_ACTIVE mandatory for live;
- OpsGate `valid_samples >= 50` and `soak_days >= 14` unchanged;
- HITL canonical preflight mandatory;
- all Frozen safety semantics (RiskGuard/Truth/Reconciliation/Kill/Flatten/
  Venue/B1/EventShock) unchanged.

## 6. Why this does not lower the security bar

- The change is driven by **data unavailability** (OI API retention), not by
  relaxing an evidence requirement.
- The resulting dataset is *stronger* than the previous 50d data: OOS grows
  from ~28 to **1,724 independent samples**, making the measured-edge estimate
  statistically meaningful for the first time.
- Every Contract gate that previously failed for "missing SOL evidence" now
  has a path to real evidence instead of fail-closed with no data.
- If OHLCV-only measured edge fails (edge <= min), the system stays BLOCKED;
  no fallback is added.

## 7. What must be re-verified after approval

1. TDD feature-set switch to `ohlcv` (train + runtime inference parity test).
2. Dataset rebuild (already complete in `data/production_alpha/sol_usdt/`).
3. Train `sol_usdt_h6.joblib` on purged/embargoed walk-forward splits.
4. Calibration + Brier + reliability on the frozen OOS.
5. Measured edge (long/short) with CI and TCA-derived min_edge.
6. Alpha Authority ENHANCE_ACTIVE only if edge certified and >= min.
7. OpsGate (time-based: 50 live samples / 14d soak) and HITL.
8. Final machine-judged FIRST_ORDER_AUTHORIZATION.

## 8. Explicit authorization request

This proposal amends two Contract items only:

1. training feature set `extended` -> `ohlcv`;
2. authorization horizon scope 6/12/24h -> primary 6h, secondary 12h, 24h
   excluded from first-order scope.

No Frozen safety semantics, no thresholds, no OpsGate/HITL requirements are
changed. Approval of this document authorizes Checkpoint 3-6 implementation.
