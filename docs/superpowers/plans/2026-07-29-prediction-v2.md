# Prediction Output v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add expected_drawdown + regime_probability to the Prediction contract and gate trades on a flag-controlled Risk/Reward ratio.

**Architecture:** Two optional strongly-typed fields are added to `contracts/prediction.py` (ADR-0301). They are derived inside the existing `to_prediction()` adapter from Forecast quantiles (p10/p50/p90) and a regime label. `AlphaGate.allow()` gains an optional R/R check that runs alongside the existing `min_edge_bps` check, gated by `alpha.rr_gate_enabled` (default OFF for zero behavior change).

**Tech Stack:** Python 3.12, pydantic v2, pytest. All changes are outside the frozen L5 execution zone.

---

## File Structure

- `src/sigforge/contracts/prediction.py` — add 2 optional fields to `Prediction`
- `src/sigforge/contracts/adapters/forecast_to_prediction.py` — derive fields; add `regime` param
- `src/sigforge/core/config/settings.py` — add `rr_gate_enabled` + `min_rr_ratio` to `AlphaSettings`
- `src/sigforge/layer7_evolution/alpha/gate.py` — add R/R check in `allow()`
- `src/sigforge/application/trade_service.py` — pass regime into `to_prediction()` at the call site (line ~54)
- `tests/test_prediction_v2.py` — new test file (derivation + degradation + backward-compat)
- `tests/test_alpha_gate_rr.py` — new test file (R/R gate flag OFF/ON + boundaries)

---

## Task 1: Add optional fields to Prediction contract

**Files:**
- Modify: `src/sigforge/contracts/prediction.py`
- Test: `tests/test_prediction_v2.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_prediction_v2.py
from __future__ import annotations

from datetime import datetime, timezone

from sigforge.contracts.prediction import Prediction, PredictionDirection


def test_prediction_has_v2_fields_with_defaults():
    p = Prediction(
        prediction_id="x",
        symbol="BTC/USDT",
        horizon="12",
        asof=datetime.now(timezone.utc),
        direction=PredictionDirection.LONG,
        confidence=0.6,
        expected_return=0.03,
    )
    assert p.expected_drawdown is None
    assert p.regime_probability == {}


def test_prediction_accepts_v2_values():
    p = Prediction(
        prediction_id="x",
        symbol="BTC/USDT",
        horizon="12",
        asof=datetime.now(timezone.utc),
        direction=PredictionDirection.LONG,
        confidence=0.6,
        expected_return=0.03,
        expected_drawdown=0.019,
        regime_probability={"trending": 1.0},
    )
    assert p.expected_drawdown == 0.019
    assert p.regime_probability == {"trending": 1.0}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_prediction_v2.py -v`
Expected: FAIL — `TypeError`/`ValidationError` (unexpected keyword `expected_drawdown`).

- [ ] **Step 3: Add the fields**

In `src/sigforge/contracts/prediction.py`, inside `class Prediction`, after the `expected_return: float` line and before `model_outputs`, add:

```python
    expected_drawdown: float | None = None
    regime_probability: dict[str, float] = Field(default_factory=dict)
```

(`Field` is already imported in this module.)

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_prediction_v2.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/contracts/prediction.py tests/test_prediction_v2.py
git commit -m "feat(prediction): add expected_drawdown + regime_probability fields (ADR-0301)"
```

---

## Task 2: Derive v2 fields in the adapter

**Files:**
- Modify: `src/sigforge/contracts/adapters/forecast_to_prediction.py`
- Test: `tests/test_prediction_v2.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_prediction_v2.py`:

```python
from decimal import Decimal

from sigforge.contracts.adapters.forecast_to_prediction import to_prediction
from sigforge.layer2_forecast.schema import Forecast


def _forecast(**kw) -> Forecast:
    base = dict(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=0.03,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=12,
        quantiles={"p10": 98.0, "p50": 100.0, "p90": 103.0},
    )
    base.update(kw)
    return Forecast(**base)


def test_drawdown_from_p10_for_long():
    pred = to_prediction(_forecast(), regime="trending")
    # abs(98-100)/100 = 0.02
    assert abs(pred.expected_drawdown - 0.02) < 1e-9
    assert pred.regime_probability == {"trending": 1.0}


def test_drawdown_from_p90_for_short():
    pred = to_prediction(_forecast(trend="down"), regime="ranging")
    # abs(103-100)/100 = 0.03
    assert abs(pred.expected_drawdown - 0.03) < 1e-9


def test_regime_none_degrades_to_unknown():
    pred = to_prediction(_forecast())
    assert pred.regime_probability == {"unknown": 1.0}
    assert pred.extensions.get("degrade_reason")


