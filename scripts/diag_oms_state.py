"""Read-only OMS/ledger state dump (positions/orders/pending approvals)."""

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
            if "position" in t.lower() or "order" in t.lower():
                try:
                    n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                    print(f"oms {t}: rows={n}")
                    cols = [
                        r[1]
                        for r in conn.execute(f"PRAGMA table_info({t})")
                    ]
                    if "position" in t.lower():
                        sel = ", ".join(
                            c
                            for c in cols
                            if c
                            in {
                                "position_id",
                                "symbol",
                                "side",
                                "size",
                                "status",
                                "state",
                                "opened_at",
                                "closed_at",
                            }
                        )
                        for row in conn.execute(
                            f"SELECT {sel or '*'} FROM {t} ORDER BY rowid DESC LIMIT 3"
                        ):
                            print("   ", row)
                except Exception:
                    pass
        conn.close()
    else:
        print("sigforge.db missing")

    p = Path("pilot_data/audit/audit-2026-08-23.jsonl")
    pend = []
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if "pending_approval" in line:
                d = json.loads(line)
                pend.append((d["approval_id"], d["timestamp"]))
    print("pending approval records today:", pend)
    print("(approval validity: 10-minute HITL window per record)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
