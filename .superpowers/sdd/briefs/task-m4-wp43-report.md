# Task M4-WP43 Report — Compatibility + Dependency Resolver

**Status:** DONE  
**Branch:** `feat/m4-plugin-host`  
**Base:** `edeb7e1` (`feat(plugins): add PluginHost with tier and permission gates`)  
**Commit:** `4953f44` — `feat(plugins): add compatibility and dependency resolver`  
**Date:** 2026-07-18  
**Model:** Grok (Cursor Grok 4.5)

---

## Goal

落地 M4 WP-M4.3：`check_compatibility`（v0 无新依赖）+ `DependencyResolver`（拓扑排序 / 环检测），并接线 `PluginHost.activate` / `activate_many`。不迁移 research/forecast registry（WP-M4.4）。

---

## TDD evidence

### RED

Wrote `tests/test_plugin_compatibility.py` and `tests/test_plugin_resolver.py` **before** production modules.

```text
$ python -m pytest tests/test_plugin_compatibility.py tests/test_plugin_resolver.py -v
ERROR collecting tests/test_plugin_compatibility.py
ModuleNotFoundError: No module named 'sigforge.plugins.compatibility'
ERROR collecting tests/test_plugin_resolver.py
ModuleNotFoundError: No module named 'sigforge.plugins.resolver'
collected 0 items / 2 errors
```

Failure mode correct: modules did not exist.

### GREEN

Implemented `compatibility.py`, `resolver.py`, wired Host, then re-ran:

```text
$ python -m pytest tests/test_plugin_compatibility.py tests/test_plugin_resolver.py tests/test_plugin_host.py tests/test_plugin_permissions.py tests/test_plugin_sdk.py tests/test_plugin_host_flag.py -v
============================= 15 passed in 0.38s ==============================
```

WP-M4.3 new: **3 passed**. Full plugin regression (WP0..WP-M4.3): **15 passed**.

---

## What changed

### 1. `src/sigforge/plugins/compatibility.py` (new)

- `CompatibilityError`
- `check_compatibility(manifest, *, engine_version, contract_version)` — v0: `contract_version` / `engine_version_range` must be `"*"` or exact match

### 2. `src/sigforge/plugins/resolver.py` (new)

- `CycleError`
- `DependencyResolver.sort_activate_order` — Kahn topo; dep id = string before `@`; cycle → `CycleError` (no partial order)

### 3. `src/sigforge/plugins/host.py` (wired)

| Path | Behavior |
|------|----------|
| `activate` | `check_compatibility` before grant/factory |
| `activate_many` | dedupe ids → filter `binds_engine` → `sort_activate_order` → activate in order; cycle → raise `CycleError` (整批拒绝，无部分 ACTIVE) |

### 4. Tests (new)

- `tests/test_plugin_compatibility.py` — engine_version exact mismatch (`99.0.0` vs `0.6.0`)
- `tests/test_plugin_resolver.py` — cycle a↔b; topo b before a

---

## Constraints honored

- No new deps (`packaging` not introduced); v0 exact / `*` only
- No research/forecast registry migration (WP-M4.4)
- No M1/M2/M3 code changes
- Cycle rejects whole `activate_many` batch

---

## Out of scope (next WPs)

- Registry facade migration (WP-M4.4)
- Semver / SpecifierSet ranges for `engine_version_range`
- Catalog / full EventBus wiring / audit events

---

## Concerns

- v0 compat rejects ranges like `>=0.6.0` (not equal to engine string); callers must use `*` or exact until a later WP
- Missing deps outside the candidate set are ignored for topo (only in-batch edges); no `MissingDependencyError` yet

---

## Review fix — CycleError propagation (Important)

**Finding:** `PluginHost.activate_many` swallowed `CycleError` and returned `[]`.

**Fix:**
- Removed try/except; `CycleError` now propagates from `sort_activate_order`
- Dedupe `plugin_ids` before building candidates (avoid false cycle on duplicates)
- Host test: `test_activate_many_cycle_raises_and_no_partial_active`

**Commit:** `fix(plugins): propagate CycleError from activate_many`

### Test evidence

```text
$ python -m pytest tests/test_plugin_resolver.py tests/test_plugin_compatibility.py tests/test_plugin_host.py tests/test_plugin_permissions.py -v
============================= test session starts =============================
collected 9 items

tests/test_plugin_resolver.py::test_cycle_rejected PASSED
tests/test_plugin_resolver.py::test_topo_order PASSED
tests/test_plugin_compatibility.py::test_engine_version_mismatch PASSED
tests/test_plugin_host.py::test_register_activate_list PASSED
tests/test_plugin_host.py::test_forever_denied_cannot_register PASSED
tests/test_plugin_host.py::test_activate_many_cycle_raises_and_no_partial_active PASSED
tests/test_plugin_permissions.py::test_grant_strips_unknown_and_denied PASSED
tests/test_plugin_permissions.py::test_execution_adapter_rejects_non_execution_caller PASSED
tests/test_plugin_permissions.py::test_execution_adapter_allows_execution_engine PASSED

============================== 9 passed in 0.29s ==============================
```