def test_missing_quantiles_yields_none_drawdown():
    pred = to_prediction(_forecast(quantiles={}), regime="trending")
    assert pred.expected_drawdown is None
    assert pred.extensions.get("drawdown_unavailable")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_prediction_v2.py -v`
Expected: FAIL — `to_prediction() got an unexpected keyword argument 'regime'`.

- [ ] **Step 3: Implement derivation**

In `src/sigforge/contracts/adapters/forecast_to_prediction.py`:

Change the signature:

```python
def to_prediction(forecast: Forecast, *, regime: str | None = None) -> Prediction:
```

Add these helpers above `to_prediction`:

```python
def _expected_drawdown(forecast: Forecast) -> tuple[float | None, str | None]:
    q = forecast.quantiles or {}
    p50 = q.get("p50")
    if p50 in (None, 0):
        return None, "drawdown_unavailable"
    if forecast.trend == "up":
        p_lo = q.get("p10")
        if p_lo is None:
            return None, "drawdown_unavailable"
        return abs(p_lo - p50) / p50, None
    if forecast.trend == "down":
        p_hi = q.get("p90")
        if p_hi is None:
            return None, "drawdown_unavailable"
        return abs(p_hi - p50) / p50, None
    return None, "drawdown_unavailable"


def _regime_probability(regime: str | None) -> tuple[dict[str, float], str | None]:
    if regime is None:
        return {"unknown": 1.0}, "missing_regime"
    return {regime: 1.0}, None
```

Inside `to_prediction`, after `extensions` is built and before the `return Prediction(...)`, add:

```python
    drawdown, drawdown_flag = _expected_drawdown(forecast)
    if drawdown_flag:
        extensions[drawdown_flag] = True
    regime_prob, regime_flag = _regime_probability(regime)
    if regime_flag:
        extensions.setdefault("degrade_reason", regime_flag)
```

Then add these two kwargs to the `Prediction(...)` constructor call:

```python
        expected_drawdown=drawdown,
        regime_probability=regime_prob,
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_prediction_v2.py -v`
Expected: PASS (all tests in file).

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/contracts/adapters/forecast_to_prediction.py tests/test_prediction_v2.py
git commit -m "feat(prediction): derive expected_drawdown (p10/p90) + regime one-hot in adapter"
```

---
## Task 3: Add R/R config to AlphaSettings

**Files:**
- Modify: `src/sigforge/core/config/settings.py` (class `AlphaSettings`)
- Test: `tests/test_alpha_gate_rr.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_alpha_gate_rr.py
from __future__ import annotations

from sigforge.core.config.settings import AlphaSettings


def test_rr_defaults():
    s = AlphaSettings()
    assert s.rr_gate_enabled is False
    assert s.min_rr_ratio == 1.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_alpha_gate_rr.py::test_rr_defaults -v`
Expected: FAIL — `AttributeError: 'AlphaSettings' object has no attribute 'rr_gate_enabled'`.

- [ ] **Step 3: Add the fields**

In `src/sigforge/core/config/settings.py`, inside `class AlphaSettings`, after `min_edge_bps` line, add:

```python
    rr_gate_enabled: bool = False
    min_rr_ratio: float = Field(default=1.5, ge=0)
```

(`Field` is already imported in this module.)

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_alpha_gate_rr.py::test_rr_defaults -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/core/config/settings.py tests/test_alpha_gate_rr.py
git commit -m "feat(alpha): add rr_gate_enabled + min_rr_ratio settings"
```

---

## Task 4: Add R/R check to AlphaGate.allow

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/gate.py` (method `AlphaGate.allow`)
- Test: `tests/test_alpha_gate_rr.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_alpha_gate_rr.py`:

```python
from sigforge.layer7_evolution.alpha.gate import AlphaGate


def _gate(**over) -> AlphaGate:
    s = AlphaSettings(min_edge_bps=0.0, decay_halt_threshold=-1.0, **over)
    return AlphaGate(s)


def test_rr_off_no_change():
    # flag OFF: passing edge should be allowed regardless of R/R
    g = _gate(rr_gate_enabled=False)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=0.10)
    assert r.allowed is True


def test_rr_on_blocks_low_ratio():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    # ratio = 0.01/0.10 = 0.1 < 1.5 -> blocked
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=0.10)
    assert r.allowed is False
    assert "rr" in r.reason.lower()


def test_rr_on_allows_high_ratio():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    # ratio = 0.05/0.02 = 2.5 >= 1.5 -> allowed
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.05, expected_drawdown=0.02)
    assert r.allowed is True


def test_rr_none_drawdown_skips():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=None)
    assert r.allowed is True


def test_rr_zero_drawdown_allows():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=0.0)
    assert r.allowed is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_alpha_gate_rr.py -v`
Expected: FAIL — `allow() got an unexpected keyword argument 'expected_return'`.

- [ ] **Step 3: Implement the R/R check**

In `src/sigforge/layer7_evolution/alpha/gate.py`, add two kwargs to `allow()` signature (after `min_factor_score`):

```python
        expected_return: float | None = None,
        expected_drawdown: float | None = None,
```

Then, immediately after the existing `expected_edge_bps < self._settings.min_edge_bps` block (before the decay_monitor block), insert:

