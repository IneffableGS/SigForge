"""WP-02: NSSM scripts exist and dry-run without touching the SCM."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


SCRIPTS = [
    "scripts/ops/install_service.ps1",
    "scripts/ops/uninstall_service.ps1",
    "scripts/ops/service_status.ps1",
]


def test_service_scripts_exist():
    for rel in SCRIPTS:
        assert Path(rel).is_file(), f"missing script: {rel}"


@pytest.mark.windows_only
def test_install_service_dry_run_does_not_touch_scm():
    """-WhatIf must print the plan and exit 0 without registering anything."""
    out = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            "scripts/ops/install_service.ps1",
            "-WhatIf",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    joined = (out.stdout or "") + (out.stderr or "")
    assert out.returncode == 0, joined
    assert "[DRY-RUN]" in joined
    assert "nssm install" in joined


@pytest.mark.windows_only
def test_uninstall_service_dry_run():
    out = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            "scripts/ops/uninstall_service.ps1",
            "-WhatIf",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    joined = (out.stdout or "") + (out.stderr or "")
    assert out.returncode == 0, joined
    assert "[DRY-RUN]" in joined or "not found" in joined
