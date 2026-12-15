"""Weekly strategy interview: one missing field at a time, no invented factor or window."""

from __future__ import annotations

import asyncio

from sigforge.application.strategy_interview import Catalog, interview, review


def test_a_complete_trend_sentence_is_ready():
    catalog = Catalog(last_monday="2026-12-14")
    out = review(
        [{"role": "user", "content": "u100 价格趋势，回看 28 和 84 天，2024-01-01 到 2025-06-02，名叫双周期趋势"}],
        catalog,
        locale="zh",
    )
    assert out["status"] == "ready"
    assert out["draft"]["rule"] == "trend_sign"
    assert out["draft"]["lookbacks_days"] == [28, 84]
    assert out["draft"]["start"] == "2024-01-01"
    assert out["draft"]["end"] == "2025-06-02"
    assert out["draft"]["name"] == "双周期趋势"
    assert "quantile" not in out["assumptions"]


def test_trend_without_a_window_asks_only_for_that_next():
    out = review([{"role": "user", "content": "做一个趋势策略，回看 28 天"}], Catalog(last_monday="2026-12-14"))
    assert out["status"] == "ask"
    assert out["missing"][0] == "window"
    assert "2024-01-01" not in (out["draft"]["start"], out["draft"]["end"])


def test_follow_up_answers_are_read_and_the_question_is_not():
    out = review(
        [
            {"role": "user", "content": "趋势策略"},
            {"role": "assistant", "content": "例如 2020-01-01 到 2021-01-04，回看 28"},
            {"role": "user", "content": "28 和 84"},
        ],
        Catalog(last_monday="2026-12-14"),
    )
    assert out["draft"]["lookbacks_days"] == [28, 84]
    assert out["draft"]["start"] == ""
    assert out["missing"][0] == "window"


def test_a_library_factor_can_finish_a_cross_section():
    out = review(
        [{"role": "user", "content": "横截面因子多空，因子 funding_8h，做空，0.1，2023-01-02 到 2024-01-08"}],
        Catalog(factors=("funding_8h", "funding_8h_slow"), last_monday="2026-12-14"),
    )
    assert out["status"] == "ready"
    assert out["draft"]["rule"] == "quantile_long_short"
    assert out["draft"]["factor"] == "funding_8h"
    assert out["draft"]["direction"] == "short"
    assert out["draft"]["quantile"] == 0.1


def test_an_unknown_factor_is_not_accepted():
    out = review(
        [{"role": "user", "content": "横截面，因子 NOT_A_FACTOR，2023-01-02 到 2024-01-08"}],
        Catalog(factors=("funding_8h",), last_monday="2026-12-14"),
    )
    assert out["status"] == "ask"
    assert "signal" in out["missing"]
    assert out["draft"]["factor"] == ""


def test_an_end_after_the_last_complete_monday_is_asked_again():
    out = review(
        [{"role": "user", "content": "趋势 28 天 2024-01-01 到 2099-01-01"}],
        Catalog(last_monday="2026-12-14"),
    )
    assert out["status"] == "ask"
    assert out["missing"][0] == "window"
    assert out["draft"]["end"] == ""


def test_a_model_that_claims_ready_cannot_skip_the_window():
    out = review(
        [{"role": "user", "content": "趋势"}],
        Catalog(last_monday="2026-12-14"),
        model={"status": "ready", "question": None, "draft": {"rule": "trend_sign", "lookbacks_days": [28]}},
    )
    assert out["status"] == "ask"
    assert "window" in out["missing"]


def test_interview_without_a_client_stays_on_the_local_questions(tmp_path):
    out = asyncio.run(interview(tmp_path, [{"role": "user", "content": "趋势"}], locale="zh", chat_client=None))
    assert out["mode"] == "rule_fallback"
    assert out["llm_configured"] is False
    assert out["status"] == "ask"
    assert out["question"]
