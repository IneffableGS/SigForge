# H-OI-8H — OI-only Research Unit Final Report

- Date: 2026-09-02 (Asia/Shanghai)
- Verdict: **HONESTLY REJECTED / UNIT CLOSED**
- Research Gate: **FAIL** (primary OOS)
- Replication / robustness: **NOT RUN** — the pre-registration runs them only
  when the primary OOS gate passes; no result rescue is attempted.

## 1. Unit identity

`H-OI-8H` — OI-only, BTC-USDT perpetual, 8h ΔOI/OI → future h24 directional
net edge. Basis removed from scope; basis pipeline remains EVIDENCE MISSING.

## 2. Hypothesis (frozen)

H1: under pre-registered funding/volatility conditions, following the 8h OI
direction of BTC-USDT perpetual has a cost-after, positive, reproducible net
edge on future h24 returns. Directional prior (long on OI expansion, short on
OI contraction) was fixed before any outcome was produced; the sign-flip was
explicitly not run.

## 3. Frozen pre-registration

`docs/research/2026-09-02-oi-only-btcusdt-8h-preregistration.md` and machine
lock `docs/audits/2026-09-02-oi-only-preregistration-lock.json` (commit
`0f9e8cc`). Nothing in the design, cost model, window, threshold or gate was
changed after results were produced.

## 4. Dataset fingerprint

- Raw manifest fingerprint:
  `fff034c7804094daba63697e37a035b28505ce5a617706eb8e53b5a71f3e0cb2`
  (OI 1080 rows, funding 540 rows, OHLCV 4321 rows; sha256-per-file manifest).
- Panel sha256:
  `3cbec51df3df1a4c189990025cd8c3e6b54933272c6481d49ee0da0a4bf95367`
  (536 fully-qualified 8h rows).
- Panel file verified byte-identical to the frozen fingerprint at run time.

## 5. Data provenance

Gate.io public API only (`contract_stats`, `funding_rate` paginated,
`candlesticks`); Binance 451-restricted in this environment and **no Binance
data is claimed**. Retrieval 2026-09-02T13:33:45Z; scripts
`scripts/oi_unit_collect.py` + `scripts/oi_unit_prepare.py`; data-quality
validation (gap-free series, zero interior missingness) in
`docs/audits/2026-09-02-oi-only-data-prep/validation.json`.

## 6. OOS boundary

179 non-overlap decision rows (24h spacing, 2026-03-07 00:00 →
2026-09-01 00:00 UTC). IS rows 40–106 (67), OOS rows 109–178 (70), purge 1,
embargo 1 (frozen formulas, derived from the dataset before any outcome
computation).

## 7. Leakage checks

PASS: sorted unique timestamps, 24h-spaced selected rows, signal inputs
available at/before entry, realized funding legs restricted to the holding
window, interior missingness zero. No leakage / provenance failure.

## 8. Discovery result (primary OOS)

| metric | value |
| --- | --- |
| OOS sample count | 70 (long 26 / short 44) |
| OOS gross edge | −40.76 bps |
| OOS net edge (`net_8h_bps`) | **−58.57 bps** |
| OOS CI-low / CI-high | −113.78 / −8.74 bps |
| OOS win rate | 41.4% |
| IS net edge | +16.81 bps (67 trades) |

Evidence: `docs/audits/2026-09-02-oi-only-oos/discovery_results.json`,
evidence_id `47ff8789051878914455c6cb` (git HEAD at run: `HEAD` recorded in
JSON provenance).

## 9. Replication result

NOT RUN (gate FAIL). The pre-registered replication only executes after a
primary OOS gate PASS; running it on a failing primary would be result rescue.

## 10. Robustness result

NOT RUN (gate FAIL), for the same reason. Regime diagnostics (non-gating,
pre-registered cells) were computed on OOS:

| cell | n | mean net bps | status |
| --- | --- | --- | --- |
| high funding tercile | 24 | −26.55 | NOT VERIFIED (n<30) |
| high volatility tercile | 23 | −65.13 | NOT VERIFIED (n<30) |
| high funding ∧ high volatility | 8 | −47.47 | NOT VERIFIED (n<30) |

No cell is used to rescue the primary result.

## 11. Research Gate result

**FAIL** — `NEGATIVE_NET_EDGE` (−58.57 bps) and `CI_BELOW_THRESHOLD`
(CI-low −113.78 < 22 bps). n=70 ≥ 50 and leakage/provenance were clean; the
failure is economic, not mechanical.

## 12. Candidate consideration

NOT REACHED. Research Gate PASS is a precondition for candidate consideration;
no candidate was created or considered.

## 13. Certification status

N/A — no certification run; `CERTIFIED_CANDIDATE` and `REAL_TRADING_ELIGIBLE`
are unchanged. `venue_cost_verified=false` (research stage).

## 14. Failure / limitation

- The frozen directional interpretation (follow 8h OI direction) shows a
  negative, statistically insignificant-at-threshold OOS edge in this ~180d
  window; IS-to-OOS sign reversal. The result does not establish any edge.
- Regime cells are underpowered (n<30) → NOT VERIFIED; no claim is made about
  funding/volatility-conditioned sub-samples.
- Limitations: single venue (Gate), single ~180d window, single asset; results
  are historical-slice facts only.

## 15. Reproduction instructions

1. `python scripts/oi_unit_collect.py` (writes raw dataset + manifest);
2. `python scripts/oi_unit_prepare.py` (panel + validation, requires
   `data/oi_research_unit/validation.json` fingerprint match);
3. `python scripts/oi_unit_discovery.py` (requires panel sha256 match with the
   frozen lock; writes `docs/audits/2026-09-02-oi-only-oos/discovery_results.json`).

Re-running with the same frozen inputs reproduces the identical JSON.

## 16. Next Human Gate

`NONE — UNIT CLOSED`. Research STOP remains in effect; no admission state
changed; no new data budget or window expansion is requested.

---

## OI RESEARCH UNIT FINAL STATUS

- STATUS = **HONESTLY REJECTED / UNIT CLOSED**
- RESEARCH GATE = **FAIL** (n=70, net_edge −58.57 bps, CI-low −113.78 bps < 22)
- CANDIDATE CONSIDERATION = **NOT REACHED**
- CERTIFICATION = **N/A / NOT RUN**
- REAL_TRADING_ELIGIBLE = **UNCHANGED (false)**
- DATA FINGERPRINT = `fff034c7804094daba63697e37a035b28505ce5a617706eb8e53b5a71f3e0cb2`
- OOS WINDOW = 2026-06-24 00:00 … 2026-09-01 00:00 UTC decision rows
  (rows 109–178 of 179)
- n = 70
- NET EDGE = −58.57 bps (`net_8h_bps` mean per trade)
- CI-LOW = −113.78 bps
- REPLICATION = NOT RUN (gate FAIL)
- ROBUSTNESS = NOT RUN (gate FAIL)
- EVIDENCE = `docs/audits/2026-09-02-oi-only-oos/discovery_results.json`
- COMMITS = data prep `6a462fd` · prereg freeze `0f9e8cc` · this closure
- PUSH = NO
- PR = NO
