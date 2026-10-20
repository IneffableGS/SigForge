"""EP1 Phase 13: OOS accumulation automation tests.

Hermetic tests for scripts/phase13_accumulate.py: closed-bar boundary,
idempotency, network-failure recovery, integrity guards, OOS readiness,
approval-cutoff semantics, canonical protection and status/log artifacts.
All network paths are mocked (same pattern as test_phase10_backfill).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.layer2_factor.backfill import end_cutoff_ms

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "phase13_accumulate.py"

TIMEFRAME = "4h"
BAR_MS = 4 * 3600 * 1000


def _load_module():
    spec = importlib.util.spec_from_file_location("phase13_accumulate", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mod():
    return _load_module()


class FakeExchange:
    def __init__(self, market_type="spot", testnet=False):
        self.market_type = market_type
        self.testnet = testnet


def _universe(*, symbols=("BTC/USDT", "ETH/USDT")):
    return {
        "universe_version": "binance_spot_v1",
        "fingerprint": "test-fp",
        "exchange": "binance",
        "testnet": False,
        "market_type": "spot",
        "symbols": list(symbols),
        "unavailable": [],
    }


def _patch_sources(monkeypatch, *, exclude_ts=(), raise_once=False, cutoff_ms=None):
    """Deterministic closed-bar source; optionally simulates network failure.

    ``cutoff_ms`` pins the closed-bar boundary so count assertions do not
    drift with the real current date (used by the heartbeat schema test).
    """
    class Source:
        def __init__(self, exchange):
            self.exchange = exchange
            self.raise_once = raise_once

        async def fetch(self, query):
            if self.raise_once:
                self.raise_once = False
                raise RuntimeError("simulated network failure")
            since = query.since
            cutoff = (
                cutoff_ms
                if cutoff_ms is not None
                else end_cutoff_ms(timeframe=TIMEFRAME)
            )
            out = []
            ts = since
            i = 0
            while ts <= cutoff:
                if ts not in exclude_ts:
                    close = 100.0 + (i % 7) * 0.5
                    out.append({
                        "timestamp": ts,
                        "open": close - 0.1,
                        "high": close + 0.3,
                        "low": close - 0.3,
                        "close": close,
                        "volume": 1000.0 + i,
                    })
                ts += BAR_MS
                i += 1
            # one UNFINISHED bar (ts > cutoff) that BAR-1 must exclude
            out.append({
                "timestamp": cutoff + BAR_MS, "open": 101.0, "high": 102.0,
                "low": 99.0, "close": 101.5, "volume": 5000.0,
            })
            return out

    monkeypatch.setattr(
        "sigforge.layer2_factor.backfill.create_binance_exchange_strict",
        lambda *, market_type, testnet: FakeExchange(market_type=market_type, testnet=testnet),
    )
    monkeypatch.setattr("sigforge.layer2_factor.backfill.CcxtOHLCVSource", Source)
    return Source


def _write_universe(tmp_path, *, symbols=("BTC/USDT", "ETH/USDT")):
    u = _universe(symbols=symbols)
    p = tmp_path / "universe.json"
    p.write_text(json.dumps(u), encoding="utf-8")
    return p, u


def _status_path(tmp_path) -> Path:
    return tmp_path / "phase13_accumulation_status.json"


def _log_path(tmp_path) -> Path:
    return tmp_path / "phase13_accumulation.ndjson"


def _run(mod, tmp_path, *, universe_file=None, extra=()):
    args = [
        "--data-dir", str(tmp_path),
        "--universe-file", str(universe_file or (tmp_path / "universe.json")),
        "--status-out", str(_status_path(tmp_path)),
        "--log-out", str(_log_path(tmp_path)),
    ]
    # Hermetic phase10 baseline: tests must not depend on the gitignored
    # data/phase10_r1/ checkout files (absent in CI). Inject a synthetic
    # baseline under tmp_path unless the caller already provides one.
    saved_phase10 = None
    if not any(a == "--phase10-root" for a in extra):
        baseline = _write_phase10(tmp_path)
        saved_phase10 = mod.PHASE10_FILES
        mod.PHASE10_FILES = list(baseline.items())
        args += ["--phase10-root", str(tmp_path)]
    try:
        return mod.main([*args, *extra])
    finally:
        if saved_phase10 is not None:
            mod.PHASE10_FILES = saved_phase10


# ---------------- 1. Closed-bar boundary ----------------


def test_closed_bar_cutoff_pure(mod):
    now = datetime(2026, 8, 5, 8, 10, tzinfo=timezone.utc)
    assert mod.closed_bar_cutoff(now) == "2026-08-05T04:00:00+00:00"


def test_e2e_excludes_unfinished_bar(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    # Freeze the clock: the post-approval bar count (and so the readiness
    # tier) grows with the real date, which would make this assertion decay.
    fixed_now = datetime(2026, 8, 8, 0, 0, tzinfo=timezone.utc)
    fixed_cutoff_ms = end_cutoff_ms(now=fixed_now, timeframe=TIMEFRAME)
    _patch_sources(monkeypatch, cutoff_ms=fixed_cutoff_ms)
    monkeypatch.setattr(
        "sigforge.layer2_factor.backfill.end_cutoff_ms",
        lambda **kwargs: fixed_cutoff_ms,
    )
    code = _run(mod, tmp_path, universe_file=u_file)
    assert code == 0
    status = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    cutoff = mod.closed_bar_cutoff(fixed_now)
    assert status["latest_closed_bar"] == cutoff
    assert status["exit_code"] == 0
    assert status["canonical_touched"] is False
    assert status["readiness"] in ("NOT_READY", "CYCLE_1_READY")


# ---------------- 2. Idempotency ----------------


def test_e2e_idempotency_two_runs(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    first = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))

    con = sqlite3.connect(f"file:{tmp_path / 'ohlcv_history_phase13.db'}?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    raw_before = con.execute("SELECT COUNT(*) FROM ohlcv_history").fetchone()[0]
    dups_before = con.execute(
        "SELECT COUNT(*)-COUNT(DISTINCT ts||'|'||exchange||'|'||symbol||'|'||timeframe) "
        "FROM ohlcv_history"
    ).fetchone()[0]
    con.close()
    pcon = sqlite3.connect(f"file:{tmp_path / 'factor_panel_phase13.db'}?mode=ro", uri=True)
    pcon.execute("PRAGMA query_only=ON")
    panel_before = pcon.execute("SELECT COUNT(*) FROM factor_values").fetchone()[0]
    pcon.close()

    assert _run(mod, tmp_path, universe_file=u_file) == 0
    second = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))

    con = sqlite3.connect(f"file:{tmp_path / 'ohlcv_history_phase13.db'}?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    raw_after = con.execute("SELECT COUNT(*) FROM ohlcv_history").fetchone()[0]
    dups_after = con.execute(
        "SELECT COUNT(*)-COUNT(DISTINCT ts||'|'||exchange||'|'||symbol||'|'||timeframe) "
        "FROM ohlcv_history"
    ).fetchone()[0]
    con.close()
    pcon = sqlite3.connect(f"file:{tmp_path / 'factor_panel_phase13.db'}?mode=ro", uri=True)
    pcon.execute("PRAGMA query_only=ON")
    panel_after = pcon.execute("SELECT COUNT(*) FROM factor_values").fetchone()[0]
    pcon.close()

    assert raw_after == raw_before
    assert dups_before == 0 and dups_after == 0
    assert panel_after == panel_before
    assert second["total_distinct_ts"] == first["total_distinct_ts"]
    assert second["post_approval_ts_count"] == first["post_approval_ts_count"]
    assert second["run_timestamp"] != first["run_timestamp"]


# ---------------- 3. Recovery (network failure -> exit 2) ----------------


def test_network_failure_exit2_preserves_status_and_panel(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    good_status = _status_path(tmp_path).read_text(encoding="utf-8")
    panel_rows = sqlite3.connect(
        f"file:{tmp_path / 'factor_panel_phase13.db'}?mode=ro", uri=True
    ).execute("SELECT COUNT(*) FROM factor_values").fetchone()[0]

    _patch_sources(monkeypatch, raise_once=True)
    assert _run(mod, tmp_path, universe_file=u_file) == 2
    # previous good status is preserved; panel untouched
    assert _status_path(tmp_path).read_text(encoding="utf-8") == good_status
    rows = sqlite3.connect(
        f"file:{tmp_path / 'factor_panel_phase13.db'}?mode=ro", uri=True
    ).execute("SELECT COUNT(*) FROM factor_values").fetchone()[0]
    assert rows == panel_rows


def test_recovery_converges_after_failure(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch, raise_once=True)
    assert _run(mod, tmp_path, universe_file=u_file) == 2
    assert not _status_path(tmp_path).exists()
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    status = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    assert status["exit_code"] == 0
    assert status["total_distinct_ts"] > 0


# ---------------- 4. Integrity ----------------


def test_integrity_gap_detected_exit3_status_preserved(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    good_status = _status_path(tmp_path).read_text(encoding="utf-8")

    # carve a mid-series hole in the raw store; the next source also skips it
    con = sqlite3.connect(tmp_path / "ohlcv_history_phase13.db")
    ts_list = [r[0] for r in con.execute(
        "SELECT ts FROM ohlcv_history WHERE symbol='BTC/USDT' ORDER BY ts"
    )]
    hole = ts_list[len(ts_list) // 2]
    con.execute("DELETE FROM ohlcv_history WHERE symbol='BTC/USDT' AND ts=?", (hole,))
    con.commit()
    con.close()

    _patch_sources(monkeypatch, exclude_ts={int(
        datetime.fromisoformat(hole).timestamp() * 1000
    )})
    assert _run(mod, tmp_path, universe_file=u_file) == 3
    assert _status_path(tmp_path).read_text(encoding="utf-8") == good_status
    log = _log_path(tmp_path).read_text(encoding="utf-8").strip().splitlines()
    assert any(json.loads(line)["exit_code"] == 3 for line in log)


def test_duplicate_keys_violation_wiring(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0

    store = mod.OhlcvHistoryStore(tmp_path / "ohlcv_history_phase13.db")
    monkeypatch.setattr(store, "duplicate_keys", lambda: 1)
    ok, violations = mod.check_integrity(
        store, tmp_path / "factor_panel_phase13.db", mod.closed_bar_cutoff(), _universe()
    )
    assert ok is False
    assert "duplicate_keys" in violations


# ---------------- 5. OOS readiness ----------------


@pytest.mark.parametrize(
    "post_count,expected",
    [
        (0, "NOT_READY"),
        (209, "NOT_READY"),
        (210, "CYCLE_1_READY"),
        (419, "CYCLE_1_READY"),
        (420, "CYCLE_2_READY"),
        (629, "CYCLE_2_READY"),
        (630, "CYCLE_3_READY"),
        (700, "CYCLE_3_READY"),
    ],
)
def test_readiness_tiers(mod, post_count, expected):
    assert mod.classify_readiness(post_count) == expected


def test_approval_cutoff_strictly_after(mod):
    approval = "2026-08-05T08:06:00.328129+00:00"
    ts = [
        "2026-08-05T04:00:00+00:00",   # before approval (excluded)
        "2026-08-05T08:00:00+00:00",   # before approval (excluded)
        "2026-08-05T08:06:00+00:00",   # == approval minute (strictly > fails)
        "2026-08-05T12:00:00+00:00",   # after approval (counted)
        "2026-08-06T00:00:00+00:00",   # after approval (counted)
    ]
    r = mod.compute_readiness(
        ts, approval,
        window_days=mod.REQUIRED_WINDOW_DAYS,
        independent_windows=mod.REQUIRED_INDEPENDENT_WINDOWS,
    )
    assert r["post_approval_ts_count"] == 2
    assert r["total_distinct_ts"] == len(ts)
    assert r["readiness"] == "NOT_READY"


# ---------------- 6/7. Canonical protection ----------------


def _write_phase10(tmp_path) -> dict:
    root = tmp_path / "p10"
    root.mkdir(parents=True, exist_ok=True)
    entries = []
    for name in ("eval.db", "life.db"):
        content = f"phase10-content-{name}".encode()
        (root / name).write_bytes(content)
        entries.append((f"p10/{name}", hashlib.sha256(content).hexdigest()))
    return dict(entries)


def test_phase10_hash_change_exit3_status_preserved(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    baseline = _write_phase10(tmp_path)
    monkeypatch.setattr(mod, "PHASE10_FILES", list(baseline.items()))
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file, extra=["--phase10-root", str(tmp_path)]) == 0
    good = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    assert good["phase10_hash_status"] == "MATCH"
    assert good["canonical_touched"] is False

    (tmp_path / "p10" / "eval.db").write_bytes(b"tampered")
    assert _run(mod, tmp_path, universe_file=u_file, extra=["--phase10-root", str(tmp_path)]) == 3
    assert json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))["run_timestamp"] == good["run_timestamp"]


def test_canonical_mtime_and_cycle_db_guards(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    baseline = _write_phase10(tmp_path)
    monkeypatch.setattr(mod, "PHASE10_FILES", list(baseline.items()))
    lifecycle = tmp_path / "alpha_lifecycle.db"
    evaluation = tmp_path / "sigforge_evaluation.db"
    lifecycle.write_bytes(b"life")
    evaluation.write_bytes(b"eval")
    mtime_life = lifecycle.stat().st_mtime_ns
    mtime_eval = evaluation.stat().st_mtime_ns

    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file, extra=["--phase10-root", str(tmp_path)]) == 0
    assert lifecycle.stat().st_mtime_ns == mtime_life
    assert evaluation.stat().st_mtime_ns == mtime_eval
    assert not (tmp_path / "alpha_cycle.db").exists()
    status = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    assert status["canonical_touched"] is False
    assert "alpha_cycle.db" not in status["files_touched"]


# ---------------- 8. Status / NDJSON artifacts ----------------


REQUIRED_STATUS_KEYS = {
    "run_timestamp", "approval_timestamp", "latest_closed_bar", "total_distinct_ts",
    "post_approval_ts_count", "required_window_days", "required_independent_windows",
    "required_total_post_approval_ts", "independent_windows_available", "readiness",
    "backfill_summary", "panel_summary", "pit_violations", "phase10_hash_status",
    "canonical_touched", "files_touched", "exit_code",
}


def test_status_artifact_fields(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    status = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    assert REQUIRED_STATUS_KEYS <= set(status)
    assert status["canonical_touched"] is False
    assert status["required_window_days"] == 210
    assert status["required_independent_windows"] == 3
    assert status["required_total_post_approval_ts"] == 630
    assert isinstance(status["backfill_summary"], dict)
    assert isinstance(status["panel_summary"], dict)
    assert isinstance(status["pit_violations"], list)
    assert status["phase10_hash_status"] == "MATCH"
    assert status["exit_code"] == 0


def test_ndjson_log_append_per_run(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    _patch_sources(monkeypatch, raise_once=True)
    assert _run(mod, tmp_path, universe_file=u_file) == 2
    lines = _log_path(tmp_path).read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    parsed = [json.loads(line) for line in lines]
    assert [p["exit_code"] for p in parsed] == [0, 2]
    assert all(p["run_timestamp"] for p in parsed)


def test_heartbeat_schema_fields_present(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    # Freeze the clock so the generated bar timeline (and therefore the
    # post-approval counts) is identical in every environment/run.
    fixed_now = datetime(2026, 8, 8, 0, 0, tzinfo=timezone.utc)
    fixed_cutoff_ms = end_cutoff_ms(now=fixed_now, timeframe=TIMEFRAME)
    _patch_sources(monkeypatch, cutoff_ms=fixed_cutoff_ms)
    monkeypatch.setattr(
        "sigforge.layer2_factor.backfill.end_cutoff_ms",
        lambda **kwargs: fixed_cutoff_ms,
    )
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    status = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    assert status["schema_version"] == 1
    assert len(status["run_id"]) == 36
    assert status["stage"] == "complete"
    assert status["exit_code"] == 0
    # Deterministic expectation derived from the same closed-bar generator:
    # C1/C2/C3 must equal the production remaining_bars() of the actual
    # post-approval count (NOT_READY tier, pinned by the fixed cutoff).
    post = int(status["post_approval_ts_count"])
    assert 0 < post < status["required_window_days"]
    exp_c1, exp_c2, exp_c3 = mod.remaining_bars(post)
    assert status["C1_remaining"] == exp_c1
    assert status["C2_remaining"] == exp_c2
    assert status["C3_remaining"] == exp_c3
    assert "duplicate_keys" in status
    assert status["monotonicity_status"] == "OK"
    assert "pit_violation_count" in status
    assert "universe_fingerprint" in status
    assert status["coverage"]
    assert status["canonical_touched"] is False
    assert set(status["files_touched"]) == {
        str(tmp_path / "ohlcv_history_phase13.db"),
        str(tmp_path / "factor_panel_phase13.db"),
        str(_status_path(tmp_path)),
        str(_log_path(tmp_path)),
    }


def test_failure_record_has_run_id_and_stage(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch, raise_once=True)
    assert _run(mod, tmp_path, universe_file=u_file) == 2
    rec = json.loads(_log_path(tmp_path).read_text(encoding="utf-8").strip().splitlines()[-1])
    assert rec["exit_code"] == 2
    assert rec["stage"] == "backfill"
    assert len(rec["run_id"]) == 36


def test_remaining_bars_boundaries(mod):
    assert mod.remaining_bars(0) == (210, 420, 630)
    assert mod.remaining_bars(210) == (0, 210, 420)
    assert mod.remaining_bars(420) == (0, 0, 210)
    assert mod.remaining_bars(630) == (0, 0, 0)
    assert mod.remaining_bars(700) == (0, 0, 0)


def test_exit_code_constants(mod):
    assert mod.EXIT_OK == 0
    assert mod.EXIT_RETRYABLE == 2
    assert mod.EXIT_GUARD == 3
