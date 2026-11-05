"""Real-fill markout diagnostic (实盘成交 markout 诊断; HG-EXEC-INFRA-1105 step 1c): arrival half spread,
slippage against the touch, cost against the mid, fee and 1/10/60/300 s markouts of every real fill,
measured on the per-second quotes of the same venue only."""
from __future__ import annotations

import json
import sqlite3

import pytest

from sigforge.application import fill_markout as fm
from sigforge.application.account_event_stream import AccountFill
from sigforge.application.quote_fill_model import Quote


def _fill(side="BUY", price="100.15", trade_ms=100_400, commission="0.04", asset="USDT", maker=False):
    return AccountFill(symbol="SOLUSDT", trade_id="1", order_id="9", client_order_id="", side=side,
                       position_side="BOTH", qty="1", price=price, commission=commission, commission_asset=asset,
                       maker=maker, realized_pnl="0", trade_ms=trade_ms, source="stream")


def _quotes(rows):
    """{second: (bid, ask)} -> QuoteSource."""

    def load(symbol, start_s, end_s):
        return [Quote(ts_s=s, bid=b, bid_qty=1.0, ask=a, ask_qty=1.0) for s, (b, a) in sorted(rows.items())
                if start_s <= s <= end_s]

    return load


QUOTES = {99: (99.9, 100.1), 101: (100.2, 100.4), 110: (99.9, 100.1), 160: (100.0, 100.2), 400: (100.4, 100.6)}


def test_a_buy_is_measured_against_the_quote_before_it_and_the_mids_after_it():
    row = fm.measure_fill(_fill(), _quotes(QUOTES), fill_venue="mainnet", reference_venue="mainnet")
    assert row["status"] == "OK" and row["arrival_quote_s"] == 99
    assert row["half_spread_bps"] == pytest.approx(10.0)            # (100.1 - 99.9) / 100 / 2
    assert row["slippage_vs_touch_bps"] == pytest.approx(4.995, abs=1e-3)  # (100.15 - 100.1) / 100.1
    assert row["cost_vs_mid_bps"] == pytest.approx(15.0)            # (100.15 - 100.0) / 100.0
    assert row["fee_bps"] == pytest.approx(3.994, abs=1e-3)         # 0.04 / 100.15
    assert row["markout_bps"]["1"] == pytest.approx(14.978, abs=1e-3)   # mid 100.3 one second later
    assert row["markout_bps"]["10"] == pytest.approx(-14.978, abs=1e-3)  # mid 100.0
    assert row["markout_bps"]["60"] == pytest.approx(-4.993, abs=1e-3)   # mid 100.1
    assert row["markout_bps"]["300"] == pytest.approx(34.948, abs=1e-3)  # mid 100.5


def test_a_sell_is_measured_with_mirrored_signs():
    row = fm.measure_fill(_fill(side="SELL", price="99.85"), _quotes(QUOTES), fill_venue="mainnet",
                          reference_venue="mainnet")
    assert row["slippage_vs_touch_bps"] == pytest.approx(5.005, abs=1e-3)   # (99.9 - 99.85) / 99.9
    assert row["cost_vs_mid_bps"] == pytest.approx(15.0)                    # (100.0 - 99.85) / 100.0
    assert row["markout_bps"]["1"] == pytest.approx(-45.068, abs=1e-3)      # (99.85 - 100.3) / 99.85


def test_the_quote_of_the_fill_second_is_never_the_arrival_quote():
    # second 100 already contains the fill itself: using it would be look-ahead
    row = fm.measure_fill(_fill(), _quotes({100: (99.9, 100.1), 101: (100.2, 100.4)}), fill_venue="mainnet",
                          reference_venue="mainnet")
    assert row["status"] == "NO_QUOTE" and row["cost_vs_mid_bps"] is None


def test_a_fill_without_a_recent_quote_is_no_quote_not_zero():
    row = fm.measure_fill(_fill(), _quotes({90: (99.9, 100.1)}), fill_venue="mainnet", reference_venue="mainnet")
    assert row["status"] == "NO_QUOTE"
    assert row["half_spread_bps"] is None and row["markout_bps"] == {"1": None, "10": None, "60": None, "300": None}


