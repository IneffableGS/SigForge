from datetime import date
from math import prod

import pytest

from sigforge.application.intraday_attribution import synchronized_cash
from sigforge.application.research_authoring import spec_sha256
from sigforge.layer7_evolution.research import intraday_backtest_job as job
from tests.test_intraday_dual_momentum import series


def test_synchronize_two_real_jobs_on_injected_bars(tmp_path):
    reports, expected = [], {}
    for symbol, tf in (("BTCUSDT", 5), ("ETHUSDT", 15)):
        meta = dict(start="2024-01-01", end="2024-01-02", bars=2880)
        payload = dict(strategy_id="configurable_ta_rule", symbol=symbol, start=meta["start"],
                       end=meta["end"], exec_timeframe_minutes=tf,
                       params=dict(signal_kind="dual_tsmom", htf_filter_mode="none"))
        spec = job.check_spec(payload, symbols_meta={symbol: meta}, today=date(2024, 1, 4))
        expected[symbol] = spec_sha256(spec)
        raw = series(1, 2880)
        raw.ts[:] -= 12 * 3600000
        report, _, _ = job.run_spec(tmp_path, symbol, "fixture", spec, expected[symbol], series_override=raw)
        reports.append(report)
    book = synchronized_cash(reports, expected_specs=expected)
    assert not book["authorizes_orders"]
    assert book["ending_equity"] == pytest.approx(sum(r["summary"]["ending_equity"] for r in reports), abs=.011)
    assert prod(1+r for r in book["returns"]) == pytest.approx(book["ending_equity"]/book["initial_equity"])
    for i, row in enumerate(book["daily_pnl"]):
        assert row["net_pnl"] == sum(r["daily_pnl"][i]["net_pnl"] for r in reports)
    with pytest.raises(ValueError, match="INCOMPLETE"):
        synchronized_cash(reports[:1], expected_specs=expected)
    with pytest.raises(ValueError, match="UNEXPECTED"):
        synchronized_cash([reports[0]]*2, expected_specs=expected)
    with pytest.raises(ValueError, match="UNALIGNED"):
        synchronized_cash([reports[0], dict(reports[1], bars=10)], expected_specs=expected)
    reports[0]["daily_pnl"][-1]["net_pnl"] += 1
    with pytest.raises(ValueError, match="UNRECONCILED"):
        synchronized_cash(reports, expected_specs=expected)
