"""The rule-based point-in-time crypto 20 index (symbol standard, CHG-2026-11-013)."""
from __future__ import annotations

from datetime import date, timedelta

from sigforge.layer0_universe.crypto_index import (
    IndexRule,
    build_index_history,
    index_fingerprint,
    index_month,
)

RULE = IndexRule()
MONTH = "2026-06"
AS_OF = date(2026, 6, 1)


def _daily(volume: float, *, days: int = 150, start_offset: int = 120) -> dict[str, float]:
    # default: 2026-02-01 .. 2026-06-30, covering the windows before both June and July
    first = AS_OF - timedelta(days=start_offset)
    return {(first + timedelta(days=i)).isoformat(): volume for i in range(days)}


def _universe(n: int, *, base: float = 1e9) -> tuple[dict, dict, dict]:
    vols = {f"C{i:02d}USDT": _daily(base / (i + 1)) for i in range(n)}
    listing = {s: "2024-01-01" for s in vols}
    perp = {s: "2024-01-01" for s in vols}
    return vols, listing, perp


def test_ranks_by_median_daily_quote_volume():
    vols, listing, perp = _universe(25)
    m = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE)
    assert m.members[:3] == ("C00USDT", "C01USDT", "C02USDT")
    assert len(m.members) == 20 and m.core == m.members[:10]
    assert m.watch == tuple(f"C{i:02d}USDT" for i in range(20, 25))
    assert set(m.collection) == set(m.members) | set(m.watch)


def test_median_is_robust_to_one_spike():
    vols, listing, perp = _universe(25)
    spiky = _daily(1.0)
    spiky[(AS_OF - timedelta(days=5)).isoformat()] = 1e15
    vols["SPIKEUSDT"], listing["SPIKEUSDT"], perp["SPIKEUSDT"] = spiky, "2024-01-01", "2024-01-01"
    m = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE)
    assert "SPIKEUSDT" not in m.members


def test_seasoning_completeness_perp_and_stable_exclusions():
    vols, listing, perp = _universe(25)
    vols["NEWUSDT"], listing["NEWUSDT"], perp["NEWUSDT"] = _daily(1e12), "2026-03-01", "2024-01-01"  # < 180 days
    vols["GAPUSDT"], listing["GAPUSDT"], perp["GAPUSDT"] = (_daily(1e12, days=80, start_offset=90), "2024-01-01",
                                                            "2024-01-01")  # 80 of the 90 days before June
    vols["NOPERPUSDT"], listing["NOPERPUSDT"], perp["NOPERPUSDT"] = _daily(1e12), "2024-01-01", None
    vols["LATEPERPUSDT"], listing["LATEPERPUSDT"], perp["LATEPERPUSDT"] = _daily(1e12), "2024-01-01", "2026-06-02"
    vols["USDCUSDT"], listing["USDCUSDT"], perp["USDCUSDT"] = _daily(1e12), "2020-01-01", "2020-01-01"
    m = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE)
    excluded = {"NEWUSDT", "GAPUSDT", "NOPERPUSDT", "LATEPERPUSDT", "USDCUSDT"}
    assert not excluded & set(m.members + m.watch)


def test_buffer_keeps_a_member_at_rank_22_and_drops_it_at_26():
    vols, listing, perp = _universe(30)
    first = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE)
    held = first.members[-1]  # rank 20
    for target, kept in ((22, True), (26, False)):
        moved = dict(vols)
        moved[held] = _daily(1e9 / target - 1)  # between ranks target-1 and target
        nxt = index_month("2026-07", moved, listing, perp, previous=first, rule=RULE)
        assert (held in nxt.members) is kept, (target, nxt.ranks.get(held))
        assert len(nxt.members) == 20


def test_newcomer_at_rank_16_waits_and_at_15_enters():
    vols, listing, perp = _universe(30)
    first = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE)
    outsider = "C25USDT"
    for target, enters in ((16, False), (15, True)):
        moved = dict(vols)
        moved[outsider] = _daily(1e9 / target + 1)  # just above the coin now at rank `target`
        nxt = index_month("2026-07", moved, listing, perp, previous=first, rule=RULE)
        assert nxt.ranks[outsider] == target
        assert (outsider in nxt.members) is enters
        assert len(nxt.members) == 20


def test_underfilled_month_is_flagged_not_padded():
    vols, listing, perp = _universe(12)
    vols["USDCUSDT"], listing["USDCUSDT"], perp["USDCUSDT"] = _daily(1e12), "2020-01-01", "2020-01-01"
    m = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE)
    assert len(m.members) == 12 and "UNDERFILLED" in m.flags
    assert "USDCUSDT" not in m.members


def test_history_is_sequential_and_fingerprinted():
    vols, listing, perp = _universe(25)
    history = build_index_history(["2026-06", "2026-07"], vols, listing, perp, rule=RULE)
    assert [m.month for m in history] == ["2026-06", "2026-07"]
    assert index_fingerprint(history, RULE) == index_fingerprint(
        build_index_history(["2026-06", "2026-07"], vols, listing, perp, rule=RULE), RULE)
    assert len(index_fingerprint(history, RULE)) == 64


def test_pegged_assets_are_excluded_by_list_and_by_price_stability():
    vols, listing, perp = _universe(25)
    closes = {s: {d: 100.0 * (1 + 0.02 * ((i % 7) - 3)) for i, d in enumerate(v)} for s, v in vols.items()}
    for sym in ("XAUTUSDT", "CRCLBUSDT", "NEWSTABLEUSDT"):
        vols[sym], listing[sym], perp[sym] = _daily(1e12), "2024-01-01", "2024-01-01"
        closes[sym] = {d: 100.0 * (1 + 0.02 * ((i % 7) - 3)) for i, d in enumerate(vols[sym])}
    closes["NEWSTABLEUSDT"] = {d: 1.0 + 0.0001 * (i % 3) for i, d in enumerate(vols["NEWSTABLEUSDT"])}
    m = index_month(MONTH, vols, listing, perp, previous=None, rule=RULE, daily_close=closes)
    assert not {"XAUTUSDT", "CRCLBUSDT", "NEWSTABLEUSDT"} & set(m.members + m.watch)
    assert {"XAUT", "CRCLB", "U"} <= set(RULE.excluded_bases)
