"""Post-P5 Production Readiness Audit (data-only, no live execution).

Reads the P5 continuity state and requires exactly 7 qualifying UTC days with
no failed/missing days (no backfill, no fabricated continuity). Writes a
machine-readable audit JSON.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

REQUIRED_QUALIFYING_DAYS = 7


def audit_p5(state: dict[str, Any], *, out_path: Path | None = None) -> dict[str, Any]:
    qualifying = state.get("qualifying_days") or []
    failed = state.get("failed_days") or []
    missing = state.get("missing_days") or []
    if failed or missing:
        verdict = "FAIL_CLOSED"
    elif len(qualifying) == REQUIRED_QUALIFYING_DAYS:
        verdict = "READY"
    else:
        verdict = "INCOMPLETE"
    result = {
        "kind": "post_p5_production_readiness_audit",
        "verdict": verdict,
        "qualifying_count": len(qualifying),
        "required_qualifying_days": REQUIRED_QUALIFYING_DAYS,
        "failed_days": failed,
        "missing_days": missing,
        "note": "P5 continuity must be independently verifier-PASS; this audit is data-only.",
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", default="docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json")
    parser.add_argument("--out", default="docs/audits/2026-08-30-post-p5-production-readiness-audit/audit.json")
    args = parser.parse_args()
    state = json.loads(Path(args.state).read_text(encoding="utf-8"))
    result = audit_p5(state, out_path=Path(args.out))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
