"""H-EXITINFO-1 daily aggregates (owner 2026-11-06: "通过H-EXITINFO 研究假设的审批"; CHG-2026-11-052): per contract
and UTC day, the Binance liquidations by the side liquidated, the Bybit ones by their raw side, and the taker
buy and sell volume of the per-second stream valued at the mid."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.layer1_data import exit_info as ei


def _ms(day: str, hour: int = 12) -> int:
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00").timestamp() * 1000)


def test_binance_liquidations_are_split_by_the_side_liquidated():
    rows = [("UNIUSDT", "BUY", 100.0, _ms("2026-11-07")), ("UNIUSDT", "SELL", 40.0, _ms("2026-11-07")),
            ("UNIUSDT", "BUY", 10.0, _ms("2026-11-08", 0))]
    out = ei.liquidation_days(rows)
    # a forced BUY closes a short: the shorts were liquidated
    assert out[("UNIUSDT", "2026-11-07")] == {"short_liq_usd": 100.0, "long_liq_usd": 40.0, "liq_events": 2}
    assert out[("UNIUSDT", "2026-11-08")]["short_liq_usd"] == 10.0


def test_taker_flow_is_valued_at_the_mid_of_each_second():
    t = int(datetime(2026, 11, 7, 1, tzinfo=timezone.utc).timestamp())
    rows = [("UNIUSDT", t, 9.9, 1.0, 10.1, 1.0, 2.0, 1.0), ("UNIUSDT", t + 1, 10.9, 1.0, 11.1, 1.0, 0.0, 3.0)]
    out = ei.taker_days(rows)[("UNIUSDT", "2026-11-07")]
    assert out["taker_buy_usd"] == pytest.approx(20.0) and out["taker_sell_usd"] == pytest.approx(10.0 + 33.0)
    assert out["seconds"] == 2


def test_the_day_rows_merge_both_sources_and_skip_the_current_day():
    liq = {("A", "2026-11-07"): {"short_liq_usd": 1.0, "long_liq_usd": 0.0, "liq_events": 1}}
    taker = {("A", "2026-11-07"): {"taker_buy_usd": 5.0, "taker_sell_usd": 4.0, "seconds": 86400},
             ("A", "2026-11-08"): {"taker_buy_usd": 1.0, "taker_sell_usd": 1.0, "seconds": 100}}
    rows = ei.day_rows(liq, {}, taker, before="2026-11-08")  # 11-08 is not complete yet
    assert [(r["symbol"], r["day"]) for r in rows] == [("A", "2026-11-07")]
    assert rows[0]["short_liq_usd"] == 1.0 and rows[0]["taker_buy_usd"] == 5.0 and rows[0]["bybit_buy_usd"] == 0.0
