# E0/P1 Engineering Foundation & Security Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the E0 Repository Foundation and P1 Security Hardening gates from Roadmap v2 with auditable, reproducible exit evidence (untrack `.venv312`, default-deny API auth, gitleaks + pip-audit + coverage in CI, env-driven freqtrade credentials, ASCII-safe CI file, repo hygiene tests).

**Architecture:** Gate-oriented hardening. A new isolated hygiene test module (`tests/test_repo_hygiene.py`) asserts repository-level invariants via `git ls-files`/file reads; a new `tests/test_api_auth.py` asserts the default-deny auth matrix. Implementation changes are confined to `api/auth.py`, `api/app.py`, three freqtrade JSON configs, `.github/workflows/ci.yml`, `pyproject.toml`, `.gitignore`, `.gitleaks.toml`, `.env.example`, and `docs/freqtrade/setup.md`. No business semantics (alpha/validation/claim/OOS/OMS/risk/execution/Phase 13) are touched.

**Tech Stack:** Python 3.11+, pytest, FastAPI/Starlette middleware, gitleaks (CI), pip-audit (CI), pytest-cov (CI), GitHub Actions.

---

## Task 1: Write the repository hygiene gate tests (RED)

**Files:**
- Create: `tests/test_repo_hygiene.py`

- [ ] **Step 1: Write the failing test file**

```python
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `python -m pytest tests/test_repo_hygiene.py -q -p no:cacheprovider`

Expected: 5 failures + 1 pass:
- FAIL `test_venv312_not_tracked` (450 tracked files)
- FAIL `test_gitignore_covers_venv_and_coverage` (`.coverage`, `htmlcov/`, `coverage.xml` missing)
- FAIL `test_no_default_credentials_in_freqtrade_configs` (old creds still present)
- FAIL `test_ci_workflow_is_ascii` (em dash bytes)
- FAIL `test_gitleaks_config_present` (file missing)
- PASS `test_env_file_is_not_tracked`

Do **not** commit the red test alone. Task 2's commit includes it.

## Task 2: Stop tracking `.venv312` (E0-1)

**Files:**
- Modify: `.git/index` via `git rm --cached` (disk files untouched)
- Test: `tests/test_repo_hygiene.py::test_venv312_not_tracked`

- [ ] **Step 1: Remove `.venv312` from the index (cached only)**

Run: `rtk git rm -r --cached .venv312`

Expected: 450 deletions staged; `.venv312/` still exists on disk.

- [ ] **Step 2: Run the test to verify it passes**

Run: `python -m pytest tests/test_repo_hygiene.py::test_venv312_not_tracked -q -p no:cacheprovider`

Expected: PASS

- [ ] **Step 3: Verify disk untouched and commit**

Run:
```powershell
git ls-files .venv312 | Measure-Object
Test-Path .venv312
git diff --check
```

Expected: `0` files tracked; `True` for path existence; no whitespace errors.

```bash
git add tests/test_repo_hygiene.py
git commit -m "chore(repo): stop tracking .venv312 and add repo hygiene tests (E0-1)"
```

> Note: linked worktrees keep their own indexes; they will pick up the removal on their next index refresh. E0 evidence is measured in the main worktree.

## Task 3: Make freqtrade API credentials env-driven (E0-2 / P1-3)

**Files:**
- Modify: `freqtrade/user_data/config/sigforge_live.json`
- Modify: `freqtrade/user_data/config/sigforge_testnet.json`
- Modify: `freqtrade/user_data/config/sigforge_testnet.docker.json`
- Test: `tests/test_repo_hygiene.py::test_no_default_credentials_in_freqtrade_configs`

- [ ] **Step 1: Replace the hardcoded values with env placeholders**

In **each** of the three JSON files, replace exactly:

```json
"password": "freqtrade",
```

with:

```json
"password": "${FREQTRADE_API_PASSWORD}",
```

and replace exactly:

```json
"jwt_secret_key": "somethingRandomSomethingRandom123"
```

with:

```json
"jwt_secret_key": "${FREQTRADE_JWT_SECRET_KEY}"
```

Use `apply_patch` for the edits (do not use shell write tricks).

- [ ] **Step 2: Run the test to verify it passes**

Run: `python -m pytest tests/test_repo_hygiene.py::test_no_default_credentials_in_freqtrade_configs -q -p no:cacheprovider`

Expected: PASS

- [ ] **Step 3: Confirm zero hits and commit**

Run: `git grep -n 'somethingRandom\|"password": "freqtrade"'`

Expected: no output (exit code 1).

```bash
git add freqtrade/user_data/config/sigforge_live.json freqtrade/user_data/config/sigforge_testnet.json freqtrade/user_data/config/sigforge_testnet.docker.json
git commit -m "chore(config): make freqtrade api credentials env-driven (E0-2, P1-3)"
```

## Task 4: Make the CI workflow ASCII-safe (E0-4)

**Files:**
- Modify: `.github/workflows/ci.yml`
- Test: `tests/test_repo_hygiene.py::test_ci_workflow_is_ascii`

- [ ] **Step 1: Replace the non-ASCII em dash**

In `.github/workflows/ci.yml`, the comment line:

```yaml
  # Exit suite (T2+T4+T5+T6) stays out of this job — see Live_MVP_WP_Checklist.md.
