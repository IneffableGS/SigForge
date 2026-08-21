"""Hard fail-closed authorization gate for scripts/ops drill entrypoints.

An ops drill may only form executable open authority when BOTH hold:
  - environment SIGFORGE_OPS_DRILL=1
  - explicit --approve APPROVE_OPS_DRILL token on the command line
Anything else exits with code 2 BEFORE any intent/order can be formed.
"""

from __future__ import annotations

import os
import sys
from typing import Sequence


OPS_APPROVE_TOKEN = "APPROVE_OPS_DRILL"


def enforce_ops_drill_authorization(argv: Sequence[str] | None = None) -> None:
    argv = list(argv) if argv is not None else sys.argv
    env_ok = os.environ.get("SIGFORGE_OPS_DRILL") == "1"
    token_ok = False
    for i, arg in enumerate(argv):
        if arg == "--approve" and i + 1 < len(argv) and argv[i + 1] == OPS_APPROVE_TOKEN:
            token_ok = True
    if not (env_ok and token_ok):
        print(
            "ops drill blocked: require SIGFORGE_OPS_DRILL=1 AND --approve APPROVE_OPS_DRILL",
            file=sys.stderr,
        )
        raise SystemExit(2)
