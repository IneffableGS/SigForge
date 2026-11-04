"""The index generator refreshes monthly volume incrementally (daily task, CHG-2026-11-013)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("build_crypto_index", ROOT / "scripts/research/build_crypto_index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_monthly_volume_is_fetched_once_per_symbol_and_month(tmp_path):
    gen = _script()
    calls: list[str] = []

    def fetch(symbol: str, since_month: str) -> dict[str, float]:
        calls.append(symbol)
        return {"2026-09": 1.0, "2026-10": 2.0}

    cache = tmp_path / "monthly.json"
    months = ["2026-10", "2026-11"]
    gen.refresh_monthly_volume(cache, ["AUSDT", "BUSDT"], months, fetch=fetch)
    gen.refresh_monthly_volume(cache, ["AUSDT", "BUSDT"], months, fetch=fetch)  # same month: nothing to fetch
    assert calls == ["AUSDT", "BUSDT"]
    gen.refresh_monthly_volume(cache, ["AUSDT", "BUSDT"], ["2026-11", "2026-12"], fetch=fetch)  # new month
    assert calls == ["AUSDT", "BUSDT", "AUSDT", "BUSDT"]
