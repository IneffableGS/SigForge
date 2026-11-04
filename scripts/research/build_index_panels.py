"""Build the crypto 20 index factor panels (daily and weekly; research only, CHG-2026-11-013).

Reads the index contract (data/universe/binance_index20_v1.json) and the daily bars of
scripts/research/build_crypto_index.py (data/research/crypto_index/daily_bars.db); writes
data/research/crypto_index/factor_panel_index20_1d.db (forward horizon "1d") and
factor_panel_index20_1w.db (Mondays, forward horizon "1w") in the FactorPanelStore schema,
so ``factor_screen.load_panel_factor`` and the research gates read them like the v2 panels.

Usage:
    python scripts/research/build_index_panels.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, to_pair
from sigforge.layer2_factor.index_panels import build_daily_panel, build_weekly_panel, panel_rows
from sigforge.layer2_factor.store import FactorPanelStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    contract = load_index_contract(data / CONTRACT_RELPATH)
    members = {month: [to_pair(s) for s in view.members] for month, view in contract.months.items()}
    wanted = {s for syms in members.values() for s in syms}
    bars: dict[str, dict[str, tuple[float, float]]] = {}
    root = data / "research" / "crypto_index"
    with sqlite3.connect(f"file:{(root / 'daily_bars.db').as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, close, qv in conn.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
            pair = to_pair(sym)
            if pair in wanted:
                bars.setdefault(pair, {})[day] = (close, qv)
    start = f"{min(contract.months)}-01"
    end = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "contract": contract.fingerprint,
              "start": start, "end": end, "panels": {}}
    for name, builder, horizon in (("1d", build_daily_panel, "1d"), ("1w", build_weekly_panel, "1w")):
        factors, forwards = builder(members, bars, start=start, end=end)
        path = root / f"factor_panel_index20_{name}.db"
        if path.exists():
            path.unlink()  # rebuilt from the contract every time: membership history may be regenerated
        factor_rows, forward_rows = panel_rows(factors, forwards, horizon=horizon)
        FactorPanelStore(path).upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
        report["panels"][name] = {"path": path.as_posix(), "timestamps": len(forwards),
                                  "factor_rows": len(factor_rows), "forward_rows": len(forward_rows),
                                  "first": min(forwards) if forwards else None,
                                  "last": max(forwards) if forwards else None}
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    report["errors"] = []
    (root / "panels_status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
