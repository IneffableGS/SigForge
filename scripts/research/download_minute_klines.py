"""Download the one-minute bars a declared study spec names (owner 2026-11-13, CHG-2026-11-076). Resumable.

Reads the spec's ``data`` section: the symbols (primary and descriptive), the warm-up start and the last entry
day. For every symbol and month in that range it takes the monthly 1m kline file of Binance Data Vision (sha256
checked against its ``.CHECKSUM``) and stores the well-formed bars in
``<data>/research/studies/minute_klines.db``. Every file asked for is recorded, so a second run asks only for
what is still missing. A month Data Vision does not have for a symbol (before its listing) is recorded as such.

It reads prices and writes them to the store; it computes nothing from them.

Usage:
    python scripts/research/download_minute_klines.py --spec config/research/studies/<spec>.json [--data-dir data]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer1_data.sources import vision_minute_klines as vm
from sigforge.layer1_data.sources.binance_vision import kline_file_url
from sigforge.layer1_data.sources.vision_download import download, http_get, open_db

OUT = Path("research") / "studies"
Get = Callable[[str], tuple[int, bytes]]


def wanted(spec: dict) -> dict[str, list[str]]:
    """symbol -> the months to hold, from the spec's data section."""
    data = spec["data"]
    out: dict[str, list[str]] = {}
    for symbol in data["primary"]["symbols"]:  # from the warm-up start: the indicators need history before an entry
        out[symbol] = vm.months(data["warmup_start"], data["primary"]["last_entry"])
    block = data.get("descriptive") or {}
    for symbol in block.get("symbols") or []:  # from its own first month; earlier months do not exist
        out[symbol] = vm.months(block["first_entry"], block["last_entry"])
    return out


def run(data_dir: Path, spec: dict, *, workers: int = 6, get: Get = http_get) -> dict:
    started = datetime.now(timezone.utc)
    store = open_db(data_dir / OUT / vm.STORE, vm.SCHEMA)
    plan = wanted(spec)
    done = {(s, p) for s, p in store.execute("SELECT symbol, period FROM files")}
    jobs = {kline_file_url("um", s, "1m", m): (s, m) for s, ms in plan.items() for m in ms if (s, m) not in done}

    def save(key, body):
        rows = vm.parse_klines_1m(body, key[0])
        kept = [r for r in rows if vm.well_formed(r)]
        store.executemany("INSERT OR REPLACE INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", kept)
        store.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?)",
                      (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows), len(kept), len(rows) - len(kept)))
        store.commit()

    step = download(jobs, workers, save, "minute klines", get)
    store.executemany("INSERT OR IGNORE INTO files VALUES (?, ?, NULL, 0, 0, 0)", [(s, p) for s, p in step["missing"]])
    store.commit()
    per_symbol = {}
    for symbol in plan:
        count, first, last = store.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM klines_1m WHERE symbol = ?",
                                           (symbol,)).fetchone()
        files, malformed = store.execute("SELECT COUNT(*), COALESCE(SUM(malformed), 0) FROM files WHERE symbol = ? "
                                         "AND sha256 IS NOT NULL", (symbol,)).fetchone()
        per_symbol[symbol] = {
            "months_wanted": len(plan[symbol]), "files": files, "bars": count, "malformed_left_out": int(malformed),
            "first_utc": datetime.fromtimestamp(first / 1000, tz=timezone.utc).isoformat() if first else None,
            "last_utc": datetime.fromtimestamp(last / 1000, tz=timezone.utc).isoformat() if last else None}
    store.close()
    report = {"started_utc": started.isoformat(), "finished_utc": datetime.now(timezone.utc).isoformat(),
              "asked": len(jobs), "missing": len(step["missing"]), "errors": len(step["errors"]),
              "symbols": per_symbol, "store": (data_dir / OUT / vm.STORE).as_posix()}
    (data_dir / OUT / "minute_klines_status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", required=True)
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args(argv)
    from sigforge.core.config.proxy import apply_data_proxy
    from sigforge.core.config.settings import load_sigforge_settings

    apply_data_proxy(load_sigforge_settings("config"))
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    report = run(Path(args.data_dir), spec, workers=args.workers)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if not report["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
