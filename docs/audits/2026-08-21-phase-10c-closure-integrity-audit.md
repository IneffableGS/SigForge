# PHASE 10B/10C Final Research Closure — Read-Only Integrity Audit

Date: 2026-08-21
Audit mode: read-only. No production code, Certification, thresholds,
Risk/Safety/StrategyEngine modified. No new research wave.

## Verdict

```
FINAL CLOSURE APPROVED
```

All five audit points hold. Two minor disclosures (P2/P3) do not change the
single verdict: NO-CANDIDATE.

## 1. 222 cells 统计口径 — HOLDS

Verified from persisted artifacts:

| phase | count | source |
|---|---:|---|
| PHASE 10 ml-direction | 6 | prior phase report (BTC/ETH x h6/h12/h24) |
| 10B hypotheses | 15 | `2026-08-20-phase-10b-research-results.md` table (5 x 3) |
| 10C 2A | 54 | results.json (27 + 27) |
| 10C 2B | 90 | wave2b_results.json (45 + 45) |
| 10C 2C | 3 | wave2c_results.json (h6/h12/h24 portfolio cells) |
| 10C 2D | 54 | wave2d_results.json (27 + 27) |
| total | 222 | arithmetic verified |

Notes (not blockers): (a) 2D is 54 cells x 2 models = 108 model evaluations;
the closure label "54 model-cells" is imprecise but the total is consistent.
(b) PHASE 10 counted symbol x horizon (direction fixed); the numbers are carried
from the prior phase report, not a regenerable artifact in docs (P3 provenance).
Either convention leaves the verdict unchanged.

## 2. 2D +40.3 bps / n=70 — CORRECTLY REJECTED BY HARD GATES

From wave2d_results.json, panel h6 RANG-S calibrated:

- n = 70 (>= 50: sample gate PASS)
- net = +88.64 (positive: net gate PASS)
- CI low = +40.26 (>= 22: CI gate PASS)
- `certified = False`, reasons = ["SPREAD_UNKNOWN_FAIL_CLOSED"]

The only hard rejection in the code is venue cost (spread UNKNOWN -> fail
closed). The user certification contract additionally requires complete
verified cost + multiplicity accounted for + calibration overfit scrutiny; the
cell fails those too (2-param IS calibration on 79 days, best of 54 comparisons,
no multiplicity correction). Correctly rejected.

## 3. `venue_cost_verified=False` — IS A HARD CERTIFICATION GATE

- wave2b.py:139/156, wave2c.py:218/231, wave2d.py:192/208: `certified=False`
  hardcoded, `SPREAD_UNKNOWN_FAIL_CLOSED` prepended unconditionally,
  `venue_cost_verified=False` fixed.
- The user's certification contract requires "complete verified cost"; spread is
  UNKNOWN (orderbook/trade tables empty) -> fail-closed is correct.
- Disclosure: the canonical `certify_candidate` helper (unchanged since
  7e6be30) checks only CI/sample/net; venue cost is enforced upstream in the
  research runners by construction (no candidate object is ever built). This is
  a layering note, not a blocker.

## 4. Multiplicity — NOT IN THE AUTOMATED CERTIFICATION LOGIC (disclosed, not a blocker)

- `rg` for multiplic/bonferroni across src: zero hits. No wave runner or
  `certify_candidate` applies multiplicity correction.
- The closure doc states this accurately: "no multiplicity correction is needed
  for the verdict (all fail the base gate); if a future cell approaches the
  gate, Bonferroni applies."
- P2 gap: the user contract lists multiplicity as a certification requirement,
  but it is report-level accounting only. It does not affect the current verdict
  because the only near-passing cell (2D +40.3/n=70) is rejected on venue cost
  regardless.

## 5. 20-bar regime bug — EVIDENCE CHAIN COMPLETE

- Pre-fix divergence: `causal_regime` (evaluator.py:73-74) uses 20-bar momentum
  (closes[-1]/closes[-21]); `build_causal_frame` used `momentum_24` for the
  regime label.
- Persisted pre-fix evidence: wave2a-results doc line 86: SOL RANG h12 n=99
  net +29.5, CI [-19.5, +78.9].
- Fix (4762b56): added `momentum_20` (features.py:36), regime uses it
  (features.py:51); `momentum_24` retained for the MOM-1 signal (features.py:35,
  67); regression test `test_fast_regime_matches_slow_20bar_definition` forces
  the divergence.
- Post-fix evidence: results.json SOL RANG h12 n=77 net -53.5, CI low -127.0.
  The +29.5 artifact is gone under the canonical definition.

## 6. Governance

`git diff --stat 0da71d0 HEAD` for `layer5_execution/**`,
`application/hitl_gate.py`, `application/strategy_engine/**`,
`strategy_candidate.py`, `production_contract.py` = EMPTY. 22 bps value remains
`PRODUCTION_MIN_EDGE_BPS = 22.0`. No Mainnet, no Paper/Shadow, no force_open /
probe.

## Final status

```
PROFITABILITY = NOT_PROVEN
CERTIFIED_CANDIDATE = NONE
REAL_TRADING = NO
PAPER/SHADOW = BLOCKED
RESEARCH_STATUS = CLOSED_OR_PAUSED
```

