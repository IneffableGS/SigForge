"""Guard: Freqtrade standalone bridge lib stays identical to the package canonical."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from sigforge.layer5_execution.bridge import intent_signals as canonical

_LIB = (
    Path(__file__).resolve().parents[1]
    / "freqtrade"
    / "user_data"
    / "strategies"
    / "sigforge_bridge_lib.py"
)


def _load_standalone():
    spec = importlib.util.spec_from_file_location("sigforge_bridge_lib", _LIB)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bridge_lib_source_matches_canonical():
    standalone_src = _LIB.read_text(encoding="utf-8")
    canonical_src = Path(canonical.__file__).read_text(encoding="utf-8")
    # Docstrings differ (path notes); compare bodies after stripping module docstring.
    def body(src: str) -> str:
        lines = src.splitlines()
        if lines and lines[0].startswith('"""'):
            # skip opening docstring block
            end = 1
            if lines[0].count('"""') == 1:
                while end < len(lines) and '"""' not in lines[end]:
                    end += 1
                end += 1
            return "\n".join(lines[end:]).strip()
        return src.strip()

    assert body(standalone_src) == body(canonical_src)


def test_bridge_lib_behavior_matches():
    standalone = _load_standalone()
    for intent in ("open_long", "open_short", "close", "add", "reduce"):
        assert standalone.map_intent_to_signals(intent) == canonical.map_intent_to_signals(intent)
    assert standalone.stoploss_from_intent({"stop_loss_pct": 0.04}) == canonical.stoploss_from_intent(
        {"stop_loss_pct": 0.04}
    )
