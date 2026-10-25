# H-NEWINFO family (OI-11 step 4) — four new-information hypotheses, Preregistration

- Date: 2026-10-26 (Asia/Shanghai); frozen **before** any evaluation period:
  `FREEZE_AT = 2026-10-26T00:00Z`. The panels hold data only up to
  2026-10-25 (derivatives since 2026-09-25, stream since 2026-10-24); those
  periods are never evaluated.
- Status: **IMMUTABLE** — no factor, direction, quantile, horizon, universe,
  cost, sampling or gate change after the freeze. Any violation invalidates the unit.
- Authorization: OI-11 plan step 4 (`docs/refactor/OI-11-L2-SKILL-PLAN.md`),
  owner approval HG-BATCH-1026 (2026-10-26).
- Machine lock: `docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json`.

## 1. Family

One hypothesis per new information source; **four tests** (family size 4,
reported with every verdict). Each unit is its own single test; no unit's
result changes another's design. No sign, horizon or parameter search.

| Unit | Factor (point-in-time, data strictly before `ts`) | Direction (ex ante) | Horizon | Single evaluation at |
| --- | --- | --- | --- | --- |
| H-TAKER-4H | `taker_4h` = log(Σ buyVol / Σ sellVol) over the 48 Binance USDT-M 5m taker points in [ts−4h, ts) (≥ 40 required) | follow: long the highest | 4h | 360 periods (≈ 60 days) |
| H-OICONF-4H | `oiconf_4h` = (OI(last < ts) / OI(last < ts−4h) − 1) × sign(ret_4h(ts)) | follow: long the highest (OI growth confirming the move) | 4h | 360 periods |
| H-FUND-4H | `funding` = last funding rate settled before ts (≤ 9h old) | contrarian: long the lowest | 4h | 360 periods |
| H-OFLOW-1H | `flow_1h` = (buy − sell) / (buy + sell) aggressive quantity over [ts−1h, ts) from the live stream collector (≥ 80% of seconds covered) | follow: long the highest | 1h | 720 periods (≈ 30 days) |

## 2. Data and returns

- Panels: `data/panels_v2/factor_panel_v2_4h_deriv.db` and
  `factor_panel_v2_1h_flow.db`, built by `layer2_factor/derivative_panels.py`
  twice a day (task `SigForge-Factor-Panels-V2`), at the timestamps of the
  universe v2 spot panels.
- Forward return of `ts` = the Binance spot bar starting at `ts`
  (copied from `factor_panel_v2_{4h,1h}.db`), universe `binance_spot_v2`.

## 3. Portfolio, cost, gate (same as H-XREV-4H)

- Long the top 30% / short the bottom 30% by the factor (flipped for the
  contrarian unit), equal weight, ≥ 1 symbol per leg —
  `measure.factor_long_short_returns`.
- Cost: `2 × PRODUCTION_CONSERVATIVE_TCA_BPS = 34 bps` per period, for every
  unit including the 1h one (full turnover of both legs each period).
- Gate, per unit, unchanged and absolute: `n ≥ 50`, `net_edge_bps > 0`,
  `CI-low ≥ 22 bps` (`time_block_bootstrap_mean_ci`, block = one day of
  periods, seed 0, 2000 resamples). Output: PASS / FAIL / INVALID /
  EVIDENCE MISSING. A PASS is reported together with the family size.

## 4. Stop conditions

- A unit with fewer periods than its threshold by 2027-03-31 →
  `HARD STOP — DATA BUDGET INSUFFICIENT` for that unit.
- A change to a panel's factor definition after the freeze → `INVALID` for
  periods after the change.
- PASS ≠ Candidate; qualification, certification and production use are
  separate later gates.

## 5. Implementation (frozen)

- Panels: `src/sigforge/layer2_factor/derivative_panels.py`
- Evaluator: `src/sigforge/layer7_evolution/research/h_newinfo.py`
- Script: `scripts/research/h_newinfo_evaluate.py`
- Tests: `tests/test_derivative_panels.py`