```

contains one UTF-8 em dash (`\xe2\x80\x94`). Replace the line with pure ASCII:

```yaml
  # Exit suite (T2+T4+T5+T6) stays out of this job -> see Live_MVP_WP_Checklist.md.
```

- [ ] **Step 2: Run the test to verify it passes**

Run: `python -m pytest tests/test_repo_hygiene.py::test_ci_workflow_is_ascii -q -p no:cacheprovider`

Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add .github/workflows/ci.yml
git commit -m "fix(ci): make workflow file ASCII-safe (E0-4)"
```

## Task 5: Add coverage artifacts to `.gitignore` and a gitleaks config (E0/P1)

**Files:**
- Modify: `.gitignore`
- Create: `.gitleaks.toml`
- Test: `tests/test_repo_hygiene.py::test_gitignore_covers_venv_and_coverage`, `tests/test_repo_hygiene.py::test_gitleaks_config_present`

- [ ] **Step 1: Append coverage artifacts to `.gitignore`**

Under the existing `# Generated / scratch` section of `.gitignore`, add:

```gitignore
.coverage
htmlcov/
coverage.xml
```

- [ ] **Step 2: Create `.gitleaks.toml`**

```toml
title = "SigForge gitleaks config"

[extend]
useDefault = true

[allowlist]
description = "Non-secret test fixtures and env templates"
paths = [
    '''tests/''',
    '''\.env\.example$''',
]
```

- [ ] **Step 3: Run the tests to verify they pass**

Run: `python -m pytest tests/test_repo_hygiene.py::test_gitignore_covers_venv_and_coverage tests/test_repo_hygiene.py::test_gitleaks_config_present -q -p no:cacheprovider`

Expected: 2 PASS

- [ ] **Step 4: Commit**

```bash
git add .gitignore .gitleaks.toml
git commit -m "chore(repo): ignore coverage artifacts and add gitleaks config (E0/P1)"
```

## Task 6: Default-deny API authentication (E0-3 / P1-3 / P1-4 / P1-5)

**Files:**
- Create: `tests/test_api_auth.py`
- Modify: `src/sigforge/api/auth.py`
- Modify: `src/sigforge/api/app.py` (`create_app` signature + `install_api_auth` call)
- Modify: `tests/conftest.py` (autouse test API key fixture)

- [ ] **Step 1: Write the failing auth matrix test**

