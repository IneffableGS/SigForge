# C1 Execution Spine Consolidation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every C1.2 Frozen Zone step has an explicit **STOP — Human Gate** checkpoint; do not cross it without user approval.

**Goal:** 将执行层收敛为唯一 live 路径（PolicyVerdict→OrderCommand，即 `policy_spine_v1` 语义），清零 `cli→layer5_execution` 与 `layer2_factor→layer5_execution` 两条 C2 baseline 边，并按 C1.1 旗标审计退役可证明死亡旗标。

**Architecture:** C1.0 门面/注入整改（application 层作为 Control 合法接缝）→ C1.1 旗标 census + 退役 → C1.2 分 5 个 Gate（G1 parity → G2 profile 启用 → G3 live force-off 移除 → G4 legacy 删除 → G5 旗标退役）→ C1.3 收尾。全部由 C2 governance（architecture_boundary / frozen_zone_integrity / config_invariant / CI governance job）护航。

**Tech Stack:** Python ≥3.11；pytest（TDD）；C2 `python -m sigforge.governance`；GitHub Actions（复用现有 CI + governance.yml）。

**Spec:** `docs/superpowers/specs/2026-08-31-c1-execution-spine-consolidation-design.md`（v0.1 DRAFT，方向已批准）

## Global Constraints

- **Frozen Zone 零修改，除非对应 Gate 已获 Human Gate 批准**。Frozen 清单：
  `layer5_execution/**`、`core/config/binance_env.py`、`core/secrets/**`、
  `application/live_preflight.py`、`config/small_live/**`、`config/soak_demo/**`。
- C1.2 每个 Frozen commit 必须：前置 0-diff 证明 → 用户批准（approved_id `C1-FZ-00X`）
  → 写入 `config/governance.yaml` exceptions → commit。**禁止跨 Gate 连续执行。**
- baseline 条目移除（C1.0 ×2、C1.3 stale）必须 Human Gate（`C1-REM-00X`），
  C2 架构守卫确认边消失后才移除。
- 严格复用 C2 governance：**不新增 check、不修改 C2 框架/工作流**。
- TDD：每任务先失败测试 → 实现 → 通过 → C2 check → 独立 commit。
- 全量回归（每阶段出口）：CI 等价 `pytest -q --ignore=tests/test_tsfm_kronos_inference.py
  -m "not windows_only and not embedding_integration" --cov=sigforge
  --cov-report=term-missing --cov-fail-under=75` + `live-mvp-hard-gate` 13 文件 +
  `pytest tests/governance`。
- 认证阈值（22bps/50）不变；P5 时间轨不动；不复活 CLOSED research。
- **不 push**（push 需用户显式授权）；不进入 C1.2 之外范围。

---

## Task 1: C1.0a — `application/execution_admin.py` 门面 + cli 去 L5 直连

**Files:**
- Create: `src/sigforge/application/execution_admin.py`
- Modify: `src/sigforge/cli/admin_kill.py`、`admin_flatten.py`、`admin_native_recovery.py`、
  `admin_ops.py`、`admin_fill_correction.py`、`admin_freqtrade_commands.py`、
  `paper.py`、`trade.py`
- Test: `tests/test_c1_import_boundaries.py`

**Interfaces:**
- Consumes: `layer5_execution` 既有符号（纯 re-export）
- Produces: `sigforge.application.execution_admin` 模块，`__all__` 覆盖
  **20 个唯一符号**（实测：11 处导入 / 8 个 cli 文件；含 `CONFIRM_KILL,
  CONFIRM_RESUME, KillConfirmError, KillSwitch, CONFIRM_FLATTEN, EmergencyFlatten,
  FlattenConfirmError, FlattenInFlightError, SkipFlagsForbiddenError,
  assert_skip_flags_allowed, ExecutionTruthStartup, OpsReliabilityService,
  OpsReliabilityRunner, IncidentLog, FillCorrectionService, FillIngestService,
  SignalBridge, EngineTarget, FillEngine, should_auto_confirm`）；
  cli 侧零 L5 import

- [ ] **Step 1: 写失败测试（静态 import 边界）**

```python
# tests/test_c1_import_boundaries.py
from __future__ import annotations

import re
from pathlib import Path

import pytest


CLI_ROOT = Path("src/sigforge/cli")
FACTOR_ROOT = Path("src/sigforge/layer2_factor")
L5_PATTERN = re.compile(r"(from|import)\s+sigforge\.layer5_execution")


def _hits(root: Path) -> list[tuple[str, int, str]]:
    out = []
    for path in root.rglob("*.py"):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if L5_PATTERN.search(line):
                out.append((path.as_posix(), i, line.strip()))
    return out


def test_cli_has_no_layer5_imports() -> None:
    assert _hits(CLI_ROOT) == []


def test_layer2_factor_has_no_layer5_imports() -> None:
    assert _hits(FACTOR_ROOT) == []
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_c1_import_boundaries.py -q`
Expected: 2 failed（cli 11 处、layer2_factor 1 处命中）

