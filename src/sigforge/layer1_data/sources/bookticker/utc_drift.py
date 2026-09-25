"""Gate 2 clock correctness check — local UTC clock offset vs a trusted reference.

Governance semantics (Human adjudication 2026-09-15):

    Gate 2 clock requirement = local UTC clock offset <= 1.0 second relative to a
    trusted NTP/UTC reference.

The forward network latency of an *exchange* HTTP request is not clock
incorrectness: it must never be reported, or treated, as clock drift. An earlier
implementation sampled the local clock before an HTTPS request and compared it
with the exchange server's response timestamp, so the request's forward latency
entered the measured value (``observed = clock_offset - forward_latency``) and a
correct local clock could be failed purely because the network was slow. That
mechanism is removed.

Measurement path implemented here::

    W32Time/NTP synchronized prerequisite     (evidence context, never a PASS criterion)
        -> trusted NTP offset measurement     (Windows Time Service, NTP exchange)
        -> local UTC clock offset [s]
        -> abs(offset) <= threshold
        -> PASS / FAIL

The offset is obtained from the operating system's own NTP client
(``w32tm /stripchart ... /dataonly``), whose value is computed from a full NTP
exchange and therefore does not contain the caller's HTTP request latency. The
gateway state (leap indicator, stratum, active source, root delay, root
dispersion) is recorded as audit evidence; RTT-like quantities are **not** part
of the verdict.

Fail-closed rules: a missing tool, unreadable output, unmet prerequisite,
unparseable offset or a NTP error code yields ``status = UNKNOWN`` — never
``PASS`` and never a silent default. Only a measured ``abs(offset) <= threshold``
is ``PASS``. No additional gate is introduced (no consecutive-pass count, no
sample count, no stability window, no implicit threshold).

This module performs no filesystem writes and no HTTP requests.
"""

from __future__ import annotations

import re
import subprocess
from datetime import datetime, timezone
from typing import Any, Callable

# Governance threshold. Pinned by config/governance.yaml and recorded per unit in
# config/research/bbo_cd_collector.json; the governance `config_invariant` check
# fails if this constant and either record disagree.
DRIFT_THRESHOLD_S = 1.0

CLOCK_CHECK_ID = "UTC_OFFSET_CHECK"

W32TM_EXE = "w32tm"
STRIPCHART_SAMPLES = 1
COMMAND_TIMEOUT_S = 20.0

# Sources Windows reports when the clock is *not* disciplined by an NTP peer.
# These literals are emitted by the OS even on localized builds.
LOCAL_CLOCK_MARKERS = ("local cmos clock", "free-running system clock")

REASON_STATUS_UNREADABLE = "W32TIME_STATUS_UNREADABLE"
REASON_PREREQUISITE = "PREREQUISITE_NOT_SYNCHRONIZED"
REASON_OFFSET_UNMEASURABLE = "NTP_OFFSET_UNMEASURABLE"
REASON_INVALID_PEER = "NTP_PEER_INVALID"

_FLOAT_RE = re.compile(r"[-+]?\d+\.\d+")
_INT_RE = re.compile(r"\d+")
_OFFSET_RE = re.compile(r"([-+])(\d+)\.(\d+)s")
_ERROR_RE = re.compile(r"0[xX][0-9A-Fa-f]{8}")
_PEER_RE = re.compile(r"^[A-Za-z0-9._:-]+$")


