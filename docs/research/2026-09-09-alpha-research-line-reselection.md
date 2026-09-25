# SigForge — Alpha Research Line Reselection Architecture Review

- Date (UTC): 2026-09-09
- HEAD: `c18d5fa`
- Phase: 10 — RESEARCH GOVERNANCE / NO EXPERIMENT EXECUTION
- Status: REVIEW COMPLETE

---

## 1. Current Research Baseline（审计）

```text
Experiment 1            = CLOSED（SOLUSDT 1H simple rule-based）
Experiment 1B           = CLOSED（BTC/ETH/SOL 1H replication）
1H Rule-Based Line      = CLOSED
Experiment 0            = KEEP / IMMUTABLE
Phase 8.1C              = HOLD
Production              = UNCHANGED
Execution               = UNCHANGED
Mainnet                 = NO TRADING
```

参考 artifacts：

```text
docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md
docs/research/2026-09-08-experiment-1-1h-core-alpha-results.md
docs/research/2026-09-08-experiment-1b-multisymbol-preregistration.md
docs/research/2026-09-08-experiment-1b-multisymbol-results.md
docs/research/2026-09-08-1h-rule-based-alpha-line-closure.md
data/experiment1b_research/audit.json
data/experiment1b_research/results.json
docs/audits/2026-09-08-trading-timeframe-alpha-architecture-review.md
```

## 2. What Was Actually Closed (and What Was Not)

Closed (negative/inconclusive evidence, per pre-registered tests):

- Directional single-symbol 1H rule families on SOLUSDT（Experiment 1）
- Cross-symbol replication on BTC/ETH/SOL 1H（Experiment 1B）
- Earlier directional R3/R4 technical families and unconditional funding carry
- Cross-sectional relative price strength H-XSEC-4H（NOT CERTIFIED）
- Cross-sectional funding reversal H-FUNDREV（REJECTED/CLOSED）
- Cross-sectional realized-vol reversal H-VOLX（REJECTED/CLOSED）
- Cross-sectional aggTrade order-flow reversal H-OFLOW（REJECTED/CLOSED）

Not closed:

- Relative-value/basis/carry mechanisms that require information not yet
  available in usable history（spot-perp basis、longitudinal OI/BBO/trades）
- Any mechanism with a genuinely new information source collected forward
- ML/AI（not attempted, but currently under-powered by data）
- The statement "crypto has no alpha" — we only closed tested constructions.

## 3. First-Principles Reframing

Question is not "what indicator next?" but:

> What economic mechanism should SigForge capture, and what information
> source proves that mechanism exists?

Distinctions that must remain separate:

```text
Timeframe hypothesis   ≠ Alpha mechanism hypothesis
Alpha mechanism        ≠ Feature family
Feature family         ≠ Model class
Model class            ≠ Execution timing
```

Experiment 1/1B falsified one narrow cell of this space:

```text
(1H OHLCV technical rules) × (direction) × (BTC/ETH/SOL) × (net after cost)
```

It did not falsify:

- cross-asset relative value built on funding/basis dispersion with a new
  information source;
- mechanisms whose economic premise is "positioning/carry" rather than
  "price pattern";
- mechanisms requiring microstructure data that SigForge does not yet hold
  for a long enough history.

## 4. Candidate Lines A–H

### A. 1H Broader Feature Research

- Economic hypothesis: unclear unless a specific new information source is
  named. If "more technical indicators on the same OHLCV," it is feature
  mining of the same price-pattern hypothesis — LOW independence.
- Information: OHLCV-derived = no new source. Funding = already tested
  (carry/reversal closed). OI/basis = data gap.
- Data availability: funding yes; OI historical gap (~20 days SOL only);
  historical basis gap.
- Statistical power: same limited universe; parameter space larger → worse
  multiple-testing profile.
- Recommendation: **REJECT as currently framed**（除非绑定新数据源）.

### B. Cross-Sectional Multi-Symbol Research

- Economic hypothesis: relative value / dispersion. This is genuinely
  distinct from single-symbol direction, and it was NOT closed by
  Experiment 1/1B.
- However, repo evidence shows the same broad relative-value construction
  space has been tested on 19×4H modern window and rejected:
  price relative strength (H-XSEC), funding reversal (H-FUNDREV), vol
  reversal (H-VOLX), aggTrade flow (H-OFLOW).
- A NEW cross-sectional line would need either a new information source
  (e.g., basis, OI, BBO, liquidations), a new universe/timeframe, or a
  different mechanism (e.g., liquidity-adjusted ranking).
- Statistical power at 1H is currently weak: only BTC/ETH/SOL have 6y 1H
  local futures history; 19-symbol breadth exists at 4H for shorter windows.
- Recommendation: **CONDITIONAL / DEFER** — not next without a new source
  or data window.

### C. Multi-Timeframe Alpha

- MTF is an architecture overlay, not an alpha mechanism. Phase 8.2 kept it
  an architecture hypothesis; Experiment 1/1B did not validate a core alpha.
- Rule: validated mechanism first, overlay later.
- Recommendation: **DEFER**.

### D. Market-Neutral / Relative-Value

- Overlaps B/E; not an independent mechanism unless the neutralization
  exposes a specific new source (basis, funding dispersion, liquidity).
- Recommendation: **DEFER / REJECT as separate line**.

### E. Funding / Basis / Carry

- Economic hypothesis: perp funding is a positioning/carry signal; basis is
  an arbitrage tension.
