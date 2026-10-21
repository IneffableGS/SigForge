from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "sigforge"
IDENT = re.compile(r"\b(horizon_decay|value_percentiles|horizon_half_life|HorizonDecay)\b")
ALLOWED = {
    "layer2_factor/ic_profile.py",
    "layer2_factor/schema.py",
    "layer2_factor/research.py",
    "cli/factor.py",
    "api/app.py",
}


def test_ic_profile_fields_are_display_evidence_only():
    offenders = []
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC).as_posix()
        if rel in ALLOWED:
            continue
        if IDENT.search(path.read_text(encoding="utf-8", errors="replace")):
            offenders.append(rel)
    assert not offenders, f"non-authoritative IC profile fields referenced in: {sorted(offenders)}"
