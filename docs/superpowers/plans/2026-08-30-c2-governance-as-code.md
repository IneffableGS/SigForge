# C2 Governance-as-Code Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 C2 Governance-as-Code —— 统一的只读 Governance Runner（checks / runner / evidence / CLI / CI），覆盖 Frozen Zone 完整性、安全边界、治理状态一致性、架构边界、配置不变量与 coverage 契约，全部 TDD、逐任务独立 commit。

**Architecture:** `src/sigforge/governance/` 新包（Cross-cutting 只读平面）：checks 为纯函数（`run(ctx, cfg) -> CheckResult`），静态注册表由 runner 排序/聚合，evidence 写入 `.scratch/governance/<run_id>/`（gitignored），CLI 薄壳（`python -m sigforge.governance`），CI 新增独立 `governance.yml` job 只调用 CLI。方案 C（library + CLI + CI 三层）。

**Tech Stack:** Python ≥ 3.11 标准库（ast / argparse / dataclasses / enum.StrEnum / json / sqlite3 / subprocess / tomllib）+ 既有依赖 PyYAML；pytest（TDD）；vulture（E1.6 WARN check）；GitHub Actions。

**Spec:** `docs/superpowers/specs/2026-08-30-c2-governance-as-code-design.md`（APPROVED v0.2）

## Global Constraints

- Python >= 3.11；check 运行期间**无网络**；全部 check 只读，绝不修改 `docs/audits/**`。
- **Frozen Zone 零修改**：`layer5_execution/**`、`core/config/binance_env.py`、`core/secrets/**`、`application/live_preflight.py`、`config/small_live/**`、`config/soak_demo/**` 在本 plan 全部任务中 diff=0。
- 本 plan 只新增：`src/sigforge/governance/**`、`tests/governance/**`、`config/governance.yaml`、`.github/workflows/governance.yml`、ci.yml 中 test job 加 `--cov-fail-under=75`、pyproject dev extras 加 `vulture>=2.7`。
- exit code：0 = PASS/PENDING（合法）；1 = BLOCK FAIL；2 = runner/config 错误（含 exception 缺 approved_id、未声明 PENDING）；3 = 必需输入缺失。PENDING 绝不伪装成 PASS。
- exception（severity downgrade / Frozen allowlist / baseline 条目）必须携带 `approved_id / reason / approved_at / approver`；C2 不制造、不批准 exception。
- 每任务：TDD（先写失败测试 → 确认失败 → 最小实现 → 确认通过）→ 全量 `pytest -q tests/governance` → Frozen Zone diff 检查 → `rtk git add/commit`（独立 commit）→ 全量回归（至少 `pytest -q --ignore=tests/test_tsfm_kronos_inference.py -m "not windows_only and not embedding_integration"` 与 CI 同参数）。
- **不 push**（push 需用户显式授权）；不修改任何既有测试文件的语义。
- E1.4 与 E1.5 之间存在 **Human Gate checkpoint**（baseline 批准），未批准不得启用 CI 中的 architecture_boundary。

---

## Task 1: governance/model.py —— 核心数据类型

**Files:**
- Create: `src/sigforge/governance/__init__.py`
- Create: `src/sigforge/governance/model.py`
- Create: `tests/governance/__init__.py`（空文件，保持 `tests` 包内模块可导入）
- Test: `tests/governance/test_model.py`

**Interfaces:**
- Consumes: 无（stdlib）
- Produces:
  - `class Verdict(StrEnum): PASS/FAIL/PENDING`
  - `class Severity(StrEnum): BLOCK/WARN`
  - `@dataclass(frozen=True) class Finding: message: str; evidence: dict | None = None`
  - `@dataclass class CheckResult: check_id, severity, verdict, findings: list[Finding], meta: dict, pending_reasons: list[str]`，方法 `to_dict() -> dict`
  - `@dataclass class GovernanceReport: run_id, head_sha, runner_version, checks: dict[str, CheckResult], verdict, pending_reasons, exit_code, warn_findings`，方法 `to_dict() -> dict`
  - `class GovernanceError(RuntimeError)`、`class RunnerError(GovernanceError)`、`class MissingInputError(GovernanceError)`

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_model.py
from __future__ import annotations

import pytest

from sigforge.governance.model import (
    CheckResult,
    Finding,
    GovernanceReport,
    RunnerError,
    Severity,
    Verdict,
)


def test_verdict_and_severity_values() -> None:
    assert [v.value for v in Verdict] == ["PASS", "FAIL", "PENDING"]
    assert [s.value for s in Severity] == ["BLOCK", "WARN"]


def test_check_result_to_dict() -> None:
    res = CheckResult(
        check_id="demo",
        severity=Severity.BLOCK,
        verdict=Verdict.PASS,
        findings=[Finding("ok", {"n": 1})],
        meta={"m": 2},
        pending_reasons=[],
    )
    d = res.to_dict()
    assert d == {
        "severity": "BLOCK",
        "verdict": "PASS",
        "findings": [{"message": "ok", "evidence": {"n": 1}}],
        "meta": {"m": 2},
        "pending_reasons": [],
    }


def test_report_to_dict() -> None:
    res = CheckResult("demo", Severity.BLOCK, Verdict.PASS)
    report = GovernanceReport(
        run_id="r1",
        head_sha="abc",
        runner_version="1",
        checks={"demo": res},
        verdict=Verdict.PASS,
        pending_reasons=[],
        exit_code=0,
        warn_findings=0,
    )
    d = report.to_dict()
    assert d["run_id"] == "r1"
    assert d["verdict"] == "PASS"
    assert d["checks"]["demo"]["verdict"] == "PASS"


def test_error_hierarchy() -> None:
    with pytest.raises(RuntimeError):
        raise RunnerError("boom")
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_model.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/__init__.py
"""C2 Governance-as-Code: read-only governance checks, runner, evidence."""

__version__ = "0.1.0"
```

```python
# src/sigforge/governance/model.py
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    PENDING = "PENDING"


class Severity(StrEnum):
    BLOCK = "BLOCK"
    WARN = "WARN"


class GovernanceError(RuntimeError):
    """Base class for governance runner/config failures."""


class RunnerError(GovernanceError):
    """Invalid check registration or verdict contract violation."""


class MissingInputError(GovernanceError):
    """A required input artifact is missing; fail-closed (exit 3)."""


@dataclass(frozen=True)
class Finding:
    message: str
    evidence: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"message": self.message, "evidence": self.evidence}


@dataclass
class CheckResult:
    check_id: str
    severity: Severity
    verdict: Verdict
    findings: list[Finding] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    pending_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity.value,
            "verdict": self.verdict.value,
            "findings": [f.to_dict() for f in self.findings],
            "meta": self.meta,
            "pending_reasons": list(self.pending_reasons),
        }


@dataclass
class GovernanceReport:
    run_id: str
    head_sha: str
    runner_version: str
    checks: dict[str, CheckResult]
    verdict: Verdict
    pending_reasons: list[str]
    exit_code: int
    warn_findings: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "head_sha": self.head_sha,
            "runner_version": self.runner_version,
            "checks": {cid: res.to_dict() for cid, res in sorted(self.checks.items())},
            "verdict": self.verdict.value,
            "pending_reasons": list(self.pending_reasons),
            "warn_findings": self.warn_findings,
            "exit_code": self.exit_code,
        }
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_model.py -v`
Expected: 4 passed

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`（确认冻结路径 0 diff）；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): core model types for C2 governance checks"`

---

## Task 2: governance/context.py —— git repo-state 枚举

**Files:**
- Create: `src/sigforge/governance/context.py`
- Test: `tests/governance/test_context.py`
- Create: `tests/governance/conftest.py`

**Interfaces:**
- Consumes: `model.GovernanceError`；stdlib `subprocess/dataclasses/Path`
- Produces:
  - `@dataclass(frozen=True) class RepoMutation: kind: str; path: str; xy: str; old_path: str | None = None`
  - `@dataclass class RepoContext: root/config_dir/data_dir/evidence_dir: Path; head_sha: str; mutations: list[RepoMutation]; tracked: set[str]; config_path: Path`
  - `RepoContext.create(root, *, config_path=None, evidence_dir=None) -> RepoContext`
  - `class RepoContextError(GovernanceError)`（git 不可用/非 repo → 由 CLI 映射 exit 2）
  - conftest fixture `git_repo(tmp_path)`：可提交、可造 mutation 的临时 git 仓库

- [ ] **Step 1: 写失败测试 + conftest fixture**

```python
# tests/governance/conftest.py
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


def _git(root: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, timeout=30
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def write_file(root: Path, rel: str, content: str = "x") -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    write_file(tmp_path, "src/sigforge/layer5_execution/oms.py", "class OMS: pass\n")
    write_file(tmp_path, "config/small_live/sigforge.yaml", "force_open: false\n")
    write_file(tmp_path, "README.md", "sigforge\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    return tmp_path
```

```python
# tests/governance/test_context.py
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
    write_file(git_repo, "src/sigforge/layer5_execution/oms.py", "class OMS: pass  # modified\n")
    write_file(git_repo, "src/sigforge/new_file.py", "n = 1\n")
    write_file(git_repo, "old.py", "old\n")
    _git(git_repo, "add", ".")
    _git(git_repo, "commit", "-q", "-m", "snapshot")
    write_file(git_repo, "old.py", "changed\n")  # unstaged modified
    _git(git_repo, "add", "src/sigforge/layer5_execution/oms.py")  # staged modified
    write_file(git_repo, "added.py", "a\n")
    _git(git_repo, "add", "added.py")
    write_file(git_repo, "untracked.py", "u\n")
    _git(git_repo, "mv", "old.py", "renamed.py")

    ctx = RepoContext.create(git_repo)
    kinds = {m.kind for m in ctx.mutations}
    assert kinds >= {"modified", "added", "untracked", "renamed"}
    assert any(m.path == "src/sigforge/layer5_execution/oms.py" for m in ctx.mutations)


def test_tracked_set(git_repo: Path) -> None:
    ctx = RepoContext.create(git_repo)
    assert "src/sigforge/layer5_execution/oms.py" in ctx.tracked


def test_not_a_repo_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(RepoContextError):
        RepoContext.create(tmp_path)
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_context.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance.context'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/context.py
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
    try:
        proc = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=30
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
            evidence_dir=Path(evidence_dir) if evidence_dir else root / ".scratch" / "governance",
            head_sha=head,
            mutations=_enumerate_mutations(root),
            tracked=_tracked_files(root),
            config_path=Path(config_path).resolve() if config_path else root / "config" / "governance.yaml",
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
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_context.py -v`
Expected: 4 passed

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): git repo-state enumeration for frozen-zone guard"`

---

## Task 3: governance/config.py —— 配置单一真相 + exception 闭环

**Files:**
- Create: `src/sigforge/governance/config.py`
- Create: `config/governance.yaml`
- Test: `tests/governance/test_config.py`

