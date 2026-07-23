#!/usr/bin/env python3
"""Regenerate read-only Soak Dashboard (ops-only; no trading)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.ops.dashboard import write_dashboard  # noqa: E402


def main() -> int:
    paths = write_dashboard()
    print(json.dumps({k: str(v) for k, v in paths.items()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
