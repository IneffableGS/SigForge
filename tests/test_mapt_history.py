"""Historical evidence is bounded, one-way and does not admit future snapshots."""
from datetime import date, timedelta

import pytest

from scripts.research import audit_mapt_history as h
from scripts.research import recover_mapt_sources as r
from sigforge.layer0_universe.crypto_index import IndexContract, IndexMonth, IndexRule


def test_price_warmup_rejects_missing_or_wrong_vintage_and_never_publishes_prices():
    days = [((date(2025, 7, 19) + timedelta(days=i)).isoformat(), 77, 78, 71, 77) for i in range(100)]
    stats = h.warmup(days)
    assert stats.keys() == {"rows", "sha256"} and stats["rows"] == 100
    for bad in [days[:-1], days + [days[0]], days[1:] + [days[0]],
                [(days[0][0], 77, 78, 71, float("nan")), *days[1:]],
                [(days[0][0], 77, 78, 71, 79), *days[1:]]]:
        with pytest.raises(ValueError):
            h.warmup(bad)


def contract(members):
    months = {m: IndexMonth(m, members, (), (), (), {}, ()) for m in h.MONTHS}
    return IndexContract(IndexRule(), months, "abc", "2026-12-20T00:00:00Z",
                         perp_symbols={"PEPEUSDT": "1000PEPEUSDT"})


def test_no_last_month_backfill_or_double_counting():
    x = contract(("PEPEUSDT", "BTCUSDT", "ARBUSDT"))
    x.months.pop("2026-01")
    overlap = h.overlap(x)
    assert len(overlap) == 13 and list(overlap)[0] == "2025-10" and list(overlap)[-1] == "2026-10"
    assert overlap["2026-01"] == {"status": "MISSING_MONTH"}
    assert overlap["2025-11"]["covered"] == 2
    assert overlap["2025-11"]["uncovered"] == ["ARBUSDT"]
    assert "1000PEPEUSDT" not in overlap["2025-11"]["outside"]
    with pytest.raises(ValueError):
        h.overlap(contract(("PEPEUSDT", "1000PEPEUSDT")))


def forward():
    return dict(kind="binance_usdm_exchange_info_forward_snapshot", captured_at_ms=r.END + 200,
                captured_at_utc="2026-11-01T00:00:00.200000+00:00", historical_backfill_prohibited=True,
                source_url="https://fapi.binance.com/fapi/v1/exchangeInfo", raw_sha256="c" * 64,
                symbols={s: dict(symbol=s, tick_size=0.01, qty_step=0.01, min_qty=1, min_notional=10,
                                 onboardDate=r.START - 1000, status="TRADING") for s in r.symbols()})


def test_snapshot_uses_capture_time_never_listing_time_as_rule_start():
    z = forward()
    a = h.precision(z)
    assert not a["admitted_count"] and set(a["statuses"]) == set(r.symbols())
    assert set(a["statuses"].values()) == {"BLOCKED_ONLY_FUTURE_PRECISION_SNAPSHOT"}
    for edit in [dict(captured_at_ms=r.START), dict(historical_backfill_prohibited=False),
                 dict(symbols={}), dict(captured_at_utc="2027-01-01T00:00:00Z")]:
        with pytest.raises(ValueError):
            h.precision({**z, **edit})
    z["symbols"]["BTCUSDT"]["min_qty"] = float("nan")
    with pytest.raises(ValueError):
        h.precision(z)