**Interfaces:**
- Consumes: `model.GovernanceError`；PyYAML；stdlib `tomllib`（本任务不用）、`datetime`
- Produces:
  - `class GovernanceConfigError(GovernanceError)`
  - `@dataclass(frozen=True) class ExceptionRecord: check_id/approved_id/reason/approved_at/approver; paths: tuple[str, ...]`
  - `@dataclass(frozen=True) class BaselineEdge: src/dst/reason/owner/approved_id`
  - `@dataclass(frozen=True) class ArchitectureBaseline: generated_at/approved_at: str | None; edges: tuple[BaselineEdge, ...]`
  - `@dataclass(frozen=True) class GovernanceConfig: version, checks_enabled: dict[str, bool], frozen_paths, exceptions, live_profiles, thresholds, coverage, inputs: dict[str, str], architecture_baseline`
  - `GovernanceConfig.load(path) -> GovernanceConfig`
  - 校验：必填键；exception 字段齐全且 `approved_at` 可解析 ISO8601；baseline 有 edges 时必须 `approved_at` 非空；checks_enabled 值为 bool

- [ ] **Step 1: 写失败测试 + 默认配置文件**

```yaml
# config/governance.yaml
version: 1
checks_enabled:
  frozen_zone_integrity: true
  security_boundary: true
  governance_state: true
  config_invariant: true
  architecture_boundary: true
  coverage_enforcement: true
  dead_code_report: true
  trend_report: true
frozen_paths:
  - "src/sigforge/layer5_execution"
  - "src/sigforge/core/config/binance_env.py"
  - "src/sigforge/core/secrets"
  - "src/sigforge/application/live_preflight.py"
  - "config/small_live"
  - "config/soak_demo"
exceptions: []
live_profiles:
  - "small_live"
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json"
  readiness_audit_path: "docs/audits/2026-08-30-post-p5-production-readiness-audit/audit.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: ".github/workflows/ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
```

```python
# tests/governance/test_config.py
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.governance.config import GovernanceConfig, GovernanceConfigError


VALID = """
version: 1
checks_enabled:
  frozen_zone_integrity: true
frozen_paths:
  - "src/sigforge/layer5_execution"
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def write_cfg(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "governance.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_loads_valid_config(tmp_path: Path) -> None:
    cfg = GovernanceConfig.load(write_cfg(tmp_path, VALID))
    assert cfg.frozen_paths == ("src/sigforge/layer5_execution",)
    assert cfg.checks_enabled["frozen_zone_integrity"] is True
    assert cfg.architecture_baseline.edges == ()


def test_exception_missing_approved_id_rejected(tmp_path: Path) -> None:
    text = VALID.replace("exceptions: []", """
exceptions:
  - check_id: frozen_zone_integrity
    reason: "no approved_id"
    approved_at: "2026-08-30T00:00:00Z"
    approver: "alice"
""")
    with pytest.raises(GovernanceConfigError):
        GovernanceConfig.load(write_cfg(tmp_path, text))


def test_exception_bad_timestamp_rejected(tmp_path: Path) -> None:
    text = VALID.replace("exceptions: []", """
exceptions:
  - check_id: frozen_zone_integrity
    approved_id: "APP-1"
    reason: "ok"
    approved_at: "not-a-date"
    approver: "alice"
""")
    with pytest.raises(GovernanceConfigError):
        GovernanceConfig.load(write_cfg(tmp_path, text))


def test_baseline_edges_without_approval_rejected(tmp_path: Path) -> None:
    text = VALID.replace(
        "architecture_baseline:\n  generated_at: null\n  approved_at: null\n  edges: []",
        """
architecture_baseline:
  generated_at: "2026-08-30T00:00:00Z"
  approved_at: null
  edges:
    - src: contracts
      dst: layer1_data
      reason: "existing debt"
      owner: "team"
      approved_id: "APP-2"
""",
    )
    with pytest.raises(GovernanceConfigError):
        GovernanceConfig.load(write_cfg(tmp_path, text))


def test_valid_exception_and_baseline_load(tmp_path: Path) -> None:
    text = VALID.replace("exceptions: []", """
exceptions:
  - check_id: frozen_zone_integrity
    approved_id: "APP-1"
    reason: "approved change"
    approved_at: "2026-08-30T00:00:00Z"
    approver: "alice"
""").replace(
        "architecture_baseline:\n  generated_at: null\n  approved_at: null\n  edges: []",
        """
architecture_baseline:
  generated_at: "2026-08-30T00:00:00Z"
  approved_at: "2026-08-30T01:00:00Z"
  edges:
    - src: contracts
      dst: layer1_data
      reason: "existing debt"
      owner: "team"
      approved_id: "APP-2"
""",
    )
    cfg = GovernanceConfig.load(write_cfg(tmp_path, text))
    assert len(cfg.exceptions) == 1
    assert cfg.exceptions[0].approved_id == "APP-1"
    assert cfg.architecture_baseline.edges[0].approved_id == "APP-2"
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_config.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance.config'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/config.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from sigforge.governance.model import GovernanceError


class GovernanceConfigError(GovernanceError):
    """Invalid or incomplete governance configuration."""


_REQUIRED = {
    "version",
    "checks_enabled",
    "frozen_paths",
    "exceptions",
    "live_profiles",
    "thresholds",
    "coverage",
    "inputs",
    "architecture_baseline",
}


@dataclass(frozen=True)
class ExceptionRecord:
    check_id: str
    approved_id: str
    reason: str
    approved_at: str
    approver: str
    paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class BaselineEdge:
    src: str
    dst: str
    reason: str
    owner: str
    approved_id: str


@dataclass(frozen=True)
class ArchitectureBaseline:
    generated_at: str | None
    approved_at: str | None
    edges: tuple[BaselineEdge, ...]


@dataclass(frozen=True)
class GovernanceConfig:
    version: int
    checks_enabled: dict[str, bool]
    frozen_paths: tuple[str, ...]
    exceptions: tuple[ExceptionRecord, ...]
    live_profiles: tuple[str, ...]
    thresholds: dict[str, float]
    coverage: dict[str, Any]
    inputs: dict[str, str]
    architecture_baseline: ArchitectureBaseline

    @classmethod
    def load(cls, path: str | Path) -> "GovernanceConfig":
        path = Path(path)
        if not path.is_file():
            raise GovernanceConfigError(f"governance config missing: {path}")
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        missing = _REQUIRED - set(raw)
        if missing:
            raise GovernanceConfigError(f"config missing keys: {sorted(missing)}")
        if not isinstance(raw["checks_enabled"], dict) or not all(
            isinstance(v, bool) for v in raw["checks_enabled"].values()
        ):
            raise GovernanceConfigError("checks_enabled must map to booleans")
        if not raw["frozen_paths"]:
            raise GovernanceConfigError("frozen_paths must not be empty")
        exceptions = tuple(_parse_exception(e, i) for i, e in enumerate(raw["exceptions"]))
        baseline = _parse_baseline(raw["architecture_baseline"])
        return cls(
            version=int(raw["version"]),
            checks_enabled=dict(raw["checks_enabled"]),
            frozen_paths=tuple(str(p) for p in raw["frozen_paths"]),
            exceptions=exceptions,
            live_profiles=tuple(str(p) for p in raw["live_profiles"]),
            thresholds={str(k): float(v) for k, v in raw["thresholds"].items()},
            coverage=dict(raw["coverage"]),
            inputs={str(k): str(v) for k, v in raw["inputs"].items()},
            architecture_baseline=baseline,
        )


def _parse_exception(item: Any, index: int) -> ExceptionRecord:
    if not isinstance(item, dict):
        raise GovernanceConfigError(f"exception[{index}] must be a mapping")
    for key in ("check_id", "approved_id", "reason", "approved_at", "approver"):
        if not item.get(key):
            raise GovernanceConfigError(f"exception[{index}] missing required field: {key}")
    try:
        datetime.fromisoformat(str(item["approved_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise GovernanceConfigError(
            f"exception[{index}] approved_at not ISO8601: {item['approved_at']}"
        ) from exc
    return ExceptionRecord(
        check_id=str(item["check_id"]),
        approved_id=str(item["approved_id"]),
        reason=str(item["reason"]),
        approved_at=str(item["approved_at"]),
        approver=str(item["approver"]),
        paths=tuple(str(p) for p in (item.get("paths") or [])),
    )


def _parse_baseline(item: Any) -> ArchitectureBaseline:
    if not isinstance(item, dict):
        raise GovernanceConfigError("architecture_baseline must be a mapping")
    edges = tuple(_parse_edge(e, i) for i, e in enumerate(item.get("edges") or []))
    if edges and not item.get("approved_at"):
        raise GovernanceConfigError(
            "architecture_baseline has edges but no approved_at (Human Gate required)"
        )
    return ArchitectureBaseline(
        generated_at=item.get("generated_at"),
        approved_at=item.get("approved_at"),
        edges=edges,
    )


def _parse_edge(item: Any, index: int) -> BaselineEdge:
    if not isinstance(item, dict):
        raise GovernanceConfigError(f"baseline edge[{index}] must be a mapping")
    for key in ("src", "dst", "reason", "owner", "approved_id"):
        if not item.get(key):
            raise GovernanceConfigError(f"baseline edge[{index}] missing required field: {key}")
    return BaselineEdge(
        src=str(item["src"]),
        dst=str(item["dst"]),
        reason=str(item["reason"]),
        owner=str(item["owner"]),
        approved_id=str(item["approved_id"]),
    )
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_config.py -v`
Expected: 5 passed；并 smoke 加载真实配置：`python -c "from sigforge.governance.config import GovernanceConfig; print(GovernanceConfig.load('config/governance.yaml').version)"` → `1`

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance config/governance.yaml tests/governance && rtk git commit -m "feat(governance): config single-source with exception closed-loop schema"`

---

## Task 4: governance/runner.py + evidence.py —— 聚合 verdict、exit code、artifact 落盘

**Files:**
- Create: `src/sigforge/governance/runner.py`
- Create: `src/sigforge/governance/evidence.py`
- Test: `tests/governance/test_runner.py`
- Test: `tests/governance/test_evidence.py`

**Interfaces:**
- Consumes: `model.*`、`context.RepoContext`、`config.GovernanceConfig`
- Produces:
  - `class Check(Protocol): check_id: str; severity: Severity; pending_allowed: bool; run(ctx, cfg) -> CheckResult`
  - `register(check: Check) -> None`；`REGISTRY: dict[str, Check]`
  - `run_all(ctx, cfg, *, check_ids: list[str] | None = None) -> GovernanceReport`
    - 聚合：任意 BLOCK FAIL → FAIL/exit 1；否则任意 PENDING → PENDING/exit 0；否则 PASS/exit 0
    - PENDING 契约：`check.pending_allowed=False` 却返回 PENDING → `RunnerError`（exit 2）
    - 未知 check_id → `RunnerError`
    - WARN findings 计数进 `warn_findings`，不影响 exit
  - `write_evidence(report, out_dir: Path) -> Path`（每 check 一个 JSON + summary.json，`sort_keys=True`）
  - `make_run_id() -> str`（`%Y%m%dT%H%M%SZ`）

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_runner.py
from __future__ import annotations

import pytest

from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    RunnerError,
    Severity,
    Verdict,
)
from sigforge.governance.runner import REGISTRY, register, run_all


class _Stub:
    def __init__(self, check_id: str, verdict: Verdict, *, pending_allowed: bool = False) -> None:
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


def _clear(id_: str) -> None:
    REGISTRY.pop(id_, None)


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
```