```python
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_app

API_KEY = "test-secret-key-0001"


def _make_client(tmp_path, api_key="", with_execution=False):
    # api_key="" (explicit empty) forces default-deny regardless of the
    # conftest SIGFORGE_API_KEY test fixture; api_key=API_KEY enables access.
    qf_app = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=with_execution,
        static_data=True,
    )
    return TestClient(create_app(qf_app, api_key=api_key))


def test_default_deny_without_key(tmp_path):
    client = _make_client(tmp_path)
    assert client.post("/analyze", json={"symbol": "BTC/USDT"}).status_code == 401
    assert client.get("/symbols").status_code == 401


def test_default_deny_trade_endpoint_without_key(tmp_path):
    client = _make_client(tmp_path, with_execution=True)
    resp = client.post("/trade", json={"symbol": "BTC/USDT", "dry_run": True})
    assert resp.status_code == 401


def test_valid_x_api_key_allows_analyze(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    resp = client.post(
        "/analyze",
        json={"symbol": "BTC/USDT"},
        headers={"X-API-Key": API_KEY},
    )
    assert resp.status_code == 200
    assert resp.json()["trace_id"]


def test_valid_bearer_key_allows_analyze(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    resp = client.post(
        "/analyze",
        json={"symbol": "BTC/USDT"},
        headers={"Authorization": f"Bearer {API_KEY}"},
    )
    assert resp.status_code == 200


def test_wrong_key_rejected(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    assert client.get("/symbols", headers={"X-API-Key": "wrong-key"}).status_code == 401


def test_public_health_and_metrics_open(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200
```

- [ ] **Step 2: Run to verify it fails**

Run: `python -m pytest tests/test_api_auth.py -q -p no:cacheprovider`

Expected: `test_default_deny_without_key` and `test_default_deny_trade_endpoint_without_key` FAIL (200 returned); the rest PASS.

- [ ] **Step 3: Implement default-deny auth in `src/sigforge/api/auth.py`**

Replace the whole file with:

```python
from __future__ import annotations

import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

_PUBLIC_PREFIXES = ("/health", "/metrics", "/ui", "/docs", "/openapi.json", "/redoc")


def resolve_api_key() -> str:
    return os.getenv("SIGFORGE_API_KEY", "").strip()


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Bearer / X-API-Key gate. Default-deny: without a configured key every
    non-public path returns 401."""

    def __init__(self, app, api_key: str = "") -> None:
        super().__init__(app)
        self._api_key = api_key

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if any(path == prefix or path.startswith(f"{prefix}/") for prefix in _PUBLIC_PREFIXES):
            return await call_next(request)
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
        else:
            token = request.headers.get("X-API-Key", "").strip()
        if not self._api_key or token != self._api_key:
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)


def install_api_auth(app, api_key: str | None = None, require_auth: bool = True) -> None:
    key = resolve_api_key() if api_key is None else api_key.strip()
    if key or require_auth:
        app.add_middleware(APIKeyMiddleware, api_key=key)
```

- [ ] **Step 4: Thread `api_key` through `create_app` in `src/sigforge/api/app.py`**

Change the signature (line ~126):

```python
def create_app(
    app_state: SigForgeApp | None = None,
    *,
    mode: str = "paper",
    watch_loop: bool = False,
    api_key: str | None = None,
) -> FastAPI:
```

Change the auth install call (line ~1058):

```python
    install_api_auth(app, api_key=api_key)
```

- [ ] **Step 5: Update existing API tests to supply a key**

Ten existing test files call `create_app` directly (`test_api.py`, `test_api_routes.py`, `test_api_trading_dashboard.py`, `test_deferred_phases.py`, `test_factor_engine.py`, `test_m5_smoke.py`, `test_sprint_improvements.py`, `test_ui_dashboard.py`, `test_universe_api.py`, `test_watch_daemon.py`). Instead of editing each request, add an autouse fixture to `tests/conftest.py` that provides a test key via env (create_app resolves it when `api_key` is not passed):

Append to `tests/conftest.py`:

```python
@pytest.fixture(autouse=True)
def _set_test_api_key(monkeypatch):
    """Provide a test API key so existing API tests keep working under default-deny."""
    monkeypatch.setenv("SIGFORGE_API_KEY", "test-secret-key")
```

`tests/test_api_auth.py` is unaffected because it passes `api_key=""` explicitly, which bypasses env resolution.

- [ ] **Step 6: Run the full API test set to verify it passes**

