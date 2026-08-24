"""Forward-collector ops alert: exit-code decision + append-only alert log."""

from __future__ import annotations

from sigforge.layer1_data.sources.bookticker.ops_alert import (
    append_alert,
    should_alert,
)


def test_should_alert_only_on_nonzero() -> None:
    assert should_alert(0) is False
    assert should_alert(1) is True
    assert should_alert(2) is True


def test_append_alert_appends_never_truncates(tmp_path) -> None:
    log = tmp_path / "alerts.log"
    append_alert(log, ts="2026-08-24T00:00:00+00:00", exit_code=1, summary="ALERT")
    append_alert(log, ts="2026-08-24T00:05:00+00:00", exit_code=1, summary="ALERT2")
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert "ALERT2" in lines[1]


def test_append_alert_fails_closed_on_missing_dir(tmp_path) -> None:
    import pytest

    from sigforge.layer1_data.sources.bookticker.ops_alert import OpsAlertError

    with pytest.raises(OpsAlertError):
        append_alert(
            tmp_path / "no_such_dir" / "a.log",
            ts="t",
            exit_code=1,
            summary="x",
        )
