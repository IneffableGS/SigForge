"""G3-R recovery resilience: venue-error classification and bounded retry policy.

RCA (2026-08-08): after a Windows reboot, the NSSM service auto-starts
serve-trading ~17s after boot while the user-space VPN (Meta Tunnel / mihomo)
only becomes ready ~7 minutes later. The startup-recovery signed request then
egresses via a non-whitelisted path and Binance rejects it with -2015; because
``ExecutionTruthStartup`` had no retry, the runtime stayed BLOCKED forever.

This module centralizes:
  * ``classify_recovery_error`` -- TRANSIENT_NETWORK / AUTH_OR_PERMISSION /
    UNKNOWN (the Binance -2015 response does not distinguish auth vs IP vs
    permission, so it is classified as AUTH_OR_PERMISSION with a LIMITED
    confirmation budget; the G3 IP-restriction case is then recovered by the
    controlled self-healing worker).
  * bounded retry schedules -- never infinite.
  * the controlled self-healing policy (min interval, max attempts per hour).

Fail-closed semantics are unchanged: any final failure still leaves
``truth_verified=false`` / ``opens_blocked=true``.
"""

from __future__ import annotations

from enum import StrEnum


class RecoveryErrorClass(StrEnum):
    """Venue recovery error classes (G3-R)."""

    TRANSIENT_NETWORK = "transient_network"
    AUTH_OR_PERMISSION = "auth_or_permission"
    UNKNOWN = "unknown"


# Startup recovery retry schedule (seconds between attempts). Bounded to 6
# retries after the initial attempt (7 reconciliation attempts total). Total
# coverage 5+15+30+60+120+180 = 410s (~7 min), sized to cover the observed
# Meta Tunnel boot-race window.
STARTUP_RETRY_SCHEDULE_SEC: tuple[int, ...] = (5, 15, 30, 60, 120, 180)

# AUTH_OR_PERMISSION gets a limited confirmation budget (never infinite):
# initial attempt + 2 confirmation retries.
AUTH_RETRY_MAX_ATTEMPTS = 3

# Controlled self-healing policy for a failed truth reconciliation.
HEAL_MIN_INTERVAL_SEC = 300  # at least 5 minutes between attempts
HEAL_MAX_PER_HOUR = 3        # at most 3 attempts per rolling hour

_AUTH_MARKERS = (
    "-2015",
    "invalid api-key",
    "invalid apikey",
    "api-key, ip, or permissions",
    "authenticationerror",
    "permission denied",
    "-2014",
    "-2008",
    "signature",
)

_NETWORK_MARKERS = (
    "timeout",
    "timed out",
    "connection",
    "disconnect",
    "dns",
    "name resolution",
    "econnrefused",
    "econnreset",
    "network is unreachable",
    "socket",
    "rate limit",
    "ratelimit",
    "429",
    "-1001",
    "-1003",
    "-1021",
    "temporary",
    "unavailable",
    "http error 5",
)


def classify_recovery_error(exc: BaseException | None) -> RecoveryErrorClass:
    """Classify a startup-recovery venue error for the retry policy.

    Authentication/permission markers take precedence (a response-based
    rejection, not a transport failure). Transport/DNS/timeout markers map to
    TRANSIENT_NETWORK. Anything else is UNKNOWN (still retried with the full
    bounded schedule).
    """

    if exc is None:
        return RecoveryErrorClass.UNKNOWN
    text = f"{type(exc).__name__}: {exc}".lower()
    if any(marker in text for marker in _AUTH_MARKERS):
        return RecoveryErrorClass.AUTH_OR_PERMISSION
    if isinstance(exc, (TimeoutError, ConnectionError)) or any(
        marker in text for marker in _NETWORK_MARKERS
    ):
        return RecoveryErrorClass.TRANSIENT_NETWORK
    return RecoveryErrorClass.UNKNOWN


def retry_delays_for(error_class: RecoveryErrorClass) -> tuple[int, ...]:
    """Return the inter-attempt delays (attempt 1 -> 2, ...) for a class."""

    if error_class is RecoveryErrorClass.AUTH_OR_PERMISSION:
        return STARTUP_RETRY_SCHEDULE_SEC[: AUTH_RETRY_MAX_ATTEMPTS - 1]
    return STARTUP_RETRY_SCHEDULE_SEC


def max_attempts_for(error_class: RecoveryErrorClass) -> int:
    """Return the total attempt budget (initial + retries) for a class."""

    return len(retry_delays_for(error_class)) + 1
