"""Factor proposals (HG-FACTOR-PROPOSAL-1111, CHG-2026-11-069): anyone with the key may propose an entry defined
by an expression; only a typed confirmation and a name approve it; the library file only grows; a retired
entry stays on record."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.application import factor_proposals as fp
from sigforge.layer2_factor.expression import parse
from sigforge.layer7_evolution.research import factor_proposal_validation as fpv
from sigforge.layer7_evolution.research import weekly_discovery as wd
from tests.conftest import REPO_ROOT

NOW = datetime(2026, 11, 16, 9, 30, tzinfo=timezone.utc)
EXPRESSION = "log(oi_value / delay(oi_value, 28))"


def repo_copy(tmp_path: Path) -> Path:
    """A repository root holding the tracked factor library, the literature registry and the entries' records."""
    root = tmp_path / "repo"
    (root / wd.LIBRARY_PATH.parent).mkdir(parents=True)
    (root / wd.LITERATURE_PATH.parent).mkdir(parents=True)
    shutil.copy(REPO_ROOT / wd.LIBRARY_PATH, root / wd.LIBRARY_PATH)
    shutil.copy(REPO_ROOT / wd.LITERATURE_PATH, root / wd.LITERATURE_PATH)
    for entry in json.loads((root / wd.LIBRARY_PATH).read_text(encoding="utf-8"))["entries"]:
        record = entry["reference"].get("record")
        if record:
            (root / record).parent.mkdir(parents=True, exist_ok=True)
            (root / record).write_text("{}", encoding="utf-8")
    return root


def ok_report(data_dir, expression, set_version):
    parsed = parse(expression, set_version=set_version)
    return {"static": fpv.static_facts(parsed), "coverage": {"weeks_scored": 49, "weeks_total": 52},
            "degenerate": {"weeks": 0}, "similarity": {"rows": [], "max_abs": 0.3}, "truncation": {"identical": True},
            "problems": [], "warnings": [], "note": fpv.NOTE}


def payload(**over):
    base = {"entry_id": "OICHG-28D-1W", "factor_id": "x_oi_chg_28d", "expression": EXPRESSION, "direction": "long",
            "rationale": "four weeks of new open interest", "reference": {"literature": "liu-tsyvinski-wu-2022"},
            "submitted_by": "research session"}
    base.update(over)
    return base


@pytest.fixture
def env(tmp_path):
    return tmp_path / "data", repo_copy(tmp_path)


def _submit(env, **over):
    data, root = env
    return fp.submit_proposal(data, payload(**over), now=NOW, root=root, validator=ok_report)


def _library(root: Path) -> bytes:
    return (root / wd.LIBRARY_PATH).read_bytes()


def _approve(env, proposal, **over):
    data, root = env
    kwargs = {"confirm": proposal["entry"]["id"], "approved_by": "IneffableGS", "note": "worth a quarter", "now": NOW,
              "root": root}
    kwargs.update(over)
    return fp.approve_proposal(data, proposal["proposal_id"], **kwargs)


def _code(call) -> tuple[int, str]:
    with pytest.raises(fp.ProposalError) as caught:
        call()
    return caught.value.status, caught.value.code


# --- the language and the draft -------------------------------------------------------------------------------------

def test_the_form_lists_the_fields_functions_and_limits_of_the_set():
    language = fp.language()
    assert language["expression_set"] == "v1" and language["panel"] == "1w"
    assert {f["name"]: f["family"] for f in language["fields"]}["funding"] == "funding"
    assert {f["name"]: f["kind"] for f in language["functions"]}["ts_mean"] == "window"
    assert language["limits"] == {"max_chars": 200, "max_nodes": 30, "max_depth": 6, "max_window": 365}
    assert language["family_start"]["funding"] == "2025-10-27" and language["window_start"]["funding"] == "2025-11-04"


