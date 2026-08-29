# Track 3 — Engineering Evidence Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立可复用的 canonical dataset 工具链（manifest / source hash / fingerprint / deterministic rebuild）、独立 verifier 模式、L0–L5 Evidence 模型工具，以及 OI/basis 官方 archive 的 **infra-only** 采集工程。

**Architecture:** 最大化复用 `src/sigforge/research_data/orderflow.py`、`orderbook_bbo.py`、`scripts/orderflow_dataset_finalize.py` 的既有模式；新增共享 `evidence.py` 与 `official_metrics.py`（镜像 orderflow 结构）；全部 TDD + 离线 fixture。

**Tech Stack:** Python 3.11, pandas/pyarrow, pytest, urllib（官方 archive），git。

**Spec:** `docs/superpowers/specs/2026-08-30-sigforge-current-technical-direction.md`（Track 3）。

## Global Constraints

- 只做 infra：禁止 feature construction / research hypothesis / prereg / Discovery / OOS / 将 OI/basis 引入 Research。
- `event_time 单调 + bid<ask + qty≥0` 不得升级为 completeness evidence（L3/L4 需独立证明）。
- 不修改 Gate/evaluator/cost/evidence semantics；不改 Master Guide / M2 contract / Frozen Zone / P5；不真实 acquisition（仅离线 fixture 测试 + infra 脚本）。
- USER WIP 原样；每个 major 模块独立 commit；TDD（先红后绿）。

## File Structure

- `src/sigforge/research_data/evidence.py`（新建：manifest/source-hash/fingerprint/rebuild + L0–L5 声明工具）
- `tests/test_evidence.py`（新建）
- `src/sigforge/research_data/verify.py`（新建：独立 verifier 通用框架）
- `tests/test_verify.py`（新建）
- `src/sigforge/research_data/official_metrics.py`（新建：OI/basis 官方 archive infra）
- `scripts/official_metrics_capability_run.py`（新建）
- `tests/test_official_metrics.py`（新建）
- `scripts/orderflow_dataset_finalize.py`（modify：改用共享 evidence.py；行为不变）
- `tests/test_orderflow_capability.py`（modify：指纹回归断言保持不变）

## Tasks

### Task 1: 共享 evidence 工具（manifest / source hash / fingerprint / rebuild）

**Files:**
- Create: `src/sigforge/research_data/evidence.py`
- Create: `tests/test_evidence.py`

**Interfaces:**
- `sha256_bytes(data: bytes) -> str`
- `sha256_file(path: Path) -> str`
- `fingerprint_of(manifest: dict) -> str`（sort_keys、default=str）
- `build_manifest(symbols, days, root, reader, validator) -> dict`（通用化，保留 orderflow 行为）
- `verify_rebuild(manifest_builder, *, args) -> (fp1, fp2)`；`fp1 != fp2 → raise`

- [ ] **Step 1 (RED):**

```python
def test_fingerprint_deterministic_and_stable():
    from sigforge.research_data.evidence import fingerprint_of
    m = {"symbols": {"X": {"d": {"sha256": "a" * 64, "rows": 1}}}, "days": ["d"]}
    assert fingerprint_of(m) == fingerprint_of(dict(m))
    assert len(fingerprint_of(m)) == 64
```

- [ ] **Step 2:** `pytest tests/test_evidence.py -q` → FAIL（模块不存在）。
- [ ] **Step 3 (GREEN):** 实现 `evidence.py`（函数体与 `orderflow.py` 中同名函数一致，避免行为漂移）。
- [ ] **Step 4:** PASS；Commit：`feat(research_data): shared evidence helpers (sha256/fingerprint/manifest/rebuild)`。

### Task 2: L0–L5 Evidence 模型工具

**Files:** Modify `src/sigforge/research_data/evidence.py`；Modify `tests/test_evidence.py`

**Interfaces:**
- `L0..L5` 常量与 `declare_levels(achieved: dict[str, bool]) -> dict`
- `assert_not_completeness_claim(invariants_ok: bool)`：invariants 仅支持 L2，禁止标注 L3/L4

- [ ] **Step 1 (RED):**

```python
def test_invariants_cannot_claim_l3():
    from sigforge.research_data.evidence import declare_levels
    with pytest.raises(ValueError):
        declare_levels({"L2": True, "L3": True})  # 无独立证据时禁止
```

- [ ] **Step 2:** FAIL。
- [ ] **Step 3 (GREEN):** 实现 `declare_levels`：L3 需显式 `event_completeness_proof`；L4 需 `source_completeness_proof`；否则 raise。
- [ ] **Step 4:** PASS；Commit：`feat(research_data): L0-L5 evidence level declaration + anti-claim guard`。

### Task 3: 独立 verifier 通用框架

**Files:**
- Create: `src/sigforge/research_data/verify.py`
- Create: `tests/test_verify.py`

