"""Research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 1, CHG-2026-11-023): the crypto 20 rule on
USDT-M perpetual quote volume with 100 members, point in time, delisted contracts kept in the history."""
from __future__ import annotations

from datetime import date, timedelta

from sigforge.layer0_universe import research_universe as ru
from sigforge.layer0_universe.crypto_index import load_index_contract


def _days(first: date, last: date) -> list[str]:
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def _market(n: int = 130, *, first=date(2024, 1, 1), last=date(2024, 6, 30)):
    """``n`` perpetuals with constant daily volume decreasing by symbol index (S000 is the largest)."""
    volume, close, first_day = {}, {}, {}
    for i in range(n):
        sym = f"S{i:03d}USDT"
        volume[sym] = {d: 1e9 / (i + 1) for d in _days(first, last)}
        close[sym] = {d: 10.0 + (k % 7) for k, d in enumerate(_days(first, last))}  # not pegged
        first_day[sym] = "2023-01-01"
    return volume, close, first_day


def test_the_research_universe_takes_the_100_largest_perpetuals():
    volume, close, first_day = _market()
    history = ru.build_research_history(["2024-05"], volume, first_day, close)
    month = history[0]
    assert len(month.members) == 100 and month.members[0] == "S000USDT" and "S100USDT" not in month.members
    assert len(month.core) == 20 and month.flags == ()


def test_members_stay_inside_the_exit_band_and_outsiders_enter_only_inside_the_entry_band():
    volume, close, first_day = _market()
    # in June S095 (a member) falls to rank 115 and S110 (an outsider) rises to rank 85
    for d in _days(date(2024, 4, 1), date(2024, 6, 30)):
        volume["S095USDT"][d] = 1e9 / 115.5
        volume["S110USDT"][d] = 1e9 / 85.5
    history = ru.build_research_history(["2024-05", "2024-07"], volume, first_day, close)
    assert "S095USDT" in history[0].members and "S110USDT" not in history[0].members  # May: normal ranks
    july = history[1]
    assert "S095USDT" in july.members  # rank ~115 is inside the exit band of 120
    assert "S110USDT" not in july.members  # rank ~86 is outside the entry band of 80 and the book is full


def test_a_delisted_contract_is_a_member_while_it_traded_and_drops_out_after():
    volume, close, first_day = _market()
    for d in _days(date(2024, 4, 1), date(2024, 6, 30)):  # delisted on 2024-04-01: no bars after
        del volume["S000USDT"][d]
        del close["S000USDT"][d]
    history = ru.build_research_history(["2024-04", "2024-06"], volume, first_day, close)
    assert "S000USDT" in history[0].members and "S000USDT" not in history[1].members


def test_a_new_listing_waits_ninety_days_and_stable_or_leveraged_tickers_never_enter():
    volume, close, first_day = _market()
    first_day["S001USDT"] = "2024-04-15"  # 47 days before 2024-06-01
    volume["USDCUSDT"] = {d: 1e12 for d in _days(date(2024, 1, 1), date(2024, 6, 30))}
    close["USDCUSDT"] = {d: 1.0 for d in volume["USDCUSDT"]}
    first_day["USDCUSDT"] = "2023-01-01"
    month = ru.build_research_history(["2024-06"], volume, first_day, close)[0]
    assert "S001USDT" not in month.members and "USDCUSDT" not in month.members


def test_the_contract_is_written_under_its_own_name_and_verified_on_load(tmp_path):
    volume, close, first_day = _market()
    history = ru.build_research_history(["2024-05", "2024-06"], volume, first_day, close)
    path = tmp_path / ru.RESEARCH_CONTRACT_RELPATH
    body = ru.write_research_contract(path, history, generated_at="2026-11-05T00:00:00+00:00",
                                      sources={"bars": "test"})
    assert body["contract"] == "binance_perp_index100_v1"
    contract = load_index_contract(path)
    assert contract.rule.size == 100 and len(contract.months["2024-06"].members) == 100
    assert ru.research_members(contract) == {m: list(v.members) for m, v in contract.months.items()}


