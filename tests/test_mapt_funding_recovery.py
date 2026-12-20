"""Check exact-time settlements and missing-key classification with independent cash amounts."""
from decimal import Decimal
import io
import zipfile

import pytest

from scripts.research import reconcile_mapt_funding as f

T = 1761955200001
S = "TAOUSDT"
A = {"symbol": S, "fundingTime": T, "fundingRate": "0.00012500", "markPrice": "200.00"}
B = dict(A, fundingTime=T+4*f.HOUR+7, fundingRate="-0.00001000")
C = dict(A, fundingTime=T+12*f.HOUR+3, fundingRate="0")
ARCHIVE = {r["fundingTime"]: (4, Decimal(r["fundingRate"])) for r in (A, B, C)}


def test_distinguish_missing_settlement_and_missing_mark_and_preserve_anomalous_cadence():
    items, gaps, report = f.reconcile(S, [A, B, C], {T: .000125, B["fundingTime"]: -.00001}, {T: A}, ARCHIVE)
    assert len(items) == 3 and items[1]["funding_time"] == B["fundingTime"]
    assert items[1]["mark_price"] == "200.00" and items[1]["available_at_ms"] is None
    assert [g["gap"] for g in gaps] == ["MISSING_MARK", "MISSING_RATE_AND_MARK"]
    assert report["unexplained_cadence"][0]["after_ms"] == B["fundingTime"]
    assert report["unexplained_cadence"][0]["next_ms"] == C["fundingTime"]
    assert report["signed_unit_checks"] == 6
    assert report["independent_calendar"] == "BLOCKED"
    assert f.unit_check(A, 1) == Decimal("-0.025")
    assert f.unit_check(B, -1) == Decimal("-0.002")
    assert f.unit_check(C, -1) == 0


@pytest.mark.parametrize("items, rates, marks, arc", [
    ([A], {T: .00013}, {}, {T: ARCHIVE[T]}),
    ([A], {T: .000125}, {T: dict(A, markPrice="199")}, {T: ARCHIVE[T]}),
    ([A], {T: .000125}, {T: dict(A, fundingRate="0.00013")}, {T: ARCHIVE[T]}),
    ([A], {T: .000125}, {T: dict(A, symbol="BTCUSDT")}, {T: ARCHIVE[T]}),
    ([A], {}, {}, {T: (4, Decimal("0.00013"))}),
    ([A], {T-1: .000125}, {}, {T: ARCHIVE[T]}),
    ([A], {}, {}, {}), ([A], {}, {}, {T: ARCHIVE[T], T-1: ARCHIVE[T]}),
    ([A, A], {}, {}, {T: ARCHIVE[T]}),
    ([A], {}, {T: dict(A, fundingTime=T-1)}, {T: ARCHIVE[T]}),
])
def test_conflicts_or_dropped_events_are_never_auto_repaired(items, rates, marks, arc):
    with pytest.raises(ValueError):
        f.reconcile(S, items, rates, marks, arc)


def test_missing_leading_archive_is_explicit_even_when_rest_is_observed():
    early = dict(A, fundingTime=1761523200000)
    rows, gaps, rec = f.reconcile(S, [early], {}, {}, {})
    assert len(gaps) == 1 and rows[0]["archive_hours"] is None
    assert rec["without_archive"] == 1 and rec["independent_calendar"] == "BLOCKED"


def archive(raw):
    x = io.BytesIO()
    with zipfile.ZipFile(x, "w") as z:
        z.writestr("TAOUSDT-fundingRate-2025-11.csv", "calc_time,funding_interval_hours,last_funding_rate\n" + raw)
    return x.getvalue()


def test_interval_must_be_the_original_and_duplicates_are_not_deduped():
    s = "1761955200001,4,0.00012500\n"
    assert f.read_intervals(archive(s), S, "2025-11") == {T: (4, Decimal("0.00012500"))}
    for invalid in (s+s, s.replace(",4,", ",0,"), s.replace(",4,", ",,"),
                    s.replace("0.00012500", "NaN"), s.replace(str(T), str(T-2))):
        with pytest.raises(ValueError):
            f.read_intervals(archive(invalid), S, "2025-11")


def test_manifest_binding_rejects_foreign_versions_before_touching_destination(tmp_path):
    from scripts.research import recover_mapt_sources as r
    with pytest.raises(ValueError, match="fingerprint"):
        f.build_funding(tmp_path, tmp_path, tmp_path, tmp_path / "new",
                        {"scope": r.REVIEW_SHA}, {"scope": r.REVIEW_SHA})
    assert not (tmp_path / "new").exists()


def test_archive_timestamp_and_receipt_count_have_to_match(tmp_path):
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.execute("create table files(kind text, symbol text, period text, sha256 text, rows integer)")
    body = archive("1761955200001,4,0.00012500\n")
    from scripts.research import recover_mapt_sources as r
    conn.execute("insert into files values (?,?,?,?,?)", ("fundingRate", S, "2025-11", r.sha(body), 2))
    with pytest.raises(ValueError, match="receipt"):
        f.checked_interval_file(conn, body, S, "2025-11", r.sha(body))
    conn.execute("update files set rows = 1")
    assert f.checked_interval_file(conn, body, S, "2025-11", r.sha(body)) == {T: ARCHIVE[T]}
    conn.close()
