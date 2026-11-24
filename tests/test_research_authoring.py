"""Run-once objects (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071): propose -> checks without returns -> the owner
approves -> one run in a child process -> exploration ledger -> a result bound to the spec's hash.

Synthetic data only (``tests/research_fixtures``): nothing computed here is a research result."""
from __future__ import annotations

import importlib.util
import json
import time

import pytest

from sigforge.application import research_authoring as ra
from sigforge.application import research_hypotheses as rh
from sigforge.application import research_runs as runs
from sigforge.application.research_records import STRATEGY_SPECS, RecordError
from tests.conftest import REPO_ROOT
from tests.research_fixtures import NOW, build_research_store
from tests.test_research_hypotheses import payload as hypothesis_payload

KIND = "strategy_spec"
LEDGER = "research/discovery/exploration_ledger.jsonl"


def _script():
    spec = importlib.util.spec_from_file_location("research_run", REPO_ROOT / "scripts/research/research_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_now(data_dir, kind, record_id, *, root=None):
    """The child's work in this process (what ``research_runs.start`` spawns)."""
    _script().main([kind, "--record-id", record_id, "--data-dir", str(data_dir)])
    return runs.status(data_dir, record_id)


def payload(**over):
    return {"name": "four-week momentum book", "universe": "u100",
            "signal": {"source": "panel_factor", "factor": "ret_28d"},
            "rule": {"kind": "quantile_long_short", "direction": "long", "quantile": 0.3},
            "start": "2021-11-01", "end": "2023-06-26", "submitted_by": "research session", **over}


def _ledger(data_dir) -> list[dict]:
    path = data_dir / LEDGER
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("research_authoring") / "data"
    build_research_store(data_dir)
    return data_dir


@pytest.fixture
def data_dir(store, tmp_path):
    """The shared synthetic stores with this test's own records, runs and ledger."""
    for rel in ("research/strategy_specs.json", "research/intraday_specs.json", "research/model_experiments.json",
                "research/mining_runs.json", "research/hypotheses.json", LEDGER):
        (store / rel).unlink(missing_ok=True)
    import shutil

    shutil.rmtree(store / "research" / "runs", ignore_errors=True)
    return store


def test_a_proposal_is_checked_stored_and_runs_nothing(data_dir):
    record = ra.submit(KIND, data_dir, payload(), now=NOW)
    assert record["record_id"] == "SP-20230712-01" and record["status"] == "PROPOSED" and record["kind"] == KIND
    spec = record["spec"]
    assert spec["cost_bps_per_side"] == 8.5 and spec["engine"] == "weekly_backtest/1" and spec["data_family"] == "price"
    assert spec["statistics"] == {"block_weeks": 4, "n_boot": 2000, "seed": 0}
    assert record["spec_sha256"] == ra.spec_sha256(spec) and len(record["spec_sha256"]) == 64
    checks = record["checks"]
    assert checks["coverage"]["weeks_with_signal"] == checks["coverage"]["weeks_in_window"] == 87
    assert checks["budget"] == {"quarter": "2023Q3", "used": 0, "limit": 12, "hard": False, "exceeded": False}
    assert checks["cost"]["trials_after"] == checks["cost"]["trials_now"] + 1
    assert not (data_dir / "research" / "runs").exists() and _ledger(data_dir) == []
    assert ra.view(KIND, data_dir, now=NOW)["pending"] == 1


@pytest.mark.parametrize("over, code", [
    ({"name": " "}, "NAME"), ({"submitted_by": ""}, "SUBMITTED_BY"), ({"universe": "all"}, "UNIVERSE"),
    ({"universe": "index20"}, "UNIVERSE"),  # a cross-sectional rule needs the panel, which covers u100 only
    ({"rule": {"kind": "long_only_top_k"}}, "RULE"),
    ({"rule": {"kind": "quantile_long_short", "direction": "long", "quantile": 0.33}}, "RULE"),
    ({"signal": {"source": "panel_factor", "factor": "not_in_panel"}}, "SIGNAL"),
    ({"signal": {"source": "expression", "text": "close"}}, "SIGNAL"), ({"signal": None}, "SIGNAL"),
    ({"signal": {"source": "model_experiment", "record_id": "MX-20230101-01"}}, "SIGNAL"),
    ({"rule": {"kind": "trend_sign", "lookbacks_days": [28, 84]}}, "SIGNAL"),  # trend takes no signal
    ({"start": "2020-12-28"}, "WINDOW"), ({"end": "2023-07-10"}, "WINDOW"), ({"start": "2023-03-06"}, "WINDOW"),
    ({"start": "yesterday"}, "WINDOW"),
])
def test_what_the_engine_does_not_offer_is_refused_before_anything_is_stored(data_dir, over, code):
    with pytest.raises(RecordError) as refused:
        ra.submit(KIND, data_dir, payload(**over), now=NOW)
    assert refused.value.status == 422 and refused.value.code == code
    assert not (data_dir / STRATEGY_SPECS.relpath).exists()


def test_the_cost_and_the_statistics_cannot_be_set_by_a_proposal(data_dir):
    record = ra.submit(KIND, data_dir, payload(cost_bps_per_side=0.0, statistics={"n_boot": 1}), now=NOW)
    assert record["spec"]["cost_bps_per_side"] == 8.5 and record["spec"]["statistics"]["n_boot"] == 2000


def test_the_same_spec_cannot_be_proposed_twice_and_a_changed_one_is_a_new_record(data_dir):
    first = ra.submit(KIND, data_dir, payload(), now=NOW)
    with pytest.raises(RecordError) as refused:
        ra.submit(KIND, data_dir, payload(name="another name, the same spec"), now=NOW)
    assert refused.value.status == 409 and refused.value.code == "DUPLICATE_SPEC"
    changed = ra.submit(KIND, data_dir, payload(rule={"kind": "quantile_long_short", "direction": "long",
                                                      "quantile": 0.2}), now=NOW)
    assert changed["record_id"] == "SP-20230712-02" and changed["spec_sha256"] != first["spec_sha256"]
    ra.withdraw(KIND, data_dir, first["record_id"], by="research session")
    again = ra.submit(KIND, data_dir, payload(), now=NOW)  # a withdrawn proposal never ran
    assert again["record_id"] == "SP-20230712-03"


def test_approval_needs_the_id_typed_again_and_a_name_then_runs_once(data_dir):
    record = ra.submit(KIND, data_dir, payload(), now=NOW)
    rid = record["record_id"]
    for confirm, name, code in ((rid.lower(), "IneffableGS", "CONFIRM"), (rid, " ", "DECIDED_BY")):
        with pytest.raises(RecordError) as refused:
            ra.approve(KIND, data_dir, rid, confirm=confirm, approved_by=name, now=NOW, start=run_now)
        assert refused.value.code == code
    assert _ledger(data_dir) == [] and runs.status(data_dir, rid) is None

    done = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["status"] == "APPROVED" and done["run"]["state"] == "DONE" and done["run"]["has_result"]
    rows = _ledger(data_dir)
    assert len(rows) == 1 and rows[0]["unit_id"] == rid and rows[0]["outcome"] == "RECORDED"
    assert rows[0]["parameters"]["spec_sha256"] == record["spec_sha256"] and rows[0]["tests_conducted"] == 1
    assert rows[0]["exploratory_stat"]["stat_kind"] == "EXPLORATORY" and rows[0]["exploratory_stat"]["weeks"] == 87

    shown = ra.detail(KIND, data_dir, rid)
    assert shown["state"] == "DONE" and shown["decided_by"] == "IneffableGS"
    result = shown["result"]
    assert result["spec_sha256"] == record["spec_sha256"] and result["stat_kind"] == "EXPLORATORY"
    assert len(result["weeks"]) == result["summary"]["weeks"] == 87 and result["ledger"]["entries"] == 1
    assert list(result["per_year"]) == ["2021", "2022", "2023"]
    assert ra.view(KIND, data_dir, now=NOW)["records"][0]["summary"]["weeks"] == 87

    with pytest.raises(RecordError) as twice:
        ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert twice.value.code == "NOT_PROPOSED"
    with pytest.raises(RecordError) as rerun:
        runs.start(data_dir, KIND, rid, spawn=lambda *a: pytest.fail("a second run must not start"))
    assert rerun.value.code == "ALREADY_RUN"
    with pytest.raises(RecordError) as retried:
        ra.retry(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", start=run_now)
    assert retried.value.code == "NOT_RETRIABLE" and len(_ledger(data_dir)) == 1


def test_the_trend_rule_runs_without_a_signal_and_a_hypothesis_links_to_its_spec(data_dir):
    hypothesis = rh.record_hypothesis(data_dir, hypothesis_payload(kind="strategy", direction="both", plan=["exploration_backtest"]),
                                      now=NOW, root=REPO_ROOT)
    record = ra.submit(KIND, data_dir, payload(signal=None, rule={"kind": "trend_sign", "lookbacks_days": [28, 84]},
                                               hypothesis_id=hypothesis["hypothesis_id"]), now=NOW)
    assert record["spec"]["signal"] is None and record["checks"]["coverage"] is None
    ra.approve(KIND, data_dir, record["record_id"], confirm=record["record_id"], approved_by="o", now=NOW, start=run_now)
    assert ra.detail(KIND, data_dir, record["record_id"])["result"]["summary"]["weeks"] == 87
    assert rh.links(data_dir)[hypothesis["hypothesis_id"]] == [
        {"type": "strategy_spec", "id": record["record_id"], "status": "APPROVED"}]
    with pytest.raises(RecordError) as unknown:
        ra.submit(KIND, data_dir, payload(hypothesis_id="HY-20990101-01", start="2021-11-08"), now=NOW)
    assert unknown.value.status == 404


def test_declined_and_withdrawn_proposals_never_run(data_dir):
    a = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    b = ra.submit(KIND, data_dir, payload(start="2021-11-08"), now=NOW)["record_id"]
    assert ra.decline(KIND, data_dir, a, confirm=a, approved_by="IneffableGS", note="not now")["status"] == "DECLINED"
    assert ra.withdraw(KIND, data_dir, b, by="research session")["status"] == "WITHDRAWN"
    states = {r["record_id"]: r["state"] for r in ra.view(KIND, data_dir, now=NOW)["records"]}
    assert states == {a: "DECLINED", b: "WITHDRAWN"} and _ledger(data_dir) == []
    for rid in (a, b):
        with pytest.raises(RecordError) as refused:
            ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", start=run_now)
        assert refused.value.code == "NOT_PROPOSED"


def test_the_child_refuses_a_record_that_is_not_approved_or_whose_spec_changed(data_dir):
    rid = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    assert run_now(data_dir, KIND, rid)["state"] == "FAILED" and "not approved" in runs.status(data_dir, rid)["error"]
    assert _ledger(data_dir) == [] and runs.result(data_dir, rid) is None

    body = STRATEGY_SPECS.read(data_dir)
    body["specs"][0]["status"] = "APPROVED"
    body["specs"][0]["spec"]["cost_bps_per_side"] = 0.0  # edited behind the approval
    STRATEGY_SPECS.write(data_dir, body, NOW)
    assert run_now(data_dir, KIND, rid)["state"] == "FAILED" and "hash" in runs.status(data_dir, rid)["error"]
    assert _ledger(data_dir) == [] and runs.result(data_dir, rid) is None
    with pytest.raises(RecordError) as changed:
        ra.submit(KIND, data_dir, payload(start="2021-11-08"), now=NOW) and ra.approve(
            KIND, data_dir, rid, confirm=rid, approved_by="o", start=run_now)
    assert changed.value.code in ("NOT_PROPOSED", "SPEC_CHANGED")


def test_a_failed_run_without_a_result_can_be_started_again_by_the_owner(data_dir):
    rid = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]

    def dies(d, kind, record_id, *, root=None):
        return runs.write_status(runs.run_dir(d, record_id), state="FAILED", kind=kind, record_id=record_id,
                                 error="killed with the backend")

    ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=dies)
    assert ra.view(KIND, data_dir, now=NOW)["records"][0]["state"] == "FAILED" and _ledger(data_dir) == []
    with pytest.raises(RecordError) as refused:
        ra.retry(KIND, data_dir, rid, confirm="wrong", approved_by="IneffableGS", start=run_now)
    assert refused.value.code == "CONFIRM"
    again = ra.retry(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", start=run_now)
    assert again["run"]["state"] == "DONE" and len(_ledger(data_dir)) == 1
    assert [h["action"] for h in ra.detail(KIND, data_dir, rid)["history"]] == ["PROPOSED", "APPROVED", "RETRY"]


def test_one_run_at_a_time_and_the_approval_waits(data_dir):
    first = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    second = ra.submit(KIND, data_dir, payload(start="2021-11-08"), now=NOW)["record_id"]
    directory = runs.run_dir(data_dir, first)
    runs.write_status(directory, state="RUNNING", kind=KIND, record_id=first, started_epoch=time.time())
    (directory / "heartbeat").write_text("now", encoding="utf-8")
    assert runs.active(data_dir)["record_id"] == first
    with pytest.raises(RecordError) as busy:
        ra.approve(KIND, data_dir, second, confirm=second, approved_by="IneffableGS", start=run_now)
    assert busy.value.code == "RUN_BUSY"
    assert STRATEGY_SPECS.find(STRATEGY_SPECS.read(data_dir), second)["status"] == "PROPOSED"


def test_a_run_whose_child_is_gone_or_past_its_limit_reads_as_failed(tmp_path):
    directory = runs.run_dir(tmp_path, "SP-20230712-09")
    now = time.time()
    runs.write_status(directory, state="RUNNING", kind=KIND, record_id="SP-20230712-09", started_epoch=now)
    (directory / "heartbeat").write_text("x", encoding="utf-8")
    assert runs.status(tmp_path, "SP-20230712-09", now=now + 5)["state"] == "RUNNING"
    gone = runs.status(tmp_path, "SP-20230712-09", now=now + runs.STALE_SECONDS + 5)
    assert gone["state"] == "FAILED" and "heartbeat" in gone["error"] and gone["has_result"] is False
    assert runs.active(tmp_path) is None and runs.status(tmp_path, "SP-20230712-00") is None

    queued = runs.run_dir(tmp_path, "SP-20230712-10")
    runs.write_status(queued, state="QUEUED", kind=KIND, record_id="SP-20230712-10")
    assert runs.status(tmp_path, "SP-20230712-10", now=time.time() + runs.QUEUE_GRACE_SECONDS + 5)["state"] == "FAILED"


def test_the_budget_counts_this_quarters_approvals_and_only_warns_for_backtests(data_dir):
    rid = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="o", now=NOW, start=run_now)
    view = ra.view(KIND, data_dir, now=NOW)
    assert view["budget"]["used"] == 1 and view["budget"]["limit"] == 12 and view["budget"]["hard"] is False
    assert view["cost"]["trials_now"] == 1 and view["form"]["cost_bps_per_side"] == 8.5
    assert {f["factor"] for f in view["form"]["panel_factors"]} == {"ret_28d", "ret_7d", "vol_28d"}
    assert view["form"]["rules"]["kinds"] == ["quantile_long_short", "count_long_short", "trend_sign"]
    assert view["form"]["window"]["last_complete_monday"] == "2023-07-03" and view["stat_kind"] == "EXPLORATORY"


