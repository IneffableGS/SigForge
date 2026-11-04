"""Core quant literature library (量化交易核心论文库; owner-approved 2026-11-04, CHG-2026-11-014).

Read-only access to ``docs/research/literature/registry.jsonl`` (one paper per line) and the
optional notes under ``docs/research/literature/notes/``. Literature is a **prior**, never
evidence: nothing here is read by a gate, certification or authorization.

Two separate checks per paper:
- ``metadata_verified``: title / authors / venue / year / DOI confirmed from a registration
  agency record (``metadata_source`` such as ``crossref:<doi>``);
- ``claims_verified``: the paper's reported effects were checked against its full text with
  page / table references, by ``claims_verified_by``. Until then every claim is unverified.

``sigforge_refs`` must point at something real in the repo:
``unit:<id>`` (amended / withdrawn units or the confirmatory test registry),
``batch:<id>`` (a declared discovery spec under ``config/research/discovery/``),
``method:<path>`` or ``doc:<path>`` (a tracked file).
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path("docs/research/literature/registry.jsonl")
TOPICS = ("multiple-testing", "decay-replication", "costs-execution", "momentum-reversal", "carry", "low-risk",
          "liquidity", "crypto", "volatility", "microstructure", "machine-learning", "sequential-testing",
          "bootstrap")
APPLICABILITY = ("direct", "analog", "method-only")
_REQUIRED = ("paper_id", "title", "authors", "year", "venue", "topics", "crypto_applicability", "sigforge_result")
_ROOT = Path(__file__).resolve().parents[4]


class LiteratureRegistryError(ValueError):
    """The literature registry is inconsistent."""


def _known_units(root: Path) -> set[str]:
    from sigforge.layer7_evolution.research.amended_units import AMENDED_UNITS, WITHDRAWN_UNITS

    units = set(AMENDED_UNITS) | set(WITHDRAWN_UNITS)
    confirmatory = root / "docs" / "registries" / "confirmatory_tests.json"
    if confirmatory.is_file():
        units |= {e["unit_id"] for e in json.loads(confirmatory.read_text(encoding="utf-8"))["entries"]}
    return units


def _known_batches(root: Path) -> set[str]:
    batches = set()
    for spec in (root / "config" / "research" / "discovery").glob("*.json"):
        try:
            batches.add(json.loads(spec.read_text(encoding="utf-8"))["batch_id"])
        except (ValueError, KeyError):
            continue
    return batches


def _check(entry: dict[str, Any], *, units: set[str], batches: set[str], root: Path) -> None:
    pid = entry.get("paper_id")
    missing = [k for k in _REQUIRED if entry.get(k) in (None, "", [])]
    if missing:
        raise LiteratureRegistryError(f"{pid}: missing {missing}")
    if not set(entry["topics"]) <= set(TOPICS):
        raise LiteratureRegistryError(f"{pid}: unknown topic in {entry['topics']}")
    if (entry.get("crypto_applicability") or {}).get("level") not in APPLICABILITY:
        raise LiteratureRegistryError(f"{pid}: crypto_applicability.level must be one of {APPLICABILITY}")
    if entry.get("metadata_verified") and not entry.get("metadata_source"):
        raise LiteratureRegistryError(f"{pid}: metadata_verified needs metadata_source")
    if entry.get("claims_verified") and not entry.get("claims_verified_by"):
        raise LiteratureRegistryError(f"{pid}: claims_verified needs claims_verified_by")
    for ref in entry.get("sigforge_refs") or []:
        kind, _, target = str(ref).partition(":")
        ok = (kind == "unit" and target in units) or (kind == "batch" and target in batches) or (
            kind in ("method", "doc") and (root / target).is_file())
        if not ok:
            raise LiteratureRegistryError(f"{pid}: unresolved sigforge ref {ref!r}")


def load_literature(path: Path | str = REGISTRY_PATH, *, root: Path | str = _ROOT) -> list[dict[str, Any]]:
    """Every registry entry, validated; raises ``LiteratureRegistryError`` on any inconsistency."""
    root = Path(root)
    full = Path(path) if Path(path).is_absolute() else root / path
    try:
        lines = [ln for ln in full.read_text(encoding="utf-8").splitlines() if ln.strip()]
        entries = [json.loads(ln) for ln in lines]
    except (OSError, ValueError) as exc:
        raise LiteratureRegistryError(f"registry unreadable: {full}: {exc}") from exc
    units, batches = _known_units(root), _known_batches(root)
    seen: set[str] = set()
    for entry in entries:
        _check(entry, units=units, batches=batches, root=root)
        if entry["paper_id"] in seen:
            raise LiteratureRegistryError(f"duplicate paper_id {entry['paper_id']}")
        seen.add(entry["paper_id"])
    return entries


def literature_summary(entries: list[dict[str, Any]]) -> dict[str, Any]:
    topics: Counter[str] = Counter(t for e in entries for t in e["topics"])
    return {
        "papers": len(entries),
        "metadata_verified": sum(1 for e in entries if e.get("metadata_verified")),
        "claims_verified": sum(1 for e in entries if e.get("claims_verified")),
        "linked_to_sigforge": sum(1 for e in entries if e.get("sigforge_refs")),
        "by_topic": dict(sorted(topics.items())),
        "by_applicability": dict(sorted(Counter(e["crypto_applicability"]["level"] for e in entries).items())),
    }


def literature_entry(paper_id: str, *, path: Path | str = REGISTRY_PATH,
                     root: Path | str = _ROOT) -> dict[str, Any] | None:
    """One entry plus its note text (``note_text``; None without a note), or None when unknown."""
    root = Path(root)
    for entry in load_literature(path, root=root):
        if entry["paper_id"] == paper_id:
            note = entry.get("note")
            note_file = root / note if note else None
            text = note_file.read_text(encoding="utf-8") if note_file and note_file.is_file() else None
            return {**entry, "note_text": text}
    return None