**Interfaces:**
- `field_delta(runner_value, verifier_value, *, tol=1e-9) -> float`
- `compare_records(runner: dict, verifier: dict, keys: list[str]) -> list[str]`（delta 超差 → problem）
- `run_independent(producer_fn, verify_fn, keys) -> dict`（`problems=[]` 或列表）

- [ ] **Step 1 (RED):**

```python
def test_delta_detects_mismatch():
    from sigforge.research_data.verify import compare_records
    problems = compare_records({"n": 10, "net": 1.0}, {"n": 10, "net": 1.5}, ["n", "net"])
    assert any("net" in p for p in problems)
```

- [ ] **Step 2:** FAIL。
- [ ] **Step 3 (GREEN):** 实现（浮点用 `math.isclose`；None==None；None vs 值 → problem）。
- [ ] **Step 4:** PASS；Commit：`feat(research_data): independent verifier framework (field delta, problems=[])`。

### Task 4: orderflow finalize 改用共享 evidence（行为不变）

**Files:**
- Modify: `scripts/orderflow_dataset_finalize.py`（import 共享函数替换本地副本）
- Modify: `tests/test_orderflow_capability.py`（指纹期望值不变）

**Interfaces:** 保持现有 CLI 输出格式与指纹不变；`fingerprint_of` 来自 `evidence.py`。

- [ ] **Step 1:** 先在 `test_orderflow_capability.py` 固定当前 `fingerprint_of` 已知输出（用现有 57-file 指纹 `2dfc8792…` 作为回归断言）。
- [ ] **Step 2:** 运行 → PASS（现状）。
- [ ] **Step 3 (GREEN):** 替换 `orderflow_dataset_finalize.py` 中的本地 `fingerprint_of` 为共享版；重跑测试与 `verify-aggtrades`（仅读 manifest，不下载）。
- [ ] **Step 4:** 指纹不变（回归通过）；Commit：`refactor(research_data): reuse shared evidence helpers in orderflow finalize (fingerprint unchanged)`。

### Task 5: OI/basis 官方 archive infra（下载/校验/manifest/fingerprint）

**Files:**
- Create: `src/sigforge/research_data/official_metrics.py`
- Create: `tests/test_official_metrics.py`
- Create: `scripts/official_metrics_capability_run.py`

**Interfaces:**
- `metrics_object_key(symbol, day, kind) -> str`（`metrics`/`premiumIndexKlines`/`markPriceKlines`/`indexPriceKlines`，复用官方 archive 路径）
- `download_verify_manifest(symbols, days, kinds, root) -> dict`（sha256 + 大小 + status；缺/错 → FAIL）
- `fingerprint_of(build_manifest(...))` 复用 `evidence.py`
- 支持 resume（manifest 记录已完成对象，跳过）

- [ ] **Step 1 (RED):**

```python
def test_manifest_missing_object_fails(tmp_path, monkeypatch):
    from sigforge.research_data.official_metrics import build_metrics_manifest
    monkeypatch.setattr("urllib.request.urlopen", _404)  # 404 -> missing
    with pytest.raises(RuntimeError):
        build_metrics_manifest(["BTCUSDT"], ["2026-01-01"], ["metrics"], tmp_path)
```

- [ ] **Step 2:** FAIL。
- [ ] **Step 3 (GREEN):** 实现：HTTP 404 → missing（fail-closed）；5xx 重试后退避；sha256 校验；manifest 记录。
- [ ] **Step 4:** PASS；再补：成功路径 fixture（本地 zip fixture）、resume（已记录跳过）、checksum mismatch → FAIL。
- [ ] **Step 5:** Commit：`feat(research_data): OI/basis official-archive infra (download/checksum/manifest/fingerprint/resume, infra-only)`。

### Task 6: OI/basis 能力 run + evidence 生成（离线）

**Files:**
- Create: `docs/audits/2026-08-30-oi-basis-infra-capability/evidence.json`（由脚本生成）

**Interfaces:** 复用 Task 5；产出 coverage/fingerprint 证据（不下载真实大窗口；仅 fixture/探针）。

- [ ] **Step 1:** 运行 `official_metrics_capability_run.py --kinds metrics --fixture-only` → 生成 evidence.json。
- [ ] **Step 2:** 校验 JSON + 指纹确定性；Commit：`audit(prod): OI/basis infra capability evidence (fixture-only, no acquisition)`。

## Commit Boundaries

Task 1–6 各自独立 commit；不合并；每个 commit 前跑对应 pytest 与 `git diff`（仅本任务文件）。

## Explicit Exclusions

feature construction / research hypothesis / prereg / Discovery / OOS；将 OI/basis 引入 Research；真实 acquisition / canonical dataset；Gate/evaluator/evidence-semantics 修改；Master Guide / M2 contract / Frozen Zone / P5 修改；push/PR。

## Execution Prerequisites

人工批准本 plan；仅离线 fixture + infra 脚本；真实 archive 采集（如需）须另行批准。