```python
# tests/governance/test_evidence.py
from __future__ import annotations

import json
from pathlib import Path

from sigforge.governance.evidence import write_evidence
from sigforge.governance.model import CheckResult, GovernanceReport, Severity, Verdict


def _report() -> GovernanceReport:
    res = CheckResult("demo", Severity.BLOCK, Verdict.PASS, meta={"n": 1})
    return GovernanceReport(
        run_id="20260830T000000Z",
        head_sha="abc123",
        runner_version="1",
        checks={"demo": res},
        verdict=Verdict.PASS,
        pending_reasons=[],
        exit_code=0,
    )


def test_writes_summary_and_per_check(tmp_path: Path) -> None:
    out = tmp_path / "ev"
    summary = write_evidence(_report(), out)
    assert summary.name == "summary.json"
    assert (out / "demo.json").is_file()
    data = json.loads(summary.read_text(encoding="utf-8"))
    assert data["verdict"] == "PASS"
    assert data["checks"]["demo"]["meta"] == {"n": 1}


def test_deterministic_bytes(tmp_path: Path) -> None:
    out1 = tmp_path / "a"
    out2 = tmp_path / "b"
    write_evidence(_report(), out1)
    write_evidence(_report(), out2)
    assert (out1 / "summary.json").read_bytes() == (out2 / "summary.json").read_bytes()
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_runner.py tests/governance/test_evidence.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance.runner'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/runner.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from sigforge.governance.context import RepoContext
from sigforge.governance.model import (
    CheckResult,
    GovernanceReport,
    RunnerError,
    Severity,
    Verdict,
)


class Check(Protocol):
    check_id: str
    severity: Severity
    pending_allowed: bool

    def run(self, ctx: RepoContext, cfg: object) -> CheckResult: ...


REGISTRY: dict[str, Check] = {}


def register(check: Check) -> None:
    REGISTRY[check.check_id] = check


def make_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def run_all(
    ctx: RepoContext,
    cfg: object,
    *,
    check_ids: list[str] | None = None,
) -> GovernanceReport:
    ids = sorted(check_ids) if check_ids is not None else sorted(REGISTRY)
    unknown = [cid for cid in ids if cid not in REGISTRY]
    if unknown:
        raise RunnerError(f"unknown check ids: {unknown}")
    results: dict[str, CheckResult] = {}
    for cid in ids:
        check = REGISTRY[cid]
        results[cid] = check.run(ctx, cfg)
    for cid, res in results.items():
        if res.verdict is Verdict.PENDING and not REGISTRY[cid].pending_allowed:
            raise RunnerError(
                f"check {cid} returned PENDING but pending is not declared for it"
            )
        if res.verdict is Verdict.PENDING and not res.pending_reasons:
            raise RunnerError(f"check {cid} returned PENDING without pending_reasons")
    block_fail = any(
        res.severity is Severity.BLOCK and res.verdict is Verdict.FAIL
        for res in results.values()
    )
    any_pending = any(res.verdict is Verdict.PENDING for res in results.values())
    if block_fail:
        verdict = Verdict.FAIL
    elif any_pending:
        verdict = Verdict.PENDING
    else:
        verdict = Verdict.PASS
    pending_reasons = [
        reason
        for res in results.values()
        for reason in res.pending_reasons
    ]
    warn_findings = sum(
        len(res.findings) for res in results.values() if res.severity is Severity.WARN
    )
    return GovernanceReport(
        run_id=make_run_id(),
        head_sha=ctx.head_sha,
        runner_version="1",
        checks=results,
        verdict=verdict,
        pending_reasons=pending_reasons,
        exit_code=1 if verdict is Verdict.FAIL else 0,
        warn_findings=warn_findings,
    )
```

```python
# src/sigforge/governance/evidence.py
from __future__ import annotations

import json
from pathlib import Path

from sigforge.governance.model import GovernanceReport


def write_evidence(report: GovernanceReport, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    for cid, res in report.checks.items():
        (out_dir / f"{cid}.json").write_text(
            json.dumps(res.to_dict(), sort_keys=True, indent=2), encoding="utf-8"
        )
    summary = out_dir / "summary.json"
    summary.write_text(
        json.dumps(report.to_dict(), sort_keys=True, indent=2), encoding="utf-8"
    )
    return summary
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_runner.py tests/governance/test_evidence.py -v`
Expected: 8 passed

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): runner aggregate verdict + evidence writer"`

---

## Task 5: governance/cli.py + __main__.py —— E1.1 完成

**Files:**
- Create: `src/sigforge/governance/cli.py`
- Create: `src/sigforge/governance/__main__.py`
- Test: `tests/governance/test_cli.py`

**Interfaces:**
- Consumes: `context.RepoContext`、`config.GovernanceConfig`、`runner.run_all`、`evidence.write_evidence`
- Produces:
  - `build_parser() -> argparse.ArgumentParser`：`check` 子命令；`--check`（repeatable）、`--format {text,json}`、`--output PATH`、`--root PATH`、`--config PATH`
  - `main(argv: list[str] | None = None) -> int`：catch `MissingInputError → 3`；`GovernanceError → 2`；正常返回 report.exit_code
  - `entry()`：`raise SystemExit(main())`

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_cli.py
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


CLI_CFG = """
version: 1
checks_enabled: {}
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _write_config(git_repo: Path) -> None:
    p = git_repo / "config" / "governance.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(CLI_CFG, encoding="utf-8")


def _run_cli(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "sigforge.governance", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_cli_empty_registry_exit_0(git_repo: Path) -> None:
    _write_config(git_repo)
    proc = _run_cli(git_repo, "check", "--check")
    assert proc.returncode == 0


def test_cli_unknown_check_exit_2(git_repo: Path) -> None:
    _write_config(git_repo)
    proc = _run_cli(git_repo, "check", "--check", "nope")
    assert proc.returncode == 2


def test_cli_json_output_and_evidence(git_repo: Path, tmp_path: Path) -> None:
    _write_config(git_repo)
    out = tmp_path / "ev"
    proc = _run_cli(
        git_repo,
        "check",
        "--check",
        "--format",
        "json",
        "--output",
        str(out),
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["verdict"] in {"PASS", "PENDING", "FAIL"}
    assert (out / "summary.json").is_file()
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_cli.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance.__main__'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/cli.py
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.evidence import write_evidence
from sigforge.governance.model import GovernanceError, MissingInputError
from sigforge.governance.runner import run_all


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sigforge.governance")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run governance checks")
    check.add_argument("--check", action="append", default=None, dest="check_ids")
    check.add_argument("--format", choices=["text", "json"], default="text")
    check.add_argument("--output", type=Path, default=None)
    check.add_argument("--root", type=Path, default=Path("."))
    check.add_argument("--config", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        ctx = RepoContext.create(args.root, config_path=args.config)
        cfg = GovernanceConfig.load(ctx.config_path)
        report = run_all(ctx, cfg, check_ids=args.check_ids)
    except MissingInputError as exc:
        print(json.dumps({"verdict": "ERROR", "exit_code": 3, "error": str(exc)}))
        return 3
    except GovernanceError as exc:
        print(json.dumps({"verdict": "ERROR", "exit_code": 2, "error": str(exc)}))
        return 2
    if args.output is not None:
        write_evidence(report, Path(args.output))
    elif ctx.evidence_dir is not None:
        write_evidence(report, ctx.evidence_dir / report.run_id)
    if args.format == "json":
        print(json.dumps(report.to_dict(), sort_keys=True, indent=2))
    else:
        _print_text(report)
    return report.exit_code


def _print_text(report: object) -> None:  # noqa: ANN001
    d = report.to_dict()
    print(f"run_id={d['run_id']} head={d['head_sha'][:12]} verdict={d['verdict']} "
          f"exit_code={d['exit_code']} warn_findings={d['warn_findings']}")
    for cid, res in sorted(d["checks"].items()):
        print(f"  {cid}: {res['severity']} {res['verdict']} "
              f"findings={len(res['findings'])} pending={res['pending_reasons']}")


def entry() -> None:
    raise SystemExit(main())
```

```python
# src/sigforge/governance/__main__.py
from sigforge.governance.cli import entry

entry()
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_cli.py -v`
Expected: 3 passed；并手动 smoke：`python -m sigforge.governance check --check --format text`（在仓库根，exit 0，verdict=PASS，无 check 注册）

- [ ] **Step 5: Frozen Zone 检查 + 提交（E1.1 出口）**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): CLI + __main__ entry (E1.1 complete)"`；随后跑全量回归（Global Constraints 中命令），确认 CI 同参数下绿。

---

## Task 6: frozen_zone_integrity check —— E1.2（A2 全 repo-state）

**Files:**
- Create: `src/sigforge/governance/checks/__init__.py`
- Create: `src/sigforge/governance/checks/frozen_zone_integrity.py`
- Test: `tests/governance/test_frozen_zone_integrity.py`

**Interfaces:**
- Consumes: `context.RepoContext/RepoMutation`、`config.GovernanceConfig/ExceptionRecord`
- Produces:
  - `class FrozenZoneIntegrityCheck: check_id="frozen_zone_integrity"; severity=Severity.BLOCK; pending_allowed=False; run(ctx, cfg) -> CheckResult`
  - helper `under_frozen(path: str, frozen_paths) -> bool`（`/` 归一化前缀匹配）
  - 逻辑：对每个 mutation，若 `path` 或 `old_path` 命中冻结路径且无 exception 覆盖 → FAIL finding；冻结目录下非 tracked 且非 ignored 文件 → BLOCK；ignored 产物（`__pycache__` 等）→ WARN finding；meta `{"violations": n, "warn_ignored": n}`

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_frozen_zone_integrity.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Severity, Verdict
from tests.governance.conftest import write_file


FROZEN_CFG = """
version: 1
checks_enabled:
  frozen_zone_integrity: true
frozen_paths:
  - "src/sigforge/layer5_execution"
  - "config/small_live"
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path, *, exceptions: str = "") -> GovernanceConfig:
    text = FROZEN_CFG.replace("exceptions: []", exceptions or "exceptions: []")
    p = tmp_path / "cfg.yaml"
    p.write_text(text, encoding="utf-8")
    return GovernanceConfig.load(p)


def _run(root: Path, cfg: GovernanceConfig) -> object:
    return FrozenZoneIntegrityCheck().run(RepoContext.create(root), cfg)


def test_clean_frozen_tree_passes(git_repo: Path, tmp_path: Path) -> None:
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_staged_modification_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(git_repo, "src/sigforge/layer5_execution/oms.py", "class OMS: pass  # x\n")
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert res.severity is Severity.BLOCK
    assert any("layer5_execution/oms.py" in f.message for f in res.findings)


def test_untracked_file_in_frozen_dir_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(git_repo, "src/sigforge/layer5_execution/new_secret.py", "x = 1\n")
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_delete_in_frozen_dir_fails(git_repo: Path, tmp_path: Path) -> None:
    (git_repo / "src/sigforge/layer5_execution/oms.py").unlink()
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_approved_exception_allows_mutation(git_repo: Path, tmp_path: Path) -> None:
    write_file(git_repo, "src/sigforge/layer5_execution/oms.py", "class OMS: pass  # x\n")
    exceptions = """
exceptions:
  - check_id: frozen_zone_integrity
    approved_id: "APP-9"
    reason: "approved frozen change"
    approved_at: "2026-08-30T00:00:00Z"
    approver: "alice"
    paths: ["src/sigforge/layer5_execution/oms.py"]
"""
    res = _run(git_repo, _cfg(tmp_path, exceptions=exceptions))
    assert res.verdict is Verdict.PASS


