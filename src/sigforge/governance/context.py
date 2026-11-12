from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from sigforge.governance.model import GovernanceError


class RepoContextError(GovernanceError):
    """git unavailable or not a git repository."""


@dataclass(frozen=True)
class RepoMutation:
    kind: str  # modified / added / deleted / renamed / copied / untracked / other
    path: str
    xy: str
    old_path: str | None = None


def _run_git(root: Path, *args: str) -> str:
    # git writes paths as bytes (UTF-8 for anything it created); the system code page (GBK on a Chinese Windows)
    # cannot decode a non-ASCII path and used to end the whole check. Bytes that are not UTF-8 survive as
    # surrogates instead of raising.
    try:
        proc = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, encoding="utf-8", errors="surrogateescape", timeout=30
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RepoContextError(f"git invocation failed: {exc}") from exc
    if proc.returncode != 0:
        raise RepoContextError(
            f"git {args[0]} failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout


def _enumerate_mutations(root: Path) -> list[RepoMutation]:
    out = _run_git(root, "status", "--porcelain=v1", "-z")
    records = out.split("\0")
    mutations: list[RepoMutation] = []
    i = 0
    while i < len(records):
        rec = records[i]
        if not rec:
            i += 1
            continue
        xy, path = rec[:2], rec[3:]
        if xy[0] in "RC" and xy[1] == " ":
            old = records[i + 1] if i + 1 < len(records) else ""
            mutations.append(
                RepoMutation(
                    kind="renamed" if xy[0] == "R" else "copied",
                    path=path,
                    xy=xy,
                    old_path=old or None,
                )
            )
            i += 2
            continue
        if xy == "??":
            mutations.append(RepoMutation(kind="untracked", path=path, xy=xy))
        elif xy[0] in "MAD":
            kind = {"M": "modified", "A": "added", "D": "deleted"}[xy[0]]
            mutations.append(RepoMutation(kind=kind, path=path, xy=xy))
        else:
            mutations.append(RepoMutation(kind="other", path=path, xy=xy))
        i += 1
    return mutations


def _tracked_files(root: Path) -> set[str]:
    out = _run_git(root, "ls-files", "-z")
    return {p for p in out.split("\0") if p}


@dataclass
class RepoContext:
    root: Path
    config_dir: Path
    data_dir: Path
    evidence_dir: Path
    head_sha: str
    mutations: list[RepoMutation]
    tracked: set[str]
    config_path: Path

    @classmethod
    def create(
        cls,
        root: str | Path,
        *,
        config_path: str | Path | None = None,
        evidence_dir: str | Path | None = None,
    ) -> "RepoContext":
        root = Path(root).resolve()
        head = _run_git(root, "rev-parse", "HEAD").strip()
        return cls(
            root=root,
            config_dir=root / "config",
            data_dir=root / "data",
            evidence_dir=(
                Path(evidence_dir) if evidence_dir else root / ".scratch" / "governance"
            ),
            head_sha=head,
            mutations=_enumerate_mutations(root),
            tracked=_tracked_files(root),
            config_path=(
                Path(config_path).resolve()
                if config_path
                else root / "config" / "governance.yaml"
            ),
        )

    def is_ignored(self, rel: str) -> bool:
        try:
            proc = subprocess.run(
                ["git", "check-ignore", "-q", "--", rel],
                cwd=self.root,
                capture_output=True,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise RepoContextError(f"git check-ignore failed: {exc}") from exc
        return proc.returncode == 0
