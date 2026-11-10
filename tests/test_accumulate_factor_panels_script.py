"""scripts/ops/accumulate_factor_panels.py writes per-panel freshness into status.json (no network)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "accumulate_factor_panels", ROOT / "scripts" / "ops" / "accumulate_factor_panels.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_status_carries_panel_freshness(tmp_path: Path, monkeypatch) -> None:
    script = _load_script()
    monkeypatch.setattr(script, "load_sigforge_settings", lambda _config_dir: None)
    monkeypatch.setattr(script, "apply_data_proxy", lambda _settings: None)
    monkeypatch.setattr(script, "accumulate", lambda data_dir, timeframes: {
        "run_at": "2026-11-03T05:54:21+00:00", "timeframes": {tf: {"timeframe": tf, "ok": True} for tf in timeframes}})
    monkeypatch.setattr(script, "build_derivative_panel", lambda data_dir: {"rows": 0, "timestamps": 0})

    assert script.main(["--data-dir", str(tmp_path), "--timeframes", "4h"]) == 0
    status = json.loads((tmp_path / "panels_v2" / "status.json").read_text(encoding="utf-8"))
    # the 1h order-flow panel is retired with the stream collector (2026-11-10): neither built nor checked
    assert set(status["freshness"]) == {"4h", "1h", "1d", "4h_deriv"} and "flow_1h" not in status
    assert not hasattr(script, "build_flow_panel_incremental")
    assert status["freshness"]["4h"] == {"newest_ts": None, "age_h": None, "stale": True}