- Evidence: unconditional carry was negative; funding-dispersion reversal
  was rejected; 4H windows.
- What remains genuinely untested with data not yet available:
  - spot-perp basis history
  - funding × regime conditioning (pre-registered earlier, sparse)
  - cross-exchange basis/arbitrage windows
- Data: funding yes; historical basis gap (spot history not held for the
  long window); OI gap.
- Recommendation: **DEFER** until basis data is acquired (forward or new
  historical source), then CONDITIONAL.

### F. Order-Flow / Microstructure

- Economic hypothesis: order flow carries information beyond price.
- Evidence: H-OFLOW (aggTrade imbalance at 4H) rejected. True L1 BBO/trades
  history is sparse (per-symbol 3 days in r2; trades_timeseries empty).
- Live collection infrastructure exists (bookticker collector), but no long
  research history yet.
- Cost/mainnet complexity: high; latency-sensitive.
- Recommendation: **DEFER to forward data collection**; not researchable now.

### G. ML / AI

- Gate: not enough cross-sectional breadth, long-history features, stable
  labels, or evidence of a base mechanism to prevent garbage-in.
- ML cannot rescue a hypothesis line that lacks an information source.
- Recommendation: **DEFER / REJECT** under current data.

### H. Pause Alpha Research / Keep Research Closed

- Given the breadth of prior negative/rejected results and data gaps, this is
  the only recommendation with no unexamined assumptions.
- Recommendation: **RECOMMEND NEXT** as default.

## 5. Decision Matrix

| Research Line | Economic Hypothesis | New Info | Data Feasibility | Stat Power | Robustness | Cost Survivability | Mainnet Fit | Complexity | Governance Risk | Recommendation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A Broader 1H features | unclear/same price pattern | LOW | MEDIUM | LOW–MED | LOW | MED | MED | LOW | HIGH | REJECT (unless new source) |
| B Cross-sectional | relative value/dispersion | MED (source-dependent) | MED | LOW (1H)/MED (4H) | MED | MED | MED | MED | HIGH | CONDITIONAL |
| C Multi-Timeframe | overlay only | LOW | MED | n/a | n/a | n/a | HIGH | MED | MED | DEFER |
| D Market-neutral/RV | overlaps B/E | LOW | MED | LOW–MED | MED | MED | MED | MED | MED | DEFER/REJECT |
| E Funding/Basis/Carry | carry/positioning tension | HIGH for basis; MED for funding | GAP for basis | MED | MED | HIGH | HIGH | LOW–MED | HIGH | CONDITIONAL (basis data first) |
| F Order-flow/micro | information in flow | HIGH | GAP historical | n/a now | n/a | n/a | MED–HIGH | HIGH | MED | DEFER (forward data) |
| G ML/AI | unspecified | LOW-MED | GAP | LOW | n/a | n/a | n/a | HIGH | VERY HIGH | DEFER/REJECT |
| H Pause/Closed | — | — | — | — | — | — | — | LOW | LOW | RECOMMEND NEXT |

## 6. Ranking

```text
Rank 1  H — Pause/Keep research closed（no data-supported novel line today）
Rank 2  E — Basis/funding carry conditional on acquiring basis history
Rank 3  F — Order-flow/microstructure after forward data collection
Rank 4  B — Cross-sectional only with a new information source/universe
Rank 5  A — Broader 1H features（reject as same-hypothesis mining）
Rank 6  C/D/G — defer/reject
```

Ranking rationale: no candidate offers simultaneously (a) a distinct economic
mechanism, (b) a genuinely new information source, and (c) sufficient
historical data today.

## 7. Decision Tree

```text
Phase 10 review
    |
    +-- data-supported novel line? -------- NO  -> KEEP RESEARCH CLOSED
    |                                          (recommended now)
    |
    +-- basis/spot-perp history available? -> YES -> funding/basis carry study
    |
    +-- forward BBO/trades data collected? -> YES -> microstructure study
    |
    +-- cross-sectional with new source?  -> YES -> new cross-sectional study
```

## 8. Recommendations / Answers

- Q1 Closed: directional 1H OHLCV technical rule families on BTC/ETH/SOL,
  net after fee/slippage/funding, OOS.
- Q2 Open: mechanisms needing new info sources (basis, OI, flow) or new
  universe; ML only after data prerequisites.
- Q3 Same-hypothesis mining: A (technical expansion), C/D overlays.
- Q4 Cross-sectional: partly tested and rejected on existing 4H data;
  only new-source variants are worth future work.
- Q5 Broader features: no new information if OHLCV-derived; reject.
- Q6 ML: insufficient data/statistical base; defer.
- Q7 MTF: defer until a mechanism is validated.
- Q8 Next line: none today.
- Q9 Why: no combination of distinct mechanism + new data + statistical power.
- Q10 If none: stay closed; optionally acquire basis/flow history first.

```text
PHASE 10 STATUS

1H Rule-Based Alpha = CLOSED
Experiment 1        = CLOSED
Experiment 1B       = CLOSED
Experiment 0        = KEEP / IMMUTABLE
Phase 8.1C          = HOLD
Production          = UNCHANGED
Execution           = UNCHANGED
Mainnet             = NO TRADING
```

```text
RECOMMENDED NEXT HUMAN GATE:
KEEP ALPHA RESEARCH CLOSED
（或，若先授权数据采集：AUTHORIZE BASIS / SPOT-PERP HISTORY ACQUISITION）
```

This document adds no production behavior and performs no experiment.
