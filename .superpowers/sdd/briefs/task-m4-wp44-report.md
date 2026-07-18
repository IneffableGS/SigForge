# Task M4-WP44 Report — Research + Forecast Compatibility Adapters (C1/C3)

**Status:** DONE  
**Branch:** `feat/m4-plugin-host`  
**Base:** `afa34f1` (`fix(plugins): propagate CycleError from activate_many`)  
**Commit:** `9f877fe` — `feat(plugins): route research/forecast registries through PluginHost`  
**Date:** 2026-07-18  
**Model:** Grok (Cursor Grok 4.5)

---

## Goal

落地 M4 WP-M4.4：Research / Forecast registry 改为 Host 权威门面；flag=0 完整回滚 legacy；factory 开启 Host 时禁止第三条加载路径。

---

## TDD evidence

### RED

Wrote `tests/test_plugin_host_research_forecast.py` **before** facade/builtins/factory changes.

```text
$ python -m pytest tests/test_plugin_host_research_forecast.py -v
FAILED test_flag_off_uses_legacy_path — unexpected keyword argument 'settings'
FAILED test_flag_on_requires_host — unexpected keyword argument 'host_enabled'
FAILED test_flag_on_activates_via_host_once — No module named 'sigforge.plugins.builtins'
FAILED test_forecast_flag_on_activates_heuristic_via_host — No module named 'sigforge.plugins.builtins'
PASSED test_facade_has_no_independent_plugin_store
4 failed, 1 passed
```

Failure mode correct: facade kwargs / builtins missing.

### GREEN

Migrated legacy bodies, rewrote facades, added builtins, wired factory; re-ran:

```text
$ python -m pytest tests/test_plugin_host_research_forecast.py tests/test_research_plugin_registry.py -v
============================= 11 passed in 0.38s ==============================

$ python -m pytest tests/test_plugin_host_research_forecast.py tests/test_research_plugin_registry.py tests/test_plugin_host_flag.py tests/test_plugin_sdk.py tests/test_plugin_host.py tests/test_plugin_permissions.py tests/test_plugin_resolver.py tests/test_plugin_compatibility.py tests/test_forecast_settings.py tests/test_live_credible.py -v
============================= 34 passed in 5.81s ==============================
```

---

## What changed

| File | Change |
|------|--------|
| `layer3_research/plugin_registry_legacy.py` | Current register/validate/create bodies (unchanged) |
| `layer3_research/plugin_registry.py` | Facade: flag → legacy or `host.activate_many`; re-exports IDs/errors/helpers |
| `layer2_forecast/registry_legacy.py` | Current `register_forecast_models` (+ helpers) |
| `layer2_forecast/registry.py` | Facade: same flag pattern; Host path returns `[]` hints |
| `plugins/builtins/research.py` | Manifests+factories for known research ids |
| `plugins/builtins/forecast.py` | Manifests+factories for models requested by `settings.models` |
| `application/factory.py` | `resolve_plugin_host_enabled`; Host+builtins when on; else legacy only |
| `tests/test_plugin_host_research_forecast.py` | C1/C3 authority / rollback / dual-activate tests |

Public names preserved: `register_research_plugins` / `register_forecast_models`.

---

## C1 / C3 checklist

### C1 — Registry 权威迁移

| Rule | Status | Evidence |
|------|--------|----------|
| Flag=1: Host sole registry authority | **PASS** | Facade only calls `host.activate_many`; no local plugin list/dict |
| Legacy modules MUST NOT keep independent plugin state (facade) | **PASS** | `test_facade_has_no_independent_plugin_store`; no `_plugins`/`_models`/`_PLUGIN_STATE` on facade modules |
| NO dual-write / dual-read / dual-activate | **PASS** | `test_flag_on_activates_via_host_once` — `engine.register` call count == n; Host state ACTIVE |
| Flag=0: full legacy path | **PASS** | `test_flag_off_uses_legacy_path` + existing `test_research_plugin_registry.py` green |

### C3 — Feature Flag 与迁移

| Rule | Status | Evidence |
|------|--------|----------|
| `SIGFORGE_PLUGIN_HOST=0` full rollback | **PASS** | Env override forces legacy even when settings.host_enabled=True |
| Flag=1: Host sole activation entry | **PASS** | Facade requires Host; raises `RuntimeError` matching `PluginHost` |
| NO third load path in factory when enabled | **PASS** | factory constructs Host, registers builtins, passes `host=` / `host_enabled=True`; no direct `engine.register(...)` outside Host path |
| Do not migrate Data/Tools | **PASS** | Untouched |
| Do not change M1/M2/M3 Policy/OMS/Event semantics | **PASS** | No M1/M2/M3 modules modified |

---

## Concerns

- Host path skips unknown / unregistered model ids silently (`activate_many` continues); legacy research path still validates/raises — behavior diverges until callers always register builtins first (factory does).
- Forecast Host path returns empty hints (no skip/degrade notes); legacy still returns hints.
- Forecast facade resolves `host_enabled=None` via `resolve_plugin_host_enabled(False)` (ForecastSettings has no `plugins`); factory always passes explicit `host_enabled`.
- Alias model ids (e.g. `kronos` vs `kronos-small`) register under the settings key on Host; engine storage still uses instance `model_id` (same as legacy).

---

## Out of scope (next WPs)

- Catalog (WP-M4.5)
- Data / Tools registry migration
- Default-on Host / deprecation warnings

---

## Follow-up fix — Host-path research ID validation (Important)

**Status:** DONE  
**Commit:** (see git) — `fix(plugins): validate research ids on Host activation path`  
**Date:** 2026-07-18

### Finding

Host activation path (`host_enabled=True`) called `host.activate_many` without `validate_research_plugin_ids`, so empty / unknown / hybrid-conflict IDs no longer raised like legacy.

### Fix

In `layer3_research/plugin_registry.py`, when `host_enabled` is True and Host is present, call `validate_research_plugin_ids(plugin_ids)` before `host.activate_many`.

### Tests

- Added `test_flag_on_host_path_rejects_unknown_and_hybrid_conflict` (UnknownResearchPluginError / ConflictingResearchPluginsError).
- Added optional `test_forecast_flag_on_requires_host` (RuntimeError when host missing).

```text
$ python -m pytest tests/test_plugin_host_research_forecast.py tests/test_research_plugin_registry.py -v
============================= 13 passed in 0.33s ==============================
```