def test_the_run_really_happens_in_a_child_process(data_dir):
    """The real spawn: a separate interpreter, the heartbeat, the status file, the result."""
    rid = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    started = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, root=REPO_ROOT)
    assert started["run"]["state"] in ("QUEUED", "RUNNING") and isinstance(started["run"]["pid"], int)
    deadline = time.time() + 120
    while time.time() < deadline and runs.status(data_dir, rid)["state"] in ("QUEUED", "RUNNING"):
        time.sleep(0.5)
    final = runs.status(data_dir, rid)
    assert final["state"] == "DONE", (final, runs.log_tail(data_dir, rid))
    assert final["pid"] != __import__("os").getpid() and final["has_result"] and len(_ledger(data_dir)) == 1
    assert "done, 1 exploration record" in "\n".join(runs.log_tail(data_dir, rid))


def test_intraday_spec_lifecycle_with_hypothesis_link(data_dir):
    import sqlite3
    from contextlib import closing
    import numpy as np
    from sigforge.indicators.series import MINUTE_MS
    from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA

    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_file)) as con, con:
        con.executescript(MINUTE_SCHEMA)
        base_ts = 1_688_169_600_000  # 2023-07-01 00:00 UTC
        rows = []
        for k in range(2880):  # 2023-07-01 .. 2023-07-02
            px = 200.0 + 10.0 * float(np.sin(k / 90.0))
            rows.append(("SYNTHUSDT", base_ts + k * MINUTE_MS, px - 0.1, px + 0.2, px - 0.2, px, 120.0, px * 120.0))
        con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)

    hyp = rh.record_hypothesis(
        data_dir,
        hypothesis_payload(
            kind="strategy",
            direction="both",
            frequency="intraday",
            shape="event",
            extra_data=["intraday_bars"],
            plan=["exploration_backtest"],
        ),
        now=NOW,
        root=REPO_ROOT,
    )
    req = {
        "name": "Divergence Reversal 5m SYNTH",
        "symbol": "SYNTHUSDT",
        "strategy_id": "divergence_reversal",
        "exec_timeframe_minutes": 5,
        "start": "2023-07-01",
        "end": "2023-07-02",
        "hypothesis_id": hyp["hypothesis_id"],
        "submitted_by": "research session",
    }
    rec = ra.submit("intraday_spec", data_dir, req, now=NOW)
    assert rec["record_id"] == "IS-20230712-01" and rec["kind"] == "intraday_spec"
    assert rec["spec"]["engine"] == "intraday_backtest/1"
    assert rec["checks"]["coverage"]["bars_1m"] == 2880

    # Duplicate spec rejected
    with pytest.raises(RecordError) as dup:
        ra.submit("intraday_spec", data_dir, req, now=NOW)
    assert dup.value.code == "DUPLICATE_SPEC"

    # Approve and run
    ra.approve("intraday_spec", data_dir, rec["record_id"], confirm=rec["record_id"], approved_by="IneffableGS",
               now=NOW, start=run_now)
    detail = ra.detail("intraday_spec", data_dir, rec["record_id"])
    assert detail["state"] == "DONE"
    assert detail["result"]["stat_kind"] == "EXPLORATORY"
    assert (runs.run_dir(data_dir, rec["record_id"]) / "trades.jsonl").is_file()
    assert len(_ledger(data_dir)) == 1
    assert hyp["hypothesis_id"] in rh.links(data_dir)

    # Empty submitted_by defaults cleanly to 'owner' for intraday_spec without raising SUBMITTED_BY
    rec_anon = ra.submit(
        "intraday_spec",
        data_dir,
        {k: v for k, v in req.items() if k != "submitted_by"} | {"name": "Anon Default 15m", "exec_timeframe_minutes": 15},
        now=NOW,
    )
    assert rec_anon["submitted_by"] == "owner"

    # Enriched view form exposes 4 wizard steps, schemas, teaching examples & symbol capabilities
    view = ra.view("intraday_spec", data_dir)
    assert len(view["form"]["wizard_steps"]) == 4
    assert len(view["form"]["instrument_schema"]) == 12
    assert len(view["form"]["risk_schema"]) == 9
    assert len(view["form"]["teaching_examples"]) >= 2
    assert len(view["form"]["catalog_symbols"]) >= 10

    # strict_confirm=True without confirmation is refused with 422 and validation_issues
    with pytest.raises(RecordError) as strict_err:
        ra.submit("intraday_spec", data_dir, {**req, "strict_confirm": True}, now=NOW)
    assert strict_err.value.status == 422
    assert isinstance((strict_err.value.report or {}).get("validation_issues"), list)
    db_file.unlink(missing_ok=True)

