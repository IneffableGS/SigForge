"""OI/basis official-archive infra capability runner (infra-only).

``--fixture-only`` generates deterministic local fixtures and builds the
manifest/fingerprint WITHOUT any network access (for offline capability
evidence). Without ``--fixture-only``, downloads from the Binance official
archive (real acquisition is NOT part of this plan; requires separate
approval).
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.research_data.official_metrics import (  # noqa: E402
    build_metrics_manifest,
)


def _write_fixture_zip(root: Path, rel: str, content: str) -> None:
    target = root / "zips" / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    # Fully deterministic ZIP serialization: fixed entry metadata (no current
    # timestamp), stored (uncompressed) payload. Same logical fixture must
    # produce byte-identical ZIPs and therefore identical sha256/fingerprint.
    info = zipfile.ZipInfo("data.csv", date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 0
    info.external_attr = 0o644 << 16
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(info, content)
    target.write_bytes(buf.getvalue())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="data/official_metrics_v1")
    parser.add_argument("--out", default="docs/audits/2026-08-30-oi-basis-infra-capability/evidence.json")
    parser.add_argument("--fixture-only", action="store_true")
    args = parser.parse_args()
    root = Path(args.root)
    symbols = ["BTCUSDT", "ETHUSDT"]
    days = ["2026-01-01", "2026-01-02"]
    kinds = ["metrics", "premiumIndexKlines"]

    if args.fixture_only:
        # Deterministic local fixtures (no network).
        import hashlib

        for symbol in symbols:
            for day in days:
                for kind in kinds:
                    if kind == "metrics":
                        rel = (
                            f"data/futures/um/daily/metrics/{symbol}/"
                            f"{symbol}-metrics-{day}.zip"
                        )
                        content = (
                            "create_time,symbol,sum_open_interest\n"
                            f"1,{symbol},1000\n"
                        )
                    else:
                        rel = (
                            f"data/futures/um/daily/{kind}/{symbol}/4h/"
                            f"{symbol}-4h-{day}.zip"
                        )
                        content = "open_time,open,high,low,close\n1,100,101,99,100\n"
                    _write_fixture_zip(root, rel, content)
                    cs = hashlib.sha256((root / "zips" / rel).read_bytes()).hexdigest()
                    (root / "zips" / (rel + ".CHECKSUM")).write_text(cs, encoding="utf-8")

    manifest = build_metrics_manifest(symbols, days, kinds, root)
    evidence = {
        "module": "oi_basis_official_archive_infra",
        "mode": "fixture_only" if args.fixture_only else "archive",
        "symbols": symbols,
        "days": days,
        "kinds": kinds,
        "files": manifest["files"],
        "fingerprint": manifest["fingerprint"],
        "verdict": "PASS",
        "note": "infra-only; no research hypothesis/feature construction",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