def test_a_proposal_becomes_the_entry_its_expression_parses_to(env):
    proposal = _submit(env)
    parsed = parse(EXPRESSION)
    assert proposal["proposal_id"] == "FP-20261116-01" and proposal["status"] == fp.STATUS_PROPOSED
    assert proposal["entry"] == {
        "id": "OICHG-28D-1W", "factor": "x_oi_chg_28d", "family": "derivative_metrics", "panel": "1w",
        "direction": "long", "expression": parsed.canonical, "expression_set": "v1",
        "expression_sha256": parsed.sha256, "families": ["derivative_metrics"], "lookback_days": 29,
        "rationale": "four weeks of new open interest", "reference": {"literature": "liu-tsyvinski-wu-2022"}}
    assert proposal["submitted_by"] == "research session" and proposal["validation"]["ok"] is True
    assert [h["action"] for h in proposal["history"]] == [fp.STATUS_PROPOSED]
    second = _submit(env, entry_id="OICHG-14D-1W", factor_id="x_oi_chg_14d",
                     expression="log(oi_value / delay(oi_value, 14))")
    assert second["proposal_id"] == "FP-20261116-02"


@pytest.mark.parametrize("over, code", [
    ({"entry_id": "oichg"}, "ENTRY_ID"), ({"entry_id": "../X"}, "ENTRY_ID"), ({"entry_id": "A" * 41}, "ENTRY_ID"),
    ({"entry_id": ""}, "ENTRY_ID"), ({"entry_id": "MOM-28D-1W"}, "ENTRY_ID_TAKEN"),
    ({"factor_id": "oi_chg_28d"}, "FACTOR_ID"), ({"factor_id": "ret_28d"}, "FACTOR_ID"), ({"factor_id": "x_OI"}, "FACTOR_ID"),
    ({"direction": "both"}, "DIRECTION"), ({"direction": None}, "DIRECTION"),
    ({"rationale": "  "}, "RATIONALE"), ({"rationale": None}, "RATIONALE"),
    ({"reference": {"literature": "no-such-paper"}}, "REFERENCE"),
    ({"reference": {"literature": "liu-tsyvinski-wu-2022", "record": "config/x.json"}}, "REFERENCE"),
    ({"reference": {"record": "config/research/discovery/no-such-file.json"}}, "REFERENCE"),
    ({"reference": {"record": "../outside.json"}}, "REFERENCE"),
    ({"expression": "close.real"}, "NOT_ALLOWED"), ({"expression": "delay(close, 0)"}, "BAD_ARGUMENT"),
    ({"expression": "open"}, "UNKNOWN_NAME"), ({"expression": ""}, "SYNTAX"), ({"expression": None}, "SYNTAX"),
    ({"expression": "close", "expression_set": "v9"}, "UNKNOWN_SET"),
])
def test_a_proposal_with_a_static_problem_is_refused_and_not_saved(env, over, code):
    data, root = env
    (root.parent / "outside.json").write_text("{}", encoding="utf-8")
    with pytest.raises(fp.ProposalError) as caught:
        _submit(env, **over)
    assert caught.value.status == 422 and caught.value.code == "PROPOSAL_INVALID"
    assert code in [p["code"] for p in caught.value.report["problems"]] and caught.value.report["ok"] is False
    assert not (data / fp.PROPOSALS_RELPATH).exists()


def test_a_source_may_be_a_file_in_the_repository(env):
    proposal = _submit(env, reference={"record": "config/research/discovery/2026-11-04-batch-b5.json"})
    assert proposal["entry"]["reference"] == {"record": "config/research/discovery/2026-11-04-batch-b5.json"}


def test_a_proposal_without_reference_succeeds_and_approves_into_library(env):
    data, root = env
    proposal = _submit(env, reference={})
    assert proposal["entry"]["reference"] == {}
    approved = _approve(env, proposal)
    assert approved["status"] == fp.STATUS_APPROVED
    library = wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)
    assert library["entries"][-1]["id"] == "OICHG-28D-1W"
    assert library["entries"][-1]["reference"] == {}


def test_several_problems_are_reported_together_and_the_expression_is_still_described(env):
    data, root = env
    report = fp.check_proposal(data, payload(entry_id="bad id", direction="up"), root=root, validator=ok_report)
    assert {p["code"] for p in report["problems"]} == {"ENTRY_ID", "DIRECTION"} and report["ok"] is False
    assert report["static"]["family"] == "derivative_metrics" and report["static"]["lookback_days"] == 29
    assert not (data / fp.PROPOSALS_RELPATH).exists()


