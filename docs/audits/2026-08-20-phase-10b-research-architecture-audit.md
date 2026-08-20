# PHASE 10B-1 — Research / Alpha Architecture Audit

Date: 2026-08-20
Baseline HEAD: 0da71d0
Scope: read-only audit of the current Research/Alpha layer.

## 1. Conclusion (short)

The repository contains three overlapping Research/Alpha generations:

1. **L2 forecast models** (`layer2_forecast/models`, incl. `ml_direction.py`) —
   legacy prediction artifacts, most authority has been superseded.
2. **L7 alpha governance** (`layer7_evolution/alpha/*`, incl. `hypothesis_registry`,
   `orderbook_alpha`, `scorecard`, `governance`, `pruning`) — heuristic IC-based
   alpha governance; not the 22 bps net-CI certification path.
3. **Strategy Engine 2.0 research** (`canonical_cost.py`, `research_evaluation.py`,
   `strategy_candidate.py`, `application/strategy_engine/*`) — the new
   net-edge + cost + CI certification pipeline.

The new pipeline is the only one wired to `StrategyEngine` / Certification. It is
technically purged at the label-overlap level, but its economic evaluation is
currently **not connected to the model prediction**: it measures the
unconditional mean forward return in a fixed long/short direction rather than the
model's trade-selection edge. This is the central blocker for PHASE 10B.

## 2. Alpha / signal inventory

### 2.1 Signals that exist in code

| ID | Location | Type | Direction authority? |
|---|---|---|---|
| `ml-direction` | `layer2_forecast/models/ml_direction.py` | ML classifier artifact | legacy |
| H01 Funding Extreme Mean Reversion | `hypothesis_registry.py` | heuristic (funding zscore) | no |
| H02 Orderbook Imbalance Momentum | `hypothesis_registry.py` + `orderbook_alpha.py` | heuristic (orderbook factors) | no |
| H03 Trend Following MA Crossover | `hypothesis_registry.py` | heuristic | no |
| H04 Volatility Breakout | `hypothesis_registry.py` | heuristic | no |
| H05 Event Risk Sentiment Reversal | `hypothesis_registry.py` | LLM/news sentiment | no |
| rule-based research plugins | `layer3_research/plugins/rule_based.py` | heuristic | no |
| LLM research plugins | `layer3_research/plugins/llm.py` | LLM opinion | no |
| `run_research_evaluation` | `layer7_evolution/alpha/research_evaluation.py` | purged WF net-edge eval (new) | feeds candidate |

### 2.2 Classification

- **Real alpha hypothesis (falsifiable economic claim):** H01, H02, H03, H04.
- **Heuristic (no economic mechanism documented beyond a rule):** rule-based plugins.
- **LLM opinion (not validated):** `llm.py`, H05 news sentiment.
- **Regime heuristic:** `regime_engine_v2/v3`, `regime_label.py`.
- **Bootstrap/default/placeholder:** `ml_direction` falls back to
  `RawForecast(confidence=0.0, risk_score=0.5, trend="flat")`; `extract_ohlcv_features`
  returns `0.0` placeholders for missing/insufficient bars; `direction_label`
  returns binary with a hardcoded `0.001` threshold.
- **Dead/legacy code:** large portions of `layer7_evolution/alpha/*` (scorecard,
  governance, pruning, bandit) are not called by the new StrategyEngine path.

## 3. Leakage / bias checklist

| Check | Finding |
|---|---|
| lookahead in features | `extract_ohlcv_features(window)` uses `bars[:i+1]` only — OK |
| lookahead in labels | `forward_return(bars, i, horizon)` uses `bars[i+horizon].close` (future label) — intended |
| label overlap purge | `purged_train_end = test_i - purge_gap`; `research_evaluation` sets `purge_gap=horizon` — OK for label overlap |
| embargo | `embargo_pct` applied — partial, coarse |
| train/test contamination | growing-window refit per test point; no cross-window contamination found — OK |
| feature timestamp mismatch | features at bar `i` aligned with label `[i, i+horizon]` — OK |
| horizon mismatch | `StrategyEngine` rejects when `research.horizon != opportunity.scope_horizon` — enforced |
| cost underestimation | `research_evaluation` accepts caller-provided `TradingCost`; UNKNOWN components make `total_bps=None` (fail-closed) — OK at contract level |
| multiple testing / data snooping | **NOT addressed** in the new pipeline; no multiplicity accounting |
| long/short asymmetry | new pipeline forces a single `direction` and does not split long/short — gap |
| regime overfitting | new pipeline hardcodes `regime="all"`; no regime split — gap |
| survivorship bias | 19-symbol 4h panel is recent-only; SOL 1h is single-symbol (survivorship of SOL itself) — documented limitation |
| calibration | `brier_score=None` always; no calibration — gap |

## 4. Research → Alpha → Candidate authority

Current single-direction authority (production):

```
TradeService.trade
  -> run_candidate_selection (universe -> CandidateOpportunity, observational)
  -> AnalyzeService.analyze (legacy L4/PM still runs; produces intent)
  -> candidate recommendation -> None
  -> candidate_mainline_blocks_execution -> BLOCK all normal modes w/o certified candidate
```

`StrategyEngine.decide` is the intended single authority and is fail-closed, but it
is **not yet the runtime producer of normal OPEN intents** (the legacy PM still
produces the intent object; it is then blocked by the candidate gate). Direction
authority is therefore **gate-neutralized** rather than **physically replaced**.

## 5. Research Gap Matrix

| Dimension | Current state | Gap |
|---|---|---|
| Hypothesis contract | partial (`strategy_hypothesis.py`, untracked) | no economic rationale + provenance enforcement |
| Economic evaluation | unconditional directional return, not signal-selected | P0 |
| Purged walk-forward | present | embargo coarse; no independent-sample sub-sampling |
| Cost model | canonical `TradingCost`, UNKNOWN!=0 | not yet wired into a signal-driven backtest |
| CI | normal approximation per-horizon | no bootstrap; no multiplicity correction |
| Long/short split | absent | P1 |
| Regime split | absent (hardcoded `all`) | P1 |
| Symbol scope | single-symbol only | P1 |
| Turnover / trade count | absent | P1 |
| Calibration | absent | P2 |
| Anti-overfitting controls | absent | P0 |
| StrategyEngine interface | strict gates exist | research evidence -> context not yet produced end-to-end | P1 |

Legend: P0 = blocks a defensible alpha claim; P1 = blocks certification-grade evidence;
P2 = should fix for production; P3 = cleanup.

