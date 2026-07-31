# ADR-0308: Regime Detection Convergence to RegimeEngineV2

- Status: Accepted
- Date: 2026-07-31
- Phase: AAE (Adaptive Alpha Engine)

## Context

Three independent regime detection implementations exist with identical 4-class labels and hardcoded thresholds:

1. `layer2_forecast/regime_router.py::detect_regime_from_snapshot(snapshot)` — lightweight, L2 model routing
2. `layer4_decision/regime.py::detect_regime(snapshot, reports)` — requires AnalystReport, L4 orchestrator
3. `layer2_forecast/training/regime.py::detect_training_regime(bars)` — OHLCV-only, training dataset labeling

Meanwhile `RegimeEngineV2` was introduced (soft probabilistic regime, configurable params, tested) but exists as a fourth parallel implementation. This violates ADR-0302 prerequisite: Regime v2 requires convergence to a single truth source before conceptual upgrades.

## Decision

1. **Designate `RegimeEngineV2` as the single truth source** for all regime detection.
2. **Three legacy functions become thin wrappers** that:
   - Preserve their existing signatures (backward-compatible)
   - Internally delegate to `RegimeEngineV2.assess()`
   - Return `dominant_regime` (single-label string)
3. **No downstream breaking changes**: all callers (RegimeRouter, orchestrator, training dataset) unchanged.
4. **No new thresholds introduced**: wrappers use default `RegimeEngineV2()` params matching legacy inflection points.

## Implementation

- `detect_regime_from_snapshot(snapshot)` → `RegimeEngineV2().assess(snapshot).dominant_regime`
- `detect_regime(snapshot, reports)` → same (`reports` unused in legacy logic, preserved for signature)
- `detect_training_regime(bars)` → build ephemeral `MarketSnapshot(ohlcv=bars)` → assess → dominant

## Consequences

**Positive:**
- Single source of truth eliminates three-way drift
- Future regime logic changes (thresholds, scoring, HMM) need only touch `RegimeEngineV2`
- Downstream consumers (optimizer, router, training) unaware of internal change
- Existing tests remain green without modification

**Negative:**
- Three thin wrappers persist (minimal maintenance cost)
- Slight indirection overhead (negligible)

## Alternatives Rejected

- **废弃三处旧函数,下游全改** — 破坏面过大,违背最小侵入原则
- **保持四处并存** — 违背 ADR-0302,允许漂移继续

## Verification

- All legacy tests (`test_phase4_5_roadmap.py::test_detect_regime_from_snapshot_event_risk`, `test_prediction_phase2.py::test_detect_training_regime_high_volatility`) must pass unchanged
- `test_regime_engine_v2.py` suite remains green
- Regime labels produced by wrappers must match legacy behavior on known snapshots
