# Market Regime Engine v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `RegimeEngineV2` that produces a soft probability distribution over the existing 4 regimes (`trending / ranging / high_volatility / event_risk`) plus `dominant_regime` + `confidence`, and feed that real distribution into Prediction v2’s `regime_probability` field — flag-gated (`regime_v2_enabled`, default OFF), fully backward compatible.

**Architecture:** New module `layer2_forecast/regime_engine_v2.py` converts the legacy hard thresholds into continuous per-class scores (sigmoids centered on the legacy thresholds), normalizes them to a distribution, and exposes `RegimeAssessment`. The `forecast_to_prediction` adapter gains an optional `regime_probability` param; when `regime_v2_enabled` is ON, `decision_pipeline` computes the assessment and threads the distribution into `to_prediction`. Flag OFF = byte-equivalent legacy one-hot path.

**Tech Stack:** Python 3.12, pydantic v2, pytest. Reuses `compute_indicators` (ma20/ma50/volatility), `snapshot.fear_greed_index`, `snapshot.metadata`. No new data source, no L5 zone touched.

**Worktree/branch:** `feature/regime-engine-v2`.

---

## Reference (verified)

- Legacy heuristics both return a single string, classes `trending/ranging/high_volatility/event_risk`:
  - `src/sigforge/layer2_forecast/regime_router.py` — `detect_regime_from_snapshot()` (used by `decision_pipeline.py:177` for model routing).
  - `src/sigforge/layer4_decision/regime.py` — `detect_regime()`.
- `compute_indicators(ohlcv) -> dict` (`src/sigforge/layer4_decision/indicators.py:10`) returns `ma20`, `ma50`, `volatility` (may be `None`), `price`.
- `MarketSnapshot` (`src/sigforge/layer1_data/models.py`): `ohlcv: list[OHLCVBar]`, `fear_greed_index: int | None` (line 73), `metadata: dict` (line 79).
- Prediction v2 field `regime_probability: dict[str, float]` already exists. Adapter `to_prediction(forecast, *, regime: str | None = None)` (`src/sigforge/contracts/adapters/forecast_to_prediction.py:66`) currently builds a one-hot `{regime: 1.0}` via `_regime_probability` (line 54).
- Live call site: `trade_service.py:55` — `to_prediction(forecast, regime=regime)` where `regime` is a string.
- `ForecastSettings` class at `src/sigforge/core/config/settings.py:274`.

## Legacy thresholds (to preserve as sigmoid inflection points)
- `high_volatility`: `volatility > 0.035`
- `trending`: `abs(ma20 - ma50) / ma50 > 0.02`
- `event_risk`: extreme sentiment (`abs(fear_greed - 50) >= 35`, i.e. <=15 or >=85) OR news urgency high
- else `ranging`

## File Structure
- `src/sigforge/layer2_forecast/regime_engine_v2.py` — NEW. `RegimeAssessment` + `RegimeEngineV2`.
- `src/sigforge/core/config/settings.py` — MODIFY. `ForecastSettings`: add `regime_v2_enabled` + `regime_k1/k2/k3`.
- `src/sigforge/contracts/adapters/forecast_to_prediction.py` — MODIFY. `to_prediction` accepts optional `regime_probability`.
- `src/sigforge/application/decision_pipeline.py` — MODIFY. When flag ON, compute assessment + expose it.
- `tests/test_regime_engine_v2.py` — NEW.

---

## Task 1: RegimeAssessment schema + soft scoring
**Files:** Create `src/sigforge/layer2_forecast/regime_engine_v2.py`; Test `tests/test_regime_engine_v2.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_regime_engine_v2.py
from __future__ import annotations

import math

from sigforge.layer2_forecast.regime_engine_v2 import (
    REGIME_CLASSES,
    RegimeAssessment,
    RegimeEngineV2,
)


def _snap(bars, *, fear_greed=50, urgency=None):
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar

    meta = {}
    if urgency is not None:
        meta["news_intelligence"] = {"urgency": urgency}
    ohlcv = [OHLCVBar(**b) for b in bars]
    return MarketSnapshot(
        symbol="BTC/USDT", ohlcv=ohlcv, fear_greed_index=fear_greed, metadata=meta
    )


def _flat_bars(n=60, price=100.0):
    return [
        {"timestamp": i, "open": price, "high": price, "low": price,
         "close": price, "volume": 1.0}
        for i in range(n)
    ]


def test_classes_are_four():
    assert REGIME_CLASSES == (
        "trending", "ranging", "high_volatility", "event_risk",
    )


def test_distribution_sums_to_one_and_confidence_is_max():
    eng = RegimeEngineV2()
    a = eng.assess(_snap(_flat_bars()))
    assert isinstance(a, RegimeAssessment)
    assert math.isclose(sum(a.regime_probability.values()), 1.0, abs_tol=1e-9)
    assert math.isclose(a.confidence, max(a.regime_probability.values()), abs_tol=1e-9)
    assert a.dominant_regime in REGIME_CLASSES


def test_no_ohlcv_falls_back_to_ranging():
    eng = RegimeEngineV2()
    from sigforge.layer1_data.models import MarketSnapshot

    a = eng.assess(MarketSnapshot(symbol="BTC/USDT", ohlcv=[]))
    assert a.dominant_regime == "ranging"
    assert a.regime_probability["ranging"] == 1.0
    assert a.confidence == 1.0
```

