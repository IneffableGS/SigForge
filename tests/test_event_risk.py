"""Event-risk guard (owner 2026-11-06: crypto is news driven; CHG-2026-11-031): a delisting, a futures delisting
or a monitoring tag on a held or tradable contract closes it at once (reduce only) and keeps it out of the book;
nothing else is touched."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sigforge.application import event_risk as er
from sigforge.layer1_data.sources.binance_announcements import AnnouncementStore

NOW = datetime(2026, 11, 9, 1, 0, tzinfo=timezone.utc)


def _ms(dt):
    return int(dt.timestamp() * 1000)


def test_contracts_are_hit_by_exact_code_or_by_the_base_ticker():
    cands = ["PUMPUSDT", "1000PEPEUSDT", "MITOUSDT", "SUSDT", "CVCUSDT"]
    multi = {"title": "Binance Futures Will Delist Multiple USDⓈ-M Perpetual Contracts (2026-10-05)",
             "body_symbols": ["PUMPBTCUSDT", "PROMPTUSDT"]}
    assert er.affected(multi, cands) == []  # PUMPBTCUSDT is another contract than PUMPUSDT
    perp = {"title": "Binance Futures Will Delist PTBUSDT and MITOUSDT USDⓈ-M Perpetual Contracts (2026-10-23)",
            "body_symbols": None}
    assert er.affected(perp, cands) == ["MITOUSDT"]
    assert er.affected({"title": "Binance Will Delist PEPE, QUICK on 2026-12-01", "body_symbols": None},
                       cands) == ["1000PEPEUSDT"]
    tag = {"title": "Binance Will Extend the Monitoring Tag to Include BICO & CVC on 2026-10-09", "body_symbols": None}
    assert er.affected(tag, cands) == ["CVCUSDT"]
    one_letter = {"title": "Binance Will Delist S, QUICK on 2026-12-01", "body_symbols": None}
    assert er.affected(one_letter, cands) == []  # a one-letter base is matched only by its exact contract
    removal = {"title": "Notice of Removal of Spot Trading Pairs - 2026-10-30", "body_symbols": ["CVCUSDT"]}
    assert er.affected(removal, cands) == []  # not an exit event


def test_the_guard_reads_the_recent_exit_events_of_the_store(tmp_path):
    db = tmp_path / "announcements" / "binance.db"
    store = AnnouncementStore(db)
    store.add([{"id": 1, "code": "a", "catalog_id": 161, "catalog_name": "Delisting",
                "release_ms": _ms(NOW - timedelta(days=3)),
                "title": "Binance Futures Will Delist Multiple USDⓈ-M Perpetual Contracts (2026-11-06)"},
               {"id": 2, "code": "b", "catalog_id": 161, "catalog_name": "Delisting",
                "release_ms": _ms(NOW - timedelta(days=45)), "title": "Binance Will Delist SOL on 2026-09-30"}], bases=[])
    store.set_body_symbols(1, ["UNIUSDT", "FOOUSDT"])
    hits = er.guard(db, ["UNIUSDT", "SOLUSDT"], now=NOW)
    assert list(hits) == ["UNIUSDT"]  # the 45-day-old event is outside the 30-day window
    assert hits["UNIUSDT"]["kind"] == "PERP_DELIST" and hits["UNIUSDT"]["article_id"] == 1
    assert er.guard(tmp_path / "missing.db", ["UNIUSDT"], now=NOW) == {}  # no store: nothing to act on


def test_exclusions_persist_and_merge(tmp_path):
    er.record_exclusions(tmp_path, {"UNIUSDT": {"kind": "PERP_DELIST", "title": "t", "article_id": 1}}, now=NOW)
    er.record_exclusions(tmp_path, {"CVCUSDT": {"kind": "MONITORING_TAG", "title": "u", "article_id": 2}}, now=NOW)
    ex = er.load_exclusions(tmp_path)
    assert sorted(ex) == ["CVCUSDT", "UNIUSDT"] and ex["UNIUSDT"]["recorded_at"] == NOW.isoformat()
    saved = json.loads((tmp_path / er.EXCLUSIONS_FILE).read_text(encoding="utf-8"))
    assert saved["CVCUSDT"]["kind"] == "MONITORING_TAG"
