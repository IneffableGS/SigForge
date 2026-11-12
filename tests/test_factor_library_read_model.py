"""Factor library and exploration ledger read models: joins by declared ids, nothing invented."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from sigforge.application import factor_catalog as fc
from sigforge.layer7_evolution.research import factor_diagnostics as fd

NOW = datetime(2026, 11, 11, tzinfo=timezone.utc)


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


def _card(**over):
    card = {"status": "OK", "n_periods": 304, "first_ts": "2021-01-04T00:00:00+00:00",
            "last_ts": "2026-10-26T00:00:00+00:00", "direction_rank_ic_mean": 0.09, "rank_ic_mean": -0.09,
            "net_turnover_scaled_bps": 18.3, "scaled_net_boot_lo_bps": -64.0, "scaled_net_boot_hi_bps": 95.0,
            "deflated_sharpe_probability": 0.02, "mean_turnover": 0.2, "number_of_trials": 69, "quarter": "2026Q4"}
    return {**card, **over}


def _report(data, batch_id, generated_at, results):
    _write(data / "research" / f"factor_screen_{batch_id.lower()}.json",
           {"batch_id": batch_id, "generated_at": generated_at, "spec_sha256": "ab" * 32, "results": results})


def test_an_empty_data_dir_lists_the_library_without_inventing_results(tmp_path):
    body = fc.factor_catalog(tmp_path)
    assert len(body["entries"]) == 16 and body["library"]["detail"] is None
    assert {e["status"] for e in body["entries"]} == {"IN_LIBRARY"}
    assert all(e["latest_screen"] is None and e["passed"] is None and e["screens"] == 0 for e in body["entries"])
    assert all(e["definition"]["factor_id"] == e["factor"] for e in body["entries"])
    assert [d["factor_id"] for d in body["unlisted_factors"]] == ["ret_1d"]
    assert body["correlation"] is None and body["panels"] is None and body["trials_total"] == 0
    assert body["stat_kind"] == "EXPLORATORY"
    lowvol = next(e for e in body["entries"] if e["id"] == "LOWVOL-28D-1W")
    assert lowvol["reference"] == {"literature": "frazzini-pedersen-2014"} and "2014" in lowvol["reference_title"]


def test_an_entry_of_a_panel_module_has_no_expression_and_is_not_retired(tmp_path):
    body = fc.factor_catalog(tmp_path)
    assert body["retired"] == 0
    module_entries, proposed = body["entries"][:10], body["entries"][10:]
    assert all(e["expression"] is None and e["retired"] is None and e["in_panel"] is None for e in module_entries)
    # the six entries approved from proposals on 2026-11-12 are expressions (four of operator set v1, two of v2)
    assert [e["id"] for e in proposed] == ["MOM-14D-1W", "HIGH-365D-1W", "MAX-28D-1W", "ABNVOL-70D-1W",
                                           "IVOL-28D-1W", "SKEW-28D-1W"]
    assert all(e["expression"] and e["retired"] is None and e["in_panel"] is None for e in proposed)
    _write(tmp_path / fc.PANELS_STATUS_RELPATH, {"finished_utc": "2026-11-11T01:12:00+00:00", "panels": {
        "1w": {"factors": {"ret_28d": {"rows": 5}}}, "1d": {"factors": {}}}})
    in_panel = {e["id"]: e["in_panel"] for e in fc.factor_catalog(tmp_path)["entries"]}
    assert in_panel["MOM-28D-1W"] is True and in_panel["LOWVOL-28D-1W"] is False


def test_an_expression_entry_shows_its_expression_and_a_retired_entry_who_retired_it(tmp_path):
    import shutil

    from sigforge.layer2_factor.expression import parse
    from sigforge.layer7_evolution.research import weekly_discovery as wd

    root = tmp_path / "repo"
    (root / wd.LIBRARY_PATH.parent).mkdir(parents=True)
    (root / wd.LITERATURE_PATH.parent).mkdir(parents=True)
    shutil.copy(fc.REPO_ROOT / wd.LITERATURE_PATH, root / wd.LITERATURE_PATH)
    parsed = parse("ts_sum(funding, 7) * log(oi_value)")
    entries = [{"id": "MOM-28D-1W", "factor": "ret_28d", "family": "price", "panel": "1w", "direction": "long",
                "rationale": "momentum", "reference": {"literature": "liu-tsyvinski-wu-2022"}},
               {"id": "X-FUND-OI-1W", "factor": "x_fund_oi", "family": "derivative_metrics", "panel": "1w",
                "direction": "short", "expression": parsed.canonical, "expression_set": "v1",
                "expression_sha256": parsed.sha256, "families": ["funding", "derivative_metrics"],
                "lookback_days": parsed.lookback_days, "rationale": "crowded and paying",
                "reference": {"literature": "schmeling-schrimpf-todorov-crypto-carry"},
                "proposal": {"id": "FP-20261116-01", "approved_by": "IneffableGS", "approved_at": "2026-11-16T10:00:00+00:00"}}]
    retired = [{"id": "MOM-28D-1W", "at": "2026-11-17T00:00:00+00:00", "by": "IneffableGS", "reason": "never close"}]
    _write(root / wd.LIBRARY_PATH, {"entries": entries, "retired": retired})
    data = tmp_path / "data"
    _write(data / fc.PANELS_STATUS_RELPATH, {"panels": {"1w": {"factors": {"ret_28d": {}}}}})

    body = fc.factor_catalog(data, root=root)
    plain, expr = body["entries"]
    assert body["retired"] == 1 and body["unlisted_factors"]  # the panel factors no entry names
    assert plain["retired"] == {"at": "2026-11-17T00:00:00+00:00", "by": "IneffableGS", "reason": "never close"}
    assert plain["expression"] is None and expr["retired"] is None
    assert expr["definition"] == {
        "factor_id": "x_fund_oi", "family": "derivative_metrics", "formula": "ts_sum(funding, 7) * log(oi_value)",
        "inputs": ["funding", "oi_value"], "lookback_days": 7, "min_data": fc.EXPRESSION_MIN_DATA,
        "module": "src/sigforge/layer2_factor/expression_sets/v1.py"}
    assert expr["expression"] == {
        "text": parsed.canonical, "expression_set": "v1", "sha256": parsed.sha256,
        "families": ["funding", "derivative_metrics"],
        "family_start": {"funding": "2025-10-27", "derivative_metrics": "2025-10-27"},
        "proposal": {"id": "FP-20261116-01", "approved_by": "IneffableGS", "approved_at": "2026-11-16T10:00:00+00:00"}}
    assert expr["in_panel"] is False and expr["status"] == "IN_LIBRARY"  # approved; the panel build has not run yet

    detail = fc.factor_detail(data, "X-FUND-OI-1W", root=root)
    assert detail["expression"]["text"] == parsed.canonical and detail["data_window"]["start"] == "2025-11-04"
    assert detail["forward_return"] and detail["diagnostics"]["status"] == "NOT_AVAILABLE"
    assert fc.factor_detail(data, "MOM-28D-1W", root=root)["retired"]["by"] == "IneffableGS"


def test_screens_and_candidates_join_by_the_declared_entry_only(tmp_path):
    _report(tmp_path, "DISCOVERY-B2-1103", "2026-11-03T09:00:00+00:00",
            [{"factor": "vol_28d", "direction": "short", **_card(net_turnover_scaled_bps=99.0)}])  # no library_entry
    _report(tmp_path, "DISCOVERY-WEEKLY-20261101", "2026-11-01T02:00:00+00:00",
            [{"library_entry": "LOWVOL-28D-1W", "factor": "vol_28d", **_card(net_turnover_scaled_bps=10.0)}])
    _report(tmp_path, "DISCOVERY-WEEKLY-20261108", "2026-11-08T02:00:00+00:00",
            [{"library_entry": "LOWVOL-28D-1W", "factor": "vol_28d", **_card()},
             {"library_entry": "MOM-28D-1W", "factor": "ret_28d",
              **_card(scaled_net_boot_lo_bps=3.0, deflated_sharpe_probability=0.97)}])
    _write(tmp_path / "research" / "discovery" / "candidates.json",
           {"candidates": {"MOM-28D-1W": {"status": "PENDING_PREREGISTRATION"}}})
    by_id = {e["id"]: e for e in fc.factor_catalog(tmp_path)["entries"]}
    lowvol, mom = by_id["LOWVOL-28D-1W"], by_id["MOM-28D-1W"]
    assert (lowvol["status"], lowvol["screens"], lowvol["passed"]) == ("SCREENED", 2, False)
    assert lowvol["latest_screen"]["batch_id"] == "DISCOVERY-WEEKLY-20261108"
    assert lowvol["latest_screen"]["net_turnover_scaled_bps"] == 18.3
    assert (mom["status"], mom["passed"]) == ("PENDING_PREREGISTRATION", True)
    assert by_id["REV-7D-1W"]["status"] == "IN_LIBRARY"


def test_detail_links_units_window_and_diagnostics(tmp_path):
    _report(tmp_path, "DISCOVERY-WEEKLY-20261108", "2026-11-08T02:00:00+00:00",
            [{"library_entry": "LOWVOL-28D-1W", "factor": "vol_28d", **_card()}])
    detail = fc.factor_detail(tmp_path, "LOWVOL-28D-1W", uses={"vol_28d": {"models": ["S5-ML-GBM-1W"], "strategies": []}})
    assert detail["data_window"] == {"start": "2021-01-04", "reason": "PRICE_FULLY_USED"}
    assert {"unit_id": "H-LOWVOL-1W", "via": "declared_factor"} in detail["links"]["units"]
    assert detail["links"]["models"] == ["S5-ML-GBM-1W"] and detail["links"]["strategies"] == []
    assert len(detail["screens"]) == 1 and "1w" not in detail["forward_return"][:2]
    assert detail["diagnostics"]["status"] == fd.STATUS_NOT_AVAILABLE

    _write(fd.batch_dir(tmp_path, "DISCOVERY-WEEKLY-20261108") / "LOWVOL-28D-1W.json",
           {"status": fd.STATUS_RECONCILED, "series": [{"ts": "2021-01-04T00:00:00+00:00", "net_bps": 1.0}]})
    assert fc.factor_detail(tmp_path, "LOWVOL-28D-1W")["diagnostics"]["status"] == fd.STATUS_RECONCILED

    funding = fc.factor_detail(tmp_path, "FUNDING-7D-1W")
    assert funding["data_window"]["reason"] == "EARLIER_HISTORY_RESERVED" and funding["links"]["units"] == []
    assert funding["diagnostics"] == {"status": "NOT_AVAILABLE", "reason": "the entry has not been screened"}
    assert fc.factor_detail(tmp_path, "NOPE") is None


def test_a_preregistered_candidate_links_its_forward_unit(tmp_path):
    _write(tmp_path / "research" / "discovery" / "candidates.json",
           {"candidates": {"MOM-28D-1W": {"status": "PREREGISTERED", "unit_id": "H-U100-MOM-28D-1W"}}})
    detail = fc.factor_detail(tmp_path, "MOM-28D-1W")
    assert detail["status"] == "PREREGISTERED"
    assert detail["links"]["units"] == [{"unit_id": "H-U100-MOM-28D-1W", "via": "discovered_unit"}]


def test_the_correlation_comes_from_the_newest_batch_that_wrote_one(tmp_path):
    _report(tmp_path, "DISCOVERY-WEEKLY-20261108", "2026-11-08T02:00:00+00:00",
            [{"library_entry": "LOWVOL-28D-1W", **_card()}])
    _write(fd.batch_dir(tmp_path, "DISCOVERY-WEEKLY-20261108") / fd.CORRELATION_FILE,
           {"ids": ["LOWVOL-28D-1W", "MOM-28D-1W"], "matrix": [[1.0, 0.14], [0.14, 1.0]]})
    assert fc.factor_catalog(tmp_path)["correlation"] == {
        "ids": ["LOWVOL-28D-1W", "MOM-28D-1W"], "matrix": [[1.0, 0.14], [0.14, 1.0]],
        "batch_id": "DISCOVERY-WEEKLY-20261108"}


def test_a_broken_library_is_reported_not_raised(tmp_path):
    (tmp_path / "config" / "research" / "discovery").mkdir(parents=True)
    (tmp_path / "config" / "research" / "discovery" / "factor_library.json").write_text("{not json", encoding="utf-8")
    body = fc.factor_catalog(tmp_path / "data", root=tmp_path)
    assert body["entries"] == [] and body["unlisted_factors"] == [] and body["library"]["detail"]
    assert fc.factor_detail(tmp_path / "data", "MOM-28D-1W", root=tmp_path) is None


def _ledger(data, rows):
    path = data / fc.LEDGER_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_ledger_view_counts_batches_in_order(tmp_path):
    _ledger(tmp_path, [
        {"unit_id": "DISCOVERY-A", "utc_day": "2026-11-03", "tests_conducted": 1, "parameters": {"spec_sha256": "s1"}},
        {"unit_id": "DISCOVERY-A", "utc_day": "2026-11-03", "tests_conducted": 1, "parameters": {"spec_sha256": "s1"}},
        {"unit_id": "S9-X", "utc_day": "2026-11-05", "tests_conducted": 1, "parameters": {}},
        {"unit_id": "H-UNIT-1W", "utc_day": "2026-11-06", "tests_conducted": 2, "parameters": {"spec_sha256": "s3"}},
    ])
    view = fc.exploration_ledger_view(tmp_path, now=NOW)
    assert view["total"] == 5 and fc.trials_total(tmp_path) == 5
    assert [(b["unit_id"], b["trials"], b["cumulative"], b["kind"]) for b in view["batches"]] == [
        ("DISCOVERY-A", 2, 2, "discovery"), ("S9-X", 1, 3, "strategy"), ("H-UNIT-1W", 2, 5, "unit")]
    assert [b["spec_sha256"] for b in view["batches"]] == ["s1", None, "s3"]
    assert (view["quarter"], view["next_full_screen"]) == ("2026Q4", "2027Q1")
    assert view["noise_benchmark"]["sample_periods"] is None
    assert all(b["noise_benchmark_sharpe"] is None for b in view["batches"]) and view["weekly"] is None


def test_noise_benchmark_uses_the_weekly_sample_and_grows_with_trials(tmp_path):
    _ledger(tmp_path, [{"unit_id": "DISCOVERY-A", "utc_day": "2026-11-03", "tests_conducted": 1}] * 2
            + [{"unit_id": "DISCOVERY-WEEKLY-20261108", "utc_day": "2026-11-08", "tests_conducted": 1}] * 67)
    _report(tmp_path, "DISCOVERY-WEEKLY-20261108", "2026-11-08T02:00:00+00:00",
            [{"library_entry": "LOWVOL-28D-1W", **_card()}, {"library_entry": "FUNDING-7D-1W", **_card(n_periods=51)}])
    view = fc.exploration_ledger_view(tmp_path, now=NOW)
    first, last = view["batches"]
    assert view["noise_benchmark"]["sample_periods"] == 304 and view["total"] == 69
    assert 0 < first["noise_benchmark_sharpe"] < last["noise_benchmark_sharpe"]
    assert last["noise_benchmark_sharpe"] == pytest.approx(0.99, abs=0.01)
    assert fc.noise_benchmark_sharpe(1, 304) == 0.0 and fc.noise_benchmark_sharpe(10, None) is None
