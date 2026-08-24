"""Read-only: dump execution ledger + order/position state for the round-trip."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def main() -> int:
    p = Path("pilot_data/audit/audit-2026-08-24.jsonl")
    if p.exists():
        print("=== execution ledger 2026-08-24 ===")
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"event": "execution"' in line:
                d = json.loads(line)
                r = d.get("result", {})
                print(
                    d.get("timestamp"),
                    "| approval:",
                    d.get("approval_id"),
                    "| success:",
                    r.get("success"),
                    "| order:",
                    r.get("order_id") or r.get("exchange_order_id"),
                    "| fill:",
                    r.get("fill_price"),
                    "| amt:",
                    r.get("amount"),
                    "| fee:",
                    r.get("fee_usdt"),
                )

    db = Path("pilot_data/sigforge.db")
    if db.exists():
        conn = sqlite3.connect(db)
        for t in ("oms_orders",):
            try:
                for row in conn.execute(
                    f"SELECT order_id, symbol, status, exchange_order_id"
                    f" FROM {t} ORDER BY rowid DESC LIMIT 4"
                ):
                    print(t, row)
            except Exception as exc:
                print("err", exc)
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