def test_a_check_saves_nothing_and_the_submitter_is_required(env):
    data, root = env
    report = fp.check_proposal(data, payload(submitted_by=""), root=root, validator=ok_report)
    assert report["ok"] is True and report["problems"] == [] and not (data / fp.PROPOSALS_RELPATH).exists()
    assert _code(lambda: _submit(env, submitted_by=" ")) == (422, "SUBMITTED_BY")


def test_a_proposal_the_checks_reject_or_cannot_judge_is_not_saved(env):
    data, root = env

    def too_similar(d, expression, version):
        return {**ok_report(d, expression, version), "problems": [fpv.problem("TOO_SIMILAR", "the same factor again")]}

    def unavailable(d, expression, version):
        raise fpv.ValidationUnavailable("research panel missing")

    for validator, code in ((too_similar, "TOO_SIMILAR"), (unavailable, "VALIDATION_UNAVAILABLE")):
        with pytest.raises(fp.ProposalError) as caught:
            fp.submit_proposal(data, payload(), now=NOW, root=root, validator=validator)
        assert caught.value.status == 422 and [p["code"] for p in caught.value.report["problems"]] == [code]
    assert not (data / fp.PROPOSALS_RELPATH).exists()


def test_an_id_or_expression_already_proposed_or_in_the_library_is_refused(env):
    data, root = env
    _submit(env)
    for over, code in (({"factor_id": "x_other"}, "ENTRY_ID_TAKEN"),
                       ({"entry_id": "OICHG-28D-B-1W", "factor_id": "x_other"}, "DUPLICATE_EXPRESSION"),
                       ({"entry_id": "OICHG-28D-B-1W", "expression": "oi_value"}, "FACTOR_ID_TAKEN")):
        report = fp.check_proposal(data, payload(**over), root=root, validator=ok_report)
        assert code in [p["code"] for p in report["problems"]], over
    spaced = fp.check_proposal(data, payload(entry_id="OICHG-28D-B-1W", factor_id="x_other",
                                             expression="log( oi_value/delay(oi_value,28) )"), root=root,
                               validator=ok_report)
    assert [p["code"] for p in spaced["problems"]] == ["DUPLICATE_EXPRESSION"]  # the canonical form is what counts


# --- the owner's decision ---------------------------------------------------------------------------------------------

def test_an_approval_appends_the_entry_and_moves_no_existing_byte(env):
    data, root = env
    before = _library(root)
    proposal = _submit(env)
    result = _approve(env, proposal)
    after = _library(root)
    library = wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)
    added = library["entries"][-1]
    assert result["status"] == fp.STATUS_APPROVED and result["entry_id"] == "OICHG-28D-1W"
    assert result["library_sha256"] == library["library_sha256"] and len(result["next"]) == 2
    assert added == {**proposal["entry"], "proposal": {"id": proposal["proposal_id"], "approved_by": "IneffableGS",
                                                        "approved_at": NOW.isoformat()}}
    assert [e["id"] for e in library["entries"][:-1]] == [e["id"] for e in json.loads(before)["entries"]]
    cut = before.rindex(b"}}") + 2  # after the last entry of the tracked file
    inserted = after[cut:len(after) - (len(before) - cut)]
    assert after[:cut] == before[:cut] and after[cut + len(inserted):] == before[cut:]  # an insertion, nothing else
    assert inserted.startswith(b',\n    {"id": "OICHG-28D-1W"') and b"\r" not in after
    stored = json.loads((data / fp.PROPOSALS_RELPATH).read_text(encoding="utf-8"))["proposals"][0]
    assert stored["status"] == fp.STATUS_APPROVED and stored["decided_by"] == "IneffableGS"
    assert stored["library_sha256_after"] == library["library_sha256"]
    assert [h["action"] for h in stored["history"]] == [fp.STATUS_PROPOSED, fp.STATUS_APPROVED]
    assert not list((root / wd.LIBRARY_PATH.parent).glob("*.tmp")) and not (data / fp.LOCK_RELPATH).exists()