def test_a_horizon_without_a_quote_leaves_only_that_markout_empty():
    quotes = {k: v for k, v in QUOTES.items() if k != 400}
    row = fm.measure_fill(_fill(), _quotes(quotes), fill_venue="mainnet", reference_venue="mainnet")
    assert row["markout_bps"]["300"] is None and row["markout_bps"]["1"] is not None


def test_a_markout_never_falls_back_to_a_quote_from_before_the_fill():
    # no row in seconds 100-101: the one-second markout stays empty instead of reusing the arrival row 99
    row = fm.measure_fill(_fill(), _quotes({99: (99.9, 100.1), 160: (100.0, 100.2)}), fill_venue="mainnet",
                          reference_venue="mainnet")
    assert row["markout_bps"]["1"] is None and row["markout_bps"]["60"] is not None


def test_a_fee_in_another_asset_is_not_converted():
    row = fm.measure_fill(_fill(asset="BNB"), _quotes(QUOTES), fill_venue="mainnet", reference_venue="mainnet")
    assert row["fee_bps"] is None and row["fee_note"] == "FEE_ASSET_BNB_NOT_CONVERTED"


def test_fills_of_another_venue_are_refused_instead_of_measured():
    # Demo Trading has its own book: on 2026-11-04 its fills were -31 to +55 bps away from the mainnet mid
    row = fm.measure_fill(_fill(), _quotes(QUOTES), fill_venue="demo", reference_venue="mainnet")
    assert row["status"] == "REFERENCE_VENUE_MISMATCH"
    assert row["cost_vs_mid_bps"] is None and row["markout_bps"]["60"] is None


def test_the_summary_counts_every_status_and_takes_medians_of_measured_fills_only():
    rows = [fm.measure_fill(f, _quotes(QUOTES), fill_venue="mainnet", reference_venue="mainnet")
            for f in (_fill(), _fill(side="SELL", price="99.85"), _fill(trade_ms=50_000))]
    summary = fm.summarize(rows)
    assert summary["fills"] == 3 and summary["by_status"] == {"NO_QUOTE": 1, "OK": 2}
    assert summary["taker"]["measured"] == 2
    assert summary["taker"]["cost_vs_mid_bps_median"] == pytest.approx(15.0)
    assert summary["taker"]["markout_bps_median"]["1"] == pytest.approx((14.978 - 45.068) / 2, abs=1e-3)
    assert summary["maker"]["measured"] == 0


# ---------------------------------------------------------------- command


def _cli():
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("account_event_stream_cli",
                                                  root / "scripts/ops/account_event_stream.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stream_db(data, rows):
    db = data / "market_streams" / "stream_1s.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE stream_1s (symbol TEXT NOT NULL, ts_s INTEGER NOT NULL, bid REAL, bid_qty REAL, "
                     "ask REAL, ask_qty REAL, buy_qty REAL NOT NULL, sell_qty REAL NOT NULL, trades INTEGER NOT NULL, "
                     "high REAL, low REAL, PRIMARY KEY (symbol, ts_s))")
        for s, (b, a) in rows.items():
            conn.execute("INSERT INTO stream_1s VALUES ('SOLUSDT', ?, ?, 1, ?, 1, 0, 0, 0, NULL, NULL)", (s, b, a))


@pytest.mark.parametrize("env, status", [("mainnet", "OK"), ("demo", "REFERENCE_VENUE_MISMATCH")])
def test_the_markouts_command_writes_a_report_per_environment(tmp_path, env, status):
    from sigforge.application.account_event_stream import AccountEventJournal

    cli = _cli()
    data = tmp_path / "data"
    _stream_db(data, QUOTES)
    journal = AccountEventJournal(data / "account_events" / env / "account_events.db")
    journal.add_fills([_fill()], received_at="2026-11-09T00:45:10+00:00")
    args = ["markouts", "--env", env, "--since", "1970-01-01", "--data-dir", str(data)]
    assert cli.main(args + (["--confirm-live"] if env == "mainnet" else [])) == 0
    report = json.loads((data / "account_events" / env / "markouts.json").read_text(encoding="utf-8"))
    assert report["reference"]["venue"] == "mainnet" and report["fills"][0]["status"] == status
    assert report["summary"]["by_status"] == {status: 1}
