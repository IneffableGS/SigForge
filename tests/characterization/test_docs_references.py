"""Guard: concrete docs/ file paths referenced by code, tests, scripts and
config must exist. Many docs/ files are load-bearing evidence and contracts
read at runtime or by tests, so pruning docs/ must not orphan a reference.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCANNED_TOPS = ("src", "tests", "scripts", "tools", "config", ".github", "deploy")
_EXT = r"(?:md|json|jsonl|py|txt|yaml|yml|csv)"
# "docs/a/b.json" style literals (no glob or format placeholders).
_LITERAL = re.compile(rf"docs/[A-Za-z0-9_.\-/]+\.{_EXT}\b")
# ROOT / "docs" / "a" / "b.json" style joins.
_JOIN = re.compile(r"""["']docs["']((?:\s*/\s*["'][A-Za-z0-9_.\-]+["'])+)""")

# Paths that scripts *write* (outputs) or that are illustrative examples in
# docstrings; they are not expected to exist in a clean checkout.
KNOWN_UNRESOLVED = {
    # Exit-gate reports written by scripts/*_exit_gate.py.
    "docs/audit/B1_exit_gate_report.md",
    "docs/audit/B2_exit_gate_report.md",
    "docs/audit/B3_exit_gate_report.md",
    "docs/audit/B4_exit_gate_report.md",
    "docs/audit/B5_exit_gate_report.md",
    "docs/audit/EP1_Phase3_exit_gate_report.md",
    "docs/admission.json",
    "docs/audits/2026-08-27-cryptohftdata-source-audit/evidence_live.json",
    "docs/audits/cert/certification_decision.json",
    "docs/audits/p5/p5_continuity_state.json",
    "docs/audits/readiness/audit.json",
    "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/r3.json",
    "docs/research/UNIT/preregistration.md",
    # Owner-signed CS-MAPT research authorization manifests (intentionally absent until owner sign-off).
    "docs/governance/cs_mapt_first_pair_owner.json",
    "docs/governance/cs_mapt_l1_owner.json",
    "docs/governance/cs_mapt_l2_owner.json",
    "docs/governance/cs_mapt_workbench_l2_owner.json",
}


def _tracked_sources() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--", *SCANNED_TOPS],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    return [ROOT / p for p in out if not p.startswith("tests/characterization/")]


def _referenced_doc_paths() -> dict[str, str]:
    refs: dict[str, str] = {}
    for path in _tracked_sources():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in _LITERAL.finditer(text):
            refs.setdefault(m.group(0), str(path.relative_to(ROOT)))
        for m in _JOIN.finditer(text):
            parts = re.findall(r"""["']([^"']+)["']""", m.group(1))
            candidate = "docs/" + "/".join(parts)
            if re.search(rf"\.{_EXT}$", candidate):
                refs.setdefault(candidate, str(path.relative_to(ROOT)))
    return refs


def test_referenced_docs_files_exist():
    missing = {
        ref: src
        for ref, src in _referenced_doc_paths().items()
        if ref not in KNOWN_UNRESOLVED and not (ROOT / ref).exists()
    }
    assert not missing, "docs/ references with no file:\n" + "\n".join(
        f"  {ref}  (from {src})" for ref, src in sorted(missing.items())
    )