- [ ] **Step 2: Run to verify it fails**
Run: `python -m pytest tests/test_regime_engine_v2.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer2_forecast/regime_engine_v2.py
from __future__ import annotations

import math

from pydantic import BaseModel, Field

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts

REGIME_CLASSES: tuple[str, ...] = (
    "trending",
    "ranging",
    "high_volatility",
    "event_risk",
)

# Legacy inflection points (see plan).
_VOL_THRESHOLD = 0.035
_TREND_THRESHOLD = 0.02
_FG_EXTREME_DELTA = 35.0  # |fg-50| >= 35  => 15 or 85


def _sigmoid(x: float) -> float:
    if x < -60:
        return 0.0
    if x > 60:
        return 1.0
    return 1.0 / (1.0 + math.exp(-x))


class RegimeAssessment(BaseModel):
    regime_probability: dict[str, float]
    dominant_regime: str
    confidence: float
    scores: dict[str, float] = Field(default_factory=dict)


class RegimeEngineV2:
    """Soft, explainable regime scoring over the 4 legacy classes."""

    def __init__(self, *, k1: float = 0.12, k2: float = 200.0, k3: float = 350.0) -> None:
        # k1: sentiment slope; k2: volatility slope; k3: trend-gap slope.
        self._k1 = k1
        self._k2 = k2
        self._k3 = k3

    def assess(self, snapshot: MarketSnapshot) -> RegimeAssessment:
        if not snapshot.ohlcv:
            return RegimeAssessment(
                regime_probability={"ranging": 1.0},
                dominant_regime="ranging",
                confidence=1.0,
                scores={},
            )
        ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
        vol = ind.get("volatility") or 0.0
        ma20 = ind.get("ma20")
        ma50 = ind.get("ma50")
        trend_gap = 0.0
        if ma20 is not None and ma50 not in (None, 0):
            trend_gap = abs(ma20 - ma50) / abs(ma50)

        fg = snapshot.fear_greed_index
        fg_extreme = 0.0
        if fg is not None:
            fg_extreme = _sigmoid(self._k1 * (abs(float(fg) - 50.0) - _FG_EXTREME_DELTA))
        meta = snapshot.metadata or {}
        news = meta.get("news_intelligence") or {}
        urgency = news.get("urgency")
        urgency_score = 0.0
        if urgency is not None:
            urgency_score = max(0.0, min(1.0, float(urgency)))

        event_risk = max(fg_extreme, urgency_score)
        high_vol = _sigmoid(self._k2 * (vol - _VOL_THRESHOLD))
        trending = _sigmoid(self._k3 * (trend_gap - _TREND_THRESHOLD))
        ranging = max(0.0, 1.0 - max(high_vol, trending))

        scores = {
            "trending": trending,
            "ranging": ranging,
            "high_volatility": high_vol,
            "event_risk": event_risk,
        }
        total = sum(scores.values())
        if total <= 0:
            prob = {"ranging": 1.0}
        else:
            prob = {k: v / total for k, v in scores.items() if v > 0}
        dominant = max(prob, key=prob.get)
        return RegimeAssessment(
            regime_probability=prob,
            dominant_regime=dominant,
            confidence=max(prob.values()),
            scores=scores,
        )
```