Run:
```powershell
python -m pytest `
  tests/test_api_auth.py tests/test_api.py tests/test_api_routes.py `
  tests/test_api_trading_dashboard.py tests/test_universe_api.py tests/test_ui_dashboard.py `
  tests/test_watch_daemon.py tests/test_factor_engine.py tests/test_deferred_phases.py `
  tests/test_sprint_improvements.py tests/test_m5_smoke.py `
  -q -p no:cacheprovider --basetemp "$env:TEMP\sigforge_api_audit"
```

Expected: all PASS

- [ ] **Step 7: Commit**

```bash
git add src/sigforge/api/auth.py src/sigforge/api/app.py tests/test_api_auth.py tests/conftest.py
git commit -m "feat(api): enforce API key auth by default (E0-3, P1-3/4/5)"
```

## Task 7: Add security/coverage tooling and CI jobs (P1-1 / P1-2 / E0-5)

**Files:**
- Modify: `pyproject.toml`
- Modify: `.github/workflows/ci.yml`

- [ ] **Step 1: Add dev/security extras and coverage config to `pyproject.toml`**

In `[project.optional-dependencies]`, change the `dev` line to include pytest-cov:

```toml
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "pytest-cov>=5.0", "chromadb>=0.5", "openai>=1.0"]
```

Add a new extra after `dev`:

```toml
security = ["pip-audit>=2.8"]
```

At the end of the file, add:

```toml
[tool.coverage.run]
source = ["sigforge"]

[tool.coverage.report]
fail_under = 0
```

> `fail_under = 0` is provisional; Task 8 freezes the real baseline after the first CI run.

- [ ] **Step 2: Update the CI workflow**

Replace `.github/workflows/ci.yml` with (pure ASCII):

```yaml
name: CI

on:
  push:
    branches: [main, master]
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev,api,news,prediction]"
      - name: Run tests with coverage
        run: pytest -q --ignore=tests/test_tsfm_kronos_inference.py --cov=sigforge --cov-report=term-missing

  # Live MVP CI hard-gate: T0 + T1 + T3 only.
  # Exit suite (T2+T4+T5+T6) stays out of this job -> see Live_MVP_WP_Checklist.md.
  live-mvp-hard-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev,api,news,prediction]"
      - name: Live MVP hard-gate T0+T1+T3
        run: |
          pytest \
            tests/integration/test_wp_g01b_golden_chain.py \
            tests/integration/test_pew_exit_smoke.py \
            tests/test_pew0_intent_wiring.py \
            tests/test_pew1_outcome_wiring.py \
            tests/test_live_mvp_flags_default_off.py \
            tests/integration/test_wp_it1_reject_paths.py \
            tests/test_mode_runtime.py \
            tests/test_risk_guard_kill_switch.py \
            tests/test_approval_policy_matrix.py \
            tests/test_oms_ack_not_filled.py \
            tests/test_oms_fill_immutable.py \
            tests/test_oms_truth_source.py \
            -q

  gitleaks:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: gitleaks/gitleaks-action@v2
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}

  dependency-audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev,security]"
      - name: pip-audit
        run: pip-audit
```

- [ ] **Step 3: Run the ASCII + hygiene tests locally**

Run: `python -m pytest tests/test_repo_hygiene.py -q -p no:cacheprovider`

Expected: 6 PASS

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml .github/workflows/ci.yml
git commit -m "chore(ci): add gitleaks, pip-audit and coverage jobs (P1-1, P1-2, E0-5)"
```

## Task 8: Document credential env vars and API auth (P1-3)

**Files:**
- Modify: `.env.example`
- Modify: `docs/freqtrade/setup.md`

- [ ] **Step 1: Update the `.env.example` API key comment**

Replace every occurrence of:

```text
# --- HTTP API (optional; unset = no auth on local serve) ---
```

with:

```text
# --- HTTP API (required for API access; unset => all non-public requests denied) ---
```

- [ ] **Step 2: Append freqtrade credential documentation to `docs/freqtrade/setup.md`**

Append at the end of the file:

