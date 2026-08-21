"""Per-UTC-day SHA-256 manifest; immutable once sealed.

``build_day_manifest`` writes atomically (temp file + ``os.replace``) and
refuses to overwrite an existing manifest. ``load_day_manifest`` recomputes the
``manifest_id`` from the body and verifies it, so any tamper fails closed.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def day_manifest_path(root: str | Path, day: datetime) -> Path:
    return Path(root) / "manifests" / f"{day.strftime('%Y-%m-%d')}.json"


def _manifest_id(body: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            {k: v for k, v in body.items() if k != "manifest_id"},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:24]


def build_day_manifest(
    *,
    root: str | Path,
    day: datetime,
    symbols: list[str],
    run_id: str,
    collector_version: str,
) -> dict[str, Any]:
    target = day_manifest_path(root, day)
    if target.exists():
        raise FileExistsError(f"day already sealed: {target}")
    files: dict[str, dict[str, Any]] = {}
    for symbol in sorted(set(symbols)):
        raw = raw_jsonl_path(root, day, symbol)
        csv = normalized_csv_path(root, day, symbol)
        if not raw.exists() or not csv.exists():
            raise FileNotFoundError(
                f"missing day files for {symbol} on {day.date()}: "
                f"raw={raw.exists()}, csv={csv.exists()}"
            )
        files[symbol] = {
            "raw": {
                "path": str(raw),
                "sha256": _sha256(raw),
                "bytes": raw.stat().st_size,
            },
            "csv": {
                "path": str(csv),
                "sha256": _sha256(csv),
                "bytes": csv.stat().st_size,
            },
        }
    body: dict[str, Any] = {
        "protocol": "bookticker-day-manifest-v1",
        "day": day.strftime("%Y-%m-%d"),
        "run_id": run_id,
        "collector_version": collector_version,
        "provider": "binance-official-ws",
        "venue": "binance-usds-m-futures",
        "data_type": "book_ticker",
        "symbols": sorted(set(symbols)),
        "files": files,
        "secret_material_present": False,
    }
    body["manifest_id"] = _manifest_id(body)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, target)
    return body


def load_day_manifest(root: str | Path, day: datetime) -> dict[str, Any]:
    target = day_manifest_path(root, day)
    if not target.exists():
        raise FileNotFoundError(f"day manifest missing: {target}")
    body = json.loads(target.read_text(encoding="utf-8"))
    if _manifest_id(body) != body.get("manifest_id"):
        raise ValueError("day manifest fingerprint mismatch (tampered/partial)")
    return body
