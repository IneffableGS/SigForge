# H-XREV-4H — Universe v2 cross-sectional 4h reversal Preregistration

- Date: 2026-10-26 (Asia/Shanghai) = 2026-10-25T17:xxZ; frozen **before** any
  evaluation data exists: `FREEZE_AT = 2026-10-25T20:00Z`, the first 4h panel
  timestamp after the newest one in the store (2026-10-25T12:00Z).
- Status: **IMMUTABLE** — no factor, quantile, horizon, universe, cost, sampling
  or gate change after this freeze. Any violation invalidates the unit.
- Authorization: OI-11 plan step 3 (`docs/refactor/OI-11-L2-SKILL-PLAN.md`),
  owner approval 2026-10-26 ("同意OI-11 规划开始……第 3 步（反转因子预注册）").
- Machine lock: `docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json`.

## 0. Discovery context (why prospective only)

The effect was found by an exploratory scan of the past year of the same panel
(`scripts/research/l2_skill_scan.py`, `data/research/l2_skill_scan_20261025.json`:
rank IC of `ret_4h` vs the next 4h return −0.041, t −6.4, before costs; three
factors scanned). That year is therefore **in sample**; only post-freeze
periods are evaluated.

## 1. Hypothesis (H1, unique)

H1: across the 20 symbols of universe `binance_spot_v2`, a portfolio long the
30% with the lowest trailing 4h return and short the 30% with the highest earns
a positive net return over the next 4h after conservative costs. If the gate
fails, H1 is rejected. The momentum direction is not registered and will not be
run.

## 2. Data

- `data/panels_v2/factor_panel_v2_4h.db` (`layer2_factor/v2_panels.py`):
  factor `ret_4h(ts) = close(bar before ts) / close(two bars before ts) - 1`
  (bars fully closed before `ts`); forward return `4h(ts)` = return of the bar
  starting at `ts`. Binance spot, fully closed bars only; refreshed twice a day
  by `SigForge-Factor-Panels-V2`.

## 3. Portfolio, cost and metric

- At each timestamp: symbols with both a factor value and a forward return,
  sorted by `ret_4h`; long the bottom 30%, short the top 30% (equal weight, ≥1
  per leg) — `measure.factor_long_short_returns(expected_direction="short",
  quantile=0.3)`.
- Cost: `2 × PRODUCTION_CONSERVATIVE_TCA_BPS = 34 bps` per period (both legs
  fully turned over every period, a conservative upper bound).
- Metric: mean net bps per 4h period (`net_edge_bps`). Periods do not overlap.

## 4. Sample and the single evaluation

- Only timestamps `≥ FREEZE_AT`. Nothing is fitted.
- Evaluated **once**, at ≥ 360 periods (≈ 60 days). Before that the verdict is
  `EVIDENCE MISSING`; interim runs report counts only.

## 5. Research Gate (unchanged, absolute)

- `n ≥ 50` periods; `net_edge_bps > 0`;
- `CI-low ≥ 22 bps` (repo `time_block_bootstrap_mean_ci`, block_size = 6
  periods = one day, seed 0, 2000 resamples);
- output strictly one of `PASS` / `FAIL` / `INVALID` / `EVIDENCE MISSING`.

The 22 bps threshold is absolute and will not be modified for any reason.

## 6. Stop conditions

- Fewer than 360 periods by 2027-02-28 → `HARD STOP — DATA BUDGET
  INSUFFICIENT`.
- A change to the panel's factor or forward-return definition after the freeze
  → `INVALID` for periods after the change.
- Research Gate PASS **≠** Candidate; qualification, certification and any
  production use are separate later gates.

## 7. Implementation (frozen)

- Evaluator: `src/sigforge/layer7_evolution/research/h_xrev.py`
- Script: `scripts/research/h_xrev_evaluate.py`
- Tests: `tests/test_h_xrev.py`