def test_non_frozen_change_passes(git_repo: Path, tmp_path: Path) -> None:
    write_file(git_repo, "README.md", "changed\n")
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PASS
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_frozen_zone_integrity.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance.checks'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/checks/__init__.py
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
```

```python
# src/sigforge/governance/checks/frozen_zone_integrity.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext, RepoMutation
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict


def under_frozen(path: str, frozen_paths: tuple[str, ...]) -> str | None:
    norm = path.replace("\\", "/")
    for fp in frozen_paths:
        f = fp.replace("\\", "/")
        if norm == f or norm.startswith(f.rstrip("/") + "/"):
            return fp
    return None


class FrozenZoneIntegrityCheck:
    check_id = "frozen_zone_integrity"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        exceptions = [e for e in cfg.exceptions if e.check_id == self.check_id]

        def covered(rel: str) -> bool:
            return any(rel in e.paths for e in exceptions)

        violations = 0
        warn_ignored = 0
        for m in ctx.mutations:
            if m.kind == "ignored":
                continue
            hit = under_frozen(m.path, cfg.frozen_paths) or (
                m.old_path is not None and under_frozen(m.old_path, cfg.frozen_paths)
            )
            if not hit:
                continue
            if covered(m.path):
                continue
            violations += 1
            findings.append(
                Finding(
                    f"frozen path mutation: {m.kind} {m.path} (frozen: {hit})",
                    {"kind": m.kind, "path": m.path, "old_path": m.old_path, "xy": m.xy},
                )
            )

        for fp in cfg.frozen_paths:
            base = ctx.root / fp
            if not base.is_dir():
                continue
            for f in base.rglob("*"):
                if not f.is_file():
                    continue
                rel = f.relative_to(ctx.root).as_posix()
                if rel in ctx.tracked:
                    continue
                if ctx.is_ignored(rel):
                    warn_ignored += 1
                    findings.append(Finding(f"ignored artifact under frozen path: {rel}"))
                else:
                    violations += 1
                    findings.append(
                        Finding(f"untracked non-ignored file under frozen path: {rel}")
                    )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if violations else Verdict.PASS,
            findings=findings,
            meta={"violations": violations, "warn_ignored": warn_ignored},
        )
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_frozen_zone_integrity.py -v`
Expected: 6 passed；在真实仓库 smoke：`python -m sigforge.governance check --check frozen_zone_integrity --format json`（工作树含 USER WIP，冻结路径应 0 mutation → PASS）

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): frozen-zone integrity check over full repo-state"`

---

## Task 7: security_boundary check —— 下单 API 越界 + live profile 语义

**Files:**
- Create: `src/sigforge/governance/checks/security_boundary.py`
- Modify: `src/sigforge/governance/checks/__init__.py`
- Test: `tests/governance/test_security_boundary.py`

**Interfaces:**
- Consumes: `scan` 无关；正则扫描 src（排除 `layer5_execution`）；PyYAML 解析 profile
- Produces:
  - `class SecurityBoundaryCheck: check_id="security_boundary"; BLOCK; pending_allowed=False`
  - `_ORDER_CALL_PATTERNS = (r"\.create_entry_order\s*\(", r"\.create_order\s*\(", r"\.execute_intent\s*\(")`
  - `_allowed_path_prefix = ("src/sigforge/layer5_execution",)`
  - profile 规则：`force_open` 必须为 `false`；`auto_confirm_modes` 不得含 `"live"`；AST 检查 `ExecutionSettings` 中所有 `*_v0`/`*_v1` bool 字段默认 `False`

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_security_boundary.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  security_boundary: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def test_clean_repo_passes(git_repo: Path, tmp_path: Path) -> None:
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_order_call_in_cognition_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer4_decision/bad.py",
        "self.exchange.create_entry_order(symbol='X')\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("layer4_decision/bad.py" in f.message for f in res.findings)


def test_order_call_in_layer5_allowed(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer5_execution/oms.py",
        "self.exchange.create_entry_order(symbol='X')\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_regex_string_is_not_a_call(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer4_decision/runtime/negative_paths.py",
        'BAD = r"create_entry_order\\s*\\("\n',
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_live_profile_force_open_true_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "config/small_live/sigforge.yaml",
        "safety:\n  force_open: true\n  auto_confirm_modes: []\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_live_profile_auto_confirm_live_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "config/small_live/sigforge.yaml",
        "safety:\n  force_open: false\n  auto_confirm_modes: [live]\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_settings_v0_flag_default_true_fails(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/core/config/settings.py",
        "class ExecutionSettings:\n    kill_switch_v0: bool = True\n",
    )
    res = SecurityBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_security_boundary.py -v`
Expected: `ModuleNotFoundError: No module named 'sigforge.governance.checks.security_boundary'`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/checks/security_boundary.py
from __future__ import annotations

import ast
import re
from pathlib import Path

import yaml

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict


_ORDER_CALL_PATTERNS = (
    r"\.create_entry_order\s*\(",
    r"\.create_order\s*\(",
    r"\.execute_intent\s*\(",
)
_ALLOWED_PREFIX = ("src/sigforge/layer5_execution",)


def _find_key(doc: object, key: str) -> object | None:
    if isinstance(doc, dict):
        if key in doc:
            return doc[key]
        for v in doc.values():
            found = _find_key(v, key)
            if found is not None:
                return found
    return None


class SecurityBoundaryCheck:
    check_id = "security_boundary"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        src_root = ctx.root / cfg.inputs["source_root"]
        for f in src_root.rglob("*.py"):
            rel = f.relative_to(ctx.root).as_posix()
            if rel.startswith(_ALLOWED_PREFIX):
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            for pattern in _ORDER_CALL_PATTERNS:
                for match in re.finditer(pattern, text):
                    line = text.count("\n", 0, match.start()) + 1
                    findings.append(
                        Finding(
                            f"order API call outside L5: {rel}:{line}",
                            {"file": rel, "line": line, "pattern": pattern},
                        )
                    )

        for profile in cfg.live_profiles:
            profile_path = ctx.root / "config" / profile / "sigforge.yaml"
            if not profile_path.is_file():
                findings.append(Finding(f"live profile missing: {profile_path}"))
                continue
            doc = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
            force_open = _find_key(doc, "force_open")
            auto_confirm = _find_key(doc, "auto_confirm_modes")
            if force_open is not False:
                findings.append(
                    Finding(
                        f"live profile {profile} force_open must be false",
                        {"value": force_open},
                    )
                )
            if auto_confirm is not None and "live" in [str(m).lower() for m in auto_confirm]:
                findings.append(
                    Finding(f"live profile {profile} auto_confirm_modes contains live")
                )

        settings_file = src_root / "core" / "config" / "settings.py"
        if settings_file.is_file():
            findings.extend(
                _flag_default_off_findings(settings_file.read_text(encoding="utf-8"))
            )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={"call_findings": len(findings)},
        )


def _flag_default_off_findings(source: str) -> list[Finding]:
    tree = ast.parse(source)
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "ExecutionSettings":
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.AnnAssign) or stmt.value is None:
                continue
            name = stmt.target.id if isinstance(stmt.target, ast.Name) else ""
            if not (name.endswith("_v0") or name.endswith("_v1")):
                continue
            if isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                findings.append(
                    Finding(f"execution flag {name} defaults to True (must be False)")
                )
    return findings
```

```python
# src/sigforge/governance/checks/__init__.py（更新为）
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
register(SecurityBoundaryCheck())
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_security_boundary.py -v`
Expected: 7 passed；真实仓库 smoke：`python -m sigforge.governance check --check security_boundary --format json` → 应为 PASS（negative_paths/venue_readiness 是字符串/注释，不会被 `\.create_order\(` 命中）

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): security boundary check (order API + live profile semantics)"`

---

## Task 8: governance_state check —— P5 / readiness / certification 一致性

**Files:**
- Create: `src/sigforge/governance/checks/governance_state.py`
- Modify: `src/sigforge/governance/checks/__init__.py`
- Test: `tests/governance/test_governance_state.py`

**Interfaces:**
- Consumes: `config.GovernanceConfig.inputs`；`model.MissingInputError`；stdlib json/glob
- Produces:
  - `class GovernanceStateCheck: check_id="governance_state"; BLOCK; pending_allowed=True`
  - `_validate_p5(state: dict, baseline: dict | None) -> tuple[list[Finding], str | None]`（PENDING reason 或 None）
  - `_validate_readiness(audit: dict, required: int) -> tuple[list[Finding], str | None]`
  - `_validate_cert_artifacts(files: list[Path]) -> tuple[list[Finding], int]`
  - P5 锚定 baseline：首次运行写 `.scratch/governance/p5_anchor_baseline.json`；后续 day0/anchor/completion 变更 → FAIL

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_governance_state.py
from __future__ import annotations

import json
from pathlib import Path

from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import MissingInputError, Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  governance_state: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "docs/audits/p5/p5_continuity_state.json"
  readiness_audit_path: "docs/audits/readiness/audit.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def _p5_state(day0: str = "2026-08-28", anchor: str = "2026-08-28T14:43:25Z", *, status: str = "P5_IN_PROGRESS", qualifying: int = 2) -> dict:
    return {
        "status": status,
        "day0_utc": day0,
        "day0_anchor_ts_utc": anchor,
        "completion_target_utc": "2026-09-04T14:43:25Z",
        "chain_days_utc": [
            "2026-08-28", "2026-08-29", "2026-08-30",
            "2026-08-31", "2026-09-01", "2026-09-02", "2026-09-03",
        ],
        "qualifying_days": ["2026-08-28", "2026-08-29"][:qualifying],
        "pending_days": ["2026-08-30", "2026-08-31", "2026-09-01", "2026-09-02", "2026-09-03"][: max(0, 7 - qualifying)],
        "failed_days": [],
        "missing_days": [],
    }


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(_p5_state(), sort_keys=True),
    )
    write_file(
        git_repo,
        "docs/audits/readiness/audit.json",
        json.dumps(
            {
                "kind": "post_p5_production_readiness_audit",
                "qualifying_count": 2,
                "required_qualifying_days": 7,
                "verdict": "INCOMPLETE",
            },
            sort_keys=True,
        ),
    )


def _run(root: Path, cfg: GovernanceConfig) -> object:
    return GovernanceStateCheck().run(RepoContext.create(root), cfg)


def test_p5_in_progress_and_readiness_incomplete_is_pending(
    git_repo: Path, tmp_path: Path
) -> None:
    _seed(git_repo)
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PENDING
    assert res.pending_reasons


def test_missing_p5_state_is_missing_input(git_repo: Path, tmp_path: Path) -> None:
    import pytest

    with pytest.raises(MissingInputError):
        _run(git_repo, _cfg(tmp_path))


