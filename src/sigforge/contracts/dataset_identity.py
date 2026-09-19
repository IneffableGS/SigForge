"""HG-13 DatasetIdentity — byte-level dataset identity (Human Gate A6).

``LOCK.dataset_fingerprint`` is a *window/declaration* identity (metadata only).
The canonical identity added here is ``dataset_sha256``: a deterministic
manifest hash over the actual dataset **bytes**.

A byte-level mismatch is a run-level integrity failure → ``BLOCK``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.canonical_serialization import (
    CanonicalizationError,
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_timestamp,
    coerce,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET: Literal["dataset_identity_v1"] = "dataset_identity_v1"
DATASET_IDENTITY_VERSION = "dataset-identity-v1"
DATASET_MANIFEST_VERSION = "dataset-manifest-v1"


def normalize_dataset_path(path: str) -> str:
    """Normalize a manifest path to a POSIX, repo-relative, lowercase-drive form.

    Rejects absolute paths, drive letters, backslashes, ``..`` traversal and
    empty segments so that the same logical dataset can never hash differently
    because of host-specific path spelling.
    """
    text = coerce(canonical_identifier, path, field="dataset_path")
    if "\\" in text:
        raise CanonicalizationError("PATH_NOT_POSIX", text)
    if text.startswith("/") or text.startswith("//"):
        raise CanonicalizationError("PATH_NOT_RELATIVE", text)
    if len(text) > 1 and text[1] == ":":
        raise CanonicalizationError("PATH_HAS_DRIVE", text)
    segments = text.split("/")
    if any(segment in ("", ".", "..") for segment in segments):
        raise CanonicalizationError("PATH_SEGMENT_INVALID", text)
    return "/".join(segments)


class DatasetFileEntry(BaseModel):
    """One file of a dataset: normalized relative path + byte-level sha256."""

    model_config = ConfigDict(frozen=True)

    path: str
    sha256: str
    bytes: int

    @field_validator("path", mode="before")
    @classmethod
    def _path(cls, value: Any) -> str:
        try:
            return normalize_dataset_path(value)
        except CanonicalizationError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("sha256", mode="before")
    @classmethod
    def _sha(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("dataset file sha256 must be 64-char lowercase hex")
        return value

    @field_validator("bytes")
    @classmethod
    def _bytes(cls, value: int) -> int:
        if value < 0:
            raise ValueError("file size cannot be negative")
        return value


class DatasetIdentity(BaseModel):
    """Byte-level dataset identity (canonical manifest)."""

    model_config = ConfigDict(frozen=True)

    dataset_ref: str
    files: tuple[DatasetFileEntry, ...]
    lock_sha256: str
    # -- metadata only (never identity-bearing) ------------------------------
    dataset_window: dict[str, str] = {}
    rows: int = 0

    @field_validator("dataset_ref", mode="before")
    @classmethod
    def _ref(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="dataset_ref")

    @field_validator("lock_sha256", mode="before")
    @classmethod
    def _lock(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("lock_sha256 must be 64-char lowercase hex")
        return value

    @field_validator("files")
    @classmethod
    def _files(cls, value: tuple[DatasetFileEntry, ...]) -> tuple[DatasetFileEntry, ...]:
        if not value:
            raise ValueError("a dataset must have at least one file")
        paths = [entry.path for entry in value]
        if len(set(paths)) != len(paths):
            raise CanonicalizationError("DUPLICATE_DATASET_PATH")
        # deterministic manifest ordering
        return tuple(sorted(value, key=lambda entry: entry.path))

    @field_validator("dataset_window")
    @classmethod
    def _window(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            return {}
        allowed = {"first", "last"}
        if set(value) != allowed:
            raise ValueError(f"dataset_window keys must be exactly {sorted(allowed)}")
        return {
            key: coerce(canonical_timestamp, value[key], field=f"dataset_window.{key}")
            for key in sorted(allowed)
        }

    @field_validator("rows")
    @classmethod
    def _rows(cls, value: int) -> int:
        if value < 0:
            raise ValueError("rows cannot be negative")
        return value

    # -- identity -------------------------------------------------------------

    def manifest_payload(self) -> dict[str, Any]:
        return {
            "manifest_version": DATASET_MANIFEST_VERSION,
            "files": [
                {"path": entry.path, "sha256": entry.sha256, "bytes": entry.bytes}
                for entry in self.files
            ],
        }

    @property
    def dataset_sha256(self) -> str:
        """Byte-level dataset identity (canonical file manifest hash)."""
        return fingerprint(self.manifest_payload())

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "version": DATASET_IDENTITY_VERSION,
            "dataset_ref": self.dataset_ref,
            "dataset_sha256": self.dataset_sha256,
            "lock_sha256": self.lock_sha256,
        }

    @property
    def dataset_identity_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    def file_paths(self) -> tuple[str, ...]:
        return canonical_identifier_tuple(
            [entry.path for entry in self.files], field="dataset_paths"
        )