def test_tradfi_index_and_premarket_perpetuals_are_not_crypto_members():
    # exchangeInfo rows (symbol, contractType, underlyingType); delisted index perpetuals are listed by name
    rows = [("S000USDT", "PERPETUAL", "COIN"), ("S001USDT", "TRADIFI_PERPETUAL", "EQUITY"),
            ("S002USDT", "PERPETUAL", "INDEX"), ("S003USDT", "TRADIFI_PERPETUAL", "COMMODITY"),
            ("S004USDT", "PERPETUAL", "PREMARKET")]
    excluded = ru.non_crypto_symbols(rows)
    assert excluded == {"S001USDT", "S002USDT", "S003USDT", "S004USDT"} | set(ru.DELISTED_INDEX_PERPETUALS)
    volume, close, first_day = _market()
    month = ru.build_research_history(["2024-05"], volume, first_day, close, excluded=excluded)[0]
    assert "S000USDT" in month.members and not excluded & set(month.members) and len(month.members) == 100


def test_tradfi_ticker_reuse_is_only_excluded_from_tradfi_launch_month():
    # ANTUSDT traded as a crypto perpetual in 2022-2024 before Binance later reused the ticker for a TradFi equity
    # perpetual. Point-in-time exclusion keeps ANTUSDT in 2024-05 and removes TradFi tickers from 2025-12 onward.
    rows = [
        ("S000USDT", "PERPETUAL", "COIN"),
        ("ANTUSDT", "TRADIFI_PERPETUAL", "EQUITY"),
        ("BTCDOMUSDT", "PERPETUAL", "INDEX"),
    ]
    cutoffs = ru.non_crypto_exclusion_months(rows)
    assert cutoffs["ANTUSDT"] == ru.TRADIFI_PERPETUAL_START_MONTH == "2025-12"
    assert cutoffs["BTCDOMUSDT"] is None
    assert "S000USDT" not in cutoffs

    days = _days(date(2024, 1, 1), date(2026, 2, 28))
    volume, close, first_day = _market(110, first=date(2024, 1, 1), last=date(2026, 2, 28))
    volume["ANTUSDT"] = {d: 5e9 for d in days}
    close["ANTUSDT"] = {d: 10.0 + (k % 7) for k, d in enumerate(days)}
    first_day["ANTUSDT"] = "2021-12-27"
    volume["BTCDOMUSDT"] = {d: 5e9 for d in days}
    close["BTCDOMUSDT"] = {d: 10.0 + (k % 7) for k, d in enumerate(days)}
    first_day["BTCDOMUSDT"] = "2021-06-21"

    hist = ru.build_research_history(["2024-05", "2025-11", "2025-12", "2026-01"],
                                     volume, first_day, close, excluded_from_month=cutoffs)
    by_month = {m.month: m.members for m in hist}
    assert "ANTUSDT" in by_month["2024-05"] and "ANTUSDT" in by_month["2025-11"]
    assert "ANTUSDT" not in by_month["2025-12"] and "ANTUSDT" not in by_month["2026-01"]
    assert all("BTCDOMUSDT" not in m for m in by_month.values())


def test_a_rebuild_reports_past_months_whose_membership_changed():
    old = {"2026-09": ["AUSDT", "BUSDT"], "2026-10": ["AUSDT", "BUSDT"], "2026-11": ["AUSDT", "BUSDT"]}
    new = {"2026-09": ["BUSDT", "AUSDT"], "2026-10": ["AUSDT", "CUSDT"], "2026-11": ["AUSDT", "CUSDT"]}
    # a forward unit already read 2026-10; rank order alone is not a change; the current month may still move
    assert ru.changed_months(old, new, before="2026-11") == ["2026-10"]
    assert ru.changed_months({}, new, before="2026-11") == []  # the first build
