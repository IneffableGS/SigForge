"""OI/basis official-archive infra (infra-only; NOT research).

Deterministic download/checksum/manifest/fingerprint for Binance official
futures archives: ``metrics`` (open interest / ratios) and
``premiumIndexKlines`` / ``markPriceKlines`` / ``indexPriceKlines`` (basis
components). Reuses the shared evidence helpers. Fail-closed: missing object,
checksum mismatch, or fetch failure raise. Resume skips verified objects.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterable

from sigforge.research_data.evidence import fingerprint_of, sha256_file

ARCHIVE_BASE = "https://data.binance.vision"
KLINE_INTERVAL = "4h"
KLINE_KINDS = ("premiumIndexKlines", "markPriceKlines", "indexPriceKlines")


def official_metrics_object_key(
    symbol: str,
    day: str,
    kind: str,
    *,
    interval: str = KLINE_INTERVAL,
) -> str:
    if kind == "metrics":
        return f"data/futures/um/daily/metrics/{symbol}/{symbol}-metrics-{day}.zip"
    if kind in KLINE_KINDS:
        return (
            f"data/futures/um/daily/{kind}/{symbol}/{interval}/"
            f"{symbol}-{interval}-{day}.zip"
        )
    raise ValueError(f"unknown archive kind: {kind!r}")


def _urlopen_with_retries(url: str, *, retries: int = 3, base_delay: float = 1.0):
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sigforge-infra"})
            return urllib.request.urlopen(req, timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise
            if exc.code in (429, 500, 502, 503, 504):
                last = exc
                time.sleep(base_delay * attempt)
                continue
            raise
        except Exception as exc:  # noqa: BLE001 - network retry
            last = exc
            time.sleep(base_delay * attempt)
    raise RuntimeError(f"fetch failed after {retries} retries: {url}: {last}")


def fetch_official_archive(
    rel_path: str,
    root: Path,
    *,
    retries: int = 3,
    base_delay: float = 1.0,
) -> Path:
    """Download one official archive zip + CHECKSUM and verify sha256."""
    root = Path(root)
    target = root / "zips" / rel_path
    cs_path = root / "zips" / (rel_path + ".CHECKSUM")
    target.parent.mkdir(parents=True, exist_ok=True)
    cs_path.parent.mkdir(parents=True, exist_ok=True)
    url = f"{ARCHIVE_BASE}/{rel_path}"

    def _get(u: str, dest: Path) -> None:
        part = dest.with_suffix(dest.suffix + ".part")
        with _urlopen_with_retries(u, retries=retries, base_delay=base_delay) as resp:
            with open(part, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
        part.replace(dest)

    if not cs_path.exists():
        _get(url + ".CHECKSUM", cs_path)
    expected = cs_path.read_text().strip().split()[0]
    if not target.exists() or sha256_file(target) != expected:
        if target.exists():
            target.unlink()
        _get(url, target)
    if sha256_file(target) != expected:
        raise RuntimeError(f"sha256 mismatch: {target}")
    return target


def build_metrics_manifest(
    symbols: Iterable[str],
    days: Iterable[str],
    kinds: Iterable[str],
    root: Path,
    *,
    retries: int = 3,
    base_delay: float = 1.0,
) -> dict:
    """Fetch (or resume) and manifest one symbol x day x kind grid."""
    root = Path(root)
    manifest_path = root / "manifest.json"
    manifest: dict = {"objects": {}}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    objects = manifest["objects"]
    for symbol in sorted(set(symbols)):
        for day in sorted(set(days)):
            for kind in sorted(set(kinds)):
                rel = official_metrics_object_key(symbol, day, kind)
                if objects.get(rel, {}).get("status") == "ok":
                    continue  # resume
                try:
                    zip_path = fetch_official_archive(rel, root, retries=retries, base_delay=base_delay)
                except urllib.error.HTTPError as exc:
                    if exc.code == 404:
                        raise RuntimeError(f"missing official archive object: {rel}") from exc
                    raise
                objects[rel] = {
                    "sha256": sha256_file(zip_path),
                    "size": zip_path.stat().st_size,
                    "status": "ok",
                }
    manifest["files"] = sum(1 for v in objects.values() if v.get("status") == "ok")
    manifest["fingerprint"] = fingerprint_of(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest
