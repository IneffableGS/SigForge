"""Gate 2 clock check — local UTC clock offset vs a trusted NTP reference.

Governance semantics under test (Human adjudication 2026-09-15):
  * Gate 2 clock requirement = local UTC clock offset <= 1.0 s relative to a
    trusted NTP/UTC reference.
  * The forward network latency of an HTTP exchange server (e.g. Binance
    ``/fapi/v1/time``) is NOT clock incorrectness and must never be treated as
    clock drift.
  * W32Time ``synchronized`` is a prerequisite / evidence context — it is never
    on its own a PASS criterion.
  * No new gates: no consecutive-pass count, no sample count, no stability
    window, no implicit threshold.

Every test injects the ``w32tm`` seams; no test touches the real clock, the
network or the Windows Time service.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

import sigforge.layer1_data.sources.bookticker.collector as collector_mod
import sigforge.layer1_data.sources.bookticker.utc_drift as utc_drift
from sigforge.layer1_data.sources.bookticker.utc_drift import (
    DRIFT_THRESHOLD_S,
    evaluate_offset,
    parse_stripchart_offset,
    parse_w32time_status,
    run_clock_check,
)

# --- fixtures: raw w32tm output shapes (localized and English) --------------

STATUS_SYNCED_LOCALIZED = """Leap 指示符: 0(无警告)
层次: 4 (次引用 - 与(S)NTP 同步)
精度: -23 (每刻度 119.209ns)
根延迟: 0.0295209s
根分散: 8.0649309s
引用 ID: 0xC61201FF (源 IP:  162.159.200.1)
上次成功同步时间: 2026/9/15 20:26:02
源: time.cloudflare.com,0x9
轮询间隔: 10 (1024s)
"""

STATUS_SYNCED_ENGLISH = """Leap Indicator: 0(no warning)
Stratum: 4 (secondary reference - syncd by (S)NTP)
Precision: -23 (119.209ns per tick)
Root Delay: 0.0295209s
Root Dispersion: 8.0649309s
ReferenceId: 0xA29FC801 (source IP:  162.159.200.1)
Last Successful Sync Time: 2026/9/15 20:26:02
Source: time.cloudflare.com,0x9
Poll Interval: 10 (1024s)
"""

STATUS_UNSYNCHRONIZED = """Leap 指示符: 3(未同步)
层次: 0 (未指定)
精度: -23 (每刻度 119.209ns)
根延迟: 0.2490273s
根分散: 7.7622238s
引用 ID: 0x00000000 (未指定)
上次成功同步时间: 未指定
源: time.cloudflare.com,0x9
轮询间隔: 10 (1024s)
"""

STATUS_LOCAL_CMOS_CLOCK = """Leap 指示符: 3(未同步)
层次: 0 (未指定)
精度: -23 (每刻度 119.209ns)
根延迟: 0.0000000s
根分散: 0.0000000s
引用 ID: 0x00000000 (未指定)
上次成功同步时间: 未指定
源: Local CMOS Clock
轮询间隔: 10 (1024s)
"""


def _status_reader(text: str):
    def _read() -> dict | None:
        return parse_w32time_status(text)

    return _read


def _offset_reader(offset_s: float | None, error: str | None = None):
    def _read(peer: str) -> tuple[float | None, str | None]:
        return offset_s, error

    return _read


# --- Test A — offset within threshold --------------------------------------


def test_A_offset_within_threshold_passes() -> None:
    rec = run_clock_check(
        status_reader=_status_reader(STATUS_SYNCED_LOCALIZED),
        offset_reader=_offset_reader(0.42),
    )
    assert rec["status"] == "PASS"
    assert rec["observed_drift_s"] == 0.42
    assert rec["abs_observed_drift_s"] == 0.42
    assert rec["threshold_s"] == 1.0
    assert rec["reference"] == "time.cloudflare.com"
    assert "checked_at_utc" in rec


def test_A2_evaluate_offset_is_pure_and_symmetric() -> None:
    assert evaluate_offset(0.0)["status"] == "PASS"
    assert evaluate_offset(-0.999)["status"] == "PASS"
    assert evaluate_offset(1.0)["status"] == "PASS"  # boundary is inclusive
    assert evaluate_offset(-1.0)["status"] == "PASS"


# --- Test B — offset beyond threshold --------------------------------------


def test_B_offset_beyond_threshold_fails() -> None:
    rec = run_clock_check(
        status_reader=_status_reader(STATUS_SYNCED_ENGLISH),
        offset_reader=_offset_reader(-1.75),
    )
    assert rec["status"] == "FAIL"
    assert rec["observed_drift_s"] == -1.75
    assert rec["abs_observed_drift_s"] == 1.75
    assert rec["threshold_s"] == 1.0


def test_B2_evaluate_offset_bounds_are_strict() -> None:
    assert evaluate_offset(1.000001)["status"] == "FAIL"
    assert evaluate_offset(-1.000001)["status"] == "FAIL"


# --- Test C — network latency must not become clock drift ------------------


def test_C_high_network_latency_does_not_become_clock_drift() -> None:
    """A high RTT / root-delay / dispersion must not flip a correct clock to FAIL."""

    high_latency_status = STATUS_SYNCED_LOCALIZED.replace(
        "根延迟: 0.0295209s", "根延迟: 3.5000000s"
    ).replace("根分散: 8.0649309s", "根分散: 19.5000000s")
    rec = run_clock_check(
        status_reader=_status_reader(high_latency_status),
        offset_reader=_offset_reader(0.31),
    )
    assert rec["status"] == "PASS"
    assert rec["observed_drift_s"] == 0.31
    # latency data is recorded for audit only
    assert rec["prerequisite"]["root_delay_s"] == 3.5
    assert rec["prerequisite"]["root_dispersion_s"] == 19.5


def test_C2_offset_alone_decides_even_when_latency_is_larger_than_offset() -> None:
    """Regression guard for the old bug: observed must be the offset, not offset-RTT."""

    rec = run_clock_check(
        status_reader=_status_reader(STATUS_SYNCED_LOCALIZED),
        offset_reader=_offset_reader(0.50),
    )
    # The old (non-compliant) implementation reported -(forward latency) mixed in.
    assert rec["observed_drift_s"] == 0.50
    assert rec["status"] == "PASS"


# --- Test D — W32Time prerequisite -----------------------------------------


def test_D_prerequisite_unsynchronized_fails_closed() -> None:
    called = {"offset": False}

    def _offset_reader(peer: str):
        called["offset"] = True
        return 0.0, None

    rec = run_clock_check(
        status_reader=_status_reader(STATUS_UNSYNCHRONIZED),
        offset_reader=_offset_reader,
    )
    assert rec["status"] == "UNKNOWN"
    assert rec["status"] != "PASS"
    assert rec["reason"] == "PREREQUISITE_NOT_SYNCHRONIZED"
    assert called["offset"] is False


def test_D2_local_cmos_clock_is_not_a_synchronized_prerequisite() -> None:
    rec = run_clock_check(
        status_reader=_status_reader(STATUS_LOCAL_CMOS_CLOCK),
        offset_reader=_offset_reader(0.0),
    )
    assert rec["status"] == "UNKNOWN"
    assert rec["prerequisite"]["synchronized"] is False


def test_D3_prerequisite_alone_is_not_a_pass() -> None:
    """Synchronized prerequisite + unmeasurable offset must NOT be PASS."""

    rec = run_clock_check(
        status_reader=_status_reader(STATUS_SYNCED_LOCALIZED),
        offset_reader=_offset_reader(None, "0x800705B4"),
    )
    assert rec["status"] == "UNKNOWN"
    assert rec["status"] != "PASS"
    assert rec["reason"] == "NTP_OFFSET_UNMEASURABLE"
    assert rec["measurement"]["error"] == "0x800705B4"


def test_D4_unparseable_status_fails_closed() -> None:
    rec = run_clock_check(
        status_reader=lambda: None,
        offset_reader=_offset_reader(0.0),
    )
    assert rec["status"] == "UNKNOWN"
    assert rec["reason"] == "W32TIME_STATUS_UNREADABLE"


def test_D5_prerequisite_fields_are_audited() -> None:
    rec = run_clock_check(
        status_reader=_status_reader(STATUS_SYNCED_LOCALIZED),
        offset_reader=_offset_reader(0.2),
    )
    pre = rec["prerequisite"]
    assert pre["synchronized"] is True
    assert pre["leap_indicator"] == 0
    assert pre["stratum"] == 4
    assert pre["source"] == "time.cloudflare.com,0x9"


# --- Test E — no Binance HTTP semantics ------------------------------------


def test_E_no_binance_http_clock_reference() -> None:
    module = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "sigforge"
        / "layer1_data"
        / "sources"
        / "bookticker"
        / "utc_drift.py"
    )
    body = module.read_text(encoding="utf-8")
    assert "fapi" not in body
    assert "binance" not in body.lower()
    assert "SERVER_TIME_URL" not in body
    assert "urllib" not in body
    assert "fetch_binance_server_time_ms" not in body


def test_E2_check_runs_without_network_or_clock(tmp_path) -> None:
    """The whole verdict is derivable from injected w32tm output alone."""

    rec = run_clock_check(
        status_reader=_status_reader(STATUS_SYNCED_ENGLISH),
        offset_reader=_offset_reader(-0.6),
    )
    assert set(rec) >= {
        "clock_check",
        "checked_at_utc",
        "reference",
        "observed_drift_s",
        "abs_observed_drift_s",
        "threshold_s",
        "status",
        "prerequisite",
        "measurement",
    }


# --- parser unit tests ------------------------------------------------------


def test_parse_w32time_status_localized_and_english_agree() -> None:
    zh = parse_w32time_status(STATUS_SYNCED_LOCALIZED)
    en = parse_w32time_status(STATUS_SYNCED_ENGLISH)
    assert zh is not None and en is not None
    assert zh["leap_indicator"] == en["leap_indicator"] == 0
    assert zh["stratum"] == en["stratum"] == 4
    assert zh["source"] == en["source"] == "time.cloudflare.com,0x9"
    assert zh["source_is_local_clock"] is False


def test_parse_w32time_status_local_clock_detected() -> None:
    parsed = parse_w32time_status(STATUS_LOCAL_CMOS_CLOCK)
    assert parsed is not None
    assert parsed["source_is_local_clock"] is True


def test_parse_w32time_status_truncated_output_is_none() -> None:
    assert parse_w32time_status("") is None
    assert parse_w32time_status("Leap Indicator: 0") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("20:24:46, +00.0610821s", 0.0610821),
        ("20:24:49, +00.0057245s", 0.0057245),
        ("20:24:53, -00.0006369s", -0.0006369),
        ("20:24:55, +00.0122381s", 0.0122381),
    ],
)
def test_parse_stripchart_offset_values(raw: str, expected: float) -> None:
    offset, error = parse_stripchart_offset(raw)
    assert error is None
    assert offset == pytest.approx(expected, abs=1e-9)


def test_parse_stripchart_offset_timeout_is_error() -> None:
    offset, error = parse_stripchart_offset("20:25:00, 错误: 0x800705B4")
    assert offset is None
    assert error == "0x800705B4"


def test_parse_stripchart_offset_ignores_header_lines() -> None:
    text = (
        "正在跟踪 time.cloudflare.com [162.159.200.1:123]。\n"
        "正在收集 1 个示例。\n"
        "当前时间是 2026/9/15 20:24:28。\n"
        "20:24:28, -00.1039091s\n"
    )
    offset, error = parse_stripchart_offset(text)
    assert error is None
    assert offset == pytest.approx(-0.1039091, abs=1e-9)


def test_threshold_constant_is_one_second() -> None:
    assert DRIFT_THRESHOLD_S == 1.0


def test_read_w32time_status_invokes_query_status(monkeypatch) -> None:
    import subprocess

    seen: list[list[str]] = []

    def _fake_run(args, **kwargs):
        seen.append(list(args))
        return subprocess.CompletedProcess(
            args, 0, stdout=STATUS_SYNCED_LOCALIZED.encode("utf-8"), stderr=b""
        )

    monkeypatch.setattr(subprocess, "run", _fake_run)
    parsed = utc_drift.read_w32time_status()
    assert seen and seen[0][1:] == ["/query", "/status"]
    assert parsed is not None and parsed["source"] == "time.cloudflare.com,0x9"


def test_measure_ntp_offset_invokes_stripchart(monkeypatch) -> None:
    import subprocess

    seen: list[list[str]] = []

    def _fake_run(args, **kwargs):
        seen.append(list(args))
        return subprocess.CompletedProcess(
            args, 0, stdout="20:24:46, +00.0610821s\n".encode("utf-8"), stderr=b""
        )

    monkeypatch.setattr(subprocess, "run", _fake_run)
    offset, error = utc_drift.measure_ntp_offset("time.cloudflare.com")
    assert error is None
    assert offset == pytest.approx(0.0610821, abs=1e-9)
    assert seen[0][1] == "/stripchart"
    assert seen[0][2] == "/computer:time.cloudflare.com"
    assert seen[0][3] == "/samples:1"
    assert seen[0][4] == "/dataonly"


def test_w32tm_binary_missing_fails_closed(monkeypatch) -> None:
    import subprocess

    def _fake_run(args, **kwargs):
        raise FileNotFoundError("w32tm not found")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    rec = utc_drift.run_clock_check()
    assert rec["status"] == "UNKNOWN"
    assert rec["reason"] == "W32TIME_STATUS_UNREADABLE"


def test_unsafe_peer_is_rejected(monkeypatch) -> None:
    hostile = STATUS_SYNCED_LOCALIZED.replace(
        "源: time.cloudflare.com,0x9", "源: bad peer; rm -rf /"
    )
    rec = run_clock_check(
        status_reader=lambda: parse_w32time_status(hostile),
        offset_reader=_offset_reader(0.1),
    )
    assert rec["status"] == "UNKNOWN"
    assert rec["reason"] == "NTP_PEER_INVALID"


# --- collector integration (fail-closed preserved) -------------------------


def _expect_collector_block(tmp_path, monkeypatch, record) -> None:
    from sigforge.layer1_data.sources.bookticker.collector import run_collector

    monkeypatch.setattr(collector_mod, "run_clock_check", lambda **_: record)
    with pytest.raises(RuntimeError, match="UTC clock check failed"):
        asyncio.run(
            run_collector(
                symbols=["BTCUSDT"],
                root=tmp_path,
                utc_clock_check=True,
                max_seconds=1.0,
            )
        )


def test_collector_refuses_start_on_clock_fail(tmp_path, monkeypatch) -> None:
    _expect_collector_block(
        tmp_path,
        monkeypatch,
        {"clock_check": "UTC_OFFSET_CHECK", "status": "FAIL", "observed_drift_s": 3.0},
    )


def test_collector_refuses_start_on_clock_unknown(tmp_path, monkeypatch) -> None:
    _expect_collector_block(
        tmp_path,
        monkeypatch,
        {
            "clock_check": "UTC_OFFSET_CHECK",
            "status": "UNKNOWN",
            "reason": "PREREQUISITE_NOT_SYNCHRONIZED",
            "observed_drift_s": None,
        },
    )