def test_an_approval_needs_the_typed_entry_id_a_name_and_a_pending_proposal(env):
    data, root = env
    before = _library(root)
    proposal = _submit(env)
    assert _code(lambda: _approve(env, proposal, confirm="OICHG-28D")) == (422, "CONFIRM")
    assert _code(lambda: _approve(env, proposal, confirm=proposal["proposal_id"])) == (422, "CONFIRM")
    assert _code(lambda: _approve(env, proposal, approved_by=" ")) == (422, "DECIDED_BY")
    assert _code(lambda: fp.approve_proposal(data, "FP-20261116-99", confirm="X", approved_by="o", root=root)) == (
        404, "UNKNOWN_PROPOSAL")
    assert _library(root) == before
    _approve(env, proposal)
    assert _code(lambda: _approve(env, proposal)) == (409, "NOT_PROPOSED")  # never twice
    assert len(wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)["entries"]) == len(json.loads(before)["entries"]) + 1


@pytest.mark.parametrize("action", ["decline", "withdraw"])
def test_a_declined_or_withdrawn_proposal_never_reaches_the_library(env, action):
    data, root = env
    before = _library(root)
    proposal = _submit(env)
    if action == "decline":
        assert _code(lambda: fp.decline_proposal(data, proposal["proposal_id"], confirm="nope", approved_by="o")) == (
            422, "CONFIRM")
        done = fp.decline_proposal(data, proposal["proposal_id"], confirm="OICHG-28D-1W", approved_by="IneffableGS",
                                   note="too close to OI-CHG-7D", now=NOW)
    else:
        assert _code(lambda: fp.withdraw_proposal(data, proposal["proposal_id"], by="")) == (422, "DECIDED_BY")
        done = fp.withdraw_proposal(data, proposal["proposal_id"], by="research session", now=NOW)
    assert done["status"] == {"decline": fp.STATUS_DECLINED, "withdraw": fp.STATUS_WITHDRAWN}[action]
    assert _code(lambda: _approve(env, proposal)) == (409, "NOT_PROPOSED")
    assert _code(lambda: fp.withdraw_proposal(data, proposal["proposal_id"], by="x")) == (409, "NOT_PROPOSED")
    assert _library(root) == before
    again = _submit(env)  # the idea may be proposed again; the old proposal stays on record
    stored = json.loads((data / fp.PROPOSALS_RELPATH).read_text(encoding="utf-8"))["proposals"]
    assert [p["status"] for p in stored] == [done["status"], fp.STATUS_PROPOSED] and again["proposal_id"].endswith("-02")


def test_an_approval_is_refused_when_the_library_took_the_id_or_the_expression_meanwhile(env):
    data, root = env
    first = _submit(env)
    store_path = data / fp.PROPOSALS_RELPATH
    store = json.loads(store_path.read_text(encoding="utf-8"))
    twin = {**first, "proposal_id": "FP-20261116-02", "entry": {**first["entry"], "id": "OICHG-28D-B-1W",
                                                              "factor": "x_oi_chg_28d_b"}}
    store["proposals"].append(twin)  # a second pending proposal of the same expression (e.g. written by hand)
    store_path.write_text(json.dumps(store), encoding="utf-8")
    _approve(env, first)
    before = _library(root)
    assert _code(lambda: _approve(env, twin)) == (409, "LIBRARY_CONFLICT")
    assert _library(root) == before


def test_two_approvals_at_once_both_land(env):
    data, root = env
    a = _submit(env)
    b = _submit(env, entry_id="OICHG-14D-1W", factor_id="x_oi_chg_14d", expression="log(oi_value / delay(oi_value, 14))")
    errors: list[Exception] = []

    def run(proposal):
        try:
            _approve(env, proposal)
        except Exception as exc:  # noqa: BLE001 - collected for the assertion
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(p,)) for p in (a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ids = [e["id"] for e in wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)["entries"]]
    assert not errors and {"OICHG-28D-1W", "OICHG-14D-1W"} <= set(ids) and len(ids) == len(set(ids))
    stored = json.loads((data / fp.PROPOSALS_RELPATH).read_text(encoding="utf-8"))["proposals"]
    assert [p["status"] for p in stored] == [fp.STATUS_APPROVED, fp.STATUS_APPROVED]


