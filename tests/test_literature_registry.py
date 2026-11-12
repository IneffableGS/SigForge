"""Core quant literature library (owner-approved 2026-11-04, CHG-2026-11-014).

Literature is a prior, never evidence: the registry only lists papers, how far their
metadata and claims were checked, and where SigForge uses or tested them."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research.literature_registry import (
    APPLICABILITY,
    REGISTRY_PATH,
    TOPICS,
    LiteratureRegistryError,
    literature_entry,
    literature_summary,
    load_literature,
)

ROOT = Path(__file__).resolve().parents[1]


def test_repo_registry_is_valid_and_holds_the_seed_list():
    entries = load_literature()
    # 32 seed papers (CHG-2026-11-014) and 8 factor sources appended for HG-RESEARCH-AUTHORING-1111 (CHG-2026-11-071)
    assert len(entries) == 40
    assert len({e["paper_id"] for e in entries}) == 40
    assert [e["paper_id"] for e in entries][:1] == ["harvey-liu-zhu-2016"]  # appended to, never reordered
    assert all(e["metadata_verified"] and e["metadata_source"].startswith("crossref:") for e in entries)
    assert not any(e["claims_verified"] for e in entries)  # nobody has checked the claims against the papers yet
    assert all(set(e["topics"]) <= set(TOPICS) for e in entries)
    assert all(e["crypto_applicability"]["level"] in APPLICABILITY for e in entries)


def test_summary_counts():
    summary = literature_summary(load_literature())
    assert summary["papers"] == 40
    assert summary["claims_verified"] == 0
    assert sum(summary["by_topic"].values()) >= 40
    assert summary["linked_to_sigforge"] >= 10


def test_entry_detail_includes_the_note_text_when_present(tmp_path):
    entry = _entry(paper_id="x-2020", note="docs/research/literature/notes/" + "x-2020.md")  # tmp only
    reg, notes = _registry(tmp_path, [entry]), tmp_path / "docs/research/literature/notes"
    notes.mkdir(parents=True)
    (notes / "x-2020.md").write_text("# x\nmechanism", encoding="utf-8")
    detail = literature_entry("x-2020", path=reg, root=tmp_path)
    assert detail["note_text"].startswith("# x")
    assert literature_entry("missing", path=reg, root=tmp_path) is None


def _entry(**override):
    base = {"paper_id": "x-2020", "title": "X", "authors": ["A B"], "year": 2020, "venue": "J",
            "doi": "10.1/x", "url": "https://doi.org/10.1/x", "open_access": "unknown", "topics": ["crypto"],
            "asset_class": "crypto", "crypto_applicability": {"level": "direct", "reason": "r"},
            "topic_summary": "s", "reported_effect": None,
            "evidence": {"costs_included": None, "out_of_sample": None, "replicated_by": []},
            "sigforge_refs": [], "sigforge_result": "not-tested",
            "metadata_verified": True, "metadata_source": "crossref:10.1/x",
            "claims_verified": False, "claims_verified_by": None, "note": None}
    base.update(override)
    return base


def _registry(tmp_path, entries):
    path = tmp_path / "registry.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("bad", [
    {"topics": ["astrology"]},
    {"crypto_applicability": {"level": "maybe", "reason": "r"}},
    {"claims_verified": True, "claims_verified_by": None},
    {"metadata_verified": True, "metadata_source": ""},
    {"sigforge_refs": ["unit:NO-SUCH-UNIT"]},
    {"sigforge_refs": ["method:src/no/such/file.py"]},
    {"sigforge_refs": ["batch:DISCOVERY-NOPE"]},
    {"sigforge_refs": ["weird:thing"]},
    {"title": ""},
])
def test_invalid_entries_are_rejected(tmp_path, bad):
    with pytest.raises(LiteratureRegistryError):
        load_literature(_registry(tmp_path, [_entry(**bad)]), root=ROOT)


def test_duplicate_ids_are_rejected(tmp_path):
    with pytest.raises(LiteratureRegistryError):
        load_literature(_registry(tmp_path, [_entry(), _entry()]), root=ROOT)


def test_refs_resolve_against_repo_sources(tmp_path):
    ok = _entry(sigforge_refs=["unit:H-FUND-4H", "unit:H-XSEC-4H", "batch:DISCOVERY-B4-1104",
                               "method:src/sigforge/layer7_evolution/research/sequential_evaluation.py"])
    assert load_literature(_registry(tmp_path, [ok]), root=ROOT)[0]["paper_id"] == "x-2020"


def test_registry_path_is_tracked_docs():
    assert REGISTRY_PATH.as_posix() == "docs/research/literature/registry.jsonl"