def _iso(epoch_s: float) -> str:
    return datetime.fromtimestamp(epoch_s, tz=timezone.utc).isoformat()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode(raw: bytes) -> str:
    """Decode tool output without ever dropping ASCII bytes.

    ``w32tm`` emits localized text; labels may be unreadable under a mismatched
    code page, but the field structure, hostnames, numbers and error codes are
    ASCII and must survive. The ladder ends in ``latin-1``, which cannot fail and
    preserves one byte per character.
    """
    for encoding in ("utf-8", "cp936", "latin-1"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("latin-1", errors="replace")


def parse_w32time_status(text: str) -> dict[str, Any] | None:
    """Parse ``w32tm /query /status`` output by field position.

    ``w32tm`` prints the same nine fields in the same order on every locale:

        1 leap indicator | 2 stratum | 3 precision | 4 root delay
        5 root dispersion | 6 reference id | 7 last successful sync
        8 source | 9 poll interval

    Only the fields needed for the prerequisite and the audit record are kept.
    Any deviation from that shape fails closed (``None``).
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 9:
        return None

    leap = _INT_RE.search(lines[0])
    stratum = _INT_RE.search(lines[1])
    root_delay = _FLOAT_RE.search(lines[3])
    root_dispersion = _FLOAT_RE.search(lines[4])
    if leap is None or stratum is None:
        return None

    last_sync = lines[6].split(":", 1)[1].strip() if ":" in lines[6] else ""
    source = lines[7].split(":", 1)[1].strip() if ":" in lines[7] else ""
    if not source:
        return None

    lowered = source.lower()
    return {
        "leap_indicator": int(leap.group()),
        "stratum": int(stratum.group()),
        "root_delay_s": float(root_delay.group()) if root_delay else None,
        "root_dispersion_s": float(root_dispersion.group())
        if root_dispersion
        else None,
        "last_successful_sync": last_sync or None,
        "source": source,
        "source_is_local_clock": any(m in lowered for m in LOCAL_CLOCK_MARKERS),
    }


def parse_stripchart_offset(text: str) -> tuple[float | None, str | None]:
    """Extract the NTP offset (seconds) from ``w32tm /stripchart`` output.

    Returns ``(offset_s, None)`` on a real sample, ``(None, error_code)`` when the
    tool reported an error (e.g. ``0x800705B4`` timeout), and ``(None, None)``
    when no usable line was present. The latter two both fail closed upstream.
    """
    match = _OFFSET_RE.search(text)
    if match is not None:
        sign = -1.0 if match.group(1) == "-" else 1.0
        return sign * float(f"{match.group(2)}.{match.group(3)}"), None
    error = _ERROR_RE.search(text)
    if error is not None:
        return None, error.group().upper().replace("0X", "0x")
    return None, None


def _unknown(
    *,
    threshold_s: float,
    reason: str,
    prerequisite: dict[str, Any] | None,
    reference: str | None,
    measurement: dict[str, Any],
) -> dict[str, Any]:
    return {
        "clock_check": CLOCK_CHECK_ID,
        "checked_at_utc": _now_iso(),
        "reference": reference,
        "observed_drift_s": None,
        "abs_observed_drift_s": None,
        "threshold_s": threshold_s,
        "status": "UNKNOWN",
        "reason": reason,
        "prerequisite": prerequisite,
        "measurement": measurement,
    }


def evaluate_offset(
    offset_s: float, threshold_s: float = DRIFT_THRESHOLD_S
) -> dict[str, Any]:
    """Pure verdict: ``PASS`` iff ``abs(offset) <= threshold`` (inclusive)."""
    value = float(offset_s)
    return {
        "clock_check": CLOCK_CHECK_ID,
        "checked_at_utc": _now_iso(),
        "reference": None,
        "observed_drift_s": value,
        "abs_observed_drift_s": abs(value),
        "threshold_s": threshold_s,
        "status": "PASS" if abs(value) <= threshold_s else "FAIL",
        "reason": None,
        "prerequisite": None,
        "measurement": None,
    }


def _run_w32tm(args: list[str], timeout_s: float = COMMAND_TIMEOUT_S) -> str | None:
    """Run a read-only ``w32tm`` query; ``None`` on any failure (fail-closed)."""
    try:
        proc = subprocess.run(
            [W32TM_EXE, *args],
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return _decode(proc.stdout or b"") + _decode(proc.stderr or b"")


def read_w32time_status() -> dict[str, Any] | None:
    """Read and parse the Windows Time Service synchronization status."""
    text = _run_w32tm(["/query", "/status"])
    if text is None:
        return None
    return parse_w32time_status(text)


def measure_ntp_offset(peer: str) -> tuple[float | None, str | None]:
    """Measure the local clock offset against one NTP peer (full NTP exchange)."""
    if not _PEER_RE.match(peer):
        return None, None
    text = _run_w32tm(
        [
            "/stripchart",
            f"/computer:{peer}",
            f"/samples:{STRIPCHART_SAMPLES}",
            "/dataonly",
        ]
    )
    if text is None:
        return None, None
    return parse_stripchart_offset(text)


def run_clock_check(
    *,
    threshold_s: float = DRIFT_THRESHOLD_S,
    status_reader: Callable[[], dict[str, Any] | None] | None = None,
    offset_reader: Callable[[str], tuple[float | None, str | None]] | None = None,
) -> dict[str, Any]:
    """Gate 2 clock verdict: NTP prerequisite -> offset -> ``abs(offset) <= 1.0``.

    ``status_reader`` / ``offset_reader`` are injection seams; the defaults run
    the read-only Windows Time Service queries.
    """
    read_status = status_reader or read_w32time_status
    read_offset = offset_reader or measure_ntp_offset

    status = read_status()
    measurement: dict[str, Any] = {
        "command": "w32tm /stripchart /computer:<peer> /samples:1 /dataonly",
        "samples": STRIPCHART_SAMPLES,
        "error": None,
    }
    if not status:
        return _unknown(
            threshold_s=threshold_s,
            reason=REASON_STATUS_UNREADABLE,
            prerequisite=None,
            reference=None,
            measurement=measurement,
        )

    synchronized = (
        status["leap_indicator"] == 0
        and status["stratum"] > 0
        and not status["source_is_local_clock"]
    )
    prerequisite = {
        "synchronized": synchronized,
        "leap_indicator": status["leap_indicator"],
        "stratum": status["stratum"],
        "source": status["source"],
        "root_delay_s": status["root_delay_s"],
        "root_dispersion_s": status["root_dispersion_s"],
        "last_successful_sync": status["last_successful_sync"],
    }
    if not synchronized:
        # The prerequisite is evidence context, never a substitute for a verdict.
        return _unknown(
            threshold_s=threshold_s,
            reason=REASON_PREREQUISITE,
            prerequisite=prerequisite,
            reference=status["source"].split(",")[0].strip() or None,
            measurement=measurement,
        )

    peer = status["source"].split(",")[0].strip()
    if not _PEER_RE.match(peer):
        return _unknown(
            threshold_s=threshold_s,
            reason=REASON_INVALID_PEER,
            prerequisite=prerequisite,
            reference=status["source"],
            measurement=measurement,
        )

    offset, error = read_offset(peer)
    measurement["peer"] = peer
    measurement["error"] = error
    if offset is None:
        return _unknown(
            threshold_s=threshold_s,
            reason=REASON_OFFSET_UNMEASURABLE,
            prerequisite=prerequisite,
            reference=peer,
            measurement=measurement,
        )

    record = evaluate_offset(offset, threshold_s)
    record["reference"] = peer
    record["prerequisite"] = prerequisite
    record["measurement"] = measurement
    return record
