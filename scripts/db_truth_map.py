"""C4.1 — read-only DB truth map generator (deterministic evidence)."""
from __future__ import annotations

import json
from pathlib import Path

from sigforge.persistence.db_truth import db_truth_map

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    entries = db_truth_map(ROOT / "data")
    out = {
        "generated_at": "2026-09-01",
        "head": __import__("subprocess").run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "entries": entries,
        "counts": {
            env: sum(1 for e in entries if e["environment"] == env)
            for env in ("production", "test", "historical", "other")
        },
    }
    path = ROOT / "docs" / "audits" / "2026-09-01-db-truth-map.json"
    path.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