- [ ] **Step 3: 创建门面（纯 re-export，零行为变更）**

```python
# src/sigforge/application/execution_admin.py
"""Control-plane facade for authorized execution-admin operations (C1.0).

Baseline remediation: ``cli`` must not import ``layer5_execution`` directly;
``application`` (Control) is the authorized seam. Pure re-export — zero
behavior change. Do not add logic here.
"""
from __future__ import annotations

from sigforge.layer5_execution.approval_policy import should_auto_confirm
from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.ops.incident import IncidentLog
from sigforge.layer5_execution.ops.runner import OpsReliabilityRunner
from sigforge.layer5_execution.ops.service import OpsReliabilityService
from sigforge.layer5_execution.recovery.fill_correction import FillCorrectionService
from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenConfirmError,
    FlattenInFlightError,
)
from sigforge.layer5_execution.safety.kill import (
    CONFIRM_KILL,
    CONFIRM_RESUME,
    KillConfirmError,
    KillSwitch,
)
from sigforge.layer5_execution.truth.skip_policy import (
    SkipFlagsForbiddenError,
    assert_skip_flags_allowed,
)
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup

__all__ = [
    "CONFIRM_FLATTEN",
    "CONFIRM_KILL",
    "CONFIRM_RESUME",
    "EmergencyFlatten",
    "EngineTarget",
    "ExecutionTruthStartup",
    "FillCorrectionService",
    "FillEngine",
    "FillIngestService",
    "FlattenConfirmError",
    "FlattenInFlightError",
    "IncidentLog",
    "KillConfirmError",
    "KillSwitch",
    "OpsReliabilityRunner",
    "OpsReliabilityService",
    "SignalBridge",
    "SkipFlagsForbiddenError",
    "assert_skip_flags_allowed",
    "should_auto_confirm",
]
```

- [ ] **Step 4: 改 8 个 cli 文件为 facade 导入（示例；其余同模式）**

```python
# src/sigforge/cli/admin_kill.py —— 头部替换为
from sigforge.application.execution_admin import (
    CONFIRM_KILL,
    CONFIRM_RESUME,
    KillConfirmError,
    KillSwitch,
)
```

```python
# src/sigforge/cli/admin_flatten.py —— 头部替换为
from sigforge.application.execution_admin import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenConfirmError,
    FlattenInFlightError,
)
```

```python
# src/sigforge/cli/admin_native_recovery.py —— 头部替换为
from sigforge.application.execution_admin import (
    ExecutionTruthStartup,
    SkipFlagsForbiddenError,
    assert_skip_flags_allowed,
)
```

函数内懒导入替换（同样改为 `from sigforge.application.execution_admin import ...`）：
`admin_ops.py`（`OpsReliabilityService/OpsReliabilityRunner/IncidentLog`）、
`admin_fill_correction.py`（`FillCorrectionService`）、
`admin_freqtrade_commands.py`（`FillIngestService/SignalBridge`）、
`trade.py`（`should_auto_confirm`）；
`paper.py` 模块级导入替换（`EngineTarget/FillEngine/SignalBridge`）。

- [ ] **Step 5: 运行确认通过**

Run: `python -m pytest tests/test_c1_import_boundaries.py tests/test_admin_fill_correction.py tests/test_fill_correction.py tests/test_fill_ingest.py tests/test_fill_ingest_paper.py tests/test_fill_ingest_isolation.py tests/test_fill_ingest_ft_shadow_alpha.py tests/test_native_recovery_demo.py tests/test_native_recovery_wiring.py tests/test_ops_runner.py tests/test_ops_service.py tests/test_signal_bridge.py tests/test_approval_policy_matrix.py tests/test_approval_expired.py tests/test_serve_fill_ingest_gate.py tests/integration/test_trading_context_matrix.py -q`
Expected: 2 passed（新静态测试）+ 上述既有测试全绿（行为零变更）；随后按 Global Constraints 跑全量回归

- [ ] **Step 6: C2 验证 + 提交**

Run: `python -m sigforge.governance check --check architecture_boundary --format json`
Expected: `cli→layer5_execution` 进入 `stale_baseline`，`new_violations=[]`，verdict PASS

Run: `rtk git add src/sigforge/application/execution_admin.py src/sigforge/cli tests/test_c1_import_boundaries.py && rtk git commit -m "refactor(c1): isolate cli from layer5_execution behind application facade (C1.0a)"`

