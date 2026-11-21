"""Factor mining runs (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071): a pre-committed random search whose output
is an evidence package (scored and effective trials, a placebo, the overfit probability), never a factor.

Synthetic data only (``tests/research_fixtures``): nothing computed here is a research result."""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pytest

from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.research_records import MINING_RUNS, RecordError
from sigforge.layer2_factor import expression as ex
from sigforge.layer7_evolution.research import factor_mining as fm
from tests.research_fixtures import NOW
from tests.test_research_authoring import _ledger, data_dir, run_now, store  # noqa: F401 - fixtures

KIND = "mining_run"
TODAY = date(2026, 11, 11)


def payload(**over):
    return {"name": "first search of the price templates", "budget": 50, "seed": 0, "placebo_repeats": 20,
            "submitted_by": "research session", **over}


# --- the search space ------------------------------------------------------------------------------------------------

def test_the_space_is_fixed_price_only_and_inside_the_language():
    space = fm.search_space()
    assert space == fm.search_space() == sorted(set(space)) and len(space) > 500
    assert len(fm.space_sha256(space)) == 64
    for text in space:
        parsed = ex.parse(text, set_version="v1")
        assert parsed.canonical == text and set(parsed.fields) <= {"close", "quote_volume"}
        assert parsed.families == ("price",) or set(parsed.families) == {"price"}


def test_a_draw_is_reproducible_without_replacement_and_follows_the_seed():
    space = fm.search_space()
    a, b = fm.draw(space, 50, 0), fm.draw(space, 50, 0)
    assert a == b and len(set(a)) == 50 and set(a) <= set(space)
    assert fm.draw(space, 50, 1) != a
    assert len(fm.draw(space, 10_000, 0)) == len(space)


# --- the protocol ----------------------------------------------------------------------------------------------------

def test_the_protocol_records_everything_that_is_fixed():
    spec = fm.check_spec(payload(), today=TODAY)
    assert spec["protocol"] == "factor_mining/1" and spec["searcher"] == "random" and spec["expression_set"] == "v1"
    assert spec["fields"] == ["close", "quote_volume"] and spec["windows"] == [7, 14, 28, 56, 91, 182]
    assert spec["start"] == "2021-01-04" and spec["end"] == "2026-11-02" and spec["budget"] == 50
    assert spec["space_size"] == len(fm.search_space()) and spec["space_sha256"] == fm.space_sha256(fm.search_space())
    assert spec["survivors"]["max"] == 3 and spec["survivors"]["p"] == 0.05 and spec["survivors"]["correlation_cap"] == 0.7
    assert "funding" not in json.dumps(spec["fields"]) and spec["controls"] == list(fm.LIBRARY_CONTROLS)


@pytest.mark.parametrize("over", [
    {"budget": 500}, {"budget": 51}, {"placebo_repeats": 5}, {"seed": -3}, {"seed": 2.0},
    {"searcher": "unknown_searcher"}, {"searcher": "genetic", "generations": 1}, {"searcher": "genetic", "generations": 99},
    {"fields": ["close", "funding"]}, {"windows": [3]}, {"start": "2024-01-01"}, {"end": "2030-01-01"},
    {"survivors": 50}, {"correlation_cap": 0.99}, {"controls": []},
])
def test_what_the_protocol_fixes_cannot_be_set(over):
    with pytest.raises(fm.SpecError) as refused:
        fm.check_spec(payload(**over), today=TODAY)
    assert refused.value.code == "PROTOCOL"


# --- the statistics ---------------------------------------------------------------------------------------------------

def test_ranks_average_ties_and_lie_in_zero_one():
    assert fm._ranks(np.array([10.0, 30.0, 20.0])) == pytest.approx([1 / 3, 1.0, 2 / 3])
    assert fm._ranks(np.array([5.0, 5.0, 1.0, 9.0])) == pytest.approx([0.625, 0.625, 0.25, 1.0])


def _weeks(n_weeks=120, n_symbols=40, seed=3):
    rng = np.random.default_rng(seed)
    return rng.normal(size=(n_weeks, n_symbols)), rng.normal(size=(n_weeks, n_symbols)), rng


def test_the_residual_takes_out_what_a_library_factor_already_says():
    candidate, control, _ = _weeks()
    own = fm.residual_ranks(candidate, [control])
    assert np.isfinite(own).all()
    for w in range(5):
        assert abs(np.corrcoef(own[w], fm._ranks(control[w]))[0, 1]) < 1e-9  # orthogonal to the control's rank
    copy = fm.residual_ranks(control, [control])
    assert np.abs(copy).max() < 1e-9  # a copy of a library factor has nothing left
    thin = candidate.copy()
    thin[0, 5:] = np.nan
    assert np.isnan(fm.residual_ranks(thin, [control])[0]).all()  # fewer than MIN_SYMBOLS names: no value