```markdown
## Config API server credentials (E0/P1)

`freqtrade/user_data/config/*.json` reads `api_server.password` and
`jwt_secret_key` from environment variables (no credentials are committed):

- `FREQTRADE_API_PASSWORD`
- `FREQTRADE_JWT_SECRET_KEY`

`api_server` stays disabled (`enabled: false`) until both variables are set.
```

- [ ] **Step 3: Commit**

```bash
git add .env.example docs/freqtrade/setup.md
git commit -m "docs(env): document API auth and freqtrade credential env vars (P1-3)"
```

## Task 9: Freeze the coverage baseline (E0-5, CI-dependent)

**Files:**
- Modify: `pyproject.toml` (`[tool.coverage.report] fail_under`)

**Constraint:** this task requires one CI run, which needs a push. Per project rules, no push happens in this stage; execute the local half now and record the CI half as PENDING_CI.

- [ ] **Step 1: Record the provisional state**

Run: `python -m pytest tests/test_repo_hygiene.py tests/test_api_auth.py tests/test_api.py tests/test_api_routes.py -q -p no:cacheprovider --basetemp "$env:TEMP\sigforge_e0_verify"`

Expected: all PASS

- [ ] **Step 2: When push is authorized, measure and freeze**

1. Push the E0/P1 branch to CI.
2. Read the `Coverage report` line from the test job log (e.g. `TOTAL 1234 456 63%`).
3. Set `fail_under = <measured integer>` in `pyproject.toml` and commit:

```bash
git commit -m "chore(ci): freeze coverage baseline at <measured integer>% (E0-5)"
```

Until this step completes, E0-5 is **PENDING_CI**, not PASS.

## Task 10: Final verification and E0/P1 exit checklist

**Files:** none (report only)

- [ ] **Step 1: Repository hygiene checks**

Run:
```powershell
git diff --check
git ls-files .venv312 | Measure-Object
git grep -n 'somethingRandom|"password": "freqtrade"'
git status --porcelain
```

Expected: no whitespace errors; 0 tracked `.venv312` files; no credential hits; only intended E0/P1 changes in status.

- [ ] **Step 2: Regression subset (safe, isolated)**

Run:
```powershell
python -m pytest `
  tests/test_repo_hygiene.py tests/test_api_auth.py tests/test_api.py tests/test_api_routes.py `
  tests/test_api_trading_dashboard.py tests/test_universe_api.py tests/test_ui_dashboard.py `
  tests/test_watch_daemon.py tests/test_factor_engine.py tests/test_deferred_phases.py `
  tests/test_sprint_improvements.py tests/test_m5_smoke.py `
  tests/test_oos_split.py tests/test_validation_policy.py tests/test_backtest_disclosure.py `
  tests/test_ic_method_isolation.py tests/test_validation_runner.py tests/test_cycle_boundary.py `
  -q -p no:cacheprovider --basetemp "$env:TEMP\sigforge_e0_regression"
```

Expected: all PASS

- [ ] **Step 3: Confirm no canonical state touched**

Run: `git status --porcelain`

Expected: only the E0/P1 files from Tasks 2-8 appear; `data/` shows no changes (it is gitignored, so confirm no unexpected new files there by checking `git status --ignored --short` count stays stable).

- [ ] **Step 4: Produce the exit checklist**

Write the E0/P1 Exit Checklist in the final report with per-criterion status:

| Criterion | Status | Evidence |
|---|---|---|
| E0-1 `.venv312` untracked | PASS | `git ls-files .venv312` = 0 + test |
| E0-2 no default creds | PASS | `git grep` zero + test |
| E0-3 API default deny | PASS | `test_api_auth` + manual 401 check |
| E0-4 CI ASCII | PASS | `test_ci_workflow_is_ascii` |
| E0-5 coverage baseline | PENDING_CI | needs push (Task 9) |
| P1-1 gitleaks in CI | PENDING_CI | job added; needs push |
| P1-2 pip-audit in CI | PENDING_CI | job added; needs push |
| P1-3 default creds removed | PASS | config + test |
| P1-4 no real secrets leaked | PASS | `.env` untracked + gitleaks config |
| P1-5 security tests isolated | PASS | `test_api_auth` tmp-only |

Any criterion marked PENDING_CI means **E0/P1 Gate is NOT declared PASS yet**; the local half is complete and ready for push approval.
