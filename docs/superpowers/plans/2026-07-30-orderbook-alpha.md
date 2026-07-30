# Orderbook Alpha Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an `orderbook` factor set (5 single-snapshot static factors) into the existing `layer2_factor` framework so they can be scored through the existing IC / decay / leaderboard governance, with zero live impact (no profile enables them by default).

**Architecture:** Pure function `compute_orderbook(ob) -> dict[str, float]` in new module `layer2_factor/orderbook.py`, computed from the single depth snapshot on `MarketSnapshot.orderbook`. Registered in `FACTOR_SETS["orderbook"]` and merged by `FactorEngine._compute_fast` only when the resolved profile factor_sets contains `"orderbook"`.

**Tech Stack:** Python 3.12, pydantic v2, pytest. Changes confined to `src/sigforge/layer2_factor/` + one new test. No L5 zone, no new settings flag.

**Worktree/branch:** `feature/orderbook-alpha`.

---

## Reference (verified)

`MarketSnapshot.orderbook` is `None` or a dict from `PublicBinanceFuturesOrderBookSource.fetch()` (`src/sigforge/layer1_data/sources/public_binance.py:184`): keys `bids`/`asks` (`[[price, qty], ...]`), `bid_depth_notional`, `ask_depth_notional`, `imbalance`, `spread_bps`, `best_bid`, `best_ask`, `depth_levels`, `source`. Mirror `compute_technical` / `compute_derivatives` in `registry.py` (return `dict[str,float]`, never raise).

## File Structure
- `src/sigforge/layer2_factor/orderbook.py` — NEW. `compute_orderbook` + `ORDERBOOK_FACTOR_IDS`.
- `src/sigforge/layer2_factor/registry.py` — MODIFY. Add `"orderbook"` to `FACTOR_SETS`.
- `src/sigforge/layer2_factor/engine.py` — MODIFY. Merge orderbook factors in `_compute_fast`.
- `tests/test_orderbook_factors.py` — NEW.

---

## Task 1: compute_orderbook pure function
**Files:** Create `src/sigforge/layer2_factor/orderbook.py`; Test `tests/test_orderbook_factors.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_orderbook_factors.py
from __future__ import annotations

from sigforge.layer2_factor.orderbook import ORDERBOOK_FACTOR_IDS, compute_orderbook


def _book(**overrides) -> dict:
    base = {
        "bids": [[100.0, 3.0], [99.5, 2.0], [99.0, 2.0], [98.5, 1.0], [98.0, 1.0], [97.0, 5.0]],
        "asks": [[100.5, 1.0], [101.0, 1.0], [101.5, 1.0], [102.0, 1.0], [102.5, 1.0], [103.0, 5.0]],
        "best_bid": 100.0, "best_ask": 100.5,
        "spread_bps": (0.5 / 100.25) * 10000, "imbalance": 0.2,
    }
    base.update(overrides)
    return base


def test_ids_constant_has_five_factors():
    assert ORDERBOOK_FACTOR_IDS == [
        "ob_imbalance", "ob_spread_bps", "ob_microprice_dev",
        "ob_depth_slope", "ob_tob_concentration",
    ]


def test_imbalance_uses_supplied_value():
    assert compute_orderbook(_book(imbalance=0.2))["ob_imbalance"] == 0.2


def test_spread_is_negated():
    assert compute_orderbook(_book(spread_bps=5.0))["ob_spread_bps"] == -5.0


def test_microprice_dev_positive_when_ask_thin():
    assert compute_orderbook(_book())["ob_microprice_dev"] > 0.0


def test_depth_slope_in_unit_range():
    assert 0.0 <= compute_orderbook(_book())["ob_depth_slope"] <= 1.0


def test_tob_concentration_in_unit_range():
    assert 0.0 <= compute_orderbook(_book())["ob_tob_concentration"] <= 1.0
```

- [ ] **Step 2: Run to verify it fails**
Run: `python -m pytest tests/test_orderbook_factors.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Write minimal implementation**

```python
# src/sigforge/layer2_factor/orderbook.py
from __future__ import annotations

ORDERBOOK_FACTOR_IDS: list[str] = [
    "ob_imbalance",
    "ob_spread_bps",
    "ob_microprice_dev",
    "ob_depth_slope",
    "ob_tob_concentration",
]

_NEAR_LEVELS = 5


def _notional(levels: list) -> float:
    total = 0.0
    for level in levels:
        if not level or len(level) < 2:
            continue
        price, qty = float(level[0]), float(level[1])
        total += price * qty
    return total


