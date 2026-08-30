from __future__ import annotations

import pytest

from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, RunnerError, Severity, Verdict
from sigforge.governance.runner import REGISTRY, register, run_all


class _Stub:
    def __init__(
        self, check_id: str, verdict: Verdict, *, pending_allowed: bool = False
    ) -> None:
        self.check_id = check_id
        self.severity = Severity.BLOCK
        self.pending_allowed = pending_allowed
        self._verdict = verdict

    def run(self, ctx: RepoContext, cfg: object) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=self._verdict,
            findings=[],
            meta={},
            pending_reasons=["reason"] if self._verdict is Verdict.PENDING else [],
        )


def _clear(check_id: str) -> None:
    REGISTRY.pop(check_id, None)


def test_empty_registry_is_pass(git_repo) -> None:  # noqa: ANN001
    ctx = RepoContext.create(git_repo)
    report = run_all(ctx, object(), check_ids=[])
    assert report.verdict is Verdict.PASS
    assert report.exit_code == 0
    assert report.checks == {}


def test_block_fail_is_exit_1(git_repo) -> None:  # noqa: ANN001
    _clear("a")
    register(_Stub("a", Verdict.FAIL))
    try:
        report = run_all(RepoContext.create(git_repo), object(), check_ids=["a"])
        assert report.verdict is Verdict.FAIL
        assert report.exit_code == 1
    finally:
        _clear("a")


def test_declared_pending_is_exit_0_but_not_pass(git_repo) -> None:  # noqa: ANN001
    _clear("p")
    register(_Stub("p", Verdict.PENDING, pending_allowed=True))
    try:
        report = run_all(RepoContext.create(git_repo), object(), check_ids=["p"])
        assert report.verdict is Verdict.PENDING
        assert report.exit_code == 0
        assert report.pending_reasons == ["reason"]
        assert report.to_dict()["verdict"] == "PENDING"
    finally:
        _clear("p")


def test_undeclared_pending_is_runner_error(git_repo) -> None:  # noqa: ANN001
    _clear("u")
    register(_Stub("u", Verdict.PENDING, pending_allowed=False))
    try:
        with pytest.raises(RunnerError):
            run_all(RepoContext.create(git_repo), object(), check_ids=["u"])
    finally:
        _clear("u")


def test_pending_plus_block_fail_is_exit_1(git_repo) -> None:  # noqa: ANN001
    _clear("a")
    _clear("p")
    register(_Stub("a", Verdict.FAIL))
    register(_Stub("p", Verdict.PENDING, pending_allowed=True))
    try:
        report = run_all(RepoContext.create(git_repo), object(), check_ids=["a", "p"])
        assert report.verdict is Verdict.FAIL
        assert report.exit_code == 1
    finally:
        _clear("a")
        _clear("p")


def test_unknown_check_id_is_runner_error(git_repo) -> None:  # noqa: ANN001
    with pytest.raises(RunnerError):
        run_all(RepoContext.create(git_repo), object(), check_ids=["nope"])
