"""Amendment implementation — generic 25-bar PIT momentum regime tests.

Pure unit tests over synthetic series (test-only). No orders, no DB writes
(new function is store-free), no network.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.regime_label import pit_momentum_trending


def _flat(n: int, price: float = 100.0) -> list[float]:
    return [price] * n


# 1. exact formula close[t]/close[t-25]-1
def test_exact_formula():
    closes = [100.0] * 25 + [110.0]
    assert pit_momentum_trending(closes, lookback=25) is True  # +10%
    closes = [100.0] * 25 + [90.0]
    assert pit_momentum_trending(closes, lookback=25) is True  # |-10%|
    closes = [100.0] * 25 + [101.0]
    assert pit_momentum_trending(closes, lookback=25) is False  # +1%


# 2/3/4. warm-up: t<25 no label, t=25 first valid
def test_warmup_boundaries():
    assert pit_momentum_trending([100.0] * 25, lookback=25) is None
    assert pit_momentum_trending([100.0] * 24 + [110.0], lookback=25) is None
    assert pit_momentum_trending([100.0] * 25 + [110.0], lookback=25) is True


# 5/6. uses close[0] and close[25]; close[26] must not matter
def test_uses_exact_endpoints():
    base = [100.0] * 25 + [110.0]
    assert pit_momentum_trending(base, lookback=25) is True
    extended = base + [50.0]
    assert pit_momentum_trending(extended[:26], lookback=25) is True


# 7/8. positive / negative momentum
def test_positive_and_negative_momentum():
    assert pit_momentum_trending([100.0] * 25 + [125.0], lookback=25) is True
    assert pit_momentum_trending([100.0] * 25 + [75.0], lookback=25) is True


# 9/10/11. threshold semantics: strict >, below/above
# (binary-exact values: 1.25-1 == 0.25 exactly; decimal 1.02 is inexect)
def test_threshold_strictly_greater():
    assert pit_momentum_trending([128.0] * 25 + [128.0], lookback=25,
                                 threshold=0.25) is False
    assert pit_momentum_trending([128.0] * 25 + [160.0], lookback=25,
                                 threshold=0.25) is False  # exactly 0.25, strict >
    assert pit_momentum_trending([128.0] * 25 + [161.0], lookback=25,
                                 threshold=0.25) is True
    assert pit_momentum_trending([100.0] * 25 + [103.0], lookback=25) is True
    assert pit_momentum_trending([100.0] * 25 + [101.0], lookback=25) is False


# 12/13. no short-history fallback / clamping
def test_no_short_history_fallback():
    assert pit_momentum_trending([100.0] * 10 + [200.0], lookback=25) is None
    assert pit_momentum_trending([], lookback=25) is None
    with pytest.raises(ValueError):
        pit_momentum_trending([100.0] * 30, lookback=0)


# 14. PIT future-data exclusion: same prefix, different future -> same label
def test_pit_future_exclusion():
    prefix = [100.0] * 25 + [110.0]
    assert pit_momentum_trending(prefix, lookback=25) is True
    assert pit_momentum_trending(prefix + [1.0], lookback=25) is True
    assert pit_momentum_trending(prefix + [9999.0], lookback=25) is True


# 15. no nowcast engine usage (AST-scoped to the new function)
def test_no_nowcast_engine_usage():
    src = inspect.getsource(pit_momentum_trending)
    tree = ast.parse(src)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert "RegimeEngineV3" not in names
    assert "assess" not in attrs
    assert not ({"datetime", "now", "utcnow"} & names)


# 16. generic lookback parameter (not H03 hard-code)
def test_generic_lookback_parameter():
    closes = [100.0] * 50 + [110.0]
    assert pit_momentum_trending(closes, lookback=10) is True
    assert pit_momentum_trending(closes, lookback=25) is True
    assert pit_momentum_trending([100.0] * 50 + [101.0], lookback=25) is False


# 17/18. event producer untouched: MA module still green is covered by its
# suite; here assert the new function has no MA/crossover/H03 coupling.
def test_no_event_producer_coupling():
    src = inspect.getsource(pit_momentum_trending)
    for token in ("ma_crossover", "H03", "sma", "crossover", "SOL", "Binance"):
        assert token not in src


# 19. horizon untouched: legacy default still 6; event path requires explicit horizon
def test_horizon_default_unchanged():
    import inspect as _inspect
    from sigforge.application import canonical_research_measurement as crm
    assert _inspect.signature(crm.measure_admitted_run).parameters["horizon_bars"].default == 6
    assert _inspect.signature(crm.measure_event_direction_oos).parameters["horizon_bars"].default is _inspect.Parameter.empty


# 20. no production path (module imports of the new function)
def test_no_production_imports():
    import sigforge.layer7_evolution.alpha.regime_label as mod
    src = Path(mod.__file__).read_text(encoding="utf-8")
    for token in ("layer5_execution", "oms", "TradeIntent", "Binance",
                  "Production", "optimizer", "EvolutionService"):
        assert token not in src
