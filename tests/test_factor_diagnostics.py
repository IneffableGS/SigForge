"""Factor diagnostics: a recorded screen taken apart inside its own window, reconciled with the record."""
from __future__ import annotations

import importlib.util
import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research import factor_diagnostics as fd
from sigforge.layer7_evolution.research.factor_screen import screen_factor

COST = 17.0
SYMBOLS = [f"S{i:02d}USDT" for i in range(12)]
ROOT = Path(__file__).resolve().parents[1]


def _stamps(n: int) -> list[str]:
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [(start + timedelta(days=7 * i)).isoformat() for i in range(n)]


def _panels(n: int = 60, seed: int = 7) -> tuple[dict, dict]:
    """A factor that predicts the forward return, with noise."""
    rng = random.Random(seed)
    factors: dict[str, dict[str, float]] = {}
    forwards: dict[str, dict[str, float]] = {}
    for ts in _stamps(n):
        factors[ts] = {s: rng.gauss(0, 1) for s in SYMBOLS}
        forwards[ts] = {s: 0.01 * factors[ts][s] + rng.gauss(0, 0.02) for s in SYMBOLS}
    return factors, forwards


def _card(factors, forwards, **kwargs):
    return screen_factor(factors, forwards, direction=kwargs.pop("direction", "long"), cost_bps=COST, block_size=4,
                         **kwargs)


def test_decompose_reproduces_the_screen_card():
    factors, forwards = _panels()
    card = _card(factors, forwards)
    parts = fd.decompose(factors, forwards, direction="long", cost_bps=COST)
    net = [r["net_bps"] for r in parts["series"]]
    assert len(net) == card["n_periods"] == 60
    assert sum(net) / len(net) == pytest.approx(card["net_turnover_scaled_bps"], abs=1e-9)
    ics = [r["rank_ic"] for r in parts["series"]]
    assert sum(ics) / len(ics) == pytest.approx(card["rank_ic_mean"], abs=1e-12)
    assert sum(v["periods"] for v in parts["by_year"].values()) == 60
    assert all(r["symbols"] == len(SYMBOLS) for r in parts["series"])


def test_buckets_rise_with_a_predictive_factor_and_flip_with_the_direction():
    factors, forwards = _panels()
    ten = SYMBOLS[:10]  # five equal groups, so the short ordering is the exact mirror of the long one
    factors = {ts: {s: row[s] for s in ten} for ts, row in factors.items()}
    forwards = {ts: {s: row[s] for s in ten} for ts, row in forwards.items()}
    long = fd.decompose(factors, forwards, direction="long", cost_bps=COST)["buckets_bps"]
    short = fd.decompose(factors, forwards, direction="short", cost_bps=COST)["buckets_bps"]
    assert len(long) == fd.BUCKETS and long[0] < long[-1]
    assert short == pytest.approx(list(reversed(long)))


def test_diagnose_stays_inside_the_recorded_window():
    factors, forwards = _panels()
    card = _card(factors, forwards)
    later, later_fwd = _panels(n=61)  # the same 60 periods plus one the screen never saw
    result = fd.diagnose(card, later, later_fwd, cost_bps=COST)
    assert result["status"] == fd.STATUS_RECONCILED and result["reason"] is None
    assert len(result["series"]) == 60 and result["window"] == [card["first_ts"], card["last_ts"]]
    assert result["recomputed_net_bps"] == pytest.approx(result["recorded_net_bps"], abs=fd.RECONCILE_TOLERANCE_BPS)


def test_diagnose_refuses_a_panel_that_changed_inside_the_window():
    factors, forwards = _panels()
    card = _card(factors, forwards)
    ts = _stamps(60)[10]
    forwards[ts] = {s: v + 0.05 * (1 if i % 2 else -1) for i, (s, v) in enumerate(forwards[ts].items())}
    result = fd.diagnose(card, factors, forwards, cost_bps=COST)
    assert result["status"] == fd.STATUS_NOT_RECONCILED
    assert "series" not in result and "buckets_bps" not in result
    assert result["recorded_net_bps"] == card["net_turnover_scaled_bps"]


def test_diagnose_reports_a_changed_period_count():
    factors, forwards = _panels()
    card = _card(factors, forwards)
    del forwards[_stamps(60)[20]]
    result = fd.diagnose(card, factors, forwards, cost_bps=COST)
    assert result["status"] == fd.STATUS_NOT_RECONCILED and "59 periods" in result["reason"]


def test_an_insufficient_screen_has_no_diagnostics():
    factors, forwards = _panels(n=10)
    card = _card(factors, forwards)
    assert card["status"] == "INSUFFICIENT"
    result = fd.diagnose(card, factors, forwards, cost_bps=COST)
    assert result["status"] == fd.STATUS_NOT_AVAILABLE and "INSUFFICIENT" in result["reason"]


def test_rank_correlation_uses_factor_values_only():
    factors, _ = _panels()
    negated = {ts: {s: -v for s, v in row.items()} for ts, row in factors.items()}
    thin = {ts: dict(list(row.items())[:4]) for ts, row in factors.items()}  # fewer than min_symbols in common
    out = fd.rank_correlation({"A": factors, "B": negated, "C": thin})
    assert out["ids"] == ["A", "B", "C"]
    assert out["matrix"][0][0] == 1.0 and out["matrix"][0][1] == pytest.approx(-1.0)
    assert out["matrix"][1][0] == out["matrix"][0][1]
    assert out["matrix"][0][2] is None and out["matrix"][2][0] is None