- [ ] **Step 4: Run to verify it passes**
Run: `python -m pytest tests/test_regime_engine_v2.py -v` → PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer2_forecast/regime_engine_v2.py tests/test_regime_engine_v2.py
git commit -m "feat(regime-v2): RegimeAssessment + soft-scoring RegimeEngineV2"
```

---

## Task 2: Legacy-threshold compatibility tests
**Files:** Test `tests/test_regime_engine_v2.py` (append)

These lock `dominant_regime` to the legacy label at legacy trigger points. If any fail, tune `k2/k3/k1` defaults (larger k = sharper) so the triggered class dominates at threshold.

- [ ] **Step 1: Write the failing tests**
Append:

```python
def _trend_bars(n=60, start=100.0, step=1.0):
    bars = []
    price = start
    for i in range(n):
        bars.append({"timestamp": i, "open": price, "high": price,
                     "low": price, "close": price, "volume": 1.0})
        price += step
    return bars


def _volatile_bars(n=60, price=100.0, rng=8.0):
    bars = []
    for i in range(n):
        hi = price + rng
        lo = price - rng
        bars.append({"timestamp": i, "open": price, "high": hi,
                     "low": lo, "close": price, "volume": 1.0})
    return bars


def test_strong_trend_is_trending():
    a = RegimeEngineV2().assess(_snap(_trend_bars(step=2.0)))
    assert a.dominant_regime == "trending"


def test_high_range_is_high_volatility():
    a = RegimeEngineV2().assess(_snap(_volatile_bars(rng=10.0)))
    assert a.dominant_regime == "high_volatility"


def test_extreme_sentiment_is_event_risk():
    a = RegimeEngineV2().assess(_snap(_flat_bars(), fear_greed=90))
    assert a.dominant_regime == "event_risk"


def test_high_news_urgency_is_event_risk():
    a = RegimeEngineV2().assess(_snap(_flat_bars(), urgency=0.9))
    assert a.dominant_regime == "event_risk"


def test_calm_flat_is_ranging():
    a = RegimeEngineV2().assess(_snap(_flat_bars(), fear_greed=50))
    assert a.dominant_regime == "ranging"
```

- [ ] **Step 2: Run to verify**
Run: `python -m pytest tests/test_regime_engine_v2.py -v`
Expected: PASS. If a class fails to dominate at its legacy trigger, increase the corresponding slope default (`k2` for volatility, `k3` for trend, `k1` for sentiment) in `RegimeEngineV2.__init__` until the trigger-point score >= ~0.9, then re-run.

- [ ] **Step 3: Commit**

```bash
git add tests/test_regime_engine_v2.py
git commit -m "test(regime-v2): legacy-threshold dominance compatibility"
```

---

## Task 3: Settings flag + slope constants
**Files:** Modify `src/sigforge/core/config/settings.py` (`ForecastSettings`, class at line 274); Test append

- [ ] **Step 1: Write the failing test**
Append:

```python
def test_forecast_settings_has_regime_v2_flags():
    from sigforge.core.config.settings import ForecastSettings

    s = ForecastSettings()
    assert s.regime_v2_enabled is False
    assert s.regime_k1 > 0
    assert s.regime_k2 > 0
    assert s.regime_k3 > 0
```

- [ ] **Step 2: Run** → FAIL (AttributeError: regime_v2_enabled).
Run: `python -m pytest tests/test_regime_engine_v2.py::test_forecast_settings_has_regime_v2_flags -v`

- [ ] **Step 3: Add fields**
Inside `class ForecastSettings` (settings.py:274), add these fields alongside existing ones (match the file’s existing `Field(...)` style; use the same default `k` values as `RegimeEngineV2.__init__`):

```python
    regime_v2_enabled: bool = False
    regime_k1: float = 0.12
    regime_k2: float = 200.0
    regime_k3: float = 350.0
```

- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit**

```bash
git add src/sigforge/core/config/settings.py tests/test_regime_engine_v2.py
git commit -m "feat(regime-v2): add regime_v2_enabled + slope settings (default OFF)"
```

---

## Task 4: Thread distribution through the adapter
**Files:** Modify `src/sigforge/contracts/adapters/forecast_to_prediction.py`; Test append

**Context:** `_regime_probability(regime)` (line 54) returns `({regime: 1.0}, None)` or `({"unknown": 1.0}, "missing_regime")`. `to_prediction` (line 66) has signature `to_prediction(forecast, *, regime: str | None = None)`. Add an optional `regime_probability: dict[str, float] | None = None`; when provided and non-empty, use it directly (skip one-hot); else keep the exact legacy behavior.

- [ ] **Step 1: Write the failing test**
Append:

```python
def test_to_prediction_accepts_distribution():
    from sigforge.contracts.adapters.forecast_to_prediction import to_prediction
    from sigforge.layer2_forecast.schema import Forecast

    forecast = Forecast(
        symbol="BTC/USDT", horizon=6, trend="up", confidence=0.7,
        forecast_return=0.03, forecast_price=105.0, direction_prob=0.7,
    )
    dist = {"trending": 0.6, "ranging": 0.3, "high_volatility": 0.1}
    pred = to_prediction(forecast, regime="trending", regime_probability=dist)
    assert pred.regime_probability == dist


