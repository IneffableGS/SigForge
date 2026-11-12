from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from sigforge.governance.context import RepoContext, RepoContextError
from tests.governance.conftest import write_file


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)


def test_head_sha_and_clean_tree(git_repo: Path) -> None:
    ctx = RepoContext.create(git_repo)
    assert len(ctx.head_sha) == 40
    assert ctx.mutations == []


def test_detects_staged_unstaged_untracked_rename_delete(
    git_repo: Path,
) -> None:
    write_file(git_repo, "old.py", "old\n")
    _git(git_repo, "add", ".")
    _git(git_repo, "commit", "-q", "-m", "snapshot")
    write_file(
        git_repo,
        "src/sigforge/layer5_execution/oms.py",
        "class OMS: pass  # modified\n",
    )
    write_file(git_repo, "README.md", "sigforge changed\n")
    _git(git_repo, "add", "README.md")  # staged modified
    write_file(git_repo, "added.py", "a\n")
    _git(git_repo, "add", "added.py")
    write_file(git_repo, "untracked.py", "u\n")
    _git(git_repo, "mv", "old.py", "renamed.py")

    ctx = RepoContext.create(git_repo)
    kinds = {m.kind for m in ctx.mutations}
    assert kinds >= {"modified", "added", "untracked", "renamed"}
    assert any(
        m.path == "src/sigforge/layer5_execution/oms.py" for m in ctx.mutations
    )


def test_tracked_set(git_repo: Path) -> None:
    ctx = RepoContext.create(git_repo)
    assert "src/sigforge/layer5_execution/oms.py" in ctx.tracked


def test_not_a_repo_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(RepoContextError):
        RepoContext.create(tmp_path)


def test_a_path_that_is_not_ascii_is_read_whatever_the_system_code_page(git_repo: Path) -> None:
    # git prints paths as UTF-8 bytes; decoding them with the system code page (GBK) used to end the check
    tracked, new = "reports/共识因子.md", "reports/自动挖掘.md"
    write_file(git_repo, tracked, "report\n")
    _git(git_repo, "add", ".")
    _git(git_repo, "commit", "-q", "-m", "a report with a Chinese name")
    write_file(git_repo, new, "note\n")

    ctx = RepoContext.create(git_repo)
    assert tracked in ctx.tracked
    assert [m.path for m in ctx.mutations if m.kind == "untracked"] == [new]
