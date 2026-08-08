from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from sigforge.core.subproc import no_window_creation_flags

logger = logging.getLogger(__name__)

KRONOS_GIT_URL = "https://github.com/shiyu-coder/Kronos.git"


def _repo_ready(path: Path) -> bool:
    return (path / "model" / "__init__.py").is_file() or (path / "model.py").is_file()


def _add_repo_to_syspath(path: Path) -> None:
    repo = str(path.resolve())
    if repo not in sys.path:
        sys.path.insert(0, repo)


def _clone_kronos_repo(target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and any(target.iterdir()):
        raise RuntimeError(f"Kronos repo path exists but is incomplete: {target}")
    logger.info("Cloning Kronos into %s", target)
    subprocess.run(
        ["git", "clone", "--depth", "1", KRONOS_GIT_URL, str(target)],
        check=True,
        capture_output=True,
        text=True,
        creationflags=no_window_creation_flags(),
    )


def resolve_kronos_repo_path(
    *,
    env_path: str = "",
    data_dir: str | Path | None = None,
    auto_clone: bool = True,
) -> Path | None:
    """Resolve local Kronos code checkout used by ``from model import Kronos``."""
    candidates: list[Path] = []
    if env_path:
        candidates.append(Path(env_path))
    elif os.environ.get("KRONOS_REPO_PATH", "").strip():
        candidates.append(Path(os.environ["KRONOS_REPO_PATH"]))
    if data_dir is not None:
        candidates.append(Path(data_dir) / "kronos_repo")
    candidates.append(Path.home() / ".cache" / "sigforge" / "kronos_repo")

    seen: set[str] = set()
    for path in candidates:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        if _repo_ready(path):
            return path

    if not auto_clone:
        return None

    if data_dir is None:
        data_dir = Path("data")
    target = Path(data_dir) / "kronos_repo"
    if _repo_ready(target):
        return target
    try:
        _clone_kronos_repo(target)
    except (OSError, subprocess.CalledProcessError) as exc:
        logger.warning("Kronos auto-clone failed: %s", exc)
        return None
    return target if _repo_ready(target) else None


def prepare_kronos_import(
    *,
    env_path: str = "",
    data_dir: str | Path | None = None,
    auto_clone: bool = True,
) -> tuple[bool, str | None, str | None]:
    """Ensure Kronos repo is importable; return (ok, repo_path, error)."""
    try:
        import einops  # noqa: F401 — Kronos hard dependency
    except ImportError:
        return (
            False,
            None,
            "missing dependency einops (pip install sigforge[forecast])",
        )

    repo = resolve_kronos_repo_path(
        env_path=env_path,
        data_dir=data_dir,
        auto_clone=auto_clone,
    )
    if repo is None:
        return (
            False,
            None,
            "Kronos repo not found; set KRONOS_REPO_PATH or enable kronos.auto_clone",
        )

    _add_repo_to_syspath(repo)
    try:
        import model  # type: ignore  # noqa: F401 — Kronos package at repo root
    except Exception as exc:  # noqa: BLE001
        return False, str(repo), f"Kronos import failed: {exc}"
    return True, str(repo), None