def test_p5_anchor_mutation_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    _run(git_repo, _cfg(tmp_path))  # 第一次运行写入 baseline
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(_p5_state(day0="2026-08-29"), sort_keys=True),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_p5_status_pass_with_7_days_passes(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    state = _p5_state(status="P5_PASS", qualifying=7)
    state["pending_days"] = []
    write_file(
        git_repo,
        "docs/audits/p5/p5_continuity_state.json",
        json.dumps(state, sort_keys=True),
    )
    write_file(
        git_repo,
        "docs/audits/readiness/audit.json",
        json.dumps(
            {
                "kind": "post_p5_production_readiness_audit",
                "qualifying_count": 7,
                "required_qualifying_days": 7,
                "verdict": "PASS",
            },
            sort_keys=True,
        ),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_cert_artifact_contradiction_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "docs/audits/cert/certification_decision.json",
        json.dumps(
            {
                "certified_candidate": True,
                "final_state": "NOT_CERTIFIED",
                "decision_tree": [
                    {"case": "A", "condition": True, "result": "PASS"},
                ],
                "evidence_chain_recheck": {"1_sample_count_ge_50": True},
                "execution_blocked": False,
                "real_trading_eligible": False,
            },
            sort_keys=True,
        ),
    )
    res = _run(git_repo, _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("certification_decision.json" in f.message for f in res.findings)
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_governance_state.py -v`
Expected: `ModuleNotFoundError`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/checks/governance_state.py
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, MissingInputError, Severity, Verdict


class GovernanceStateCheck:
    check_id = "governance_state"
    severity = Severity.BLOCK
    pending_allowed = True

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        pending: list[str] = []
        p5_path = ctx.root / cfg.inputs["p5_state_path"]
        readiness_path = ctx.root / cfg.inputs["readiness_audit_path"]
        if not p5_path.is_file():
            raise MissingInputError(f"p5 state missing: {p5_path}")
        if not readiness_path.is_file():
            raise MissingInputError(f"readiness audit missing: {readiness_path}")

        p5 = json.loads(p5_path.read_text(encoding="utf-8"))
        findings.extend(_validate_p5(p5, ctx))
        if p5.get("status") == "P5_IN_PROGRESS":
            pending.append("p5 continuity in progress (time-gated)")

        audit = json.loads(readiness_path.read_text(encoding="utf-8"))
        f, p = _validate_readiness(audit)
        findings.extend(f)
        pending.extend(p)

        cert_files = sorted(ctx.root.glob(cfg.inputs["certification_glob"]))
        f2, certified_count = _validate_cert_artifacts(cert_files)
        findings.extend(f2)
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PENDING if pending else Verdict.PASS,
            findings=findings,
            meta={
                "p5_status": p5.get("status"),
                "readiness_verdict": audit.get("verdict"),
                "certified_candidates": certified_count,
            },
            pending_reasons=pending,
        )


def _validate_p5(state: dict, ctx: RepoContext) -> list[Finding]:
    findings: list[Finding] = []
    try:
        anchor = datetime.fromisoformat(str(state["day0_anchor_ts_utc"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return [Finding("p5 state missing/invalid day0_anchor_ts_utc")]
    expected_target = (anchor + timedelta(hours=168)).isoformat()
    expected_days = [(anchor + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    if state.get("completion_target_utc") != expected_target:
        findings.append(Finding("p5 completion_target mismatch", {"expected": expected_target}))
    if state.get("chain_days_utc") != expected_days:
        findings.append(Finding("p5 chain_days mismatch", {"expected": expected_days}))
    qualifying = set(state.get("qualifying_days") or [])
    pending_days = set(state.get("pending_days") or [])
    if not qualifying.issubset(set(expected_days)):
        findings.append(Finding("p5 qualifying_days outside chain"))
    if state.get("status") == "P5_PASS":
        if len(qualifying) != 7 or pending_days:
            findings.append(Finding("p5 status PASS but qualifying != 7 or pending non-empty"))
    else:
        if state.get("status") != "P5_IN_PROGRESS":
            findings.append(Finding(f"unknown p5 status: {state.get('status')}"))
        if len(qualifying) >= 7 and not pending_days:
            findings.append(Finding("p5 in progress but all days qualifying"))
    _check_anchor_baseline(state, ctx, findings)
    return findings


def _check_anchor_baseline(state: dict, ctx: RepoContext, findings: list[Finding]) -> None:
    baseline_dir = ctx.evidence_dir
    baseline_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = baseline_dir / "p5_anchor_baseline.json"
    snapshot = {
        "day0_utc": state.get("day0_utc"),
        "day0_anchor_ts_utc": state.get("day0_anchor_ts_utc"),
        "completion_target_utc": state.get("completion_target_utc"),
    }
    if baseline_path.is_file():
        prior = json.loads(baseline_path.read_text(encoding="utf-8"))
        for key in snapshot:
            if prior.get(key) != snapshot[key]:
                findings.append(
                    Finding(f"p5 anchor baseline mutated: {key}", {"prior": prior.get(key), "now": snapshot[key]})
                )
    else:
        baseline_path.write_text(json.dumps(snapshot, sort_keys=True, indent=2), encoding="utf-8")


def _validate_readiness(audit: dict) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    pending: list[str] = []
    try:
        count = int(audit["qualifying_count"])
        required = int(audit["required_qualifying_days"])
    except (KeyError, TypeError, ValueError):
        return [Finding("readiness audit missing qualifying fields")], []
    derived = "PASS" if count >= required else "INCOMPLETE"
    if audit.get("verdict") != derived:
        findings.append(Finding("readiness verdict mismatch", {"derived": derived}))
    if derived == "INCOMPLETE":
        pending.append(f"post-p5 readiness audit incomplete ({count}/{required})")
    return findings, pending


def _validate_cert_artifacts(files: list[Path]) -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    certified = 0
    for path in files:
        doc = json.loads(path.read_text(encoding="utf-8"))
        certified_candidate = bool(doc.get("certified_candidate"))
        final_state = doc.get("final_state")
        if certified_candidate:
            certified += 1
        tree_results = [str(r.get("result", "")) for r in (doc.get("decision_tree") or [])]
        any_fail = any("FAIL" in r for r in tree_results)
        if any_fail and final_state in {"CERTIFIED", "CERTIFIED_CANDIDATE"}:
            findings.append(Finding(f"{path.name}: final_state certified despite decision FAIL"))
        recheck = doc.get("evidence_chain_recheck") or {}
        all_true = all(v is True for v in recheck.values())
        if certified_candidate and (not all_true or final_state != "CERTIFIED"):
            findings.append(Finding(f"{path.name}: certified_candidate contradicts evidence/final_state"))
        if doc.get("execution_blocked") is False and final_state != "CERTIFIED":
            findings.append(Finding(f"{path.name}: not certified but execution not blocked"))
        if doc.get("real_trading_eligible") is True and not certified_candidate:
            findings.append(Finding(f"{path.name}: real_trading_eligible without certified candidate"))
    return findings, certified
```

```python
# src/sigforge/governance/checks/__init__.py（更新为）
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
register(SecurityBoundaryCheck())
register(GovernanceStateCheck())
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_governance_state.py -v`
Expected: 5 passed；真实仓库 smoke：`python -m sigforge.governance check --check governance_state --format json` → 预期 `PENDING`（P5 in progress，readiness 2/7）且 exit 0

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): governance-state consistency check (p5/readiness/certification)"`

---

## Task 9: config_invariant check —— 认证阈值 AST 校验

**Files:**
- Create: `src/sigforge/governance/checks/config_invariant.py`
- Modify: `src/sigforge/governance/checks/__init__.py`
- Test: `tests/governance/test_config_invariant.py`

**Interfaces:**
- Consumes: `config.GovernanceConfig.thresholds/checks_enabled`；stdlib ast/tomllib
- Produces:
  - `class ConfigInvariantCheck: check_id="config_invariant"; BLOCK; pending_allowed=False`
  - `_read_threshold_from_ast(path, name) -> float | None`
  - `_read_func_default(path, func, arg) -> float | None`
  - 校验 `production_contract.py::PRODUCTION_MIN_EDGE_BPS == 22.0`、`research_evaluation.py::has_sufficient_evidence(min_samples) == 50`；缺失源文件 → MissingInputError；`checks_enabled` 非空且值全 bool（配置加载已保证，冗余断言）

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_config_invariant.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  config_invariant: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/production_contract.py",
        "PRODUCTION_MIN_EDGE_BPS = 22.0\n",
    )
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/research_evaluation.py",
        "def has_sufficient_evidence(self, min_samples: int = 50) -> bool:\n    return True\n",
    )


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def test_matching_thresholds_pass(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_edge_threshold_change_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/production_contract.py",
        "PRODUCTION_MIN_EDGE_BPS = 15.0\n",
    )
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
    assert any("PRODUCTION_MIN_EDGE_BPS" in f.message for f in res.findings)


def test_min_samples_change_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "src/sigforge/layer7_evolution/alpha/research_evaluation.py",
        "def has_sufficient_evidence(self, min_samples: int = 30) -> bool:\n    return True\n",
    )
    res = ConfigInvariantCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_config_invariant.py -v`
Expected: `ModuleNotFoundError`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/checks/config_invariant.py
from __future__ import annotations

import ast
from pathlib import Path

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, MissingInputError, Severity, Verdict


class ConfigInvariantCheck:
    check_id = "config_invariant"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        src_root = ctx.root / cfg.inputs["source_root"]
        edge_path = src_root / "layer7_evolution" / "alpha" / "production_contract.py"
        samples_path = src_root / "layer7_evolution" / "alpha" / "research_evaluation.py"
        if not edge_path.is_file():
            raise MissingInputError(f"production_contract.py missing: {edge_path}")
        if not samples_path.is_file():
            raise MissingInputError(f"research_evaluation.py missing: {samples_path}")
        findings: list[Finding] = []
        expected_edge = float(cfg.thresholds["production_min_edge_bps"])
        expected_samples = float(cfg.thresholds["certification_min_samples"])
        actual_edge = _read_assigned_constant(edge_path, "PRODUCTION_MIN_EDGE_BPS")
        actual_samples = _read_func_default(samples_path, "has_sufficient_evidence", "min_samples")
        if actual_edge is None or actual_edge != expected_edge:
            findings.append(
                Finding(
                    "PRODUCTION_MIN_EDGE_BPS mismatch",
                    {"expected": expected_edge, "actual": actual_edge},
                )
            )
        if actual_samples is None or actual_samples != expected_samples:
            findings.append(
                Finding(
                    "has_sufficient_evidence min_samples mismatch",
                    {"expected": expected_samples, "actual": actual_samples},
                )
            )
        if not cfg.checks_enabled:
            findings.append(Finding("checks_enabled must not be empty"))
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={
                "production_min_edge_bps": actual_edge,
                "certification_min_samples": actual_samples,
            },
        )


def _read_assigned_constant(path: Path, name: str) -> float | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, (int, float)):
                return float(value.value)
    return None


def _read_func_default(path: Path, func: str, arg: str) -> float | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func:
            for a in node.args.args:
                if a.arg == arg and a.annotation is not None:
                    defaults = node.args.defaults
                    idx = len(node.args.args) - len(defaults)
                    for i, d in enumerate(defaults):
                        if node.args.args[idx + i].arg == arg:
                            if isinstance(d, ast.Constant) and isinstance(d.value, (int, float)):
                                return float(d.value)
    return None
```

