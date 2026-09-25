# SigForge — RC-01 / RC-03 Research Closure Record

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` (master, ahead 3, uncommitted prior work untouched)
- Type: Research Protocol Closure (research plane only; no governance semantic change)

## Decision

```text
RC-01 = FALSIFIED   (closed; do not reopen via regime conditioning, threshold,
                     symbol, horizon, or cost tuning)
RC-03 = NOT_READY / CLOSED
         TRUE BLOCKER = post-hoc threshold / condition definition
```

## RC-01 Closure Evidence (falsification spike, pre-registered)

- Cell: SOLUSDT zscore_24 / zscore_48, h12, 14bps round-trip.
- Reproduction vs `data/experiment1b_research/results.json`: exact match
  (z24: TRAIN -16.45 / VAL +3.09 / OOS +6.35 bps, n=254; z48: -21.24 / +4.97 / +3.47, n=238).
- Yearly net14: positive only 3/7 calendar years; 2025Q2 strongly negative
  (z24 -42.4 / z48 -45.6 bps); 2026Q2 negative.
- Pre-registered temporal tests: 365d rolling 4/60 positive; 730d rolling 0/48;
  180d sequential blocks 8/12 negative (z24).
- OOS internal forward split: 2026H1 z24 -0.7 / z48 -7.5 bps (fail at 14bps).
- Cross-symbol replication (BTC/ETH, full grid, no selection): all OOS net14
  negative (BTC -10.9/-10.6; ETH -1.2/-4.5 bps).
- Multiplicity: 126-cell OOS ranking t-rank 2/126 (naive p=0.016), but circular
  block bootstrap (168h, B=600/symbol-seed200): p(null max mean >= 15.1) = 0.248,
  p(null max t >= 0.54) = 0.360, p(null RC-01 mean >= 6.35) = 0.070,
  p(null positive-cell-count >= 6) = 0.122. Selection bias not excludable.
- Verdict: pattern consistent with time-period dependence + selection bias.

## RC-03 Closure Evidence (conditional gross edge audit)

- Clue (volHIGH / trendUP / funding<=0) audit findings:
  1. original vol threshold = OOS trade median (post-hoc, not a priori);
  2. original funding condition = holding-window funding (look-ahead, not tradable);
  3. conjunction never evaluated in RC-01 (marginal splits only);
  4. tradable re-definitions: OOS-median variant +51.8bps gross (n=78, OOS only)
     vs full-history-median variant -11.0bps gross / -24.5bps net14 (n=80,
     frequency 3.1% of bars, 9-22 trades/yr, zero trades in 2024/2026).
  5. sign flips with threshold provenance -> hypothesis not freezable without
     post-hoc choice.
- Verdict: NOT_READY; no pre-registration issued.

## Discovery Dataset Designation

```text
DISCOVERY / EXPLORATORY = experiment1 + experiment1b
  (SOL/BTC/ETH 1H klines + funding, 2020-09-14 -> 2026-08-16/20)
Also fully consumed: basis-v1 (basis/carry line, closed),
RG-05/RG-05v2 (114+18 cells, 0 qualified), RG-06 (42 cells, 0 qualified),
H-XSEC / H-FUNDREV / H-VOLX / H-OFLOW / H-LIQX (rejected).
```

Use restrictions: replication, falsification, method validation, previously
preregistered analysis, diagnostics only. No further unrestricted
factor x horizon x symbol x threshold search.

## Governance

```text
No Certification threshold change (22bps / n>=50 / net>0 unchanged)
No Candidate, ResearchResult, ResearchEvidence, Qualification created
No production / Frozen Zone / execution changes
No orders, no measurement authorization
No commit, no push
```