---

## Task 2: C1.0a Human Gate — 移除 `cli→layer5_execution` baseline 条目

**Files:**
- Modify: `config/governance.yaml`

- [ ] **Step 1: STOP — Human Gate（C1-REM-001）**

向用户呈报：C2 architecture_boundary 已确认 `cli→layer5_execution` 边消失
（stale baseline）。**等待用户批准移除该 baseline 条目**（approved_id `C1-REM-001`）。

- [ ] **Step 2: 批准后更新配置**

```yaml
# config/governance.yaml —— 删除 architecture_baseline.edges 中
#   - src: cli
#     dst: layer5_execution
#     及其 reason/owner/approved_id 行
```

- [ ] **Step 3: 验证 + 提交**

Run: `python -m pytest tests/governance -q`（66 passed）；`python -m sigforge.governance check --format json`（verdict PENDING，architecture_boundary PASS，new_violations=[]，stale 仅剩 layer2_factor 边）

Run: `rtk git commit -m "chore(governance): remove approved cli->layer5 baseline entry (human gate C1-REM-001)"`

---

## Task 3: C1.0b — `FactorEngine.scan` whitelist 依赖注入

**Files:**
- Modify: `src/sigforge/layer2_factor/engine.py`
- Modify: `src/sigforge/application/whitelist_sync.py`
- Modify: `src/sigforge/cli/scan.py`
- Modify: `src/sigforge/api/app.py`
- Test: `tests/test_c1_import_boundaries.py`（扩展）、`tests/test_whitelist_injection.py`

**Interfaces:**
- Consumes: `application/whitelist_sync.get_whitelist_syncer()`
- Produces: `engine.scan(*, ..., sync_whitelist: bool = False, apply_ft_config: bool = False, whitelist_sync: Callable | None = None)`

- [ ] **Step 1: 写失败测试（fail-closed + 注入契约）**

```python
# tests/test_whitelist_injection.py
from __future__ import annotations

import pytest

from sigforge.application.whitelist_sync import get_whitelist_syncer
from sigforge.layer2_factor.engine import FactorEngine


def test_scan_sync_whitelist_without_provider_fails_closed() -> None:
    engine = FactorEngine.__new__(FactorEngine)  # noqa: S101 - 仅触发前置守卫
    with pytest.raises(RuntimeError, match="whitelist_sync"):
        import asyncio

        asyncio.run(engine.scan(sync_whitelist=True))


def test_get_whitelist_syncer_returns_callables() -> None:
    syncer = get_whitelist_syncer()
    assert callable(syncer["sync_whitelist_from_rows"])
    assert callable(syncer["sync_freqtrade_config_pairs"])
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_whitelist_injection.py -q`
Expected: 2 failed（scan 未加守卫；`get_whitelist_syncer` 不存在）

- [ ] **Step 3: 实现**

```python
# src/sigforge/layer2_factor/engine.py —— scan() 签名与守卫
    async def scan(
        self,
        *,
        profile: str | None = None,
        timeframe: str | None = None,
        dry_run: bool = False,
        top: int | None = None,
        with_daily: bool = True,
        sync_whitelist: bool = False,
        apply_ft_config: bool = False,
        whitelist_sync: Callable | None = None,  # C1.0b: 依赖注入替代 L5 直连
    ) -> ScanResult:
        if sync_whitelist and whitelist_sync is None:
            raise RuntimeError(
                "scan(sync_whitelist=True) requires whitelist_sync provider "
                "(inject via application.whitelist_sync.get_whitelist_syncer)"
            )
```

```python
# 同文件 —— 原 427-441 行替换为
        if sync_whitelist:
            snapshot = whitelist_sync["sync_whitelist_from_rows"](
                self._app,
                ranked.rows,
                profile=prof_name,
                timeframe=tf,
                max_positions=top or prof.top_k,
            )
            if apply_ft_config:
                whitelist_sync["sync_freqtrade_config_pairs"](self._app, snapshot)
```

```python
# src/sigforge/application/whitelist_sync.py —— 追加
from collections.abc import Callable
from typing import Any


def get_whitelist_syncer() -> dict[str, Callable[..., Any]]:
    """C1.0b: application-seam provider for engine.scan whitelist injection."""
    return {
        "sync_whitelist_from_rows": sync_whitelist_from_rows,
        "sync_freqtrade_config_pairs": sync_freqtrade_config_pairs,
    }
```

```python
# src/sigforge/cli/scan.py —— engine.scan 调用点
    from sigforge.application.whitelist_sync import get_whitelist_syncer
    result = await engine.scan(
        profile=args.profile,
        timeframe=args.timeframe,
        dry_run=args.dry_run,
        top=args.top,
        with_daily=not args.fast,
        sync_whitelist=args.sync_whitelist,
        apply_ft_config=args.apply_ft_config,
        whitelist_sync=get_whitelist_syncer() if args.sync_whitelist else None,
    )
```

