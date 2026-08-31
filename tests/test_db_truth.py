"""C4 — DB truth map + test/production isolation contract."""
from __future__ import annotations

from pathlib import Path

from sigforge.persistence.db_truth import PRODUCTION_PREFIXES, classify_db


def test_classify_production_db() -> None:
    entry = classify_db(Path("data/sigforge.db"))
    assert entry["environment"] == "production"
    assert entry["owner"] == "production"


def test_classify_test_db() -> None:
    entry = classify_db(Path("data/_test_governance_exec_gap.db"))
    assert entry["environment"] == "test"


def test_production_truth_map_does_not_include_test_dbs(tmp_path: Path) -> None:
    from sigforge.persistence.db_truth import db_truth_map

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "sigforge.db").write_bytes(b"x")
    (tmp_path / "data" / "_test_governance_x.db").write_bytes(b"x")
    entries = db_truth_map(tmp_path / "data")
    prod = {e["path"] for e in entries if e["environment"] == "production"}
    assert any("sigforge.db" in p for p in prod)
    assert not any("_test_governance" in p for p in prod)


def test_production_prefixes_exist() -> None:
    assert "sigforge.db" in PRODUCTION_PREFIXES
    assert "submission_ledger.db" in PRODUCTION_PREFIXES
