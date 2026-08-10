"""Wave H3: alpha decay detection (read-only recommender)."""

from __future__ import annotations

import json

from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
    assess_alpha_decay,
)


def test_breach_recommends_suspend() -> None:
    assessment = assess_alpha_decay(alpha_ref="ob_1", decay=0.8, threshold=0.5)
    assert assessment.breach is True
    assert assessment.recommend_suspend is True
    assert assessment.recommend_retire is False


def test_breach_with_rising_trend_recommends_retire() -> None:
    assessment = assess_alpha_decay(
        alpha_ref="ob_1", decay=0.8, threshold=0.5, trend="rising"
    )
    assert assessment.recommend_retire is True
    assert any("retire" in r for r in assessment.reasons)


def test_no_decay_data_fail_closed() -> None:
    assessment = assess_alpha_decay(alpha_ref="ob_1", decay=None)
    assert assessment.breach is False
    assert assessment.recommend_suspend is False
    assert any("no decay" in r for r in assessment.reasons)


def test_health_state_triggers_suspend_recommendation() -> None:
    assessment = assess_alpha_decay(
        alpha_ref="ob_1", decay=0.1, threshold=0.5, health_state="marginal"
    )
    assert assessment.recommend_suspend is True


def test_cli_alpha_decay_check() -> None:
    from sigforge.cli.main import main as cli_main
    from io import StringIO
    import sys

    buf = StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        rc = cli_main(
            [
                "admin",
                "alpha-decay",
                "check",
                "--alpha-ref",
                "ob_1",
                "--decay",
                "0.8",
                "--threshold",
                "0.5",
                "--trend",
                "rising",
                "--json",
            ]
        )
    finally:
        sys.stdout = old
    assert rc == 0
    payload = json.loads(buf.getvalue())
    assert payload["recommend_retire"] is True
