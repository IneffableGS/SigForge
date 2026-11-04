"""Route A on the paper account (owner 2026-11-04): the H-LOWVOL-1W book re-formed on Mondays, filled on
recorded quotes, marked daily; paper evidence only."""
from __future__ import annotations

import importlib.util
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.application.quote_fill_model import Quote

ROOT = Path(__file__).resolve().parents[1]
SYMS = [f"{c * 3}USDT" for c in "ABCDEFGHIJ"]
MONDAY = datetime(2026, 11, 9, 0, 30, tzinfo=timezone.utc)


def _script():
    spec = importlib.util.spec_from_file_location("paper_low_vol", ROOT / "scripts/ops/paper_low_vol.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _closes():
    out = {}
    for k, s in enumerate(SYMS):
        price, series = 100.0, {}
        for i in range(60):
            d = datetime(2026, 9, 20, tzinfo=timezone.utc) + timedelta(days=i)
            price *= math.exp((0.01 + 0.004 * k) * (1 if i % 2 else -1))
            series[d.isoformat()] = price
        out[s] = series
    return out


def _quotes(symbol, start_s, end_s):
    return [Quote(ts_s=t, bid=99.95, bid_qty=1e6, ask=100.05, ask_qty=1e6, high=100.05, low=99.95)
            for t in range(max(start_s, int(MONDAY.timestamp()) - 600), end_s + 1, 1)]


def _run(module, tmp_path, now, **kw):
    return module.run(tmp_path, now=now, quotes=_quotes, members=SYMS, perp={s: s for s in SYMS},
                      closes=_closes(), min_notional={}, **kw)


def test_forms_the_book_then_fills_and_marks_it(tmp_path):
    module = _script()
    first = _run(module, tmp_path, MONDAY)
    assert first["last_rebalance"] == "2026-11-09" and first["orders_submitted"]
    assert first["positions"] == [] and first["authority"] == "PAPER_EVIDENCE_ONLY"
    later = _run(module, tmp_path, MONDAY + timedelta(hours=1))
    assert later["fills_settled"] == len(first["orders_submitted"]) and not later["orders_submitted"]
    gross = sum(p["notional_usdt"] for p in later["positions"])
    assert 200 < gross <= 240.5 and {p["side"] for p in later["positions"]} == {"long", "short"}
    assert later["equity_usdt"] < 120  # spread and fees cost something; no price move
    book = json.loads((tmp_path / "research/paper_low_vol/book.json").read_text(encoding="utf-8"))
    assert "BTCUSDT" not in book["targets_usdt"]


def test_rebalances_only_on_mondays_unless_forced(tmp_path):
    module = _script()
    _run(module, tmp_path, MONDAY)
    tuesday = _run(module, tmp_path, MONDAY + timedelta(days=1))
    assert tuesday["orders_submitted"] == [] and tuesday["last_rebalance"] == "2026-11-09"
    forced = _run(module, tmp_path, MONDAY + timedelta(days=1, minutes=5), force=True)
    assert forced["last_rebalance"] == "2026-11-10"
