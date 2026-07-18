# Task WP-EXIT Report — M4 Plugin Host exit

**Status:** DONE  
**Branch:** `feat/m4-plugin-host`  
**Base HEAD before task:** `9fd3c90` (docs(gap): P2-10 cycle detect only on activate_many)  
**Commit:** (see git after `docs: mark M4 Plugin Host exit`)  
**Date:** 2026-07-18

---

## Goal

Mark M4 DONE on migration board; close Gap P1-08 / P2-09 / P2-10 (v0); run full plugin acceptance suite; **no new Host/M5 feature code**.

---

## Verification

```text
pytest tests/test_plugin_host_flag.py tests/test_plugin_sdk.py tests/test_plugin_host.py tests/test_plugin_permissions.py tests/test_plugin_resolver.py tests/test_plugin_compatibility.py tests/test_plugin_host_research_forecast.py tests/test_plugin_catalog.py tests/test_research_plugin_registry.py -v
```

**Result:** `30 passed in 0.76s` (exit code 0)

| File | Count |
|------|-------|
| `test_plugin_host_flag.py` | 3 |
| `test_plugin_sdk.py` | 4 |
| `test_plugin_host.py` | 3 |
| `test_plugin_permissions.py` | 3 |
| `test_plugin_resolver.py` | 2 |
| `test_plugin_compatibility.py` | 1 |
| `test_plugin_host_research_forecast.py` | 7 |
| `test_plugin_catalog.py` | 1 |
| `test_research_plugin_registry.py` | 6 |
| **Total** | **30** |

---

## Acceptance checklist evidence

| # | Criterion | Evidence |
|---|-----------|----------|
| 1 | Host `list()` fields | `src/sigforge/plugins/host.py` `list()` → `plugin_id` / `version` / `binds_engine` / `permissions` (granted) / `tier` / `state`; `test_register_activate_list` |
| 2 | Research + Forecast via Host when flag=1 | `test_flag_on_activates_via_host_once`, `test_forecast_flag_on_activates_heuristic_via_host` |
| 3 | Cycle / bad Manifest / forever-denied reject | `test_activate_many_cycle_raises…`, `test_plugin_sdk` forever-denied + tier rejects, `test_forever_denied_cannot_register` |
| 4 | activation + invoke auth; execution adapter `caller_role` | `test_grant_strips_unknown_and_denied`, `test_execution_adapter_rejects_non_execution_caller`, `test_execution_adapter_allows_execution_engine` |
| 5 | No Plugin→Broker / hard override / approval grant / OMS truth write | forever-denied permissions + Host register gates; WP0 static discipline |
| 6 | flag=1: no independent facade state / dual-write / third path | `test_facade_has_no_independent_plugin_store`, `test_flag_on_host_path_rejects_unknown_and_hybrid_conflict` |
| 7 | flag=0 rollback | `test_flag_off_uses_legacy_path` + `test_default_false_when_env_unset` |
| 8 | No M5; M1/M2/M3 designs untouched as SoT | Exit is docs-only; no edits to M1/M2/M3 design boundaries |
| 9 | Gap + board DONE | `migration-board.md` M4=**DONE**; P1-08 / P2-09 / P2-10 → **Closed (M4 v0)**; Gap Analysis synced |
| 10 | paper smoke + Host suite green | **30 passed** (includes `test_research_plugin_registry.py`) |

---

## Docs updated

| File | Change |
|------|--------|
| `docs/architecture/migration-board.md` | M4 → **DONE**; M5 → **READY**; Gaps Closed; Exit checklist Done + 30-pass note |
| `docs/architecture/SigForge_Gap_Analysis.md` | P1-08 / P2-09 / P2-10 → **Closed (M4 v0)** |
| `docs/architecture/M4_Plugin_Host_Design.md` | Status → implementation landed; §11 checkboxes; §13.1 DONE |
| `docs/implementation/M4_Plugin_Host_Implementation_Plan.md` | WP-EXIT checkboxes marked done |
| `.superpowers/sdd/progress.md` | WP-EXIT complete |

---

## Explicitly NOT claimed

- Marketplace UI
- Usage / ops metrics
- Data / Tools / Workflow registry authority cutover
- M5 Agent Runtime / ReplayEngine / Evolution
- OS-level sandbox / remote hot-load

---

## Concerns / residual debt

1. **Flag default off** — `SIGFORGE_PLUGIN_HOST` remains opt-in; live default still legacy registries.
2. **P2-09 honesty** — Catalog is placeholder (`catalog_rows` + `docs/plugins/CATALOG.md`); usage metrics not implemented.
3. **P2-10 honesty** — Cycle detect on `activate_many` (not every single-activate path).
4. **Other registries** — Data/Tools/Workflow still outside Host authority until later work.

---

## Forbidden (confirmed)

- No new Plugin Host feature code in this Exit commit (docs + board/Gap only)
- No M5 Agent Runtime / Replay
- No edits claiming Marketplace or usage metrics landed