```python
# src/sigforge/governance/checks/__init__.py（更新为）
from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
register(SecurityBoundaryCheck())
register(GovernanceStateCheck())
register(ConfigInvariantCheck())
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_config_invariant.py -v`
Expected: 3 passed；真实仓库 smoke：`python -m sigforge.governance check --check config_invariant --format json` → PASS（仓库常量确为 22.0/50）

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance && rtk git commit -m "feat(governance): certification-threshold invariant check"`

---

## Task 10: architecture_boundary check + baseline 生成（E1.4，含 Human Gate checkpoint）

**Files:**
- Create: `src/sigforge/governance/scan.py`（AST import 收集 + SCC）
- Create: `src/sigforge/governance/checks/architecture_boundary.py`
- Modify: `src/sigforge/governance/checks/__init__.py`
- Modify: `src/sigforge/governance/cli.py`（新增 `baseline` 子命令）
- Test: `tests/governance/test_scan.py`
- Test: `tests/governance/test_architecture_boundary.py`

**Interfaces:**
- Consumes: `scan.collect_import_edges`、`scan.PLANE`、`config.ArchitectureBaseline`
- Produces:
  - `scan.PLANE: dict[str, str]`（与 `_m0_dep_scan.py` 一致）
  - `scan.collect_import_edges(src_root: Path) -> dict[str, set[str]]`
  - `scan.find_sccs(adj) -> list[list[str]]`
  - `ArchitectureBoundaryCheck: check_id="architecture_boundary"; BLOCK; pending_allowed=False`；新违规 → FAIL；baseline 存量 → WARN；baseline 消失 → stale WARN；meta 含 `new_violations/baseline_warn/stale_baseline/scc_count`
  - `cli baseline --output PATH`：把当前违规边以 yaml proposal 写出（`approved_at: null`），供 Human Gate 批准后入 `config/governance.yaml`
  - 违规规则：Cognition→layer5_execution；{layer2_forecast,layer2_factor,layer3_research,layer3_scenario}→layer5_execution；cli→layer5_execution；contracts→layer*

- [ ] **Step 1: 写失败测试（scan + check + baseline CLI）**

```python
# tests/governance/test_scan.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.scan import collect_import_edges, find_sccs
from tests.governance.conftest import write_file


def test_collects_top_level_edges(tmp_path: Path) -> None:
    root = tmp_path / "src"
    write_file(root, "sigforge/layer4_decision/x.py", "from sigforge.layer5_execution import X\n")
    write_file(root, "sigforge/contracts/y.py", "from sigforge.layer1_data import Z\n")
    edges = collect_import_edges(root / "sigforge")
    assert edges["layer4_decision"] == {"layer5_execution"}
    assert edges["contracts"] == {"layer1_data"}


def test_find_sccs(tmp_path: Path) -> None:
    root = tmp_path / "src"
    write_file(root, "sigforge/a.py", "import sigforge.b\n")
    write_file(root, "sigforge/b.py", "import sigforge.a\n")
    edges = collect_import_edges(root / "sigforge")
    sccs = find_sccs(edges)
    assert any("a" in comp and "b" in comp for comp in sccs)
```

```python
# tests/governance/test_architecture_boundary.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  architecture_boundary: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: "2026-08-30T00:00:00Z"
  approved_at: "2026-08-30T01:00:00Z"
  edges:
    - src: contracts
      dst: layer1_data
      reason: "existing debt"
      owner: "team"
      approved_id: "APP-B1"
"""


CFG_NO_BASELINE = """
version: 1
checks_enabled:
  architecture_boundary: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path, *, with_baseline: bool = True) -> GovernanceConfig:
    text = CFG if with_baseline else CFG_NO_BASELINE
    p = tmp_path / "cfg.yaml"
    p.write_text(text, encoding="utf-8")
    return GovernanceConfig.load(p)


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/layer4_decision/x.py",
        "from sigforge.layer5_execution import X\n",
    )


def test_new_cognition_to_execution_violation_fails(
    git_repo: Path, tmp_path: Path
) -> None:
    _seed(git_repo)
    res = ArchitectureBoundaryCheck().run(
        RepoContext.create(git_repo), _cfg(tmp_path, with_baseline=False)
    )
    assert res.verdict is Verdict.FAIL


def test_baseline_entry_becomes_warn(git_repo: Path, tmp_path: Path) -> None:
    write_file(
        git_repo,
        "src/sigforge/contracts/y.py",
        "from sigforge.layer1_data import Z\n",
    )
    res = ArchitectureBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS
    assert res.meta["baseline_warn"] == [("contracts", "layer1_data")]


def test_stale_baseline_reported_not_fatal(git_repo: Path, tmp_path: Path) -> None:
    res = ArchitectureBoundaryCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS
    assert res.meta["stale_baseline"] == [("contracts", "layer1_data")]
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_scan.py tests/governance/test_architecture_boundary.py -v`
Expected: `ModuleNotFoundError`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/scan.py
from __future__ import annotations

import ast
from pathlib import Path

PLANE = {
    "cli": "Control", "api": "Control", "tui": "Control", "ui": "Control",
    "application": "Control", "workflow": "Control", "notifications": "Control",
    "layer0_universe": "Cognition", "layer1_data": "Cognition",
    "layer2_forecast": "Cognition", "layer2_factor": "Cognition",
    "layer2_graph": "Cognition", "layer3_research": "Cognition",
    "layer3_scenario": "Cognition", "layer4_decision": "Cognition",
    "intelligence": "Cognition", "layer6_memory": "Cognition",
    "layer5_execution": "Execution+Policy",
    "layer7_evolution": "Evolution",
    "contracts": "CrossCutting", "core": "CrossCutting",
    "persistence": "CrossCutting", "audit": "CrossCutting",
    "governance": "CrossCutting", "research_data": "CrossCutting", "pilot": "Control",
}


def top_of(module: str) -> str:
    rest = module[len("sigforge."):] if module.startswith("sigforge.") else module
    return rest.split(".")[0] if rest else ""


def collect_import_edges(src_root: Path) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {}
    for path in src_root.rglob("*.py"):
        rel = path.relative_to(src_root).as_posix().removesuffix(".py").replace("/", ".")
        src = top_of(rel)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("sigforge."):
                edges.setdefault(src, set()).add(top_of(node.module))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("sigforge."):
                        edges.setdefault(src, set()).add(top_of(alias.name))
    return edges


def find_sccs(adj: dict[str, set[str]]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[list[str]] = []
    counter = 0

    def strongconnect(node: str) -> None:
        nonlocal counter
        index[node] = low[node] = counter
        counter += 1
        stack.append(node)
        on_stack.add(node)
        for nxt in sorted(adj.get(node, set())):
            if nxt not in index:
                strongconnect(nxt)
                low[node] = min(low[node], low[nxt])
            elif nxt in on_stack:
                low[node] = min(low[node], index[nxt])
        if low[node] == index[node]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == node:
                    break
            sccs.append(sorted(comp))

    for node in sorted(adj):
        if node not in index:
            strongconnect(node)
    return [c for c in sccs if len(c) > 1]
```

```python
# src/sigforge/governance/checks/architecture_boundary.py
from __future__ import annotations

from sigforge.governance.config import ArchitectureBaseline, GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict
from sigforge.governance.scan import PLANE, collect_import_edges, find_sccs


_RESEARCH_PREDICTION = {"layer2_forecast", "layer2_factor", "layer3_research", "layer3_scenario"}


def _is_violation(src: str, dst: str) -> bool:
    if PLANE.get(src) == "Cognition" and dst == "layer5_execution":
        return True
    if src in _RESEARCH_PREDICTION and dst == "layer5_execution":
        return True
    if src == "cli" and dst == "layer5_execution":
        return True
    if src == "contracts" and dst.startswith("layer"):
        return True
    return False


class ArchitectureBoundaryCheck:
    check_id = "architecture_boundary"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        src_root = ctx.root / cfg.inputs["source_root"]
        edges = collect_import_edges(src_root)
        violations = sorted(
            (s, d) for s, dsts in edges.items() for d in dsts if _is_violation(s, d)
        )
        baseline = cfg.architecture_baseline
        baseline_set = {(e.src, e.dst) for e in baseline.edges}
        new_violations = [v for v in violations if v not in baseline_set]
        baseline_warn = [v for v in violations if v in baseline_set]
        stale_baseline = sorted(baseline_set - set(violations))
        findings: list[Finding] = []
        for src, dst in new_violations:
            findings.append(
                Finding(f"new architecture violation: {src} -> {dst}", {"src": src, "dst": dst})
            )
        for src, dst in baseline_warn:
            findings.append(Finding(f"baseline debt (warn): {src} -> {dst}"))
        for src, dst in stale_baseline:
            findings.append(Finding(f"stale baseline entry (warn): {src} -> {dst}"))
        sccs = find_sccs(edges)
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if new_violations else Verdict.PASS,
            findings=findings,
            meta={
                "new_violations": new_violations,
                "baseline_warn": baseline_warn,
                "stale_baseline": stale_baseline,
                "scc_count": len(sccs),
                "sccs": sccs,
            },
        )
```

```python
# src/sigforge/governance/cli.py —— 新增 baseline 子命令（在 build_parser 中追加）
    baseline = sub.add_parser("baseline", help="emit architecture baseline proposal")
    baseline.add_argument("--output", type=Path, required=True)
    baseline.add_argument("--root", type=Path, default=Path("."))
    baseline.add_argument("--config", type=Path, default=None)


# main() 中新增分支（在 args.command == "check" 之前）
    if args.command == "baseline":
        return _cmd_baseline(args)


def _cmd_baseline(args: object) -> int:  # noqa: ANN001
    from sigforge.governance.config import GovernanceConfig
    from sigforge.governance.context import RepoContext
    from sigforge.governance.checks.architecture_boundary import _is_violation
    from sigforge.governance.scan import collect_import_edges
    import yaml

    ctx = RepoContext.create(args.root, config_path=args.config)
    cfg = GovernanceConfig.load(ctx.config_path)
    edges = collect_import_edges(ctx.root / cfg.inputs["source_root"])
    violations = sorted(
        (s, d) for s, dsts in edges.items() for d in dsts if _is_violation(s, d)
    )
    proposal = {
        "architecture_baseline": {
            "generated_at": "PENDING_HUMAN_APPROVAL",
            "approved_at": None,
            "edges": [
                {"src": s, "dst": d, "reason": "", "owner": "", "approved_id": ""}
                for s, d in violations
            ],
        }
    }
    Path(args.output).write_text(
        yaml.safe_dump(proposal, sort_keys=False), encoding="utf-8"
    )
    return 0
```

```python
# src/sigforge/governance/checks/__init__.py（更新为）
from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
register(SecurityBoundaryCheck())
register(GovernanceStateCheck())
register(ConfigInvariantCheck())
register(ArchitectureBoundaryCheck())
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_scan.py tests/governance/test_architecture_boundary.py -v`
Expected: 5 passed；真实仓库生成 proposal：`python -m sigforge.governance baseline --output .scratch/governance/baseline_proposal.yaml`（输出当前违规边：预期含 contracts→layer1/2/3/7 等）

