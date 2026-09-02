# H-OI-8H — BTC-USDT Perp 8h ΔOI/OI → h24 (OI-only) Preregistration

- Date: 2026-09-02 (Asia/Shanghai), frozen **before** any OOS/edge evaluation.
- Status: **IMMUTABLE** — no parameter, horizon, universe, cost, regime or gate
  change after this freeze. Any violation invalidates the unit.
- Unit scope: **OI-only**. Basis is out of scope and remains EVIDENCE MISSING.

## 1. Hypothesis (H1, unique)

H1: the 8h change rate of BTC-USDT perpetual open interest
(`ΔOI/OI = OI(E)/OI(E-8h) - 1`) has no universal predictive power, but under
pre-registered funding/volatility conditions there is a cost-after, positive,
reproducible net edge on the future h24 directional return of BTC-USDT
perpetual. If the primary OOS gate fails, H1 is rejected.

Directional prior (frozen ex ante, before any result is produced): follow the
OI direction — long when `ΔOI/OI > 0`, short when `ΔOI/OI < 0`. The opposite
sign interpretation is **not** pre-registered and will not be run (sign fishing
is forbidden); a negative primary result therefore rejects this directional
interpretation of H1.

## 2. Universe / venue / data

- Instrument: BTC-USDT perpetual (Gate.io USDT-margined futures).
- Source: Gate.io public API (Binance returns 451 in this environment);
  provenance string `gate` / `gate_funding_rate:paginated`; **no Binance data
  is claimed**.
- Raw immutable dataset (retrieved 2026-09-02T13:33:45Z, script
  `scripts/oi_unit_collect.py`):

| file | rows | first (UTC) | last (UTC) |
| --- | --- | --- | --- |
| `oi_4h.jsonl` (Gate contract_stats, 4h) | 1080 | 2026-03-06 16:00 | 2026-09-02 12:00 |
| `funding_8h.jsonl` (Gate funding_rate, 8h) | 540 | 2026-03-06 16:00 | 2026-09-02 08:00 |
| `ohlcv_1h.jsonl` (Gate candlesticks, 1h) | 4321 | 2026-03-06 13:00 | 2026-09-02 13:00 |

- Dataset manifest fingerprint (files sha256, manifest.json):
  `fff034c7804094daba63697e37a035b28505ce5a617706eb8e53b5a71f3e0cb2`
- Derived 8h panel (`panel_8h.jsonl`, script `scripts/oi_unit_prepare.py`):
  536 fully-qualified 8h-end rows, first 2026-03-07 00:00, last
  2026-09-01 08:00 UTC; sha256
  `3cbec51df3df1a4c189990025cd8c3e6b54933272c6481d49ee0da0a4bf95367`
- Validation (data-quality only, no outcomes): gap-free series; interior
  missingness = 0; window-edge exclusions = first grid point (OI 8h history
  before dataset start) and final 3 grid points (no full 24h hold/funding
  legs). See `docs/audits/2026-09-02-oi-only-data-prep/validation.json`.

## 3. Panel semantics (leakage-safe construction)

- 1h Gate candle stamped `E` is final at `E` (verified empirically: rows frozen
  on re-fetch); `close(E)` is the price at `E`.
- Gate contract_stats rows stamped `E` are likewise final at `E`.
- Gate funding is stamped `boundary + 1s`; normalized to the exact 8h boundary
  in `oi_unit_prepare.py` (503/540 raw stamps normalized; documented).
- Panel row `E` exists only when all of the following are present: OI at `E`
  and `E-8h`, 1h closes at `E` and `E+24h`, funding at `E+8h`, `E+16h`,
  `E+24h`. Any missing input drops the row (fail-closed; no interpolation).
- Signal inputs use only information available at/before `E`; the three
  realized funding legs settle inside the holding window and are used for cost
  accounting only.

## 4. Feature / variants / sampling

- Feature: `ΔOI/OI(E) = OI(E)/OI(E-8h) - 1` (8h change ending at `E`).
- Primary variants: **1** (budget cap ≤2). No secondary variant is run.
- Multiplicity: `tests_conducted=1`, primary-only; no grid, no lookback search,
  no parameter tuning, no post-hoc cell/sign/window selection.
- Non-overlap sampling: decision rows every 24h (every 3rd 8h grid row from the
  first usable row, i.e., step 3, entry spaced ≥24h); 179 selected rows
  2026-03-07 00:00 → 2026-09-01 00:00 UTC.
- Signal: `+1` if `ΔOI/OI > 0`, `-1` if `< 0`, no trade if `== 0` or missing.
  Sign distribution over all selected rows: 86 long / 93 short (structural
  fact, not an outcome).

## 5. Return / cost / metric

- Entry price `P_in = close(E)`; exit price `P_exit = close(E+24h)`; gross
  direction-adjusted return in bps:
  `gross_bps = dir * (P_exit/P_in - 1) * 1e4`.
