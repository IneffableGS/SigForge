"""Skip-flag policy for Execution Truth — Phase 1D BLK-1 (ETAS §3.4)."""

from __future__ import annotations

_HARD_MODES = frozenset({"testnet", "live"})


class SkipFlagsForbiddenError(RuntimeError):
    """Raised when skip-recover/skip-sync is requested on testnet/live."""


def assert_skip_flags_allowed(
    *,
    mode: str,
    skip_recover: bool = False,
    skip_sync: bool = False,
) -> None:
    """Fail-closed: paper/research may skip; testnet/live must not.

    Raises SkipFlagsForbiddenError — callers must abort startup (no warn-and-continue).
    """
    mode_key = str(mode).lower()
    if mode_key not in _HARD_MODES:
        return
    forbidden: list[str] = []
    if skip_recover:
        forbidden.append("skip-recover")
    if skip_sync:
        forbidden.append("skip-sync")
    if not forbidden:
        return
    flags = ", ".join(forbidden)
    raise SkipFlagsForbiddenError(
        f"[TRUTH] {flags} forbidden in mode={mode_key}: "
        "Fail Closed — mandatory Startup Recovery / Sync required"
    )