```python
        if (
            self._settings.rr_gate_enabled
            and expected_return is not None
            and expected_drawdown is not None
            and expected_drawdown > 0
        ):
            rr_ratio = abs(expected_return) / expected_drawdown
            if rr_ratio < self._settings.min_rr_ratio:
                return AlphaGateResult(
                    allowed=False,
                    reason=(
                        f"rr_ratio {rr_ratio:.2f} below "
                        f"min_rr_ratio {self._settings.min_rr_ratio}"
                    ),
                    expected_edge_bps=expected_edge_bps,
                )
```

Note: when `expected_drawdown is None` or `== 0`, the guard is skipped (not blocked), matching the spec boundaries (`rr_skipped_no_drawdown` / `rr_infinite`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_alpha_gate_rr.py -v`
Expected: PASS (all 6).

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer7_evolution/alpha/gate.py tests/test_alpha_gate_rr.py
git commit -m "feat(alpha): R/R gate alongside min_edge_bps, flag-gated default OFF"
```

---
## Task 5: Pass regime into to_prediction at the call site

**Files:**
- Modify: `src/sigforge/application/trade_service.py:98`

**Context:** The projection function that calls `to_prediction(forecast)` at line 98 already has a `regime: str` parameter in scope (declared at line 93 of the same function). No new plumbing is needed — just forward it.

- [ ] **Step 1: Verify regime is in scope**

Run: `python -m pytest tests/test_prediction_v2.py -v` (confirm Task 1–2 still green before touching the call site)
Expected: PASS.

- [ ] **Step 2: Forward regime at the call site**

In `src/sigforge/application/trade_service.py`, change line 98 from:

```python
        prediction = to_prediction(forecast) if forecast is not None else None
```

to:

```python
        prediction = to_prediction(forecast, regime=regime) if forecast is not None else None
```

(The enclosing function already declares `regime: str`; do not add a parameter.)

- [ ] **Step 3: Run the adapter + projection-adjacent tests**

Run: `python -m pytest tests/test_prediction_v2.py tests/test_contract_adapters.py -v`
Expected: PASS. (`to_prediction`'s new `regime` kwarg is optional, so `test_contract_adapters.py` — which calls it without regime — must still pass and exercise the `{"unknown": 1.0}` degrade path.)

- [ ] **Step 4: Commit**

```bash
git add src/sigforge/application/trade_service.py
git commit -m "feat(prediction): pass regime into to_prediction at ledger projection"
```

---

## Task 6: Full regression + wrap-up

**Files:** none (verification only)

- [ ] **Step 1: Run the full affected surface**

Run: `python -m pytest tests/test_prediction_v2.py tests/test_alpha_gate_rr.py tests/test_contract_adapters.py -v`
Expected: PASS (all).

- [ ] **Step 2: Run the broader suite to confirm no regression**

Run: `python -m pytest tests/ -q`
Expected: no new failures introduced by these changes. (If pre-existing unrelated failures exist, note them but do not fix — out of scope.)

- [ ] **Step 3: Confirm flag-OFF invariant**

Manually confirm: with `AlphaSettings()` defaults (`rr_gate_enabled=False`), `AlphaGate.allow(...)` behavior is identical to pre-change — the R/R block is unreachable. This is the rollback guarantee.

- [ ] **Step 4: Final commit (if any doc/notes changed)**

```bash
git add -A
git commit -m "chore(prediction): prediction-v2 3A complete (flag OFF default)"
```

---

## Rollback Plan

- Single flag: set `alpha.rr_gate_enabled=False` (default) → R/R check unreachable, behavior identical to pre-change.
- New contract fields are optional with defaults → old serialized Prediction JSON deserializes unchanged; no schema migration.
- `to_prediction(regime=...)` is an optional kwarg → existing callers unaffected.
- No frozen-zone (L5) files touched.

---

## Self-Review (writing-plans)

**Spec coverage:**
- prediction-v2-design §1 (contract fields) → Task 1
- §2.1 expected_drawdown (p10/p90, positive magnitude) → Task 2
- §2.2 regime_probability one-hot + None→unknown → Task 2
- §2.3 degrade traces → Task 2 (`drawdown_unavailable` / `degrade_reason`)
- §3 R/R gate config + AND with min_edge_bps → Task 3, Task 4
- §3.3 None-skip / zero-allow boundaries → Task 4 (tests `test_rr_none_drawdown_skips`, `test_rr_zero_drawdown_allows`)
- §4 call site passes regime → Task 5
- §5 four test classes → Task 1/2 (derivation, degradation, backward-compat) + Task 4 (R/R flag OFF/ON + boundaries)

**Placeholder scan:** none — every code step shows exact code.

**Type consistency:** `to_prediction(forecast, *, regime=None)`, `expected_drawdown: float | None`, `regime_probability: dict[str,float]`, `allow(..., expected_return=None, expected_drawdown=None)` — consistent across Tasks 1–5.