def test_a_planted_signal_gets_a_large_t_and_the_placebo_does_not():
    candidate, noise, rng = _weeks(n_weeks=160)
    residual = fm.residual_ranks(candidate, [])
    returns = 0.25 * candidate + noise  # next week's return leans on the candidate
    cut = fm.split_weeks(160)
    direction, t, tail = fm.directional_t(fm.weekly_ic(residual, returns), cut)
    assert direction == 1 and t > 8 and tail.shape == (160 - cut,)
    flipped_direction, flipped_t, _ = fm.directional_t(fm.weekly_ic(residual, -returns), cut)
    assert flipped_direction == -1 and flipped_t == pytest.approx(t)  # the head sets the sign, the tail is judged
    placebo = [fm.directional_t(fm.weekly_ic(residual, fm.permuted_returns(returns, rng)), cut)[1] for _ in range(20)]
    assert max(placebo) < 4 < t


def test_a_permutation_keeps_each_weeks_returns_and_its_missing_names():
    _, returns, rng = _weeks(n_weeks=6, n_symbols=12)
    returns[2, :4] = np.nan
    shuffled = fm.permuted_returns(returns, rng)
    assert (np.isnan(shuffled) == np.isnan(returns)).all() and not np.array_equal(shuffled[0], returns[0])
    for w in range(6):
        assert sorted(shuffled[w][np.isfinite(shuffled[w])]) == sorted(returns[w][np.isfinite(returns[w])])


def test_too_few_evaluation_weeks_give_no_statistic():
    candidate, returns, _ = _weeks(n_weeks=60)
    _, t, _ = fm.directional_t(fm.weekly_ic(fm.residual_ranks(candidate, []), returns), fm.split_weeks(60))
    assert t is None  # 40 evaluation weeks, fewer than MIN_EVALUATION_WEEKS


def test_near_copies_count_as_one_trial():
    rng = np.random.default_rng(9)
    a, b = rng.normal(size=200), rng.normal(size=200)
    series = [a, a + 0.05 * rng.normal(size=200), -a, b, b + 0.05 * rng.normal(size=200), rng.normal(size=200)]
    assert fm.effective_trials(series) == 3 and fm.effective_trials([a]) == 1 and fm.effective_trials([]) == 0


def test_the_overfit_probability_is_high_for_noise_and_low_for_one_true_series():
    rng = np.random.default_rng(1)
    noise = [rng.normal(size=160) for _ in range(40)]
    assert fm.overfit_probability(noise) > 0.3
    real = [rng.normal(size=160) + (0.8 if i == 0 else 0.0) for i in range(40)]
    assert fm.overfit_probability(real) < 0.05
    assert fm.overfit_probability(noise[:1]) is None and 0 <= fm.overfit_probability(noise) <= 1


# --- a run -------------------------------------------------------------------------------------------------------------

def test_propose_approve_search_once_and_count_every_scored_expression(data_dir):  # noqa: F811
    record = ra.submit(KIND, data_dir, payload(), now=NOW)
    rid = record["record_id"]
    assert rid == "MR-20230712-01" and record["checks"]["trials_at_most"] == 53
    assert record["checks"]["cost"]["trials_after"] == record["checks"]["cost"]["trials_now"] + 53
    assert record["checks"]["budget"] == {"quarter": "2023Q3", "used": 0, "limit": 1, "hard": True, "exceeded": False}
    assert record["checks"]["controls_available"] == ["ret_28d", "ret_7d", "vol_28d"]

    done = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    result = ra.detail(KIND, data_dir, rid)["result"]
    counts = result["counts"]
    assert counts["drawn"] == 50 and counts["scored"] + counts["not_scored"] == 50 and counts["scored"] > 30
    assert 1 <= counts["effective"] <= counts["scored"] and counts["survivor_backtests"] == len(result["survivors"]) <= 3
    assert result["verdict"] == ("CANDIDATES_FOR_FORWARD" if result["survivors"] else "NO_CANDIDATE")
    assert result["placebo"]["repeats"] == 20 and 0 < result["placebo"]["p_of_best"] <= 1
    assert result["placebo"]["best_t_median"] <= result["placebo"]["best_t_p95"] <= result["placebo"]["best_t_max"]
    assert 0 <= result["overfit_probability"] <= 1 and result["stat_kind"] == "EXPLORATORY"
    assert result["weeks"]["direction_setting"] + result["weeks"]["evaluation"] == result["weeks"]["total"]
    assert [row["t"] for row in result["top"]] == sorted((row["t"] for row in result["top"]), reverse=True)
    assert result["summary"]["scored"] == counts["scored"] and result["controls_used"] == ["ret_28d", "ret_7d", "vol_28d"]
    for survivor in result["survivors"]:
        assert survivor["p_against_placebo_best"] <= 0.05 and survivor["library_correlation"] < 0.7
        assert survivor["backtest"]["weeks"] == result["weeks"]["evaluation"]

    log = [json.loads(line) for line in (runs.run_dir(data_dir, rid) / "candidates.jsonl").read_text(
        encoding="utf-8").splitlines()]
    assert len(log) == 50 and {row["status"] for row in log} <= {"SCORED", "NOT_SCORED"}
    assert sum(row["status"] == "SCORED" for row in log) == counts["scored"]
    rows = _ledger(data_dir)
    assert len(rows) == 1 and rows[0]["unit_id"] == rid and rows[0]["parameters"]["kind"] == "mining_run"
    assert rows[0]["tests_conducted"] == counts["scored"] + counts["survivor_backtests"]
    assert rows[0]["parameters"]["space_sha256"] == record["spec"]["space_sha256"]
    assert runs.status(data_dir, rid)["trials"] == rows[0]["tests_conducted"]


