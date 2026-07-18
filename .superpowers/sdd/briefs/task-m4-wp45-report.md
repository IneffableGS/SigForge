# Task M4-WP45 Report — Catalog placeholder + Gap/board docs

**Status:** DONE  
**Branch:** `feat/m4-plugin-host`  
**Base:** `608ccca` (`fix(plugins): validate research ids on Host activation path`)  
**Commit:** `069f1ed` — `docs(plugins): add catalog placeholder for M4`  
**Date:** 2026-07-18  
**Model:** Cursor Grok 4.5

---

## Goal

落地 M4 WP-M4.5：Catalog 占位（文档 + `catalog_rows`）、诚实更新 Gap P1-08 / P2-09/10(v0)、准备 migration-board M4 Exit 清单。**不**将 Phase M4 标为 DONE（留给 WP-EXIT）。

---

## What changed

| Path | Change |
|------|--------|
| `docs/plugins/CATALOG.md` | 列定义：plugin_id / binds_engine / tier / risk notes；注明 usage metrics **未实现**；Marketplace / Data·Tools cutover 非目标 |
| `src/sigforge/plugins/catalog.py` | `catalog_rows(host) -> host.list()` |
| `tests/test_plugin_catalog.py` | 断言 `catalog_rows(host) == host.list()` |
| `docs/architecture/SigForge_Gap_Analysis.md` | P1-08 / P2-09 / P2-10 → **Landed (M4 v0)**（Exit→Closed 仍 pending） |
| `docs/architecture/migration-board.md` | M4 仍 **IN PROGRESS**；拆出 P2-09/10；新增 **M4 Exit checklist**（#9 Partial；Phase DONE 留给 EXIT） |

---

## Tests

```text
$ python -m pytest tests/test_plugin_catalog.py tests/test_plugin_host.py -v
============================== 4 passed in 0.18s ==============================
```

---

## Gap honesty

| ID | Status after WP4.5 |
|----|--------------------|
| P1-08 | **Landed (M4 v0)** — Host path for Research·Forecast; flag default off; Exit → Closed pending |
| P2-09 | **Landed (M4 v0)** — Compatibility + Tier + Catalog placeholder; **no** usage metrics / Marketplace |
| P2-10 | **Landed (M4 v0)** — Resolver cycle detect on activate paths |

---

## Forbidden check

- No Marketplace UI  
- No Data/Tools authority cutover  
- No M5 features  
- migration-board Phase M4 **not** marked DONE  

---

## Concerns

- Catalog 文档 inventory 表为空快照；运营侧需后续从 Host 生成。  
- Gap「Landed (M4 v0)」≠ Closed；WP-EXIT 需再核对验收套件并标 Phase DONE。  

---

## Follow-up note (doc accuracy)

P2-10 Gap 表述已修正：cycle detect 仅在 `activate_many`（非 `activate`）。见后续 commit `docs(gap): P2-10 cycle detect only on activate_many`。
