"""Repository hygiene gate tests (E0/P1).

Isolated and read-only: never touches canonical DBs, network, or trading state.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_CREDS = ("somethingRandomSomethingRandom123", '"password": "freqtrade"')
FREQTRADE_CONFIGS = (
    "freqtrade/user_data/config/sigforge_live.json",
    "freqtrade/user_data/config/sigforge_testnet.json",
    "freqtrade/user_data/config/sigforge_testnet.docker.json",
)


def _git_ls_files(rel: str) -> list[str]:
    proc = subprocess.run(
        ["git", "ls-files", rel],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return [line for line in proc.stdout.splitlines() if line.strip()]


def test_venv312_not_tracked() -> None:
    assert _git_ls_files(".venv312") == []


def test_gitignore_covers_venv_and_coverage() -> None:
    text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in (".venv312/", ".coverage", "htmlcov/", "coverage.xml"):
        assert entry in text, f".gitignore missing {entry!r}"


def test_no_default_credentials_in_freqtrade_configs() -> None:
    for rel in FREQTRADE_CONFIGS:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for needle in FORBIDDEN_CREDS:
            assert needle not in text, f"{rel} still contains {needle!r}"


def test_ci_workflow_is_ascii() -> None:
    raw = (REPO_ROOT / ".github/workflows/ci.yml").read_bytes()
    assert all(b < 128 for b in raw), "ci.yml must be pure ASCII"


def test_gitleaks_config_present() -> None:
    assert (REPO_ROOT / ".gitleaks.toml").is_file()


def test_env_file_is_not_tracked() -> None:
    assert ".env" in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
