# 1H Rolling-30D Strategy-Driven Production Mainline (Gate 1)

> **Type:** Governance decision record (mainline reframe) — no runtime, no threshold
> **Date (UTC):** 2026-09-16
> **Status:** ADOPTED — Human Gate 1 (`1H Rolling-30D Strategy-Driven Production Mainline Reframe`)
> **Baseline HEAD:** `d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this record

## 1. Decision

The long-term production mainline is declared to be:

~~~text
Latest closed 1H bar
  -> Rolling historical 30D research window (as_of = that bar's close)
  -> Features / Factors
  -> Research Qualification
  -> AlphaEvidence
  -> Candidate
  -> Certification  == the STRATEGY / ALPHA VERSION (never the hourly data)
  -> Certified Strategy Version (production strategy authority binding)
  -> 每个最新 1H market context 产生 StrategyDecision
  -> TradeIntent -> Policy -> Safety / HITL -> OMS -> Binance
  -> Long-term production operation
~~~

H-BBO-CD is confirmed as an **independent, parallel research / microstructure /
venue-cost / TCA stream** and **must not be a platform-level blocking gate** for
the 1H production mainline.

## 2. Semantic definitions (normative)

### A. Discovery Window (unchanged, unit-local)

~~~text
discovery_window_days = 30   belongs to the H-BBO-CD Research Unit only
it is NOT: a platform production timer, a certification timer, a candidate timer,
           the 1H rolling window, or a live-readiness timer
~~~

### B. Production Research Window (new)

~~~text
for each latest CLOSED 1H bar, with that bar's close as the as_of boundary:
    rolling_window = [latest closed 1H] + [preceding historical 30D context]
It is a rolling lookback. It is NOT "collect 30 continuous days before trading".
Implementation: src/sigforge/layer7_evolution/research/rolling_window.py
~~~

### C. Certification Object

~~~text
Certification == Certified Strategy / Alpha Version
Certification != Certification(hourly market data)
Implementation: src/sigforge/application/strategy_authority.py
~~~

### D. Hourly Decision

~~~text
Certified Strategy Version + latest closed 1H market context -> StrategyDecision -> TradeIntent
Certification is NOT re-run per 1H bar.
Implementation: src/sigforge/application/hourly_research_cycle.py
~~~

## 3. Re-certification triggers (definitional, never calendar/hourly)

~~~text
strategy_version_changed · alpha_or_model_or_factor_definition_changed ·
frozen_evaluation_contract_changed · material_evidence_change ·
decay_or_invalidation_condition_met · governance_triggered_recertification
~~~

## 4. Threshold semantics (normative; numbers unchanged)

~~~text
alpha.min_edge_bps = 8     research-layer / exploratory / screening threshold ONLY
                           never => certified, never => production eligible,
                           never => live execution
PRODUCTION_MIN_EDGE_BPS = 22   production certification / production eligibility
certification min samples = 50
~~~

No threshold value is changed by this record. `22 bps` and `n >= 50` remain the
production hard gates.

## 5. Mainline invariants (unchanged)

~~~text
AI / research never places orders
TradeIntent -> Policy -> OMS remains the only execution spine
External executor != brain
Candidate certification is required before strategy-driven execution
no Safety Gate / HITL / Policy / OMS / Truth / Ledger / Reconciliation weakening
Frozen Zone unchanged (this record changes no Frozen artifact)
~~~

## 6. Evidence

~~~text
code   : layer7_evolution/research/rolling_window.py · application/hourly_research_cycle.py ·
         application/strategy_authority.py
tests  : tests/test_rolling_window.py · tests/test_hourly_research_cycle.py ·
         tests/test_threshold_semantics.py
audit  : docs/audits/2026-09-16-1h-rolling-30d-gate1/gate2-package.md
~~~

## 7. Non-goals

~~~text
no threshold change · no Frozen Zone change · no execution-path change ·
no H-BBO-CD contract change · no new authority plane ·
no claim that production is ready (CERTIFIED_CANDIDATE = NONE,
REAL_TRADING_ELIGIBLE = FALSE, I4 = FALSE remain in force)
~~~