- Round-trip cost: canonical `base_round_trip_cost_bps() = 18.1 bps`
  (fee 5 + spread 2 + slippage 2 per leg ×2 + precision 0.1).
- Funding cost: the three actual realized Gate funding rates settled at
  `E+8h`, `E+16h`, `E+24h`; long pays, short receives (repo canonical
  convention: `fund = sum(rate_i) * 1e4`; `net = gross - 18.1 - dir*fund`).
  Missing funding leg → no trade (already excluded by panel construction).
- Venue spread is a data-availability boolean only; measured spread is NOT
  added (`venue_cost_verified=false` at research stage). This does not relax
  the cost model; it is the documented h-xsec research convention and blocks
  certification-grade claims.
- Primary metric **`net_8h_bps`** := mean per-trade net bps over the 8h-sampled
  purged OOS (reported also as `net_edge_bps`).

## 6. Windows (frozen formulas)

On the ordered 179 selected rows (`n=179`):

- `min_bars = 40` (warmup), `oos_frac = 0.6` → `oos_start_raw = 107`;
- `purge = 1` (24h horizon), `embargo = max(1, int(n*0.01)) = 1`;
- IS = selected rows `[40, 106]` → 67 observations;
- OOS = selected rows `[109, 178]` → 70 observations;
- feature availability ≤ decision row time; execution at `E`; exit at `E+24h`;
  purged boundary between IS and OOS (rows 107–108 excluded), embargo row 108;
- no overlap between trades; OOS never used for any parameter or cell choice.

## 7. Research Gate (unchanged, absolute)

Primary OOS only:

- `n ≥ 50` OOS trades;
- `net_edge_bps > 0`;
- `CI-low ≥ 22 bps` (time-block bootstrap, block_size=3 consecutive daily
  decisions, seed 0, 2000 resamples — repo `time_block_bootstrap_mean_ci`);
- cost-aware, purged, embargoed, anti-leakage, provenance-valid;
- output strictly one of `PASS` / `FAIL` / `INVALID` / `EVIDENCE MISSING`.

Threshold 22 bps is absolute and will not be modified for any reason.

## 8. Regime diagnostics (non-gating, ≤3 cells)

Registered on OOS trades only, using causal trailing values known at `E`:

1. funding tercile (aligned funding rate ≤ `E-8h`, 3 bins);
2. volatility tercile (std of the last 20 daily `close(E)` returns);
3. funding × volatility double-condition (high-funding ∧ high-volatility).

Each cell requires ≥30 OOS observations to be reported, otherwise the cell is
`NOT VERIFIED / EVIDENCE INSUFFICIENT`. Cells never enter the Research Gate
(regime fishing is forbidden); they are reported for context only.

## 9. Robustness (pre-registered)

Run only if the primary OOS gate passes, without changing any parameter:

- R1 degraded OOS: second half of the OOS window (selected rows `[143,178]`,
  36 rows), same gate thresholds on net and CI-low (sample gate n≥50 applies to
  the primary OOS only and is explicitly not applied to the smaller robustness
  cells; nothing is relaxed — the same 22 bps / positive-net criteria apply).
- R2 cost stress: full OOS with round-trip cost ×1.5 (27.15 bps), same CI-low
  and positive-net criteria.
- Long-only and short-only legs are reported as diagnostics (non-gating).
- Robustness failure → HONESTLY REJECTED / UNIT CLOSED; no parameter rescue.

## 10. Replication (pre-registered)

Run only if the primary OOS gate passes:

- independent implementation (does not import the discovery script), same
  frozen dataset fingerprint, parameters, cost model and windows;
- PASS requires identical OOS sample count and per-field deltas ≤ 1e-6 bps
  versus discovery (repo family convention: replication proves reproducibility
  of the historical slice, not economic stability);
- failure → HONESTLY REJECTED / UNIT CLOSED.

## 11. Budget and stop conditions

- Data window ≈180d (fixed); 1 OOS campaign; 1 freeze; 1 replication;
  pre-registered robustness; ≤1 primary variant; ≤3 regime cells.
- Data insufficiency for the frozen design → `HARD STOP — DATA BUDGET
  INSUFFICIENT` with a concrete additional-data estimate; no window expansion.
- Leakage/provenance failure → `INVALID`; cannot be repaired without a new
  prereg freeze.
- Research Gate PASS **≠** Candidate; certification and live eligibility are
  separate later gates requiring formal production-form measured evidence.

## 12. Evidence contract

Every phase output records: unit id, dataset fingerprint, feature definition,
frozen parameters, sample counts, gross/net bps, CI-low, OOS boundary, regime
breakdown, provenance (script, git HEAD), and the gate verdict. Machine lock:
`docs/audits/2026-09-02-oi-only-preregistration-lock.json`.
