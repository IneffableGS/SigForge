"""Units preregistered from the weekly discovery (HG-UNIVERSE-DISCOVERY-1105 item 4, CHG-2026-11-023): the owner's
approval freezes a forward unit whose spec and code are hash-locked; nothing before its forward start is read."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer7_evolution.research import discovered_unit as du
from sigforge.layer7_evolution.research import weekly_discovery as wd

NOW = datetime(2026, 11, 5, 10, 30, tzinfo=timezone.utc)  # a Thursday


def _candidate(status=wd.STATUS_PENDING):
    return {"candidate_id": "MOM-28D-1W", "factor": "ret_28d", "panel": "1w", "direction": "long", "status": status,
            "first_batch": "DISCOVERY-WEEKLY-20261108", "latest": {"batch_id": "DISCOVERY-WEEKLY-20261108",
                                                                    "passed": True, "n_periods": 300}}


def _entry():
    return {"id": "MOM-28D-1W", "factor": "ret_28d", "family": "price", "panel": "1w", "direction": "long",
            "rationale": "four-week cross-sectional momentum", "reference": {"literature": "liu-tsyvinski-wu-2022"}}


def _spec(**over):
    kwargs = {"approved_by": "IneffableGS", "note": "approved on the screening page", "now": NOW,
              "library_sha256": "b" * 64}
    kwargs.update(over)
    return du.preregistration_spec(_candidate(), _entry(), **kwargs)


def test_the_forward_start_is_the_first_monday_strictly_after_approval():
    assert du.forward_start_after(NOW) == datetime(2026, 11, 9, tzinfo=timezone.utc)
    assert du.forward_start_after(datetime(2026, 11, 9, tzinfo=timezone.utc)) == datetime(2026, 11, 16, tzinfo=timezone.utc)
    assert du.forward_start_after(datetime(2026, 11, 8, 23, 59, tzinfo=timezone.utc)) == datetime(2026, 11, 9,
                                                                                                    tzinfo=timezone.utc)


def test_the_spec_freezes_the_screened_construction_as_a_daily_forward_test():
    spec = _spec()
    assert spec["unit_id"] == "H-U100-MOM-28D-1W" and spec["factor"] == "ret_28d" and spec["direction"] == "long"
    assert spec["forward_start"] == "2026-11-09T00:00:00+00:00" and spec["rebalance_every"] == 7
    assert spec["looks"] == [90, 180, 270, 365] and spec["one_sided_alpha"] == 0.025
    assert spec["approved_by"] == "IneffableGS" and spec["approved_at"] == NOW.isoformat()
    assert spec["source"]["candidate_id"] == "MOM-28D-1W" and spec["source"]["library_sha256"] == "b" * 64


@pytest.mark.parametrize("over", [{"approved_by": " "}, {"approved_by": ""}])
def test_an_approval_needs_the_approvers_name(over):
    with pytest.raises(du.PreregistrationError):
        _spec(**over)


def test_only_a_pending_candidate_matching_its_library_entry_can_be_preregistered():
    with pytest.raises(du.PreregistrationError):
        du.preregistration_spec(_candidate(wd.STATUS_LAPSED), _entry(), approved_by="o", note="", now=NOW,
                                library_sha256="b" * 64)
    with pytest.raises(du.PreregistrationError):
        du.preregistration_spec(_candidate(), {**_entry(), "direction": "short"}, approved_by="o", note="", now=NOW,
                                library_sha256="b" * 64)


def test_the_preregistration_is_written_once_with_a_lock_over_the_spec_and_the_code(tmp_path):
    spec_path, lock_path = du.write_preregistration(_spec(), tmp_path)
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    assert lock["units"] == ["H-U100-MOM-28D-1W"] and lock["spec_sha256"] == du.sha256_file(spec_path)
    assert set(lock["files"]) == set(du.LOCKED_FILES) and du.lock_problems(lock_path, tmp_path) == []
    with pytest.raises(FileExistsError):
        du.write_preregistration(_spec(), tmp_path)


def test_a_changed_spec_is_reported_by_the_lock(tmp_path):
    spec_path, lock_path = du.write_preregistration(_spec(), tmp_path)
    body = json.loads(spec_path.read_text(encoding="utf-8"))
    spec_path.write_text(json.dumps({**body, "direction": "short"}), encoding="utf-8")
    assert du.lock_problems(lock_path, tmp_path) == [spec_path.name]


def _panel(tmp_path, *, days: int, start: datetime):
    import numpy as np

    from sigforge.layer2_factor.store import FactorPanelStore

    rng = np.random.default_rng(3)
    db = tmp_path / du.PANEL_RELPATH
    db.parent.mkdir(parents=True, exist_ok=True)
    factor_rows, forward_rows = [], []
    for k in range(days):
        ts = (start + timedelta(days=k)).isoformat()
        for i in range(10):
            value = float(rng.normal())
            factor_rows.append((ts, "binance", f"S{i}USDT", "ret_28d", value, "slow"))
            forward_rows.append((ts, "binance", f"S{i}USDT", "1d", 0.01 * value))
    FactorPanelStore(db).upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
    return db


def test_periods_start_at_the_forward_start_and_pay_cost_on_the_weekly_rebalance(tmp_path):
    from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS

    db = _panel(tmp_path, days=40, start=datetime(2026, 10, 26, tzinfo=timezone.utc))  # 14 days before the start
    periods = du.build_periods(_spec(), db)
    assert len(periods) == 26
    assert periods[0].timestamp == int(datetime(2026, 11, 9, tzinfo=timezone.utc).timestamp())
    charged = [p for p in periods if p.net_bps != p.gross_bps]
    assert len(charged) == 4  # re-formed on days 0, 7, 14, 21
    first = periods[0]
    assert first.gross_bps - first.net_bps == pytest.approx(2 * PRODUCTION_CONSERVATIVE_TCA_BPS)  # turnover 1.0: new book


def test_before_the_first_look_the_unit_reports_missing_evidence(tmp_path):
    db = _panel(tmp_path, days=40, start=datetime(2026, 10, 26, tzinfo=timezone.utc))
    result = du.evaluate(_spec(), db)
    assert result["unit_id"] == "H-U100-MOM-28D-1W" and result["verdict"] == "EVIDENCE MISSING"


def test_every_preregistered_unit_is_evaluated_with_its_lock_problems(tmp_path):
    _panel(tmp_path, days=40, start=datetime(2026, 10, 26, tzinfo=timezone.utc))
    spec_path, _ = du.write_preregistration(_spec(), tmp_path)
    results = du.evaluate_all(tmp_path)
    assert [(r["unit_id"], r["lock_problems"]) for r in results] == [("H-U100-MOM-28D-1W", [])]
    spec_path.write_text("{}", encoding="utf-8")
    assert du.evaluate_all(tmp_path)[0]["lock_problems"] == [spec_path.name]


def test_a_missing_panel_is_missing_evidence_for_that_unit_not_a_crash(tmp_path):
    du.write_preregistration(_spec(), tmp_path)  # no panel built
    [result] = du.evaluate_all(tmp_path)
    assert result["verdict"] == "EVIDENCE MISSING" and result["lock_problems"] == []
    assert "panel" in result["reason"]