```python
# src/sigforge/api/app.py:490 附近 —— 同样注入
            sync_whitelist=body.sync_whitelist,
            whitelist_sync=get_whitelist_syncer() if body.sync_whitelist else None,
```

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/test_whitelist_injection.py tests/test_c1_import_boundaries.py -q`
Expected: 4 passed（含 layer2_factor 无 L5 import 的静态断言）

- [ ] **Step 5: C2 验证 + 提交**

Run: `python -m sigforge.governance check --check architecture_boundary --format json`
Expected: `layer2_factor→layer5_execution` 进入 stale_baseline，new_violations=[]

Run: `rtk git add src/sigforge/layer2_factor/engine.py src/sigforge/application/whitelist_sync.py src/sigforge/cli/scan.py src/sigforge/api/app.py tests && rtk git commit -m "refactor(c1): inject whitelist syncer into FactorEngine.scan (C1.0b)"`

---

## Task 4: C1.0b Human Gate — 移除 `layer2_factor→layer5_execution` baseline 条目

**Files:**
- Modify: `config/governance.yaml`

- [ ] **Step 1: STOP — Human Gate（C1-REM-002）**

向用户呈报 stale baseline 证据，等待批准移除（approved_id `C1-REM-002`）。

- [ ] **Step 2: 批准后删除对应 edges 条目并提交**

Run: `python -m pytest tests/governance -q`；`python -m sigforge.governance check --format json`（PENDING，0 new violations）
Run: `rtk git commit -m "chore(governance): remove approved layer2_factor->layer5 baseline entry (human gate C1-REM-002)"`

---

## Task 5: C1.1 — 旗标 census + 退役 `portfolio_engine_v0`

**Files:**
- Create: `scripts/governance_flag_census.py`
- Modify: `src/sigforge/core/config/settings.py`（删除 `portfolio_engine_v0`）
- Create: `docs/audits/2026-08-31-c1-flag-census.json`（census 输出）
- Test: `tests/test_flag_census.py`

**Interfaces:**
- Produces: `scripts/governance_flag_census.py`（只读工具）—— census 必须**真实覆盖** 5 个维度，
  不得只做 settings/YAML 正则：
  1. `field`：settings.py AST 解析的 v0/v1 bool 字段（含 `use_order_command` 特例行）；
  2. `src_consumers` / `test_consumers`：全库（src/、tests/）逐字段引用扫描（文件+行号，排除 settings.py 与 census 脚本）；
  3. `profiles`：PyYAML 解析 small_live / soak_demo / 根 sigforge.yaml，逐字段逐 profile 布尔值；
  4. `activation_plan`：curated 表（来源：C2 Final Audit 决策矩阵 + Master Guide + C1 方向批准），不得编造；
  5. `decision`：RETIRE / KEEP / KEEP-UNTIL-C1.2 / DO_NOT_TOUCH，每条带 `decision_source`。

- [ ] **Step 1: 写失败测试（census 契约 + 退役目标）**

```python
# tests/test_flag_census.py
from __future__ import annotations

from sigforge.core.config.settings import ExecutionSettings


def test_portfolio_engine_v0_removed_from_settings() -> None:
    assert not hasattr(ExecutionSettings(), "portfolio_engine_v0")


def test_hardened_flags_still_present() -> None:
    settings = ExecutionSettings()
    for name in (
        "mode_runtime_v0",
        "oms_lifecycle_v0",
        "risk_guard_v0",
        "fill_immutable_v0",
        "kill_switch_v0",
    ):
        assert getattr(settings, name) is False