def compute_orderbook(ob: dict | None) -> dict[str, float]:
    """Single-snapshot orderbook factors. Never raises; missing -> {}."""
    if not ob:
        return {}
    bids = ob.get("bids") or []
    asks = ob.get("asks") or []
    if not bids or not asks:
        return {}
    try:
        best_bid = float(ob.get("best_bid") or bids[0][0])
        best_ask = float(ob.get("best_ask") or asks[0][0])
        bid_qty0 = float(bids[0][1])
        ask_qty0 = float(asks[0][1])
    except (TypeError, ValueError, IndexError):
        return {}
    if best_bid <= 0 or best_ask <= 0:
        return {}
    mid = (best_bid + best_ask) / 2.0
    if mid <= 0:
        return {}

    out: dict[str, float] = {}

    imbalance = ob.get("imbalance")
    if imbalance is None:
        bid_notional = _notional(bids)
        ask_notional = _notional(asks)
        total = bid_notional + ask_notional
        if total > 0:
            out["ob_imbalance"] = (bid_notional - ask_notional) / total
    else:
        out["ob_imbalance"] = float(imbalance)

    spread_bps = ob.get("spread_bps")
    if spread_bps is None:
        spread_bps = (best_ask - best_bid) / mid * 10000.0
    out["ob_spread_bps"] = -float(spread_bps)

    denom = bid_qty0 + ask_qty0
    if denom > 0:
        microprice = (best_bid * ask_qty0 + best_ask * bid_qty0) / denom
        out["ob_microprice_dev"] = (microprice - mid) / mid * 10000.0

    bid_notional = _notional(bids)
    ask_notional = _notional(asks)
    total_notional = bid_notional + ask_notional
    if total_notional > 0:
        near_notional = _notional(bids[:_NEAR_LEVELS]) + _notional(asks[:_NEAR_LEVELS])
        out["ob_depth_slope"] = near_notional / total_notional
        tob_notional = best_bid * bid_qty0 + best_ask * ask_qty0
        out["ob_tob_concentration"] = tob_notional / total_notional

    return out
```

- [ ] **Step 4: Run to verify it passes**
Run: `python -m pytest tests/test_orderbook_factors.py -v` → PASS (6 passed).

- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer2_factor/orderbook.py tests/test_orderbook_factors.py
git commit -m "feat(orderbook): compute_orderbook 5 single-snapshot factors"
```

---

## Task 2: Degradation + direction-consistency tests
**Files:** Test `tests/test_orderbook_factors.py` (append)

- [ ] **Step 1: Write the failing tests**
Append:

```python
def test_none_book_returns_empty():
    assert compute_orderbook(None) == {}


def test_empty_sides_return_empty():
    assert compute_orderbook({"bids": [], "asks": []}) == {}
    assert compute_orderbook({"bids": [[100.0, 1.0]], "asks": []}) == {}


def test_zero_mid_returns_empty():
    ob = {"bids": [[0.0, 1.0]], "asks": [[0.0, 1.0]], "best_bid": 0.0, "best_ask": 0.0}
    assert compute_orderbook(ob) == {}


def test_malformed_levels_do_not_raise():
    ob = {"bids": [["x", "y"]], "asks": [[100.5, 1.0]], "best_bid": 100.0, "best_ask": 100.5}
    assert compute_orderbook(ob) == {}


def test_bid_heavy_book_is_bullish():
    ob = {
        "bids": [[100.0, 10.0], [99.0, 5.0]],
        "asks": [[100.5, 1.0], [101.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5, "imbalance": 0.6,
    }
    out = compute_orderbook(ob)
    assert out["ob_imbalance"] > 0.0
    assert out["ob_microprice_dev"] > 0.0
```

- [ ] **Step 2: Run** → PASS (Task 1 impl already covers these; except-guard makes malformed return `{}`).
Run: `python -m pytest tests/test_orderbook_factors.py -v`

- [ ] **Step 3: Commit**

```bash
git add tests/test_orderbook_factors.py
git commit -m "test(orderbook): degradation + direction-consistency coverage"
```

---

## Task 3: Register the orderbook factor set
**Files:** Modify `src/sigforge/layer2_factor/registry.py`; Test append

- [ ] **Step 1: Write the failing test**
Append:

```python
def test_orderbook_set_registered():
    from sigforge.layer2_factor.registry import FACTOR_SETS, factor_ids_for_sets

    assert "orderbook" in FACTOR_SETS
    assert FACTOR_SETS["orderbook"] == ORDERBOOK_FACTOR_IDS
    assert set(factor_ids_for_sets(["orderbook"])) == set(ORDERBOOK_FACTOR_IDS)
```

- [ ] **Step 2: Run** → FAIL (assert "orderbook" in FACTOR_SETS).
Run: `python -m pytest tests/test_orderbook_factors.py::test_orderbook_set_registered -v`