# --- the batch writer and the hook in factor_screen_run -------------------------------------------------


def _write_panel_db(path: Path, panels: dict[str, dict], forwards: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE factor_values (ts TEXT, symbol TEXT, factor_id TEXT, value REAL)")
        conn.execute("CREATE TABLE forward_returns (ts TEXT, symbol TEXT, horizon TEXT, return_pct REAL)")
        for factor_id, panel in panels.items():
            conn.executemany("INSERT INTO factor_values VALUES (?, ?, ?, ?)",
                             [(ts, s, factor_id, v) for ts, row in panel.items() for s, v in row.items()])
        conn.executemany("INSERT INTO forward_returns VALUES (?, ?, '1w', ?)",
                         [(ts, s, v) for ts, row in forwards.items() for s, v in row.items()])


def _research_data(tmp_path: Path) -> tuple[Path, Path]:
    """A data dir with a weekly research panel and a declared batch of one library entry."""
    data = tmp_path / "data"
    factors, forwards = _panels()
    rng = random.Random(3)
    side = {name: {ts: {s: rng.gauss(0, 1) for s in SYMBOLS} for ts in factors}
            for name in ("ret_1d", "vol_28d", "size_qv90")}
    side["size_qv90"] = {ts: {s: 14.0 + abs(v) for s, v in row.items()} for ts, row in side["size_qv90"].items()}
    _write_panel_db(data / "research" / "universe100" / "factor_panel_u100_1w.db", {"ret_28d": factors, **side},
                    forwards)
    stamps = _stamps(61)
    spec = {"batch_id": "DISCOVERY-TEST-1", "cost_bps_round_trip": COST, "discovery_end": stamps[-1],
            "candidates": [{"factor": "ret_28d", "source": "research_panel", "universe": "u100", "panel": "1w",
                            "direction": "long", "rebalance_every": 1, "library_entry": "MOM-28D-1W",
                            "family": "price", "quarter": "2026Q4", "period": [stamps[0], stamps[-1]],
                            "rationale": "test"}]}
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    return data, spec_path


def _runner():
    spec = importlib.util.spec_from_file_location("factor_screen_run_under_test",
                                                  ROOT / "scripts" / "research" / "factor_screen_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_screened_batch_writes_reconciled_diagnostics(tmp_path, capsys):
    data, spec_path = _research_data(tmp_path)
    assert _runner().main(["--spec", str(spec_path), "--data-dir", str(data)]) == 0
    capsys.readouterr()
    report = json.loads((data / "research" / "factor_screen_discovery-test-1.json").read_text(encoding="utf-8"))
    entry = fd.read_entry(data, "DISCOVERY-TEST-1", "MOM-28D-1W")
    assert entry["status"] == fd.STATUS_RECONCILED and entry["stat_kind"] == "EXPLORATORY"
    assert entry["spec_sha256"] == report["spec_sha256"] and entry["batch_id"] == "DISCOVERY-TEST-1"
    assert len(entry["series"]) == report["results"][0]["n_periods"]
    assert entry["recorded_net_bps"] == report["results"][0]["net_turnover_scaled_bps"]
    assert fd.read_correlation(data, "DISCOVERY-TEST-1")["ids"] == ["MOM-28D-1W"]


def test_failing_diagnostics_never_fail_the_batch(tmp_path, monkeypatch, capsys):
    data, spec_path = _research_data(tmp_path)

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(fd, "write_batch", boom)
    assert _runner().main(["--spec", str(spec_path), "--data-dir", str(data)]) == 0
    assert "diagnostics skipped: RuntimeError: disk full" in capsys.readouterr().out
    assert (data / "research" / "factor_screen_discovery-test-1.json").is_file()
    assert fd.read_entry(data, "DISCOVERY-TEST-1", "MOM-28D-1W") is None


def test_write_batch_skips_other_sources_and_unsafe_names(tmp_path):
    data, _ = _research_data(tmp_path)
    report = {"batch_id": "B-1", "results": [
        {"source": "pit_price", "library_entry": "X-1", "factor": "ret_28d", "panel": "1w"},
        {"source": "research_panel", "factor": "ret_28d", "panel": "1w"},
        {"source": "research_panel", "library_entry": "../escape", "factor": "ret_28d", "panel": "1w"},
    ]}
    assert fd.write_batch(report, data, cost_bps=COST) == {}
    assert not (data / fd.DIAGNOSTICS_RELDIR).exists()
    assert fd.read_entry(data, "B-1", "../escape") is None


def test_the_backfill_script_reports_each_entry(tmp_path, capsys):
    data, spec_path = _research_data(tmp_path)
    monkey_runner = _runner()
    assert monkey_runner.main(["--spec", str(spec_path), "--data-dir", str(data)]) == 0
    report = data / "research" / "factor_screen_discovery-test-1.json"
    for path in (data / fd.DIAGNOSTICS_RELDIR).rglob("*.json"):
        path.unlink()
    spec = importlib.util.spec_from_file_location("factor_diagnostics_cli",
                                                  ROOT / "scripts" / "research" / "factor_diagnostics.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    capsys.readouterr()
    assert cli.main(["--report", str(report), "--data-dir", str(data)]) == 0
    assert "MOM-28D-1W" in capsys.readouterr().out
    assert fd.read_entry(data, "DISCOVERY-TEST-1", "MOM-28D-1W")["status"] == fd.STATUS_RECONCILED
