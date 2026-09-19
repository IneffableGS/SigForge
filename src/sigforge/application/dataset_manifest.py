"""HG-13 byte-level dataset identity (C5).

Implements the A6 distinction: ``LOCK.dataset_fingerprint`` is a
window/declaration identity, while ``dataset_sha256`` must be computed from the
**actual dataset bytes** (a canonical multi-file manifest hash).

Reuse note: the byte-level hashing approach mirrors
``layer7_evolution/research/snapshot.py:_sha256`` (chunked read) rather than
introducing a second hashing convention.

A missing file or a byte-level mismatch is a run-level integrity failure
(``BLOCK``) — never FAIL / EXCLUDE.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import Path

from sigforge.contracts.canonical_serialization import is_hex64
from sigforge.contracts.dataset_identity import (
    DatasetFileEntry,
    DatasetIdentity,
    normalize_dataset_path,
)

REASON_FILE_MISSING = "DATASET_FILE_MISSING"
REASON_BYTES_MISMATCH = "DATASET_BYTES_MISMATCH"
REASON_NO_FILES = "DATASET_HAS_NO_FILES"

_CHUNK = 1 << 20


def sha256_file(path: Path | str, *, chunk: int = _CHUNK) -> str:
    """SHA-256 of the file bytes (streamed; no whole-file buffering)."""
    digest = sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve(path: str, root: Path | str | None) -> Path:
    normalized = normalize_dataset_path(path)
    base = Path(root) if root is not None else Path(".")
    return base / normalized


def build_dataset_identity(
    *,
    dataset_ref: str,
    files: Sequence[str],
    lock_sha256: str,
    root: Path | str | None = None,
    dataset_window: Mapping[str, str] | None = None,
    rows: int = 0,
) -> DatasetIdentity:
    """Build a byte-level ``DatasetIdentity`` from the declared file set."""
    if not files:
        raise ValueError(REASON_NO_FILES)
    entries: list[DatasetFileEntry] = []
    for declared in files:
        resolved = _resolve(declared, root)
        if not resolved.is_file():
            raise FileNotFoundError(f"{REASON_FILE_MISSING}:{declared}")
        entries.append(
            DatasetFileEntry(
                path=declared,
                sha256=sha256_file(resolved),
                bytes=resolved.stat().st_size,
            )
        )
    return DatasetIdentity(
        dataset_ref=dataset_ref,
        files=tuple(entries),
        lock_sha256=lock_sha256,
        dataset_window=dict(dataset_window or {}),
        rows=rows,
    )


def verify_dataset_identity(
    identity: DatasetIdentity, *, root: Path | str | None = None
) -> tuple[bool, tuple[str, ...]]:
    """Recompute the manifest from the actual bytes (BLOCK on any mismatch)."""
    reasons: list[str] = []
    for entry in identity.files:
        resolved = _resolve(entry.path, root)
        if not resolved.is_file():
            reasons.append(f"{REASON_FILE_MISSING}:{entry.path}")
            continue
        if resolved.stat().st_size != entry.bytes:
            reasons.append(f"{REASON_BYTES_MISMATCH}:{entry.path}")
            continue
        if sha256_file(resolved) != entry.sha256:
            reasons.append(f"{REASON_BYTES_MISMATCH}:{entry.path}")
    if reasons:
        return False, tuple(reasons)
    return True, ()


def lock_dataset_fingerprint_is_not_byte_identity(
    lock_dataset_fingerprint: str, identity: DatasetIdentity
) -> tuple[bool, str]:
    """Explicit guard: the legacy LOCK fingerprint must never be used as bytes id.

    Returns ``(True, "")`` only when the caller is NOT conflating the two.
    """
    if not is_hex64(lock_dataset_fingerprint):
        return False, "LOCK_FINGERPRINT_MALFORMED"
    if lock_dataset_fingerprint == identity.dataset_sha256:
        return False, "LOCK_FINGERPRINT_CONFLATED_WITH_DATASET_BYTES"
    return True, ""