- [ ] **Step 3: Add the registration**
In `registry.py` add near top imports (~line 6): `from sigforge.layer2_factor.orderbook import ORDERBOOK_FACTOR_IDS`
Then add to `FACTOR_SETS`, after the `"graph": [...]` entry, before the closing brace (~line 43):

```python
    "orderbook": ORDERBOOK_FACTOR_IDS,
```

(`ALL_FACTOR_IDS` recomputes from `FACTOR_SETS.values()` automatically.)

- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer2_factor/registry.py tests/test_orderbook_factors.py
git commit -m "feat(orderbook): register orderbook factor set in FACTOR_SETS"
```

---

## Task 4: Merge orderbook factors in FactorEngine fast tier
**Files:** Modify `src/sigforge/layer2_factor/engine.py` (inside `_compute_fast.one`, ~line 182-184); Test append

**Context:** `one()` fetches `snap` via `hub.get_snapshot(...)` (populates `snap.orderbook` when an ORDERBOOK source is registered — `layer1_data/hub.py:250`). Factors accumulate in local `factors`, then filtered by `wanted` at line 184. Insert the orderbook block before that filter; `wanted` already gates it.

- [ ] **Step 1: Write the failing test**
Append:

```python
def test_engine_merge_expression():
    """Verifies the exact merge expression Task 4 inserts into engine.py."""
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer2_factor import engine as engine_mod

    book = {
        "bids": [[100.0, 3.0], [99.0, 2.0]],
        "asks": [[100.5, 1.0], [101.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5, "imbalance": 0.3, "spread_bps": 5.0,
    }
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=[], orderbook=book)
    factor_sets = ["orderbook"]
    factors: dict[str, float] = {}
    if "orderbook" in factor_sets and snap.orderbook is not None:
        factors.update(engine_mod.compute_orderbook(snap.orderbook))
    assert "ob_imbalance" in factors
    assert factors["ob_spread_bps"] == -5.0
```

Note: if `MarketSnapshot` requires more fields than `symbol`, add them minimally (`models.py:60` — `ohlcv`/`orderbook` are optional-with-defaults).

- [ ] **Step 2: Run** → FAIL (AttributeError: engine has no attribute compute_orderbook).
Run: `python -m pytest tests/test_orderbook_factors.py::test_engine_merge_expression -v`

- [ ] **Step 3: Wire the engine**
Add import after the existing `from sigforge.layer2_factor.registry import (...)` block (~line 22):

```python
from sigforge.layer2_factor.orderbook import compute_orderbook
```

Then inside `_compute_fast`’s `one(symbol)` closure, immediately after the `if "derivatives" in factor_sets:` block (after line 183 `factors.update(compute_derivatives(snap))`) and BEFORE the `factors = {k: v for k, v in factors.items() if k in wanted}` filter, insert:

```python
                if "orderbook" in factor_sets and snap.orderbook is not None:
                    factors.update(compute_orderbook(snap.orderbook))
```

- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit**

```bash
git add src/sigforge/layer2_factor/engine.py tests/test_orderbook_factors.py
git commit -m "feat(orderbook): merge orderbook factors in FactorEngine fast tier (gated by factor_sets)"
```

---

## Task 5: Full regression + wrap-up
**Files:** none (verification only)

- [ ] **Step 1:** `python -m pytest tests/test_orderbook_factors.py -v` → PASS (all).
- [ ] **Step 2:** `python -m pytest tests/ -q -k factor` → no NEW failures. Pre-existing G2/G4/G5 drift out of scope.
- [ ] **Step 3:** `Get-ChildItem -Recurse config -Include *.yml,*.yaml,*.json | Select-String -Pattern orderbook` → no profile references `orderbook` (rollback guarantee).

## Rollback Plan
- Orderbook factors only computed when a profile `factor_sets` contains `"orderbook"`; no shipped profile does → zero default change.
- `compute_orderbook` degrades to `{}` on missing/malformed book.
- Full removal: delete `"orderbook"` in `FACTOR_SETS` + merge block in `engine.py`.
- No settings flag, no contract change, no L5 touched.

## Self-Review
- Spec coverage: 5 factors+sign → T1; degradation+direction → T2; register → T3; engine merge gated → T4; acceptance → T5.
- Placeholder scan: none.
- Type consistency: `compute_orderbook(ob: dict | None) -> dict[str, float]`, `ORDERBOOK_FACTOR_IDS: list[str]`, `FACTOR_SETS["orderbook"] = ORDERBOOK_FACTOR_IDS` consistent across T1/T3/T4.