- [ ] **Step 5: Human Gate checkpoint（STOP）**

**暂停，等待人工批准**：将 `.scratch/governance/baseline_proposal.yaml` 交由 review：逐边填 `reason / owner / approved_id`，设置 `generated_at` 与 `approved_at`，批准后写入 `config/governance.yaml` 的 `architecture_baseline`（edges 非空时必须 approved_at 非空，配置加载会强制校验）。**未批准前不得在 CI 启用 architecture_boundary**（见 Task 11）。批准后：`rtk git add ... && rtk git commit -m "chore(governance): approved architecture baseline (human gate)"`

---

## Task 11: coverage_enforcement check + CI 集成（E1.5）

**Files:**
- Create: `src/sigforge/governance/checks/coverage_enforcement.py`
- Modify: `src/sigforge/governance/checks/__init__.py`
- Create: `.github/workflows/governance.yml`
- Modify: `.github/workflows/ci.yml`（test job 追加 `--cov-fail-under=75`）
- Test: `tests/governance/test_coverage_enforcement.py`

**Interfaces:**
- Consumes: `tomllib`（pyproject）、PyYAML（ci.yml）
- Produces:
  - `CoverageEnforcementCheck: check_id="coverage_enforcement"; BLOCK; pending_allowed=False`：pyproject `[tool.coverage.report].fail_under == 75`；ci.yml test job 任一 run 含 `--cov-fail-under=75`；**不执行 pytest/coverage**
  - `.github/workflows/governance.yml`：ubuntu、checkout fetch-depth 0、python 3.11、`pip install -e ".[dev]"`、`pytest -q tests/governance`、`python -m sigforge.governance check --format json`、upload artifact
  - ci.yml 修改仅一行：test job pytest 命令加 `--cov-fail-under=75`

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_coverage_enforcement.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.coverage_enforcement import CoverageEnforcementCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  coverage_enforcement: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: ".github/workflows/ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def _seed(git_repo: Path) -> None:
    write_file(
        git_repo,
        "pyproject.toml",
        "[tool.coverage.report]\nfail_under = 75\n",
    )
    write_file(
        git_repo,
        ".github/workflows/ci.yml",
        'jobs:\n  test:\n    steps:\n      - run: pytest --cov=sigforge --cov-report=term-missing --cov-fail-under=75\n',
    )


def test_matching_contract_passes(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = CoverageEnforcementCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.PASS


def test_missing_fail_under_flag_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        ".github/workflows/ci.yml",
        'jobs:\n  test:\n    steps:\n      - run: pytest --cov=sigforge\n',
    )
    res = CoverageEnforcementCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL


def test_pyproject_fail_under_mismatch_fails(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    write_file(
        git_repo,
        "pyproject.toml",
        "[tool.coverage.report]\nfail_under = 80\n",
    )
    res = CoverageEnforcementCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert res.verdict is Verdict.FAIL
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_coverage_enforcement.py -v`
Expected: `ModuleNotFoundError`

- [ ] **Step 3: 最小实现 + CI 文件**

```python
# src/sigforge/governance/checks/coverage_enforcement.py
from __future__ import annotations

import tomllib
from pathlib import Path

import yaml

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, MissingInputError, Severity, Verdict


class CoverageEnforcementCheck:
    check_id = "coverage_enforcement"
    severity = Severity.BLOCK
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        pyproject = ctx.root / cfg.inputs["pyproject_path"]
        ci = ctx.root / cfg.inputs["ci_workflow_path"]
        if not pyproject.is_file():
            raise MissingInputError(f"pyproject missing: {pyproject}")
        if not ci.is_file():
            raise MissingInputError(f"ci workflow missing: {ci}")
        expected = int(cfg.coverage["fail_under"])
        findings: list[Finding] = []
        with pyproject.open("rb") as fh:
            data = tomllib.load(fh)
        actual = data.get("tool", {}).get("coverage", {}).get("report", {}).get("fail_under")
        if actual is None or int(actual) != expected:
            findings.append(
                Finding("pyproject coverage fail_under mismatch", {"expected": expected, "actual": actual})
            )
        workflow = yaml.safe_load(ci.read_text(encoding="utf-8")) or {}
        runs: list[str] = []
        for job in workflow.get("jobs", {}).values():
            for step in job.get("steps", []):
                run = step.get("run")
                if isinstance(run, str):
                    runs.append(run)
        if not any(f"--cov-fail-under={expected}" in r for r in runs):
            findings.append(
                Finding("ci test job missing --cov-fail-under", {"expected_flag": f"--cov-fail-under={expected}"})
            )
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.FAIL if findings else Verdict.PASS,
            findings=findings,
            meta={"fail_under": actual, "ci_flag_present": bool(findings) is False},
        )
```

```yaml
# .github/workflows/governance.yml
name: governance

on:
  push:
    branches: [main, master]
  pull_request:

jobs:
  governance:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: pip install -e ".[dev]"
      - name: Governance check tests
        run: pytest -q tests/governance
      - name: Run governance checks
        run: python -m sigforge.governance check --format json
      - name: Upload governance evidence
        uses: actions/upload-artifact@v4
        with:
          name: governance-evidence
          path: .scratch/governance
```

```yaml
# .github/workflows/ci.yml —— test job 唯一修改（其余不动）：
#     run: pytest -q --ignore=tests/test_tsfm_kronos_inference.py -m "not windows_only and not embedding_integration" --cov=sigforge --cov-report=term-missing --cov-fail-under=75
```

```python
# src/sigforge/governance/checks/__init__.py（更新为）
from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.checks.coverage_enforcement import CoverageEnforcementCheck
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.runner import register

for _check in (
    FrozenZoneIntegrityCheck(),
    SecurityBoundaryCheck(),
    GovernanceStateCheck(),
    ConfigInvariantCheck(),
    ArchitectureBoundaryCheck(),
    CoverageEnforcementCheck(),
):
    register(_check)
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_coverage_enforcement.py -v`
Expected: 3 passed；本地验证 coverage 契约：`python -m sigforge.governance check --check coverage_enforcement --format json` → PASS（修改 ci.yml 后）

- [ ] **Step 5: 前置条件 + 提交**

**前置条件**：Task 10 的 Human Gate baseline 批准已完成（否则 CI governance job 会因 architecture_boundary 当前违规而红）。随后 `rtk git add src/sigforge/governance tests/governance .github/workflows && rtk git commit -m "feat(governance): coverage contract check + governance CI job (E1.5)"`；推送由用户显式授权后执行。

---

## Task 12: seam fail-closed 测试补全（E1.6 之一）

**Files:**
- Test: `tests/governance/test_p5_verifier.py`
- Test: `tests/governance/test_seam_coverage.py`

**Interfaces:**
- Consumes: `docs/audits/2026-08-28-p5-continuity/verifier.py`（子进程复制运行）、`EvaluationLedger.append`、`build_execution_gap_report`、`build_paper_live_gap_report`、`first_order_preflight_from_candidate`、`FirstOrderCandidate`
- Produces: 无（纯测试任务）

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_p5_verifier.py
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def _daily(ts: str) -> dict:
    return {
        "passed": True,
        "truth_verified": True,
        "recovery_state": "synced",
        "venue_ready": True,
        "flat_verified": True,
        "approvals_created": 0,
        "orders_placed": 0,
        "safety_state": "normal",
        "ts": ts,
    }


def _build_verifier_tree(tmp_path: Path) -> Path:
    """REPO = tmp_path；EVIDENCE_DIR = tmp_path/repo/audits/2026-08-28-p5-continuity。"""
    evidence = tmp_path / "repo" / "audits" / "2026-08-28-p5-continuity"
    soak = tmp_path / "pilot_data" / "pilot"
    evidence.mkdir(parents=True)
    soak.mkdir(parents=True)
    shutil.copy(
        Path("docs/audits/2026-08-28-p5-continuity/verifier.py"), evidence / "verifier.py"
    )
    anchor = "2026-08-28T14:43:25.630246+00:00"
    state = {
        "status": "P5_PASS",
        "day0_utc": "2026-08-28",
        "day0_anchor_ts_utc": anchor,
        "completion_target_utc": "2026-09-04T14:43:25.630246+00:00",
        "chain_days_utc": [
            "2026-08-28", "2026-08-29", "2026-08-30",
            "2026-08-31", "2026-09-01", "2026-09-02", "2026-09-03",
        ],
        "qualifying_days": ["2026-08-28", "2026-08-29", "2026-08-30",
                            "2026-08-31", "2026-09-01", "2026-09-02", "2026-09-03"],
        "pending_days": [],
        "failed_days": [],
        "missing_days": [],
    }
    (evidence / "p5_continuity_state.json").write_text(
        json.dumps(state, sort_keys=True), encoding="utf-8"
    )
    (evidence / "day0_daily_check_20260828T144325Z.json").write_text(
        json.dumps(_daily(anchor), sort_keys=True), encoding="utf-8"
    )
    for i, day in enumerate(state["chain_days_utc"]):
        ts = f"2026-08-{28 + i:02d}T10:00:00+00:00"
        (soak / f"soak_daily_{day.replace('-', '')}T100000Z.json").write_text(
            json.dumps(_daily(ts), sort_keys=True), encoding="utf-8"
        )
    return tmp_path


def test_verifier_passes_on_full_7day_chain(tmp_path: Path) -> None:
    root = _build_verifier_tree(tmp_path)
    proc = subprocess.run(
        [sys.executable, "repo/audits/2026-08-28-p5-continuity/verifier.py"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads((root / "repo" / "audits" / "2026-08-28-p5-continuity" / "verify_report.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "PASS"


def test_verifier_fails_on_day0_mismatch(tmp_path: Path) -> None:
    root = _build_verifier_tree(tmp_path)
    ev = root / "repo" / "audits" / "2026-08-28-p5-continuity"
    (ev / "day0_daily_check_20260828T144325Z.json").write_text(
        json.dumps({**json.loads((ev / "day0_daily_check_20260828T144325Z.json").read_text()), "ts": "2026-08-29T00:00:00+00:00"}),
        encoding="utf-8",
    )
    proc = subprocess.run(
        [sys.executable, "repo/audits/2026-08-28-p5-continuity/verifier.py"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 1
```

