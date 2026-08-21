"""G13: operational bypasses cannot reach the normal application authority."""

from __future__ import annotations

from pathlib import Path


def test_application_never_imports_first_live_probe() -> None:
    root = Path("src/sigforge/application")
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "first_live_probe" in text or "scripts.ops" in text or "scripts/ops" in text:
            offenders.append(str(path))
    assert offenders == []


def test_first_live_probe_script_is_removed() -> None:
    probe = Path("scripts/ops/first_live_probe.py")
    assert not probe.exists()
