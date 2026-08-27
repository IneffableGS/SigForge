"""Reproducible CryptoHFTData source audit (read-only, no downloads of data).

Probes exchange info, symbol coverage, candle manifests, and funding object
existence, then writes a machine-readable evidence JSON.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.research_data.cryptohftdata import CryptoHFTDataSource
from sigforge.research_data.canonical import SYMBOLS_19


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exchange", default="binance_futures")
    p.add_argument("--out", default="docs/audits/2026-08-27-cryptohftdata-source-audit/evidence_live.json")
    p.add_argument("--api-key", default=None, help="optional; defaults to CRYPTOHFTDATA_API_KEY env")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    source = CryptoHFTDataSource(api_key=args.api_key)
    evidence: dict = {
        "audit_script": "scripts/chd_source_audit.py",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "sdk_version": source._chd.__version__,  # noqa: SLF001
        "transport": source.transport,
        "exchange": args.exchange,
        "exchanges": source.list_exchanges(),
        "exchange_info": source.exchange_info(args.exchange),
        "candle_symbol_count": len(source.list_symbols(args.exchange, data_type="candles")),
        "candle_coverage": {},
        "funding_object_probes": {},
    }
    for sym in SYMBOLS_19:
        symbol = f"{sym}USDT"
        cov = source.candle_coverage(symbol, exchange=args.exchange)
        evidence["candle_coverage"][symbol] = {
            "partitions": cov.partitions,
            "first_open_time_ms": cov.first_open_time_ms,
            "last_open_time_ms": cov.last_open_time_ms,
            "gap_count": cov.gap_count,
            "interval": cov.interval,
        }
    # funding object existence at the verified window edges
    for day_hour in ("2026-04-25/00", "2026-08-26/20"):
        key = f"{args.exchange}/{day_hour}/BTCUSDT_mark_price.parquet"
        try:
            frame = source._client._download_single_file(key)  # noqa: SLF001
            evidence["funding_object_probes"][key] = (
                {"exists": True, "rows": 0 if frame is None else len(frame)}
                if frame is not None
                else {"exists": False}
            )
        except Exception as exc:  # noqa: BLE001 - audit records failures
            evidence["funding_object_probes"][key] = {"exists": False, "error": str(exc)[:200]}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8")
    print(f"wrote {out}")
    print("candle symbols:", len(evidence["candle_coverage"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