def test_to_prediction_legacy_one_hot_unchanged():
    from sigforge.contracts.adapters.forecast_to_prediction import to_prediction
    from sigforge.layer2_forecast.schema import Forecast

    forecast = Forecast(
        symbol="BTC/USDT", horizon=6, trend="up", confidence=0.7,
        forecast_return=0.03, forecast_price=105.0, direction_prob=0.7,
    )
    pred = to_prediction(forecast, regime="trending")
    assert pred.regime_probability == {"trending": 1.0}
```

Note: adjust the `Forecast(...)` kwargs to match required fields in `src/sigforge/layer2_forecast/schema.py` if construction fails; keep only what is required + the fields the adapter reads.

- [ ] **Step 2: Run** → FAIL (unexpected kwarg regime_probability).
Run: `python -m pytest tests/test_regime_engine_v2.py::test_to_prediction_accepts_distribution -v`

- [ ] **Step 3: Edit the adapter**
Change the `to_prediction` signature (line 66) to add the new param:

```python
def to_prediction(
    forecast: Forecast,
    *,
    regime: str | None = None,
    regime_probability: dict[str, float] | None = None,
) -> Prediction:
```

Then replace the regime block (lines 91-93) with:

```python
    if regime_probability:
        regime_prob, regime_flag = regime_probability, None
    else:
        regime_prob, regime_flag = _regime_probability(regime)
    if regime_flag:
        _append_degrade_reason(extensions, regime_flag)
```

- [ ] **Step 4: Run** → PASS (both new tests + existing `tests/test_prediction_v2.py` unaffected).
Run: `python -m pytest tests/test_regime_engine_v2.py tests/test_prediction_v2.py -v`

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/contracts/adapters/forecast_to_prediction.py tests/test_regime_engine_v2.py
git commit -m "feat(regime-v2): to_prediction accepts explicit regime_probability distribution"
```

---

## Task 5: Wire the pipeline (flag-gated) + compat regression
**Files:** Modify `src/sigforge/application/decision_pipeline.py` (`run_forecast`, returns `(forecast, regime_hint)` at line 247); Test append

**Context:** `run_forecast` already computes `regime_hint` (string) only when `regime_router_enabled`. Add: when `forecast.regime_v2_enabled` is ON, compute `RegimeEngineV2().assess(snapshot)` and stash its `regime_probability` so the caller can pass it to `to_prediction`. Minimal seam: attach the distribution onto the returned forecast’s extensions OR return via an added optional out-param. To avoid changing the `(forecast, regime_hint)` return contract, store the distribution on `snapshot.metadata["regime_v2"]` (metadata is a plain dict, already threaded to the ledger stage). The ledger projection at `trade_service.py:55` then reads it.

- [ ] **Step 1: Write the failing test**
Append:

```python
def test_pipeline_stashes_distribution_when_enabled():
    """When regime_v2_enabled, run_forecast writes distribution to metadata."""
    import asyncio
    from sigforge.application import decision_pipeline as dp

    a = RegimeEngineV2().assess(_snap(_trend_bars(step=2.0)))
    # The pipeline helper under test:
    snap = _snap(_trend_bars(step=2.0))
    dp.maybe_stash_regime_v2(snap, enabled=True)
    assert "regime_v2" in snap.metadata
    assert abs(sum(snap.metadata["regime_v2"].values()) - 1.0) < 1e-9


def test_pipeline_no_stash_when_disabled():
    from sigforge.application import decision_pipeline as dp

    snap = _snap(_trend_bars(step=2.0))
    dp.maybe_stash_regime_v2(snap, enabled=False)
    assert "regime_v2" not in snap.metadata
```

- [ ] **Step 2: Run** → FAIL (AttributeError: maybe_stash_regime_v2).
Run: `python -m pytest tests/test_regime_engine_v2.py::test_pipeline_stashes_distribution_when_enabled -v`

- [ ] **Step 3: Add the helper + call site**
In `src/sigforge/application/decision_pipeline.py`, add a module-level helper (near the other helpers, before `run_forecast`):