```python
# tests/governance/test_seam_coverage.py
from __future__ import annotations

from pathlib import Path

from sigforge.application.candidate_first_order_preflight import (
    first_order_preflight_from_candidate,
)
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report
from sigforge.layer7_evolution.alpha.paper_live_gap import build_paper_live_gap_report
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _candidate(*, certified: bool = True) -> FirstOrderCandidate:
    return FirstOrderCandidate(
        symbol="SOL/USDT",
        horizon=12,
        direction="long",
        strategy_id="s1",
        gross_edge_bps=40.0,
        tca_bps=18.0,
        net_edge_bps=22.0,
        ci_low_bps=24.0,
        certified=certified,
        evidence_fingerprint="fp1",
        liquidity_available=True,
        venue_feasible=True,
        risk_approved=True,
        safety_approved=True,
        hitl_ready=True,
    )


def test_candidate_preflight_fail_closed_on_none() -> None:
    res = first_order_preflight_from_candidate(None, min_edge_bps=22.0)
    assert res.passed is False
    assert "no certified executable candidate" in res.reason


def test_candidate_preflight_rejects_uncertified() -> None:
    res = first_order_preflight_from_candidate(_candidate(certified=False), min_edge_bps=22.0)
    assert res.passed is False


def test_candidate_preflight_passes_when_eligible() -> None:
    res = first_order_preflight_from_candidate(_candidate(), min_edge_bps=22.0)
    assert res.passed is True


def test_execution_gap_empty_ledger() -> None:
    ledger = EvaluationLedger(Path("data/_test_governance_exec_gap.db"))
    try:
        report = build_execution_gap_report(ledger)
        assert report.count == 0
        assert report.mean_gap_bps is None
    finally:
        ledger.db_path.unlink(missing_ok=True)


def test_execution_gap_counts_rows() -> None:
    ledger = EvaluationLedger(Path("data/_test_governance_exec_gap2.db"))
    try:
        ledger.append(trace_id="t1", symbol="SOL/USDT", kind="execution_gap", payload={"gap_bps": 5.0})
        report = build_execution_gap_report(ledger)
        assert report.count == 1
        assert report.mean_gap_bps == 5.0
    finally:
        ledger.db_path.unlink(missing_ok=True)


def test_paper_live_gap_empty_ledger() -> None:
    ledger = EvaluationLedger(Path("data/_test_governance_plg.db"))
    try:
        report = build_paper_live_gap_report(ledger, window="30d")
        assert report.symbols == []
    finally:
        ledger.db_path.unlink(missing_ok=True)


def test_paper_live_gap_aggregates() -> None:
    ledger = EvaluationLedger(Path("data/_test_governance_plg2.db"))
    try:
        ledger.append(trace_id="t1", symbol="SOL/USDT", kind="paper_alpha", payload={"excess_alpha_bps": 10.0})
        ledger.append(trace_id="t2", symbol="SOL/USDT", kind="live_alpha", payload={"excess_alpha_bps": 4.0})
        report = build_paper_live_gap_report(ledger, window="30d")
        assert len(report.symbols) == 1
        assert report.symbols[0].paper_n == 1
        assert report.symbols[0].live_n == 1
        assert report.symbols[0].alpha_delta_bps == 6.0
    finally:
        ledger.db_path.unlink(missing_ok=True)
```

- [ ] **Step 2: 运行确认失败/为空**

Run: `python -m pytest tests/governance/test_p5_verifier.py tests/governance/test_seam_coverage.py -v`
Expected: 收集 10 个测试（P5 verifier 2 + seam 8），当前阶段失败或跳过（新文件先确认能收集）

- [ ] **Step 3: 修复实现（若 seam 行为与预期不符）**

预期全部通过；若 `paper_live_gap`/`execution_gap` 语义与测试假设不符（如字段命名），按"修复测试断言以反映真实契约 + 记录契约事实"处理，**不得修改 seam 源码**（它们不是本 plan 的生产代码变更范围；若发现真实 defect，单独开 issue 走 Frozen/评审流程）。

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_p5_verifier.py tests/governance/test_seam_coverage.py -v`
Expected: 10 passed

- [ ] **Step 5: Frozen Zone 检查 + 提交**

Run: `rtk git status --porcelain`；`rtk git add tests/governance && rtk git commit -m "test(governance): seam fail-closed coverage (p5 verifier, execution/paper-live gap, candidate preflight)"`

---

## Task 13: WARN checks —— dead_code_report + trend_report（E1.6 完成）

**Files:**
- Create: `src/sigforge/governance/checks/dead_code_report.py`
- Create: `src/sigforge/governance/checks/trend_report.py`
- Modify: `src/sigforge/governance/checks/__init__.py`
- Modify: `pyproject.toml`（dev extras 加 `"vulture>=2.7"`）
- Test: `tests/governance/test_warn_checks.py`

**Interfaces:**
- Consumes: `scan.collect_import_edges/find_sccs`；subprocess vulture（缺失时降级为 WARN finding）
- Produces:
  - `DeadCodeReportCheck: check_id="dead_code_report"; WARN; pending_allowed=False`：运行 `vulture src tests freqtrade vulture_whitelist.py --min-confidence 80`，meta `{"vulture_findings": n}`；vulture 不存在 → finding "vulture unavailable"（不阻断）
  - `TrendReportCheck: check_id="trend_report"; WARN; pending_allowed=False`：SCC 数、每包 LOC、总文件数 → meta；无阈值 fail

- [ ] **Step 1: 写失败测试**

```python
# tests/governance/test_warn_checks.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.checks.dead_code_report import DeadCodeReportCheck
from sigforge.governance.checks.trend_report import TrendReportCheck
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import Severity, Verdict
from tests.governance.conftest import write_file


CFG = """
version: 1
checks_enabled:
  dead_code_report: true
  trend_report: true
frozen_paths: ["src/sigforge/layer5_execution"]
exceptions: []
live_profiles: ["small_live"]
thresholds:
  production_min_edge_bps: 22.0
  certification_min_samples: 50
coverage:
  fail_under: 75
inputs:
  p5_state_path: "x.json"
  readiness_audit_path: "y.json"
  certification_glob: "docs/audits/**/certification_decision.json"
  ci_workflow_path: "ci.yml"
  pyproject_path: "pyproject.toml"
  source_root: "src/sigforge"
architecture_baseline:
  generated_at: null
  approved_at: null
  edges: []
"""


def _cfg(tmp_path: Path) -> GovernanceConfig:
    p = tmp_path / "cfg.yaml"
    p.write_text(CFG, encoding="utf-8")
    return GovernanceConfig.load(p)


def _seed(git_repo: Path) -> None:
    write_file(git_repo, "src/sigforge/layer2_forecast/m.py", "X = 1\n")


def test_warn_checks_never_fail_aggregate(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    ctx = RepoContext.create(git_repo)
    cfg = _cfg(tmp_path)
    for check in (DeadCodeReportCheck(), TrendReportCheck()):
        res = check.run(ctx, cfg)
        assert res.severity is Severity.WARN
        assert res.verdict is Verdict.PASS
        assert isinstance(res.meta, dict)


def test_dead_code_reports_counts(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = DeadCodeReportCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert "vulture_findings" in res.meta


def test_trend_report_has_metrics(git_repo: Path, tmp_path: Path) -> None:
    _seed(git_repo)
    res = TrendReportCheck().run(RepoContext.create(git_repo), _cfg(tmp_path))
    assert "scc_count" in res.meta
    assert "file_count" in res.meta
    assert res.meta["scc_count"] >= 0
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/governance/test_warn_checks.py -v`
Expected: `ModuleNotFoundError`

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/governance/checks/dead_code_report.py
from __future__ import annotations

import shutil
import subprocess

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Finding, Severity, Verdict


class DeadCodeReportCheck:
    check_id = "dead_code_report"
    severity = Severity.WARN
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        findings: list[Finding] = []
        if shutil.which("vulture") is None:
            findings.append(Finding("vulture not installed; dead-code report skipped"))
            return CheckResult(
                check_id=self.check_id,
                severity=self.severity,
                verdict=Verdict.PASS,
                findings=findings,
                meta={"vulture_findings": None, "skipped": True},
            )
        proc = subprocess.run(
            ["vulture", "src", "tests", "freqtrade", "vulture_whitelist.py", "--min-confidence", "80"],
            cwd=ctx.root,
            capture_output=True,
            text=True,
            timeout=180,
        )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.PASS,
            findings=findings,
            meta={"vulture_findings": len(lines), "sample": lines[:20]},
        )
```

```python
# src/sigforge/governance/checks/trend_report.py
from __future__ import annotations

from pathlib import Path

from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.model import CheckResult, Severity, Verdict
from sigforge.governance.scan import collect_import_edges, find_sccs


class TrendReportCheck:
    check_id = "trend_report"
    severity = Severity.WARN
    pending_allowed = False

    def run(self, ctx: RepoContext, cfg: GovernanceConfig) -> CheckResult:
        src_root = ctx.root / cfg.inputs["source_root"]
        edges = collect_import_edges(src_root)
        files = list(src_root.rglob("*.py"))
        loc_by_pkg: dict[str, int] = {}
        for f in files:
            pkg = f.relative_to(src_root).as_posix().split("/")[0]
            loc_by_pkg[pkg] = loc_by_pkg.get(pkg, 0) + len(f.read_text(encoding="utf-8", errors="replace").splitlines())
        return CheckResult(
            check_id=self.check_id,
            severity=self.severity,
            verdict=Verdict.PASS,
            findings=[],
            meta={
                "scc_count": len(find_sccs(edges)),
                "file_count": len(files),
                "loc_by_pkg": dict(sorted(loc_by_pkg.items(), key=lambda kv: -kv[1])),
            },
        )
```

```python
# src/sigforge/governance/checks/__init__.py（最终）
from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.checks.coverage_enforcement import CoverageEnforcementCheck
from sigforge.governance.checks.dead_code_report import DeadCodeReportCheck
from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.checks.trend_report import TrendReportCheck
from sigforge.governance.runner import register

for _check in (
    FrozenZoneIntegrityCheck(),
    SecurityBoundaryCheck(),
    GovernanceStateCheck(),
    ConfigInvariantCheck(),
    ArchitectureBoundaryCheck(),
    CoverageEnforcementCheck(),
    DeadCodeReportCheck(),
    TrendReportCheck(),
):
    register(_check)
```

```toml
# pyproject.toml —— dev 数组追加一行（其余不动）
    "vulture>=2.7",
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/governance/test_warn_checks.py -v`
Expected: 3 passed；`pip install -e ".[dev]"` 后 `python -m sigforge.governance check --format json` 全量运行：exit 0，`verdict` 为 `PASS` 或 `PENDING`（取决于 P5 状态），WARN findings 进入 summary

- [ ] **Step 5: Frozen Zone 检查 + 提交（E1.6 出口）**

Run: `rtk git status --porcelain`；`rtk git add src/sigforge/governance tests/governance pyproject.toml && rtk git commit -m "feat(governance): warn checks (dead-code report, trend report) — C2 E1 complete"`；随后全量回归（Global Constraints 命令）+ 确认冻结路径 0 diff。

---

## Final Verification（E1 完成标准）

- [ ] `pytest -q tests/governance` 全绿（预计 ~45+ 测试）
- [ ] 全量 `pytest -q --ignore=tests/test_tsfm_kronos_inference.py -m "not windows_only and not embedding_integration"` 绿（coverage ≥ 75）
- [ ] `python -m sigforge.governance check --format json`：exit 0（PASS 或声明过的 PENDING），summary.json 落盘 `.scratch/governance/<run_id>/`
- [ ] Frozen Zone 0 mutation（`rtk git status --porcelain` 冻结路径无变更）
- [ ] 每任务独立 commit；evidence（测试输出 + check JSON）随 commit message 引用
- [ ] **不 push**；push 等待用户显式授权

---

* 本 plan 依据 APPROVED spec v0.2；E1.4 Human Gate checkpoint（baseline 批准）未完成前，不得在 CI 启用 architecture_boundary。