def test_flag_census_json_is_complete() -> None:
    import json
    from pathlib import Path

    census = json.loads(
        Path("docs/audits/2026-08-31-c1-flag-census.json").read_text(encoding="utf-8")
    )
    rows = {r["field"]: r for r in census["flags"]}
    assert rows["portfolio_engine_v0"]["decision"] == "RETIRE"
    assert rows["portfolio_engine_v0"]["activation_plan"]
    assert rows["portfolio_engine_v0"]["src_consumers"] == []
    assert rows["portfolio_engine_v0"]["test_consumers"]
    for field in ("policy_spine_v1", "risk_guard_v0", "command_bus_v1", "use_order_command"):
        assert field in rows
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_flag_census.py -q`
Expected: `test_portfolio_engine_v0_removed_from_settings` failed（字段仍在）

- [ ] **Step 3: 退役（先引用核验）**

Run: `rg -n "portfolio_engine_v0" src tests config`
Expected: 仅 settings.py 定义与 tests 引用；确认无其他 src 消费者后：

```python
# src/sigforge/core/config/settings.py —— 删除该字段定义行
#     portfolio_engine_v0: bool = False
```

- [ ] **Step 4: census 脚本 + 证据**

```python
# scripts/governance_flag_census.py（只读工具，输出多维真实 census JSON）
"""C1.1 flag census: field / src consumers / tests / profiles / activation plan / decision."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "src" / "sigforge" / "core" / "config" / "settings.py"
SRC_ROOT = ROOT / "src" / "sigforge"
TESTS_ROOT = ROOT / "tests"
PROFILE_PATHS = {
    "small_live": ROOT / "config" / "small_live" / "sigforge.yaml",
    "soak_demo": ROOT / "config" / "soak_demo" / "sigforge.yaml",
    "root": ROOT / "config" / "sigforge.yaml",
}

# Curated decision table — 来源：C2 Final Audit 决策矩阵（2026-08-30）+ Master Guide + C1 方向批准。
DECISIONS: dict[str, dict[str, str]] = {
    "portfolio_engine_v0": {"decision": "RETIRE", "activation_plan": "no src consumers (C2 audit)", "decision_source": "C2 Final Audit 2026-08-30"},
    "policy_spine_v1": {"decision": "KEEP-UNTIL-C1.2", "activation_plan": "C1.2 spine activation (approved direction)", "decision_source": "C1 design 2026-08-31"},
    "use_order_command": {"decision": "KEEP-UNTIL-C1.2", "activation_plan": "C1.2 G4 legacy removal", "decision_source": "C1 design 2026-08-31"},
    "risk_split_v0": {"decision": "KEEP-UNTIL-C1.2", "activation_plan": "C1.2 G5 re-evaluation", "decision_source": "C1 design 2026-08-31"},
    "trading_state_v0": {"decision": "KEEP-UNTIL-C1.2", "activation_plan": "C1.2 G5 re-evaluation", "decision_source": "C1 design 2026-08-31"},
    "strategy_port_v0": {"decision": "KEEP", "activation_plan": "backtest spine experimental; re-evaluate at C1.3", "decision_source": "C1 design 2026-08-31"},
    "decision_fusion_v0": {"decision": "KEEP", "activation_plan": "P0-D activation plan", "decision_source": "C2 audit (P0-C/D)"},
    "universe_to_candidate_v0": {"decision": "KEEP", "activation_plan": "P0-C activation plan", "decision_source": "C2 audit (P0-C/D)"},
    "command_bus_v1": {"decision": "KEEP", "activation_plan": "M2/M5 target state", "decision_source": "C2 audit (M2/M5)"},
    "ledger_projector_v1": {"decision": "KEEP", "activation_plan": "M2/M5 target state", "decision_source": "C2 audit (M2/M5)"},
    "production_event_wiring_v1": {"decision": "KEEP", "activation_plan": "M2/M5 target state", "decision_source": "C2 audit (M2/M5)"},
}


def _settings_fields() -> list[str]:
    tree = ast.parse(SETTINGS.read_text(encoding="utf-8"))
    fields: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
            if name.endswith("_v0") or name.endswith("_v1"):
                fields.append(name)
    return sorted(set(fields)) + ["use_order_command"]  # 非 v0/v1 特例行


def _consumers(root: Path, field: str, exclude: Path) -> list[dict]:
    out: list[dict] = []
    for path in root.rglob("*.py"):
        if path.resolve() == exclude.resolve():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = [
            i
            for i, ln in enumerate(text.splitlines(), 1)
            if re.search(rf"\b{re.escape(field)}\b", ln)
        ]
        if lines:
            out.append({"file": path.relative_to(ROOT).as_posix(), "lines": lines[:10]})
    return out


def _profile_values(field: str) -> dict[str, bool | None]:
    out: dict[str, bool | None] = {}
    for name, path in PROFILE_PATHS.items():
        if not path.is_file():
            out[name] = None
            continue
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        out[name] = _find_bool(doc, field)
    return out


def _find_bool(doc: object, key: str) -> bool | None:
    if isinstance(doc, dict):
        if key in doc and isinstance(doc[key], bool):
            return doc[key]
        for value in doc.values():
            found = _find_bool(value, key)
            if found is not None:
                return found
    return None


def main() -> int:
    report: dict = {
        "generated_at": "2026-08-31",
        "counts": {"total": 0, "retire": 0, "keep": 0, "do_not_touch": 0},
        "flags": [],
    }
    for field in _settings_fields():
        src = _consumers(SRC_ROOT, field, SETTINGS)
        tests = _consumers(TESTS_ROOT, field, SETTINGS)
        decision = DECISIONS.get(
            field,
            {
                "decision": "DO_NOT_TOUCH",
                "activation_plan": "hardened/enabled state (24 flags)",
                "decision_source": "C2 Final Audit",
            },
        )
        report["flags"].append(
            {
                "field": field,
                "src_consumers": src,
                "test_consumers": tests,
                "profiles": _profile_values(field),
                "activation_plan": decision["activation_plan"],
                "decision": decision["decision"],
                "decision_source": decision["decision_source"],
            }
        )
    report["counts"]["total"] = len(report["flags"])
    report["counts"]["retire"] = sum(1 for f in report["flags"] if f["decision"] == "RETIRE")
    report["counts"]["keep"] = sum(1 for f in report["flags"] if f["decision"].startswith("KEEP"))
    report["counts"]["do_not_touch"] = sum(1 for f in report["flags"] if f["decision"] == "DO_NOT_TOUCH")
    out = ROOT / "docs" / "audits" / "2026-08-31-c1-flag-census.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Run: `python scripts/governance_flag_census.py`

- [ ] **Step 5: 运行确认通过 + C2 + 提交**

Run: `python -m pytest tests/test_flag_census.py tests/governance -q`
Run: `python -m sigforge.governance check --format json`（config_invariant PASS）
Run: `rtk git add scripts/governance_flag_census.py src/sigforge/core/config/settings.py docs/audits/2026-08-31-c1-flag-census.json tests/test_flag_census.py && rtk git commit -m "refactor(c1): retire unused portfolio_engine_v0 flag + emit flag census (C1.1)"`

---

## Task 6: C1.2 G1 — Spine parity suite（非 Frozen）

**Files:**
- Create: `tests/test_spine_parity.py`

**Interfaces:**
- Consumes: `test_policy_sequence.py` 模式（FakeExchange / RiskLimits / ExecutionPipeline / build_policy_verdict / from_intent_and_policy）
- Produces: parity 参数化测试（guard-baseline vs guard+spine 组合）

- [ ] **Step 1: 写失败测试（基于 `tests/test_policy_sequence.py` 模式与真实对象结构）**

```python
# tests/test_spine_parity.py
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="parity-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
    )


def _pipeline(tmp_path, *, spine: bool):  # noqa: ANN202
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        mode="paper",
        risk_guard_v0=True,
        policy_spine_v1=spine,
        trading_context=make_paper_trading_context(),
    )
    return pipe, ex, repo


def test_propose_parity_approval_and_risk_pre(tmp_path) -> None:  # noqa: ANN001
    guard, _, _ = _pipeline(tmp_path, spine=False)
    spine, _, _ = _pipeline(tmp_path / "spine", spine=True)
    g = guard.propose(_intent())
    s = spine.propose(_intent())
    assert g.risk_passed is True and s.risk_passed is True
    assert g.approval is not None and s.approval is not None
    # RiskGuard.pre 的 observable 结果一致（passed + reason codes）
    assert guard._last_risk_pre.passed is spine._last_risk_pre.passed  # noqa: SLF001
    assert guard._last_risk_pre.reason_codes == spine._last_risk_pre.reason_codes  # noqa: SLF001


def test_confirm_parity_execution_outcome(tmp_path) -> None:  # noqa: ANN001
    guard, _, g_repo = _pipeline(tmp_path, spine=False)
    spine, _, s_repo = _pipeline(tmp_path / "spine", spine=True)
    # guard 路径经 _route_execution → oms.execute_intent；spine 经 _execute_via_policy_spine
    # → oms.execute_command（执行机制差异已由 test_policy_sequence 覆盖）；此处只验证
    # 外部可观察的执行结果 parity。
    g_prop = guard.propose(_intent())
    s_prop = spine.propose(_intent())
    g_res = guard.confirm_and_execute(g_prop.approval.approval_id)
    s_res = spine.confirm_and_execute(s_prop.approval.approval_id)
    assert g_res.success is True and s_res.success is True
    assert g_res.fill_price == s_res.fill_price
    assert g_res.amount == s_res.amount
    assert g_repo.count_open_positions() == 1
    assert s_repo.count_open_positions() == 1


def test_spine_policy_verdict_observable_fields(tmp_path) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path, spine=True)
    intent = _intent()
    prop = pipe.propose(intent)
    pipe.confirm_and_execute(prop.approval.approval_id)
    verdict = pipe.last_policy_verdict
    assert verdict is not None
    assert verdict.intent_id == intent.intent_id
    assert verdict.allowed is True
    assert verdict.approval_status == "confirmed"
    assert verdict.risk_pre.passed is True
    assert verdict.risk_post is not None and verdict.risk_post.passed is True
    assert verdict.sizing is not None
    assert verdict.sizing.target_size_pct == Decimal("0.05")


def test_spine_order_command_observable_fields(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path, spine=True)
    captured: list[object] = []
    original = pipe.oms.execute_command
    monkeypatch.setattr(
        pipe.oms, "execute_command",
        lambda *a, **kw: (captured.append(a[0]), original(*a, **kw))[1],
    )
    intent = _intent()
    prop = pipe.propose(intent)
    res = pipe.confirm_and_execute(prop.approval.approval_id)
    assert res.success is True
    assert len(captured) == 1
    command = captured[0]
    assert command.intent_id == intent.intent_id
    assert command.symbol == "BTC/USDT"
    assert command.side == "long"
    assert command.order_type == "market"
    assert command.requested_size_pct == Decimal("0.05")
    assert command.authorized_size_pct is not None
    assert command.policy_verdict_ref
    assert command.exit is not None


def test_guard_path_has_no_policy_verdict(tmp_path) -> None:  # noqa: ANN001
    guard, _, _ = _pipeline(tmp_path, spine=False)
    prop = guard.propose(_intent())
    guard.confirm_and_execute(prop.approval.approval_id)
    assert guard.last_policy_verdict is None
```

- [ ] **Step 2: 运行确认失败/通过基线**

Run: `python -m pytest tests/test_spine_parity.py -q`
Expected: 以实际结果为准——全绿说明当前 guard+spine 组合已满足外部执行语义 parity
（记录为 G1 evidence）；红则逐项修复实现（**不得放宽断言**）。`test_confirm_parity_execution_outcome`
中的 monkeypatch 说明为示意：执行时以 `_route_execution`/`execute_intent` 实际签名核对并修正，
断言目标（success/fill_price/amount/position）不变。

- [ ] **Step 3: 提交（仅测试 + parity 证据）**

Run: `rtk git add tests/test_spine_parity.py && rtk git commit -m "test(c1): spine-vs-guard parity suite (C1.2 G1 evidence)"`

---

## Task 7: C1.2 G2 — Human Gate #1：交易 profile 启用 `policy_spine_v1`

**Files:**
- Modify: `config/small_live/sigforge.yaml`、`config/soak_demo/sigforge.yaml`（**Frozen**）
- Test: `tests/test_small_live_config.py`、`tests/test_small_live_feature_contract.py` 更新

- [ ] **Step 1: STOP — Human Gate（C1-FZ-001）**

向用户呈报：parity suite 绿 + 全量回归 + 0-diff 证明。**等待批准后**修改两个 Frozen profile：

```yaml
# config/small_live/sigforge.yaml 与 config/soak_demo/sigforge.yaml
# execution: 段追加
  policy_spine_v1: true
```

- [ ] **Step 2: 批准后修改 + 更新 profile 测试断言（pipeline 构造含 spine）**

- [ ] **Step 3: 验证（强制）**

Run: 全量回归 + `live-mvp-hard-gate` 13 文件 + `pytest tests/governance` +
`python -m sigforge.governance check --format json`（frozen_zone_integrity 将 FAIL——
  **必须**先在 config/governance.yaml exceptions 写入 `C1-FZ-001` 记录（含 approved_id/
  reason/approved_at/approver + 两个 profile 路径）再 commit）

Run: `rtk git add config/small_live config/soak_demo config/governance.yaml tests && rtk git commit -m "feat(c1): enable policy spine in trading profiles (human gate C1-FZ-001)"`

---

## Task 8: C1.2 G3 — Human Gate #2：移除 live force-off

**Files:**
- Modify: `src/sigforge/layer5_execution/pipeline.py:123`（**Frozen**）

- [ ] **Step 1: STOP — Human Gate（C1-FZ-002）**

等待批准。批准后：

```python
# pipeline.py —— 删除 live force-off（policy_spine_v1 成为无条件默认）
#        self.policy_spine_v1 = bool(policy_spine_v1) and not live_trading
        self.policy_spine_v1 = bool(policy_spine_v1)
```

- [ ] **Step 2: 更新相关测试（`test_policy_sequence.py`/`tests/integration/flags.py` 中
  LIVE_FORCE_OFF 语义断言改为"live 不再强制 off"）**

- [ ] **Step 3: 验证 + 提交（exceptions 写 `C1-FZ-002` 后再 commit）**

Run: 全量回归 + live-mvp-hard-gate + governance 套件 + C2 check
Run: `rtk git commit -m "feat(c1): policy spine active on live (human gate C1-FZ-002)"`

---

## Task 9: C1.2 G4 — Human Gate #3：删除 legacy 路径与 `use_order_command`

**Files:**
- Modify: `src/sigforge/layer5_execution/pipeline.py`（**Frozen**）

- [ ] **Step 0: `_route_execution` call-site census（删除前置，禁止凭函数名直接删）**

Run: `rg -n "_route_execution" src tests scripts tools`
预期（2026-08-31 预登记证据）：仅 `pipeline.py:1147,1231,1287,1336` 四个调用点，
全部位于 legacy 分支（`risk_guard_v0` 非 spine 分支 / 非 guard legacy 分支），
无 src 外部、无 tests 直接引用。**若发现任何非 legacy 合法消费者 → 立即 STOP 报告，
不得扩大范围。**

- [ ] **Step 1: STOP — Human Gate（C1-FZ-003）**

等待批准。批准后删除以下 legacy 分支（保留 spine + guard 组合为唯一路径）：

1. `propose()`：`if self.policy_spine_v1:` 分支保留为唯一实现；删除
   `risk_guard_v0` 分支中的 `_route_execution` 调用与末尾 legacy
   `risk_engine.pre_check → _route_execution` 分支；
2. `confirm_and_execute()`：删除 non-spine `_route_execution` 分支；
3. `_route_execution()` 中 `use_order_command` 分支（line ~483）删除，
   路由收敛到 `_execute_via_policy_spine`；
4. `__init__` 中 `use_order_command` 参数与赋值删除。

- [ ] **Step 2: 先写/更新失败测试（legacy 路径消失断言）**

```python
# tests/test_c1_spine_sole_path.py
def test_pipeline_no_longer_accepts_use_order_command(tmp_path) -> None:
    pipe = _pipeline(tmp_path)
    assert not hasattr(pipe, "use_order_command")
```

- [ ] **Step 3: 实现删除 + 全量验证 + 提交（exceptions `C1-FZ-003`）**

Run: 全量回归 + live-mvp-hard-gate + governance + C2 check
Run: `rtk git commit -m "feat(c1): policy spine is the sole execution path (human gate C1-FZ-003)"`

---

## Task 10: C1.2 G5 — Human Gate #4：退役默认化旗标

**Files:**
- Modify: `src/sigforge/core/config/settings.py`（非 Frozen）
- Modify: `src/sigforge/layer5_execution/pipeline.py`（视复评，Frozen）

- [ ] **Step 1: 复评 `risk_split_v0` / `trading_state_v0`（G4 后）**

若两者在 spine 下无独立语义 → 退役；否则保留并记录。

- [ ] **Step 2: STOP — Human Gate（C1-FZ-004 如需）**

退役 `policy_spine_v1`、`use_order_command`（默认化）；删除 settings 字段 + pipeline
参数；`risk_split_v0`/`trading_state_v0` 按复评。

- [ ] **Step 3: 验证 + 提交**

Run: 全量回归 + `test_flag_census.py` 更新 + C2 check
Run: `rtk git commit -m "refactor(c1): retire defaulted execution flags (human gate C1-FZ-004)"`

---

## Task 11: C1.3 — 收尾清理

**Files:**
- Modify: `docs/architecture/2026-08-25-current-architecture-guide.md`（执行路径章节）
- Modify: `config/governance.yaml`（stale baseline 清理，Human Gate `C1-REM-003`）

- [ ] **Step 1: 更新执行路径文档（唯一 spine 表述）**
- [ ] **Step 2: STOP — Human Gate（C1-REM-003）**：移除任何 stale baseline 条目
- [ ] **Step 3: 最终回归 + C2 全量 check + 冻结 0-diff 复核**
- [ ] **Step 4: 提交**

Run: `rtk git commit -m "docs(c1): execution spine sole-path documentation + baseline cleanup (human gate C1-REM-003)"`

---

## Final Verification（C1 收口标准）

- [ ] `pytest tests/governance tests/test_c1_import_boundaries.py tests/test_spine_parity.py tests/test_flag_census.py -q` 全绿
- [ ] 全量 CI 等价回归绿（coverage ≥75；唯一已知例外为本地 `test_wave2a` 数据漂移，与 C1 无关）
- [ ] `python -m sigforge.governance check --format json`：BLOCK checks PASS（PENDING 仅 governance_state 合法）、
  architecture_boundary `new_violations=[]`、baseline 仅剩 contracts×4（或按后续模块处理）
- [ ] Frozen Zone：C1.2 各 Gate 变更均有 `C1-FZ-*` approved_id 记录，0 意外 diff
- [ ] 每任务独立 commit；**不 push**（push 等待用户授权）

---

* 本 plan 依据 APPROVED 方向（A+C / C1.0→C1.3 / 两条 baseline 边 / policy spine 唯一 live 路径 / C1.2 逐 commit Human Gate）。C1.2 每个 Frozen commit 前必须暂停等待批准。