```python
def maybe_stash_regime_v2(snapshot, *, enabled: bool) -> None:
    """Stash a soft regime distribution onto snapshot.metadata when enabled."""
    if not enabled:
        return
    from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2

    assessment = RegimeEngineV2().assess(snapshot)
    snapshot.metadata["regime_v2"] = assessment.regime_probability
```

Then inside `run_forecast`, right after the `regime_router` block (after line 181), call it:

```python
    if app.settings and app.settings.forecast.regime_v2_enabled:
        maybe_stash_regime_v2(snapshot, enabled=True)
```

- [ ] **Step 4: Consume it in the ledger projection**
In `src/sigforge/application/trade_service.py`, at the `to_prediction` call (line 55), pass the stashed distribution when present. Change:

```python
        prediction = to_prediction(forecast, regime=regime) if forecast is not None else None
```

to:

```python
        regime_dist = None
        if forecast is not None:
            snap_meta = getattr(forecast, "snapshot_metadata", None)  # if unavailable, see note
        prediction = (
            to_prediction(forecast, regime=regime, regime_probability=regime_dist)
            if forecast is not None
            else None
        )
```

Note: `_record_analysis_decisions` (trade_service.py:42) does not currently receive the snapshot. The lowest-risk wiring is to add an optional `regime_probability: dict | None = None` param to `_record_analysis_decisions` and pass `snapshot.metadata.get("regime_v2")` from its caller. Inspect the caller of `_record_analysis_decisions` (search `_record_analysis_decisions(` in trade_service.py) and thread `regime_probability=snapshot.metadata.get("regime_v2")` through. Keep flag OFF => param stays `None` => legacy one-hot path (Task 4 guarantees equivalence).

- [ ] **Step 5: Run compat + wiring tests**
Run: `python -m pytest tests/test_regime_engine_v2.py tests/test_prediction_v2.py -v` → PASS.
Then flag-OFF regression: `python -m pytest tests/ -q -k "decision or forecast or prediction"` → no NEW failures.

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/application/decision_pipeline.py src/sigforge/application/trade_service.py tests/test_regime_engine_v2.py
git commit -m "feat(regime-v2): flag-gated pipeline wiring + ledger distribution passthrough"
```

---

## Task 6: Full regression + default-OFF confirmation
**Files:** none (verification only)

- [ ] **Step 1:** `python -m pytest tests/test_regime_engine_v2.py -v` → PASS (all).
- [ ] **Step 2:** `python -m pytest tests/ -q -k "regime or decision or forecast or prediction"` → no NEW failures.
- [ ] **Step 3:** Confirm `regime_v2_enabled` defaults to `False` in every shipped config: `Get-ChildItem -Recurse config -Include *.yml,*.yaml,*.json | Select-String -Pattern regime_v2` → none (or explicit `false`).

## Rollback Plan
- `regime_v2_enabled=False` (default) => `maybe_stash_regime_v2` returns immediately, `to_prediction` uses legacy one-hot => byte-equivalent to pre-change.
- Single flag flip disables the whole feature at runtime.
- Full removal: delete `regime_engine_v2.py`, the 4 settings fields, the adapter param branch, and the pipeline helper + call. All additive; no legacy code deleted.
- No OMS / Risk Gate / execution / L5 zone touched. `regime_probability` is a projection-only field consumed by the ledger, not by TradeIntent.

## Self-Review
- Spec coverage (Sec 2 + 3B + 4B): 4-class soft scoring + RegimeAssessment schema → T1; legacy-threshold compat → T2; settings flag + slopes → T3; adapter distribution seam → T4; flag-gated pipeline + ledger passthrough + compat regression → T5; full regression + default-OFF → T6.
- Placeholder scan: none. T5 Step 4 gives an explicit inspect-and-thread instruction because the exact `_record_analysis_decisions` caller signature must be read at implementation time; the wiring shape (optional `regime_probability` param defaulting to `None`) is fully specified.
- Type consistency: `RegimeAssessment.regime_probability: dict[str, float]`, `REGIME_CLASSES: tuple`, `RegimeEngineV2.assess() -> RegimeAssessment`, `to_prediction(..., regime_probability: dict[str,float] | None)`, `maybe_stash_regime_v2(snapshot, *, enabled: bool)` consistent across T1/T3/T4/T5. Slope defaults (`k1=0.12, k2=200.0, k3=350.0`) identical in `RegimeEngineV2.__init__` (T1) and `ForecastSettings` (T3).
