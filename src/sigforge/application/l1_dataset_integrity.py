"""Underlying-byte re-verification for sealed days (C-L1-08 / Q-05).

Q-05: ``BYTE_IDENTITY_REQUIRED`` means the underlying bytes must be
re-verifiable -- it does NOT mean "always rehash everything".

``bookticker.manifest.load_day_manifest`` only recomputes the manifest's own
fingerprint; it cannot notice a replaced data file. This module adds the missing
check: recompute every ``manifest.files[*].{raw,csv}.sha256`` from disk. A
mismatch is an INVALID finding (never a silent repair, never a deletion).
"""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from pathlib import Path

from sigforge.layer1_data.sources.bookticker.manifest import load_day_manifest

_CHUNK = 1 << 20

REASON_FILE_MISSING = "DAY_DATA_FILE_MISSING"
REASON_BYTE_MISMATCH = "DAY_DATA_BYTE_MISMATCH"


def sha256_file(path: Path) -> str:
    digest = sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_day_dataset_bytes(
    *, root: str | Path, day: datetime
) -> tuple[bool, tuple[str, ...]]:
    """Recompute the sealed day's file hashes; returns (ok, reasons).

    A missing/unreadable manifest raises (that is an unverifiable dataset, not a
    verified one) -- callers map it to INTEGRITY UNKNOWN/INVALID, never to VALID.
    """
    manifest = load_day_manifest(root, day)
    reasons: list[str] = []
    for symbol, entry in sorted((manifest.get("files") or {}).items()):
        for kind in ("raw", "csv"):
            meta = entry.get(kind) or {}
            declared_path = str(meta.get("path") or "")
            declared_sha = str(meta.get("sha256") or "")
            if not declared_path or not declared_sha:
                reasons.append(f"{REASON_FILE_MISSING}:{symbol}:{kind}")
                continue
            path = Path(declared_path)
            if not path.is_file():
                reasons.append(f"{REASON_FILE_MISSING}:{symbol}:{kind}")
                continue
            if sha256_file(path) != declared_sha:
                reasons.append(f"{REASON_BYTE_MISMATCH}:{symbol}:{kind}")
    return (not reasons, tuple(reasons))


__all__ = [
    "REASON_BYTE_MISMATCH",
    "REASON_FILE_MISSING",
    "sha256_file",
    "verify_day_dataset_bytes",
]
