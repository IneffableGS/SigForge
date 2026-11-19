"""Hypothesis records (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071): a record is a note that is never edited,
its validation plan is a choice among the paths that exist, and what it was turned into is read from the stores
that carry its id."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from sigforge.application import research_hypotheses as rh
from sigforge.application.research_records import MODEL_EXPERIMENTS, STRATEGY_SPECS, RecordError
from tests.conftest import REPO_ROOT

NOW = datetime(2026, 11, 16, 9, 30, tzinfo=timezone.utc)


def payload(**over):
    return {"kind": "factor", "statement": "Two-week winners keep winning over the next week.",
            "mechanism": "Slow diffusion of information among retail holders.", "direction": "long",
            "literature": ["liu-tsyvinski-wu-2022"], "data_families": ["price"], "frequency": "weekly",
            "shape": "cross_section",
            "falsification": "The weekly screen's net lower bound is not above zero.",
            "plan": ["factor_screen", "forward_unit"], "created_by": "IneffableGS", "source": "human", **over}


def test_a_record_gets_an_id_and_is_stored_as_written(tmp_path):
    record = rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    assert record["hypothesis_id"] == "HY-20261116-01" and record["status"] == "OPEN"
    assert record["plan"] == ["factor_screen", "forward_unit"] and record["created_at"] == NOW.isoformat()
    second = rh.record_hypothesis(tmp_path, payload(statement="Another idea."), now=NOW, root=REPO_ROOT)
    assert second["hypothesis_id"] == "HY-20261116-02"
    stored = json.loads((tmp_path / rh.STORE.relpath).read_text(encoding="utf-8"))
    assert [h["hypothesis_id"] for h in stored["hypotheses"]] == ["HY-20261116-01", "HY-20261116-02"]


@pytest.mark.parametrize("over, code", [
    ({"statement": "  "}, "INCOMPLETE"), ({"mechanism": ""}, "INCOMPLETE"), ({"falsification": None}, "INCOMPLETE"),
    ({"kind": "unit"}, "KIND"), ({"direction": "both"}, "DIRECTION"), ({"source": "llm"}, "SOURCE"),
    ({"created_by": ""}, "CREATED_BY"), ({"data_families": []}, "DATA_FAMILIES"),
    ({"data_families": ["orderflow"]}, "DATA_FAMILIES"), ({"plan": []}, "PLAN"),
    ({"plan": ["factor_screen", "factor_screen"]}, "PLAN"), ({"plan": ["holdout_test"]}, "PLAN"),
    ({"literature": ["not-a-paper"]}, "LITERATURE"), ({"literature": "liu-tsyvinski-wu-2022"}, "LITERATURE"),
    ({"frequency": None}, "FIT"), ({"frequency": "hourly"}, "FIT"), ({"shape": "portfolio"}, "FIT"),
    ({"extra_data": ["tick_data"]}, "FIT"), ({"extra_data": ["order_book", "order_book"]}, "FIT"),
    ({"kind": "strategy"}, "DIRECTION"),  # "long" is which end of a ranking is bought: a factor's word
    ({"shape": "single_asset_timing", "plan": ["factor_screen"]}, "PLAN"),  # nothing to screen: no ranking
    ({"frequency": "intraday", "plan": ["exploration_backtest"]}, "PLAN"),  # no path: the plan must stay empty
    ({"other_sources": [{"note": ""}]}, "OTHER_SOURCES"), ({"other_sources": [{"url": "https://x.test"}]}, "OTHER_SOURCES"),
    ({"other_sources": [{"note": "a video", "url": "ftp://x.test"}]}, "OTHER_SOURCES"),
    ({"other_sources": [{"note": "n"}] * 6}, "OTHER_SOURCES"), ({"other_sources": "a video"}, "OTHER_SOURCES"),
    ({"other_sources": [{"note": "n" * 301}]}, "OTHER_SOURCES"),
])
def test_what_is_missing_or_not_offered_is_refused(tmp_path, over, code):
    with pytest.raises(RecordError) as refused:
        rh.record_hypothesis(tmp_path, payload(**over), now=NOW, root=REPO_ROOT)
    assert refused.value.status == 422 and refused.value.code == code
    assert not (tmp_path / rh.STORE.relpath).exists()


def test_an_own_idea_needs_no_literature_and_a_plan_cannot_state_its_own_rule(tmp_path):
    record = rh.record_hypothesis(tmp_path, payload(literature=[]), now=NOW, root=REPO_ROOT)
    assert record["literature"] == []
    assert {p for p, _ in rh.PLAN_PATHS} == {"factor_screen", "forward_unit", "exploration_backtest", "incubation"}
    assert "rule" not in record and "threshold" not in record  # the rules live in code, never in a record


def test_dropping_keeps_the_record_and_needs_who_and_why(tmp_path):
    record = rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    with pytest.raises(RecordError) as refused:
        rh.drop_hypothesis(tmp_path, record["hypothesis_id"], by="IneffableGS", reason=" ", now=NOW)
    assert refused.value.code == "DROP"
    rh.drop_hypothesis(tmp_path, record["hypothesis_id"], by="IneffableGS", reason="wrong window", now=NOW)
    view = rh.hypothesis_view(tmp_path, root=REPO_ROOT)
    assert view["open"] == 0 and view["dropped"] == 1
    assert view["hypotheses"][0]["stage"] == "DROPPED" and view["hypotheses"][0]["drop_reason"] == "wrong window"
    with pytest.raises(RecordError) as again:
        rh.drop_hypothesis(tmp_path, record["hypothesis_id"], by="IneffableGS", reason="twice", now=NOW)
    assert again.value.status == 409
    with pytest.raises(RecordError) as unknown:
        rh.drop_hypothesis(tmp_path, "HY-20990101-01", by="x", reason="y", now=NOW)
    assert unknown.value.status == 404


def test_a_replacement_names_the_record_it_supersedes(tmp_path):
    first = rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    second = rh.record_hypothesis(tmp_path, payload(supersedes=first["hypothesis_id"]), now=NOW, root=REPO_ROOT)
    assert second["supersedes"] == first["hypothesis_id"]
    with pytest.raises(RecordError) as refused:
        rh.record_hypothesis(tmp_path, payload(supersedes="HY-20990101-01"), now=NOW, root=REPO_ROOT)
    assert refused.value.status == 404


def test_require_open_is_what_other_stores_call_before_keeping_an_id(tmp_path):
    record = rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    assert rh.require_open(tmp_path, None) is None and rh.require_open(tmp_path, "") is None
    assert rh.require_open(tmp_path, record["hypothesis_id"]) == record["hypothesis_id"]
    with pytest.raises(RecordError) as unknown:
        rh.require_open(tmp_path, "HY-20990101-01")
    assert unknown.value.status == 404
    rh.drop_hypothesis(tmp_path, record["hypothesis_id"], by="o", reason="r", now=NOW)
    with pytest.raises(RecordError) as dropped:
        rh.require_open(tmp_path, record["hypothesis_id"])
    assert dropped.value.code == "HYPOTHESIS_NOT_OPEN"


def test_links_come_from_the_stores_that_carry_the_id(tmp_path):
    record = rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    hid = record["hypothesis_id"]
    proposals = tmp_path / "research" / "discovery" / "factor_proposals.json"
    proposals.parent.mkdir(parents=True)
    proposals.write_text(json.dumps({"proposals": [
        {"proposal_id": "FP-20261116-01", "status": "PROPOSED", "hypothesis_id": hid, "entry": {"id": "MOM-14D-1W"}},
        {"proposal_id": "FP-20261116-02", "status": "PROPOSED", "hypothesis_id": None, "entry": {"id": "X-1W"}}]}),
        encoding="utf-8")
    STRATEGY_SPECS.write(tmp_path, {"specs": [{"record_id": "SP-20261116-01", "status": "DONE", "hypothesis_id": hid}]}, NOW)
    MODEL_EXPERIMENTS.write(tmp_path, {"experiments": [{"record_id": "MX-20261116-01", "status": "PROPOSED"}]}, NOW)
    assert rh.links(tmp_path) == {hid: [
        {"type": "factor_proposal", "id": "FP-20261116-01", "status": "PROPOSED", "entry_id": "MOM-14D-1W"},
        {"type": "strategy_spec", "id": "SP-20261116-01", "status": "DONE"}]}
    row = rh.hypothesis_view(tmp_path, root=REPO_ROOT)["hypotheses"][0]
    assert row["stage"] == "QUANTIFIED" and len(row["links"]) == 2


def test_the_view_lists_what_the_form_offers_and_an_unreadable_store_is_said(tmp_path):
    view = rh.hypothesis_view(tmp_path, root=REPO_ROOT)
    assert view["hypotheses"] == [] and view["detail"] is None
    assert [f["family"] for f in view["families"]] == ["price", "funding", "derivative_metrics"]
    assert view["families"][0]["discovery_start"] == "2021-01-04" and view["families"][0]["usage_rows"] >= 13
    assert [p["id"] for p in view["plan_paths"]] == [p for p, _ in rh.PLAN_PATHS]
    assert any(p["paper_id"] == "liu-tsyvinski-wu-2022" for p in view["literature"])
    store = tmp_path / rh.STORE.relpath
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("{not json", encoding="utf-8")
    broken = rh.hypothesis_view(tmp_path, root=REPO_ROOT)
    assert broken["hypotheses"] == [] and "unreadable" in broken["detail"]
    with pytest.raises(RecordError) as refused:  # never start a fresh store over one that cannot be read
        rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    assert refused.value.code == "STORE_UNREADABLE" and store.read_text(encoding="utf-8") == "{not json"


# --- what an idea needs before a path can take it (CHG-2026-11-075) -----------------------------------------------------

def test_the_fit_says_which_paths_can_take_an_idea_and_what_it_lacks():
    every = [p for p, _ in rh.PLAN_PATHS]
    assert rh.fit("weekly", "cross_section") == {"paths": every, "missing": []}
    assert rh.fit("weekly", "single_asset_timing") == {"paths": ["exploration_backtest", "incubation"], "missing": []}
    assert rh.fit("intraday", "event", ["intraday_bars"]) == {"paths": ["exploration_backtest"], "missing": []}
    assert rh.fit("intraday", "single_asset_timing", ["intraday_bars"]) == {
        "paths": ["exploration_backtest"], "missing": []}
    assert rh.fit("daily", "cross_section") == {"paths": [], "missing": ["daily_rebalance_backtest"]}
    assert rh.fit("weekly", "event") == {"paths": [], "missing": ["event_strategy_backtest"]}
    assert rh.fit("weekly", "cross_section", ["order_book"]) == {"paths": [], "missing": ["data_order_book"]}
    assert rh.fit("intraday", "cross_section", ["other", "intraday_bars"]) == {"paths": [], "missing": [
        "intraday_backtest", "data_intraday_bars", "data_other"]}
    named = {m for f in rh.FREQUENCIES for s in rh.SHAPES for m in rh.fit(f, s, rh.EXTRA_DATA)["missing"]}
    assert named == set(rh.MISSING_CAPABILITIES)  # every capability the fit can name is described


def reversal(**over):
    """An intraday divergence-reversal idea: now fits exploratory intraday_spec, unless it requires L2 order book."""
    kw = dict(
        kind="strategy",
        direction="both",
        frequency="intraday",
        shape="event",
        extra_data=["intraday_bars"],
        plan=["exploration_backtest"],
        literature=[],
        other_sources=[{"note": "a trading video", "url": "https://example.test/v"}],
        statement="A divergence at a key level reverses once price crosses the trigger.",
    )
    kw.update(over)
    return payload(**kw)


def test_an_idea_no_path_can_take_is_recorded_as_waiting_with_an_empty_plan(tmp_path):
    supported = rh.record_hypothesis(tmp_path, reversal(), now=NOW, root=REPO_ROOT)
    assert supported["fit"] == {"paths": ["exploration_backtest"], "missing": []}
    assert supported["plan"] == ["exploration_backtest"]

    blocked = rh.record_hypothesis(
        tmp_path,
        reversal(extra_data=["intraday_bars", "order_book"], plan=[]),
        now=NOW,
        root=REPO_ROOT,
    )
    assert blocked["plan"] == [] and blocked["fit"] == {"paths": [], "missing": ["data_order_book"]}
    assert blocked["frequency"] == "intraday" and blocked["shape"] == "event"
    assert blocked["direction"] == "both" and blocked["literature"] == []
    assert blocked["other_sources"] == [{"note": "a trading video", "url": "https://example.test/v"}]
    rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    view = rh.hypothesis_view(tmp_path, root=REPO_ROOT)
    assert [h["stage"] for h in view["hypotheses"]] == ["OPEN", "NO_PATH", "OPEN"] and view["no_path"] == 1
    assert view["waiting"] == [{"capability": "data_order_book", "hypotheses": 1}]
    rh.drop_hypothesis(tmp_path, blocked["hypothesis_id"], by="o", reason="tested elsewhere", now=NOW)
    after = rh.hypothesis_view(tmp_path, root=REPO_ROOT)
    assert after["waiting"] == [] and after["no_path"] == 0  # a dropped idea no longer asks for anything


def test_a_strategy_says_which_sides_it_trades_and_a_source_need_not_be_a_paper(tmp_path):
    assert rh.DIRECTIONS_BY_KIND == {"factor": ("long", "short", "unspecified"),
                                     "strategy": ("both", "long_only", "short_only", "unspecified")}
    for direction in rh.DIRECTIONS_BY_KIND["strategy"]:
        made = rh.record_hypothesis(tmp_path, payload(kind="strategy", direction=direction, plan=["exploration_backtest"]),
                                    now=NOW, root=REPO_ROOT)
        assert made["direction"] == direction
    with pytest.raises(RecordError) as refused:
        rh.record_hypothesis(tmp_path, payload(direction="long_only"), now=NOW, root=REPO_ROOT)
    assert refused.value.code == "DIRECTION"
    own = rh.record_hypothesis(tmp_path, payload(literature=[], other_sources=[]), now=NOW, root=REPO_ROOT)
    assert own["literature"] == [] and own["other_sources"] == []  # an own idea: no source of either kind
    both = rh.record_hypothesis(tmp_path, payload(other_sources=[{"note": "  desk notes, 2026-10  "}]), now=NOW,
                                root=REPO_ROOT)
    assert both["literature"] == ["liu-tsyvinski-wu-2022"] and both["other_sources"] == [
        {"note": "desk notes, 2026-10", "url": None}]


def test_the_view_offers_the_fit_questions_and_reads_an_older_record_without_guessing(tmp_path):
    store = tmp_path / rh.STORE.relpath
    store.parent.mkdir(parents=True, exist_ok=True)
    old = {k: v for k, v in rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT).items()
           if k not in ("frequency", "shape", "extra_data", "fit", "other_sources")}
    store.write_text(json.dumps({"hypotheses": [old]}), encoding="utf-8")
    view = rh.hypothesis_view(tmp_path, root=REPO_ROOT)
    row = view["hypotheses"][0]  # written before the questions existed: nulls, and still open
    assert (row["frequency"], row["shape"], row["fit"], row["extra_data"], row["other_sources"]) == (None, None, None, [], [])
    assert row["stage"] == "OPEN" and view["no_path"] == 0 and view["waiting"] == []
    assert view["frequencies"] == list(rh.FREQUENCIES) and view["shapes"] == list(rh.SHAPES)
    assert view["extra_data"] == list(rh.EXTRA_DATA) and view["directions_by_kind"]["strategy"][0] == "both"
    assert len(view["fit_table"]) == 9
    weekly = next(r for r in view["fit_table"] if (r["frequency"], r["shape"]) == ("weekly", "cross_section"))
    assert weekly["paths"] == [p for p, _ in rh.PLAN_PATHS] and weekly["missing"] == []
    assert [c["id"] for c in view["missing_capabilities"]] == list(rh.MISSING_CAPABILITIES)


@pytest.mark.asyncio
async def test_hypothesis_assist_extracts_strategy_fields_and_reports_gaps(tmp_path):
    from sigforge.application import research_hypothesis_assist as rha

    idea = (
        "大背离反转策略（BTCUSDT 5m）：在 D1/H1 Volume Profile 支撑阻力位95000-95400观察 1m/5m MACD 背离，"
        "结合局部 23.6% 斐波那契突破触发开单，38.2% 平仓一半保本，66% 全平，严格控制当日回撤。"
    )
    res = await rha.assist_hypothesis(tmp_path, idea, locale="zh")
    assert res["mode"] == "rule_fallback"
    assert res["draft"]["kind"] == "strategy"
    assert res["draft"]["frequency"] == "intraday"
    assert res["draft"]["shape"] == "event"
    assert "exploration_backtest" in res["draft"]["plan"]
    assert res["next_step"]["target"] == "intraday_spec"
    assert res["next_step"]["prefill"]["symbol"] == "BTCUSDT"
    assert res["next_step"]["prefill"]["strategy_id"] == "divergence_reversal"
    assert res["next_step"]["prefill"]["preset_resistance_text"] == "95000-95400"

    vague = await rha.assist_hypothesis(tmp_path, "跌多了就买，涨多了就卖", locale="zh")
    assert len(vague["missing_items"]) >= 4

    class FakeChat:
        model = "gpt-fake"
        provider = "openai"

        async def chat(self, *, system, user, max_tokens=800, temperature=None):
            return json.dumps({
                "draft": {
                    "kind": "strategy",
                    "direction": "both",
                    "statement": "5m MACD divergence reversal at key S/R.",
                    "mechanism": "Momentum exhaustion plus mean reversion.",
                    "falsification": "Net expectancy <= 0 after 2x fees.",
                    "frequency": "intraday",
                    "shape": "event",
                    "extra_data": ["intraday_bars"],
                    "data_families": ["price"],
                    "plan": ["factor_screen", "exploration_backtest"],  # factor_screen must be sanitized away for intraday
                    "other_sources": [],
                },
                "missing_items": ["Specify date range"],
                "suggestions": ["Test ETHUSDT as well"],
                "next_step": {
                    "target": "intraday_spec",
                    "rationale": "Run intraday backtest",
                    "prefill": {
                        "symbol": "ETHUSDT",
                        "exec_timeframe_minutes": 5,
                        "divergence_timeframe_minutes": 1,
                        "risk_per_trade_usd": 500,
                        "daily_max_loss_usd": 1500,
                        "direction": "long_only",
                    },
                },
            })

    llm_res = await rha.assist_hypothesis(tmp_path, idea, locale="en", chat_client=FakeChat())
    assert llm_res["mode"] == "llm"
    assert llm_res["model"] == "gpt-fake"
    assert llm_res["draft"]["plan"] == ["exploration_backtest"]
    pref = llm_res["next_step"]["prefill"]
    assert pref["symbol"] == "ETHUSDT"
    assert pref["exec_timeframe_minutes"] <= pref["divergence_timeframe_minutes"]
    assert pref["risk_per_trade"] == "500"
    assert pref["max_daily_loss"] == "1500"
    assert pref["trade_direction"] == "long_only"

    class EmptyOnceChat:
        model = "gpt-reasoning"
        provider = "openai"
        calls = 0

        async def chat(self, *, system, user, max_tokens=800, temperature=None):
            self.calls += 1
            if self.calls == 1:
                return ""
            return json.dumps({
                "draft": {
                    "kind": "strategy", "direction": "both", "statement": "Retry succeeded.",
                    "mechanism": "Recovered after empty reasoning turn.", "falsification": "Net <= 0.",
                    "frequency": "intraday", "shape": "event", "extra_data": ["intraday_bars"],
                    "data_families": ["price"], "plan": ["exploration_backtest"], "other_sources": [],
                },
                "missing_items": [],
                "suggestions": [],
                "next_step": {"target": "intraday_spec", "rationale": "ok", "prefill": {}},
            })

    retry_res = await rha.assist_hypothesis(tmp_path, idea, locale="zh", chat_client=EmptyOnceChat())
    assert retry_res["mode"] == "llm"

    class AlwaysEmptyChat:
        model = "gpt-reasoning"
        provider = "openai"

        async def chat(self, *, system, user, max_tokens=800, temperature=None):
            return ""

    empty_res = await rha.assist_hypothesis(tmp_path, idea, locale="zh", chat_client=AlwaysEmptyChat())
    assert empty_res["mode"] == "rule_fallback"
    assert "empty content" in (empty_res["llm_error"] or "")


def test_delete_hypothesis_removes_unlinked_and_blocks_linked(tmp_path):
    first = rh.record_hypothesis(tmp_path, payload(), now=NOW, root=REPO_ROOT)
    second = rh.record_hypothesis(tmp_path, payload(statement="To keep or drop"), now=NOW, root=REPO_ROOT)

    deleted = rh.delete_hypothesis(tmp_path, first["hypothesis_id"], now=NOW)
    assert deleted == {"ok": True, "deleted": first["hypothesis_id"]}
    ids = [h["hypothesis_id"] for h in rh.hypothesis_view(tmp_path, root=REPO_ROOT)["hypotheses"]]
    assert ids == [second["hypothesis_id"]]

    # Dropped unlinked record can also be deleted
    rh.drop_hypothesis(tmp_path, second["hypothesis_id"], by="owner", reason="clean", now=NOW)
    rh.delete_hypothesis(tmp_path, second["hypothesis_id"], now=NOW)
    assert rh.hypothesis_view(tmp_path, root=REPO_ROOT)["hypotheses"] == []

    # Deleting missing id raises 404
    with pytest.raises(RecordError) as missing_err:
        rh.delete_hypothesis(tmp_path, "HY-20990101-99", now=NOW)
    assert missing_err.value.status == 404

    # Deleting a linked hypothesis is refused with 409 HYPOTHESIS_LINKED
    linked = rh.record_hypothesis(tmp_path, payload(statement="Linked idea"), now=NOW, root=REPO_ROOT)
    store = STRATEGY_SPECS.read(tmp_path)
    store[STRATEGY_SPECS.key].append({"record_id": "SP-20261116-01", "hypothesis_id": linked["hypothesis_id"], "status": "PROPOSED"})
    STRATEGY_SPECS.write(tmp_path, store, NOW)
    with pytest.raises(RecordError) as linked_err:
        rh.delete_hypothesis(tmp_path, linked["hypothesis_id"], now=NOW)
    assert linked_err.value.status == 409 and linked_err.value.code == "HYPOTHESIS_LINKED"


@pytest.mark.asyncio
async def test_hypothesis_assist_synthesizes_generic_strategy_rules_for_custom_ideas(tmp_path):
    from sigforge.application import research_hypothesis_assist as rha
    from sigforge.layer7_evolution.research.intraday_strategies import normalize_strategy_params

    idea = "ETHUSDT 5m 使用唐奇安通道突破配合日内 VWAP 过滤和 1h ADX > 20 确认方向，1.5x ATR 止损，3R 止盈"
    res = await rha.assist_hypothesis(tmp_path, idea, locale="zh", chat_client=None)
    ns = res["next_step"]
    assert ns["target"] == "intraday_spec"
    pf = ns["prefill"]
    assert pf["strategy_id"] == "generic_strategy"
    assert len(pf["indicators"]) >= 3
    norm = normalize_strategy_params(
        "generic_strategy",
        {
            "exec_timeframe_minutes": pf["exec_timeframe_minutes"],
            "indicators": pf["indicators"],
            "long_entry_rules": pf["long_entry_rules"],
            "short_entry_rules": pf["short_entry_rules"],
        },
    )
    assert any(slot["name"] == "vwap" for slot in norm["indicators"])
