# Orderbook Alpha Engine + Market Regime Engine v2 — Design Spec

> Status: Approved (brainstorming). Next step: writing-plans.
> Date: 2026-07-30
> Scope: Adaptive Alpha Engine Phase — first parallel batch (Data → Factor / Regime → Prediction v2).

## Goal

Deliver two decoupled, offline-verifiable alpha capabilities that both feed the
already-frozen Prediction v2 contract, without touching live TradeIntent /
execution:

1. **Orderbook Alpha** — a new \`orderbook\` factor set inside the existing
   \`layer2_factor\` framework (reusing IC / decay / leaderboard / profiles
   governance).
2. **Regime Engine v2** — a new \`RegimeEngineV2\` that produces a probability
   distribution over the existing 4 regimes and fills Prediction v2's
   \`regime_probability\` field, while staying backward compatible with the legacy
   single-string label consumers.

Everything ships flag/profile default OFF: zero live impact, fully
verifiable / backtestable / reversible.

## Agreed Design Decisions (brainstorming)

1. Orderbook Alpha = new factor set inside existing \`layer2_factor\` (reuse
   IC/decay/leaderboard/profiles governance). *(chosen A)*
2. First version = single-snapshot static factors only (imbalance, spread_bps,
   depth slope, microprice deviation, top-of-book concentration). No time-series /
   streaming book. *(chosen A)*
3. Regime v2 = new \`RegimeEngineV2\` producing
   \`{regime_probability, dominant_regime, confidence}\`; \`dominant_regime\` stays
   string-compatible; flag-gated gradual replacement of the two legacy call
   sites. *(chosen A)*
4. Keep the current 4 regime classes; convert hard thresholds into soft
   (continuous) scores normalized into a probability distribution — no training,
   fully explainable, \`dominant_regime = argmax\`. *(chosen A)*
5. The two modules are runtime-decoupled; they only share "same development
   batch + non-overlapping write set". No runtime dependency. *(chosen A)*
6. First version delivers offline evidence only; all flags/profiles default OFF;
   no live impact. *(chosen A)*

Implementation baseline: **Plan 甲 (dual-track thin integration)**.

---

## Existing Context (verified in code)

- \`layer2_factor\` is a mature factor framework: \`FACTOR_SETS\`
  (technical/derivatives/onchain/news/graph), \`registry.py\` \`compute_*\`
  functions returning \`dict[str, float]\`, plus IC / decay / leaderboard /
  profiles / neutralize infrastructure.
  - \`src/sigforge/layer2_factor/registry.py\` — \`FACTOR_SETS\`, \`compute_technical\`, ...
  - \`src/sigforge/layer2_factor/engine.py\` — \`FactorEngine.compute()\` with
    fast/daily/all tiers; fast tier = technical/derivatives/graph (live fetch).
  - \`src/sigforge/layer2_factor/schema.py\` — \`FactorRow\`, \`FactorICResult\`, \`FactorDecayResult\`.
- Real orderbook source exists:
  \`src/sigforge/layer1_data/sources/public_binance.py\` →
  \`PublicBinanceFuturesOrderBookSource.fetch()\` returns a single depth snapshot
  dict. \`MarketSnapshot.orderbook: dict | None\` holds it.
  - dict fields: \`bids\`, \`asks\` (\`[[price, qty], ...]\`), \`bid_depth_notional\`,
    \`ask_depth_notional\`, \`imbalance\`, \`spread_bps\`, \`best_bid\`, \`best_ask\`,
    \`depth_levels\`, \`source\`.
- Two duplicate regime heuristics, both returning a single string label:
  - \`src/sigforge/layer2_forecast/regime_router.py\` →
    \`detect_regime_from_snapshot()\` + \`RegimeRouter.route()\` (used by
    \`application/decision_pipeline.py:177\` for L2 model routing).
  - \`src/sigforge/layer4_decision/regime.py\` → \`detect_regime()\` (used by
    \`layer4_decision/orchestrator.py:380\` for decision state).
  - Both classify into: \`trending / ranging / high_volatility / event_risk\`.
- Prediction v2 already has \`regime_probability: dict[str, float]\`
  (\`src/sigforge/contracts/prediction.py\`). The adapter
  \`src/sigforge/contracts/adapters/forecast_to_prediction.py\` currently builds it
  as a one-hot \`{regime: 1.0}\` from the single string label
  (\`to_prediction(forecast, *, regime: str | None = None)\`). This is the exact
  seam where the real distribution plugs in.

---

## Section 1 — Orderbook Factor Definitions

New factor set \`"orderbook"\`, computed by a pure function
\`compute_orderbook(ob: dict) -> dict[str, float]\`.

| Factor ID | Meaning | Formula |
|---|---|---|
| \`ob_imbalance\` | Notional bid/ask depth imbalance | Use \`imbalance\`; if missing \`(bid_notional - ask_notional) / (bid_notional + ask_notional)\`. Range [-1, 1] |
| \`ob_spread_bps\` | Relative spread (bps), sign-adjusted | Use \`spread_bps\`; else \`(best_ask - best_bid)/mid*1e4\`. Factor = **\`-spread_bps\`** (smaller spread = better; keeps "larger factor = more favorable" convention) |
| \`ob_microprice_dev\` | Microprice vs mid deviation (bps) | \`microprice = (best_bid*ask_qty0 + best_ask*bid_qty0)/(bid_qty0+ask_qty0)\`; factor = \`(microprice - mid)/mid*1e4\`. Positive = book leans to buyers |
| \`ob_depth_slope\` | Depth decay toward top of book | \`near5_notional / total_notional\` (first 5 levels vs full). High = liquidity concentrated near top (thin, slippage-prone). Range [0, 1] |
| \`ob_tob_concentration\` | Top-of-book concentration | \`(bid_qty0 + ask_qty0)*price / total_notional\` = best level share of full book. High = fragile single-level book |

Conventions:
- **Pure function, no IO, no state** — takes one dict, returns \`dict[str,float]\`,
  same style as \`compute_technical\` / \`compute_derivatives\`.
- **Missing/exception-safe degradation** — \`orderbook\` None, empty \`bids/asks\`,
  division-by-zero → return \`{}\` (factor absent for that symbol; existing panel
  logic handles it). Never raise.
- **Direction consistency** — every factor follows "larger = more bullish /
  favorable" so existing IC sign interpretation stays consistent
  (\`ob_spread_bps\` is negated for this reason).
- **No cross-snapshot / time-series** — OFI, CVD slope, cancels deferred to v2.

---

## Section 2 — Regime v2 Soft Scoring + Result Schema

Keep the 4 classes \`trending / ranging / high_volatility / event_risk\`. Convert
hard thresholds into continuous scores, normalize into a probability
distribution.

**Inputs**: \`MarketSnapshot\` — reuse \`compute_indicators\` for
\`volatility / ma20 / ma50\`; reuse \`fear_greed_index\` and
\`metadata.news_intelligence.urgency\`. No new data source.

**Per-class raw score (>= 0):**
- \`event_risk_score\`:
  - \`fg_extreme = sigmoid(k1 * (|fear_greed - 50| - 35))\` (closer to 85/10 → higher)
  - \`urgency = clamp(news_intelligence.urgency, 0, 1)\`
  - \`event_risk_score = max(fg_extreme, urgency)\`
- \`high_volatility_score = sigmoid(k2 * (volatility - 0.035))\` (legacy threshold 0.035 = inflection)
- \`trending_score = sigmoid(k3 * (|ma20-ma50|/ma50 - 0.02))\` (legacy threshold 0.02 = inflection)
- \`ranging_score = 1 - max(high_volatility_score, trending_score)\` (residual)

**Normalize → probability:**
- \`regime_probability[r] = score_r / Σ score\` (if Σ == 0 → \`ranging = 1.0\`).
- \`dominant_regime = argmax(regime_probability)\` (= legacy string label; feeds both legacy consumers).
- \`confidence = max(regime_probability)\` (sharper distribution = more confident).

**Key conventions:**
- \`event_risk\` keeps its "priority" semantics via \`max()\` (extreme sentiment /
  urgent news naturally raise its score) rather than a hard override. \`k1\` is
  calibrated so that near the legacy trigger points (fg >= 85 / urgency >= 0.8)
  the score ≈ 0.9, guaranteeing \`dominant_regime\` matches the legacy label at
  legacy trigger points (regression-locked).
- \`k1/k2/k3\` slope constants live in settings, defaults calibrated so inflection =
  legacy threshold.
- No ohlcv / no data → \`{ranging: 1.0}, confidence = 1.0\` (matches legacy
  \`detect_regime\` fallback).

**Result Schema** (\`RegimeAssessment\`, in \`layer2_forecast/regime_engine_v2.py\`):

\`\`\`python
class RegimeAssessment(BaseModel):
    regime_probability: dict[str, float]   # 4 classes, sum = 1
    dominant_regime: str                    # argmax, legacy-compatible label
    confidence: float                       # max prob, [0, 1]
    scores: dict[str, float] = {}           # raw un-normalized scores, for debug/explain
\`\`\`

**Compatibility guarantees:**
- \`RegimeEngineV2.assess(snapshot) -> RegimeAssessment\`.
- With \`dominant_regime\`, the two legacy consumers (orchestrator, RegimeRouter)
  behave equivalently when flag ON; flag OFF fully uses the legacy path.
- Only \`regime_probability\` is the new output, feeding the
  \`forecast_to_prediction\` adapter to fill Prediction v2's same-named field.

---

## Section 3 — File-level Plan + Flags + Write-set Split

**New flags/settings** (matching existing \`AlphaSettings.rr_gate_enabled\` style,
default OFF):
- \`ForecastSettings.regime_v2_enabled: bool = False\` — controls whether
  Prediction v2 uses RegimeEngineV2's real distribution.
- \`ForecastSettings.regime_k1/regime_k2/regime_k3: float\` — slope constants,
  calibrated defaults (inflection = legacy threshold).
- Existing \`regime_router_enabled\` unchanged.
- Orderbook needs no new flag: the \`orderbook\` factor set only activates when a
  profile's \`factor_sets\` explicitly contains \`"orderbook"\` (default: none do).

### Worktree A — Orderbook Alpha (write set: \`layer2_factor\` + test)

| File | Change |
|---|---|
| \`src/sigforge/layer2_factor/orderbook.py\` | New: \`compute_orderbook(ob) -> dict[str,float]\` (5 factors + degradation) |
| \`src/sigforge/layer2_factor/registry.py\` | Add \`"orderbook": [...]\` to \`FACTOR_SETS\`; export orderbook factor ids |
| \`src/sigforge/layer2_factor/engine.py\` | In fast tier, when \`"orderbook" in sets\`, call \`compute_orderbook(snapshot.orderbook)\` per symbol and merge into panel |
| \`tests/test_orderbook_factors.py\` | New: formula correctness + degradation (None/empty/div-zero) + IC-flow smoke |

Branch: \`feature/orderbook-alpha\`.

### Worktree B — Regime v2 (write set: \`layer2_forecast\` + adapter + settings + pipeline + test)

| File | Change |
|---|---|
| \`src/sigforge/layer2_forecast/regime_engine_v2.py\` | New: \`RegimeEngineV2\` + \`RegimeAssessment\` + soft scoring |
| \`src/sigforge/core/config/settings.py\` | \`ForecastSettings\`: add \`regime_v2_enabled\` + \`regime_k1/k2/k3\` |
| \`src/sigforge/contracts/adapters/forecast_to_prediction.py\` | When flag ON, accept an optional \`regime_probability\` distribution (from v2) replacing the one-hot |
| \`src/sigforge/application/decision_pipeline.py\` | When flag ON, \`run_forecast\` uses \`RegimeEngineV2.assess()\` and passes the distribution to \`to_prediction\`; flag OFF keeps legacy \`RegimeRouter\` string path |
| \`tests/test_regime_engine_v2.py\` | New: scoring/normalization/argmax-legacy-compat + Prediction v2 emits non-empty distribution |

Branch: \`feature/regime-engine-v2\`.

### Write-set overlap check
- A touches only \`layer2_factor/*\` + 1 new test.
- B touches only \`layer2_forecast/*\`, \`settings.py\`, \`forecast_to_prediction.py\`,
  \`decision_pipeline.py\` + 1 new test.
- No file overlap. \`settings.py\` only B. \`registry.py\` only A. → Safe to run two
  worktrees in parallel; merge in any order.

### Acceptance (offline, flags default OFF)
- A: \`compute_orderbook\` unit tests green; orderbook factors' IC/decay numbers
  computable over a sample panel via the existing CLI/IC flow.
- B: with \`regime_v2_enabled=OFF\`, behavior byte-for-byte equivalent to current
  (regression); with ON, Prediction v2's \`regime_probability\` is a real
  (non-one-hot) distribution, and at legacy trigger points \`dominant_regime\`
  matches the legacy label.

---

## Section 4 — Tests, Risks, YAGNI

### Test checklist

Worktree A — \`tests/test_orderbook_factors.py\`
- Formula correctness: known bids/asks → assert each of 5 factors (imbalance
  sign, spread negated, microprice deviation direction, depth slope ∈ [0,1], tob
  concentration ∈ [0,1]).
- Degradation safety: \`orderbook=None\`, empty bids/asks, single level,
  div-zero (total=0) → return \`{}\`, no exception.
- Direction consistency: bid-heavy book → \`ob_imbalance>0\` and \`ob_microprice_dev>0\`.
- Integration smoke: \`"orderbook"\` present in \`FACTOR_SETS\`; engine merges
  factors into panel when profile includes orderbook (mock snapshot).

Worktree B — \`tests/test_regime_engine_v2.py\`
- Normalization: \`Σ regime_probability == 1\` (float tolerance); \`confidence == max(prob)\`.
- Legacy-threshold compat: \`volatility=0.05\` → dominant \`high_volatility\`;
  \`|ma20-ma50|/ma50=0.04\` → \`trending\`; \`fear_greed=90\` or \`urgency=0.9\` →
  \`event_risk\`; flat input → \`ranging\`.
- Fallback: no ohlcv → \`{ranging:1.0}\`, confidence=1.0.
- Prediction v2 wiring: \`regime_v2_enabled=ON\` → \`to_prediction\` emits
  multi-class non-one-hot distribution; OFF → legacy one-hot (existing
  \`test_prediction_v2.py\` does not regress).
- Compat regression: flag OFF → \`decision_pipeline.run_forecast\` output
  equivalent to pre-change.

### Risk register

| Risk | Level | Mitigation |
|---|---|---|
| Binance depth snapshot noisy / single-level jitter → unstable factors | Med | v1 offline IC only, no live; drop if IC/decay fails, never enters profile |
| \`snapshot.orderbook\` None in many historical/backtest samples → wide orderbook factor gaps | Med | Degrade to \`{}\`, existing panel-missing logic; IC report must note sample coverage |
| Regime slope constants \`k1/k2/k3\` mis-calibrated → dominant_regime drifts from legacy | Med | Calibrate inflection = legacy threshold + legacy-threshold compat unit tests; flag default OFF |
| \`decision_pipeline.run_forecast\` change touches L4 edge | Med | flag OFF = byte-equivalent legacy path + regression tests; v2 only in flag-ON branch |
| \`regime_probability\` key set changing from 4 classes affects Prediction v2 downstream | Low | Fixed to 4 classes + \`unknown\` fallback; field is already \`dict[str,float]\` |
| Two-worktree merge order | Low | No file overlap; merge any order, each runs its own regression |

### YAGNI boundaries (explicitly NOT in v1)
- No time-series orderbook factors (OFI, CVD slope, depth delta, cancels/spoofing) → v2.
- No streaming/incremental order book maintenance.
- No HMM/clustering regime learning; no expanding regime classes.
- No regime-modulated orderbook factor weights; no per-regime IC evaluation → roadmap enhancement.
- No orderbook factors into any live profile / composite_score.
- No \`regime_probability\` affecting confidence / R/R gate.
