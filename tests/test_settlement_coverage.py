import json
import sqlite3
from contextlib import closing

import pytest

from sigforge.application.settlement_coverage import END_MS, START_MS, settlement_coverage


def fixture(root):
    minute = root / "research/studies/minute_klines.db"
    rates = root / "research/universe100/derivatives.db"
    marks = root / "derivatives_history.db"
    minute.parent.mkdir(parents=True)
    rates.parent.mkdir(parents=True)
    with closing(sqlite3.connect(minute)) as db, db:
        db.execute("CREATE TABLE files(symbol,period)")
        db.execute("INSERT INTO files VALUES ('A','2026-04')")
    with closing(sqlite3.connect(rates)) as db, db:
        db.execute("CREATE TABLE funding_rates(symbol,funding_time)")
        db.executemany("INSERT INTO funding_rates VALUES ('A',?)", [(START_MS+i,) for i in range(5)])
        db.execute("INSERT INTO funding_rates VALUES ('A',?)", (END_MS,))
    with closing(sqlite3.connect(marks)) as db, db:
        db.execute("CREATE TABLE funding_rates(symbol,funding_time,payload)")
        for i, m in enumerate([100, None, 0, -1, '1.5', 4]):
            db.execute("INSERT INTO funding_rates VALUES ('A',?,?)", (START_MS+i, json.dumps({
                "fundingTime": START_MS+i, "symbol": "A", "markPrice": m})))
        db.execute("INSERT INTO funding_rates VALUES ('A',?,'invalid')", (END_MS,))
    return rates


def test_metadata_only_no_rate_or_price_series_required(tmp_path):
    fixture(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    r = settlement_coverage(tmp_path)
    assert r["duration_days"] == 370
    assert r["totals"] == {"rate_timestamps": 5, "matching_marks": 2, "missing_marks": 3, "extra_marks": 1}
    assert r["symbols"]["A"]["precision"] == "NOT_PROVIDED"
    assert r["execution"] == "BLOCKED" and not r["returns_computed"]
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_unsettled_missing_and_duplicate_sources_block(tmp_path):
    with pytest.raises(ValueError, match="MISSING_SOURCE"):
        settlement_coverage(tmp_path)
    rates = fixture(tmp_path)
    with closing(sqlite3.connect(rates)) as db, db:
        db.execute("INSERT INTO funding_rates VALUES ('A',?)", (START_MS,))
    with pytest.raises(ValueError, match="DUPLICATE"):
        settlement_coverage(tmp_path)
    rates.with_suffix(".db-wal").touch()
    with pytest.raises(ValueError, match="UNSETTLED_JOURNAL"):
        settlement_coverage(tmp_path)


@pytest.mark.parametrize("value", [True, "1garbage", "1e9999", "null", "true", [1], {"price": 1}])
def test_sqlite_coercion_does_not_certify_corrupt_mark(tmp_path, value):
    fixture(tmp_path)
    path = tmp_path / "derivatives_history.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE funding_rates SET payload=? WHERE funding_time=?", (
            json.dumps({"symbol": "A", "fundingTime": START_MS, "markPrice": value}), START_MS))
    assert settlement_coverage(tmp_path)["totals"]["matching_marks"] == 1
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO funding_rates VALUES ('A',?,'invalid')", (START_MS,))
    with pytest.raises(ValueError, match="DUPLICATE_SETTLEMENT_MARK"):
        settlement_coverage(tmp_path)
