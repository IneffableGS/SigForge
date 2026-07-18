# SigForge Plugin Catalog (placeholder)

> **Status:** M4 v0 placeholder — inventory view only.  
> **Source of truth at runtime:** `PluginHost.list()` / `sigforge.plugins.catalog.catalog_rows`.  
> **Not implemented:** Marketplace UI, usage / ops metrics, install / publish, Data·Tools authority cutover.

## Columns

| Column | Meaning |
|--------|---------|
| `plugin_id` | Stable plugin identifier |
| `binds_engine` | Target engine binding (`research`, `forecast`, …) |
| `tier` | Sandbox tier (`0` trusted in-process … higher = stricter) |
| `risk notes` | Human risk / boundary notes (docs only; not enforced here) |

Runtime `list()` also exposes `version`, granted `permissions`, and `state` (`REGISTERED` / `ACTIVE` / `DISABLED`).

## Inventory (docs snapshot)

Fill / refresh as builtins and third-party plugins land. Prefer regenerating from Host in ops tooling later.

| plugin_id | binds_engine | tier | risk notes |
|-----------|--------------|------|------------|
| *(empty until Host register)* | — | — | Builtins register at factory when `host_enabled`; no static Marketplace index |

## Explicit non-goals (this file)

- **Usage metrics** — SDK metrics stub exists; catalog does **not** aggregate or display usage.
- **Marketplace** — discovery / install / ratings → post-M4.
- **Authority cutover** — Data / Tools registry ownership remains outside this placeholder.