def test_a_library_file_that_does_not_load_is_never_written(env):
    data, root = env
    proposal = _submit(env)
    path = root / wd.LIBRARY_PATH
    broken = path.read_bytes().replace(b'"factor": "ret_28d"', b'"factor": "made_up"')
    path.write_bytes(broken)
    assert _code(lambda: _approve(env, proposal)) == (409, "LIBRARY_UNREADABLE")
    path.write_bytes(b'{"entries": [')
    assert _code(lambda: _approve(env, proposal)) == (409, "LIBRARY_UNREADABLE")
    assert path.read_bytes() == b'{"entries": [' and not list(path.parent.glob("*.tmp"))
    stored = json.loads((data / fp.PROPOSALS_RELPATH).read_text(encoding="utf-8"))["proposals"][0]
    assert stored["status"] == fp.STATUS_PROPOSED


def test_another_writer_holding_the_library_blocks_and_a_dead_one_does_not(env, monkeypatch):
    data, root = env
    proposal = _submit(env)
    lock = data / fp.LOCK_RELPATH
    lock.write_text("", encoding="utf-8")
    monkeypatch.setattr(fp, "LOCK_WAIT_SECONDS", 0.2)
    before = _library(root)
    assert _code(lambda: _approve(env, proposal)) == (409, "LIBRARY_BUSY")
    assert _library(root) == before and lock.exists()
    monkeypatch.setattr(fp, "LOCK_STALE_SECONDS", 0.0)  # the holder died: its lock is older than the limit
    assert _approve(env, proposal)["status"] == fp.STATUS_APPROVED and not lock.exists()


def test_a_proposal_store_that_cannot_be_read_is_not_replaced(env):
    data, root = env
    path = data / fp.PROPOSALS_RELPATH
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    assert _code(lambda: _submit(env)) == (500, "STORE_UNREADABLE")
    assert path.read_text(encoding="utf-8") == "{not json"
    view = fp.proposal_view(data, root=root, now=NOW)
    assert view["proposals"] == [] and "unreadable" in view["detail"] and fp.pending_summary(data) is None


# --- the text of the library file --------------------------------------------------------------------------------------

def test_appending_keeps_the_files_own_layout_and_line_endings():
    entry = {"id": "X-A-1W", "factor": "x_a", "family": "price", "panel": "1w", "direction": "long",
             "expression": "close", "expression_set": "v1", "expression_sha256": "ab" * 32, "families": ["price"],
             "lookback_days": 1, "rationale": "含中文的依据", "reference": {"literature": "p"},
             "proposal": {"id": "FP-20261116-01", "approved_by": "o", "approved_at": "t"}}
    for newline in ("\n", "\r\n"):
        text = newline.join(['{', '  "note": "the word \\"entries\\": [ appears in a string",', '  "entries": [',
                             '    {"id": "A", "nested": {"entries": [1, 2]}}', '  ],', '  "after": {"k": [1]}', '}', ''])
        out = fp.append_entry_text(text, entry)
        body = json.loads(out)
        assert body["entries"][-1] == entry and body["entries"][0] == {"id": "A", "nested": {"entries": [1, 2]}}
        assert body["after"] == {"k": [1]} and out.count(newline) == text.count(newline) + 4
        assert ("\r\n" in out) == (newline == "\r\n") and "含中文的依据" in out
        at = text.index("}}") + 2
        assert out.startswith(text[:at]) and out.endswith(text[at:])
    with pytest.raises(ValueError):
        fp.append_entry_text('{"entries": []}', entry)
    with pytest.raises(ValueError):
        fp.entry_text({**entry, "surprise": 1})


def test_retirements_go_to_the_end_of_their_own_list():
    text = '{\n  "entries": [\n    {"id": "A"},\n    {"id": "B"}\n  ]\n}\n'
    first = fp.append_retired_text(text, {"id": "A", "at": "t1", "by": "o", "reason": "r"})
    assert json.loads(first)["retired"] == [{"id": "A", "at": "t1", "by": "o", "reason": "r"}]
    assert first.startswith(text[:text.rindex("]") + 1]) and first.endswith("\n}\n")
    second = fp.append_retired_text(first, {"id": "B", "at": "t2", "by": "o", "reason": "r"})
    assert [r["id"] for r in json.loads(second)["retired"]] == ["A", "B"]
    assert second.startswith(first[:first.rindex("}") - 6])  # the earlier record is untouched
    emptied = fp.append_retired_text('{"entries": [{"id": "A"}], "retired": []}', {"id": "A", "at": "t", "by": "o",
                                                                                   "reason": "r"})
    assert json.loads(emptied)["retired"][0]["id"] == "A"
    grown = fp.append_entry_text(second, {"id": "C", "factor": "x_c"})  # entries is no longer the last key
    assert [e["id"] for e in json.loads(grown)["entries"]] == ["A", "B", "C"]
    assert json.loads(grown)["retired"] == json.loads(second)["retired"]


