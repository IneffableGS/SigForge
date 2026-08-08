"""Serve-trading process exit-code contract (F-6).

Stable, auditable process exit codes for the NSSM-managed trading runtime so
that NSSM ``AppExit`` can distinguish fail-closed refusals (no restart loop)
from genuine crashes (auto-restart). Do NOT renumber: the NSSM AppExit
mapping in ``scripts/ops/install_service.ps1`` depends on these exact values.

Contract:
    0  OK               -- normal / controlled exit                  (NSSM: Exit)
    1  UNEXPECTED_CRASH -- unhandled exception / abnormal termination
                           (also Python's default unhandled-exception code)
                                                                    (NSSM: Restart)
    2  SAFETY_BLOCK     -- safety / policy / truth fail-closed refusal to
                           start or operate; matches the documented
                           native-recovery convention BLOCKED=2       (NSSM: Exit)
    3  CONFIG_ERROR     -- configuration / environment prevents startup
                                                                    (NSSM: Exit)

Ambiguity note: argparse usage errors exit 2 (``SystemExit``) by convention.
In the service context both SAFETY_BLOCK and CLI misuse mean "do not
auto-restart", so the NSSM mapping stays unambiguous even though the numeric
value is shared with the argparse convention.
"""

from __future__ import annotations

from enum import IntEnum


class ExitCode(IntEnum):
    """Serve-trading process exit codes (stable contract, see module doc)."""

    OK = 0
    UNEXPECTED_CRASH = 1
    SAFETY_BLOCK = 2
    CONFIG_ERROR = 3
