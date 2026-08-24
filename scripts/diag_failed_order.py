"""Read-only: dump the latest OMS order rows + audit execution attempts."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def main() -> int:
    db = Path("pilot_data/sigforge.db")
    if db.exists():
        conn = sqlite3.connect(db)
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        ]
        for t in tables:
            if "order" in t.lower():
                cols = [
                    r[1] for r in conn.execute(f"PRAGMA table_info({t})")
                ]
                print(f"=== {t} columns: {cols}")
                try:
                    for row in conn.execute(
                        f"SELECT * FROM {t} ORDER BY rowid DESC LIMIT 4"
                    ):
                        print("   ", row)
                except Exception as exc:
                    print("   err", exc)
        conn.close()

    p = Path("pilot_data/audit/audit-2026-08-24.jsonl")
    if p.exists():
        print("=== audit 2026-08-24 execution attempts ===")
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"event": "execution"' in line:
                d = json.loads(line)
                print(json.dumps(d, indent=1, sort_keys=True)[:1600])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