# --- retiring -----------------------------------------------------------------------------------------------------------

def test_retiring_an_entry_keeps_it_and_stops_its_screening(env):
    data, root = env
    before = _library(root)
    result = fp.retire_entry(data, "REV-7D-1W", confirm="REV-7D-1W", decided_by="IneffableGS",
                             reason="screened in three quarters, never close", now=NOW, root=root)
    after = _library(root)
    library = wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)
    assert result["retired"] == {"id": "REV-7D-1W", "at": NOW.isoformat(), "by": "IneffableGS",
                                 "reason": "screened in three quarters, never close"}
    assert library["entries"] == wd.load_factor_library(REPO_ROOT / wd.LIBRARY_PATH)["entries"]  # every entry stays
    assert wd.retired_ids(library) == {"REV-7D-1W"} and result["library_sha256"] == library["library_sha256"]
    assert "REV-7D-1W" not in [e["id"] for e in wd.due_entries(library["entries"], set(), retired=wd.retired_ids(library))]
    cut = before.rindex(b"]") + 1
    assert after[:cut] == before[:cut] and after.endswith(before[cut:])
    fp.retire_entry(data, "MOM-28D-1W", confirm="MOM-28D-1W", decided_by="IneffableGS", reason="second", now=NOW, root=root)
    assert wd.retired_ids(wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)) == {"REV-7D-1W", "MOM-28D-1W"}
    assert _library(root).startswith(after[:after.rindex(b"]")].rstrip())  # the first record did not move


def test_retiring_needs_a_library_entry_its_typed_id_a_name_and_a_reason(env):
    data, root = env
    before = _library(root)

    def retire(entry_id="REV-7D-1W", **over):
        kwargs = {"confirm": entry_id, "decided_by": "IneffableGS", "reason": "enough", "now": NOW, "root": root}
        kwargs.update(over)
        return fp.retire_entry(data, entry_id, **kwargs)

    assert _code(lambda: retire("NOPE-1W")) == (404, "UNKNOWN_FACTOR_ENTRY")
    assert _code(lambda: retire(confirm="REV-7D")) == (422, "CONFIRM")
    assert _code(lambda: retire(decided_by="")) == (422, "DECIDED_BY")
    assert _code(lambda: retire(reason=" ")) == (422, "DECIDED_BY")
    assert _library(root) == before
    retire()
    assert _code(retire) == (409, "ALREADY_RETIRED")


def test_an_entry_can_be_approved_after_a_retirement_and_retired_after_its_approval(env):
    data, root = env
    fp.retire_entry(data, "REV-7D-1W", confirm="REV-7D-1W", decided_by="o", reason="r", now=NOW, root=root)
    proposal = _submit(env)
    _approve(env, proposal)
    fp.retire_entry(data, "OICHG-28D-1W", confirm="OICHG-28D-1W", decided_by="o", reason="r", now=NOW, root=root)
    library = wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)
    assert library["entries"][-1]["id"] == "OICHG-28D-1W" and wd.retired_ids(library) == {"REV-7D-1W", "OICHG-28D-1W"}


# --- the read model and the subprocess -----------------------------------------------------------------------------------