def test_one_mining_run_a_quarter_is_a_hard_limit(data_dir):  # noqa: F811
    first = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    second = ra.submit(KIND, data_dir, payload(seed=1), now=NOW)["record_id"]
    started = []
    fake = lambda d, kind, rid, *, root=None: started.append(rid) or {"state": "QUEUED"}  # noqa: E731
    ra.approve(KIND, data_dir, first, confirm=first, approved_by="IneffableGS", now=NOW, start=fake)
    with pytest.raises(RecordError) as refused:
        ra.approve(KIND, data_dir, second, confirm=second, approved_by="IneffableGS", now=NOW, start=fake)
    assert refused.value.status == 409 and refused.value.code == "BUDGET" and started == [first]
    assert MINING_RUNS.find(MINING_RUNS.read(data_dir), second)["status"] == "PROPOSED"
    view = ra.view(KIND, data_dir, now=NOW)
    assert view["budget"]["exceeded"] and view["budget"]["hard"] and view["form"]["space_size"] == len(fm.search_space())
    assert view["form"]["fields"] == ["close", "quote_volume"] and len(view["form"]["examples"]) == 6


def test_a_changed_search_space_refuses_to_run_an_approved_protocol(data_dir, monkeypatch):  # noqa: F811
    rid = ra.submit(KIND, data_dir, payload(), now=NOW)["record_id"]
    monkeypatch.setattr(fm, "WINDOWS", (7, 14))  # the code changed after the approval
    done = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "FAILED" and "search space changed" in done["run"]["error"]
    assert _ledger(data_dir) == [] and runs.result(data_dir, rid) is None


def test_genetic_mining_evolves_v2_expressions_within_budget(data_dir):  # noqa: F811
    record = ra.submit(KIND, data_dir, payload(name="gp v2 search", searcher="genetic", generations=3, seed=7), now=NOW)
    rid = record["record_id"]
    assert record["spec"]["searcher"] == "genetic" and record["spec"]["expression_set"] == "v2"
    assert record["spec"]["generations"] == 3

    done = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    result = ra.detail(KIND, data_dir, rid)["result"]
    assert result["searcher"] == "genetic"
    assert result["counts"]["drawn"] == 50 and result["counts"]["scored"] > 20
    assert len(result["evolution"]) >= 2
    assert all(step["best_expression"] for step in result["evolution"])


def test_llm_guided_mining_iterates_with_feedback_and_falls_back_cleanly(data_dir, monkeypatch):  # noqa: F811
    spec = fm.check_spec(payload(searcher="llm_guided", prompt="volume divergence"), today=TODAY, data_dir=data_dir)
    assert spec["searcher"] == "llm_guided" and spec["expression_set"] == "v2"

    class _FakeClient:
        model = "fake-quant-llm"

        def __init__(self):
            self.prompts = []

        async def chat(self, *, system, user, max_tokens=2500, temperature=0.4):
            self.prompts.append(user)
            if len(self.prompts) == 1:
                return json.dumps([
                    {"expression": "ts_corr(close, quote_volume, 14)", "rationale": "volume-price correlation"},
                    {"expression": "invalid_fn(close, 7)", "rationale": "bad syntax test"},
                    {"expression": "cs_zscore(close / delay(close, 7) - 1)", "rationale": "z-scored 7d momentum"},
                ])
            return json.dumps([
                {"expression": "ts_decay_linear(close / delay(close, 14) - 1, 7)", "rationale": "decayed momentum"},
            ])

    client = _FakeClient()
    result, records, log = fm.run_spec(data_dir, "MR-LLM-01", "llm test", spec, "a" * 64, chat_client=client)
    assert result["searcher"] == "llm_guided" and result["llm"]["model"] == "fake-quant-llm"
    assert not result["llm"]["fallback"] and len(result["llm"]["rounds"]) == 3
    assert any("AVOID SYNTAX" in p for p in client.prompts[1:])
    assert any(r.get("rationale") == "volume-price correlation" for r in log)
    assert result["counts"]["drawn"] == 50 and len(records) == 1

    # Fallback when no LLM API key is configured
    import sigforge.intelligence.llm_client as lc

    monkeypatch.setattr(lc, "llm_configured", lambda: False)
    fb_result, _, _ = fm.run_spec(data_dir, "MR-LLM-02", "llm fallback", spec, "b" * 64)
    assert fb_result["llm"]["fallback"] is True and fb_result["counts"]["drawn"] == 50
