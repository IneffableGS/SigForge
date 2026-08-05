# Dependency Security Follow-up (E0/P1 P1-2)

**Created:** 2026-08-05
**Source:** CI run `31002460319` (PR #5, branch `codex/e0-p1-hardening`)
**Decision:** No automatic dependency upgrades in E0/P1. Vulnerabilities below
are tracked here and handled in a dedicated follow-up.

## Findings (pip-audit)

| Package | Installed | Advisory | Fix Versions | Status |
|---|---|---|---|---|
| chromadb | 1.5.9 | PYSEC-2026-311 | (none upstream) | EXEMPTED (see below) |
| setuptools | 79.0.1 | PYSEC-2026-3447 | 83.0.0 | RESOLVED (constraint setuptools>=83.0.0) |

Notes:
- `sigforge 0.6.0` is skipped by pip-audit (not published on PyPI) - expected.
- chromadb is a dev/memory extra dependency; setuptools is a build/transitive tool.
- Verified via CI run `31004312490`: after the setuptools constraint, only
  PYSEC-2026-311 remains.

## ChromaDB PYSEC-2026-311 Impact Analysis (CVE-2026-45829)

- **Affected component:** ChromaDB FastAPI HTTP server (`chromadb/server/fastapi/__init__.py`,
  `create_collection` loads attacker-controlled embedding-function configuration before
  the auth check -> pre-authentication RCE). Only reachable when a Chroma server is
  deployed and network-exposed.
- **SigForge runtime path:** NOT exposed. SigForge uses chromadb only as an embedded
  client (`layer6_memory/chroma_store.py`: `PersistentClient` / `EphemeralClient`,
  in-process, local files). No `HttpClient` and no Chroma server startup anywhere in
  `src/`. chromadb is only in the `dev` / `memory` extras (not base dependencies) and
  the factory falls back to `InMemoryMemoryStore` when chromadb is unavailable.
- **Safe upgradeable version:** NONE. PyPI latest is 1.5.9 (installed version); the
  upstream advisory remains open and the maintainers have not confirmed a fix.

## Explicit Exemption Record (ONLY PYSEC-2026-311)

| Field | Value |
|---|---|
| Advisory | PYSEC-2026-311 (CVE-2026-45829), chromadb 1.5.9 |
| Scope | ONLY this advisory; any other vulnerability still fails CI |
| Reason | No fix version upstream; vulnerable HTTP server path is not used by SigForge (embedded client only) |
| Owner | IneffableGS (repo maintainer) |
| Review / expiry | 2026-09-05 (30 days), or immediately when upstream releases a fixed chromadb version |
| CI control | `pip-audit --ignore-vuln PYSEC-2026-311` in the dependency-audit job |

## Next Actions

- [x] Review PYSEC-2026-311 upstream advisory and SigForge impacted usage (done above).
- [x] Upgrade setuptools to >=83.0.0 via the `security` extra constraint.
- [ ] Re-check upstream chromadb releases; lift the exemption when a fixed version exists.
- [ ] Re-run `pip-audit` after any dependency change and confirm no NEW advisories.