def test_the_view_lists_proposals_newest_first_with_the_cost_of_one_more_entry(env):
    data, root = env
    ledger = data / "research" / "discovery" / "exploration_ledger.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text("".join(json.dumps({"unit_id": "DISCOVERY-WEEKLY-20261108", "tests_conducted": 1,
                                          "utc_day": "2026-11-08", "parameters": {}}) + "\n" for _ in range(69)),
                      encoding="utf-8")
    first = _submit(env)
    _submit(env, entry_id="OICHG-14D-1W", factor_id="x_oi_chg_14d", expression="log(oi_value / delay(oi_value, 14))")
    fp.decline_proposal(data, first["proposal_id"], confirm="OICHG-28D-1W", approved_by="o", now=NOW)
    view = fp.proposal_view(data, root=root, now=NOW)
    assert [p["entry"]["id"] for p in view["proposals"]] == ["OICHG-14D-1W", "OICHG-28D-1W"] and view["pending"] == 1
    assert view["cost"]["trials_now"] == 69 and view["cost"]["trials_after"] == 70
    assert view["cost"]["library_entries"] == 16 and view["cost"]["library_retired"] == 0
    assert view["thresholds"]["reject_above"] == 0.98 and view["thresholds"]["warn_above"] == 0.7
    assert {"paper_id", "title"} == set(view["literature"][0]) and len(view["literature"]) > 10
    assert view["detail"] is None and view["language"]["expression_set"] == "v1"
    assert fp.pending_summary(data) == [{"proposal_id": "FP-20261116-02", "entry_id": "OICHG-14D-1W",
                                         "submitted_by": "research session", "submitted_at": NOW.isoformat()}]


def test_the_checks_run_in_a_subprocess_and_a_failure_is_unavailable(tmp_path, monkeypatch):
    calls = {}

    def fake(command, **kwargs):
        calls.update(command=command, **kwargs)
        return subprocess.CompletedProcess(command, calls.pop("rc", 0), stdout=calls.pop("out", ""), stderr="boom")

    monkeypatch.setattr(fp.subprocess, "run", fake)
    calls["out"] = 'a warning line\n{"problems": [], "static": {}}\n'
    assert fp.run_validation(tmp_path, "close", "v1", root=tmp_path) == {"problems": [], "static": {}}
    assert calls["command"][1:4] == [str(tmp_path / fp.VALIDATE_SCRIPT), "validate", "--stdin"]
    assert json.loads(calls["input"]) == {"expression": "close", "expression_set": "v1"}
    assert calls["timeout"] == fp.VALIDATE_TIMEOUT_SECONDS and calls["cwd"] == tmp_path
    for rc, out, match in ((2, '{"unavailable": "research panel missing"}', "panel missing"), (1, "", "exited 1"),
                           (0, "not json", "exited 0")):
        calls.update(rc=rc, out=out)
        with pytest.raises(fpv.ValidationUnavailable, match=match):
            fp.run_validation(tmp_path, "close", "v1", root=tmp_path)

    def slow(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(fp.subprocess, "run", slow)
    with pytest.raises(fpv.ValidationUnavailable, match="did not finish"):
        fp.run_validation(tmp_path, "close", "v1", root=tmp_path, timeout=3)


def test_the_view_lists_the_language_of_every_operator_set_a_proposal_may_use(tmp_path):
    view = fp.proposal_view(tmp_path, root=REPO_ROOT)
    assert list(view["languages"]) == ["v1", "v2"] and view["languages"]["v1"] == view["language"]
    v2 = view["languages"]["v2"]
    assert v2["expression_set"] == "v2" and {"open", "high", "low", "volume", "vwap"} <= {f["name"] for f in v2["fields"]}
    assert {"ts_corr", "where", "ts_skew", "cs_mean"} <= {f["name"] for f in v2["functions"]}
    assert len(v2["functions"]) == len(view["language"]["functions"]) + 26


def test_a_proposal_on_operator_set_v2_is_checked_with_that_set(tmp_path, monkeypatch):
    root = repo_copy(tmp_path)
    seen = []

    def validator(data_dir, expression, version):
        seen.append((expression, version))
        return ok_report(data_dir, expression, version)

    body = payload(entry_id="SKEW-56D-1W", factor_id="x_skew_56d", expression="ts_skew(close / delay(close, 1) - 1, 56)",
                   expression_set="v2")
    report = fp.check_proposal(tmp_path / "data", body, root=root, validator=validator)
    assert report["ok"] and seen == [("ts_skew((close / delay(close, 1)) - 1, 56)", "v2")]
    with_v1 = fp.check_proposal(tmp_path / "data", {**body, "expression_set": "v1"}, root=root, validator=validator)
    assert not with_v1["ok"] and [p["code"] for p in with_v1["problems"]] == ["UNKNOWN_NAME"]  # v1 has no ts_skew
    proposal = fp.submit_proposal(tmp_path / "data", body, root=root, validator=validator)
    assert proposal["entry"]["expression_set"] == "v2" and proposal["entry"]["lookback_days"] == 57
