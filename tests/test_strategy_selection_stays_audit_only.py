"""OI-51: the strategy-selection rule behind the alpha decision layer has never
been evaluated (``bandit/prior.BanditPriorAdapter`` mixes an AlphaScore softmax
with regime routing 70/30, uncalibrated constants). Until a selection rule passes
its own preregistered evaluation, no shipped config may switch the alpha decision
layer to ``enhance``; ``audit_only`` (the default) and ``off`` are allowed."""
from __future__ import annotations

from pathlib import Path

import yaml

REPO_CONFIG = Path(__file__).resolve().parents[1] / "config"


def _configs_enabling_enhance(root: Path) -> list[str]:
    hits = []
    for path in sorted(root.rglob("*.y*ml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        alpha = doc.get("alpha") if isinstance(doc, dict) else None
        decision = alpha.get("decision") if isinstance(alpha, dict) else None
        if isinstance(decision, dict) and decision.get("integration_mode") == "enhance":
            hits.append(path.relative_to(root).as_posix())
    return hits


def test_no_shipped_config_enables_enhance():
    assert _configs_enabling_enhance(REPO_CONFIG) == []


def test_guard_detects_a_config_that_enables_enhance(tmp_path):
    (tmp_path / "profile").mkdir()
    (tmp_path / "profile" / "x.yaml").write_text(
        "alpha:\n  decision:\n    integration_mode: enhance\n", encoding="utf-8")
    (tmp_path / "ok.yaml").write_text(
        "alpha:\n  decision:\n    integration_mode: audit_only\n", encoding="utf-8")
    assert _configs_enabling_enhance(tmp_path) == ["profile/x.yaml"]
