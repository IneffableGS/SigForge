# Dependency Security Follow-up (E0/P1 P1-2)

**Created:** 2026-08-05
**Source:** CI run `31002460319` (PR #5, branch `codex/e0-p1-hardening`)
**Decision:** No automatic dependency upgrades in E0/P1. Vulnerabilities below
are tracked here and handled in a dedicated follow-up.

## Findings (pip-audit)

| Package | Installed | Advisory | Fix Versions | Status |
|---|---|---|---|---|
| chromadb | 1.5.9 | PYSEC-2026-311 | (none upstream) | EXEMPTED (see below) |
| chromadb | 1.5.9 | CVE-2026-45830 | (none upstream) | EXEMPTED (see below) |
| chromadb | 1.5.9 | CVE-2026-45831 | (none upstream) | EXEMPTED (see below) |
| chromadb | 1.5.9 | CVE-2026-45833 | (none upstream) | EXEMPTED (see below) |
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

## ChromaDB 2026-08 Additional Advisories Impact Analysis

CI (`dependency-audit`) reported three further chromadb 1.5.9 advisories. All are
server-side only, with no upstream fix (last affected = 1.5.9, the installed
latest version):

| Advisory | Description | Server-only? |
|---|---|---|
| CVE-2026-45830 (GHSA-2wm9-hf6c-p5cr) | tenant authorization bypass: authenticated user can read/write any tenant's collection | yes (server API) |
| CVE-2026-45831 (GHSA-xph7-9rjv-w5fr) | SimpleRBACAuthorizationProvider ignores tenant/database/collection scope -> cross-tenant actions | yes (server API) |
| CVE-2026-45833 (GHSA-36p7-vc44-83pf) | code injection via malicious model repo + `trust_remote_code=true` in collections API | yes (server API) |

SigForge impact: NONE exposed. SigForge uses chromadb only as an embedded client
(`layer6_memory/chroma_store.py`: `PersistentClient` / `EphemeralClient`, in-process,
local files). No Chroma HTTP server startup, no `HttpClient`, no multi-tenant setup
anywhere in `src/`. All three require an authenticated attacker against a running
Chroma server, which SigForge never starts.

## Explicit Exemption Record (chromadb 1.5.9, consolidated)

| Field | Value |
|---|---|
| Advisories | PYSEC-2026-311 (CVE-2026-45829), CVE-2026-45830, CVE-2026-45831, CVE-2026-45833 (chromadb 1.5.9) |
| Scope | ONLY these chromadb 1.5.9 advisories; any other vulnerability still fails CI |
| Reason | No fix version upstream (PyPI latest = 1.5.9); vulnerable HTTP server path is not used by SigForge (embedded client only, no server startup, no multi-tenant) |
| Owner | IneffableGS (repo maintainer) |
| Review / expiry | 2027-01-31 (renewed 2026-12-03 via DG-5 / CHG-2026-12-006; aligned with `FREEZE-2026-11-05` `layer6_memory` removal), or immediately when upstream releases a fixed chromadb version |
| CI control | `pip-audit --ignore-vuln PYSEC-2026-311 --ignore-vuln CVE-2026-45830 --ignore-vuln CVE-2026-45831 --ignore-vuln CVE-2026-45833` in the dependency-audit job |

## 2026-12-03 Re-verification & Renewal (B-3 / DG-5 / CHG-2026-12-006)

- **PyPI check (2026-12-03):** Installed and latest stable release on PyPI remains `chromadb 1.5.9`; upstream still has no fixed release for `PYSEC-2026-311` / `CVE-2026-45829`, `CVE-2026-45830`, `CVE-2026-45831`, or `CVE-2026-45833`.
- **Exposure check (2026-12-03):** Usage remains strictly confined to the frozen `layer6_memory/chroma_store.py` embedded client (`PersistentClient` / `EphemeralClient`), imported by only 6 non-frozen files (`factory.py`, `factory_memory.py`, `admin_ops_commands.py`, `controlled_pipeline.py`, `reflection.py`, `layer7_evolution/service.py`) with `InMemoryMemoryStore` fallback; no `HttpClient` or Chroma FastAPI server exists in `src/`.
- **Owner decision (DG-5):** Renew exemption review/expiry to `2027-01-31`, aligned with the scheduled `FREEZE-2026-11-05` removal of frozen `layer6_memory` (or lift earlier if upstream releases a patched version).

## Next Actions

- [x] Review PYSEC-2026-311 upstream advisory and SigForge impacted usage (done above).
- [x] Upgrade setuptools to >=83.0.0 via the `security` extra constraint.
- [x] Re-check upstream chromadb 1.5.9 status (2026-12-03) and renew exemption through `2027-01-31` under DG-5 (`CHG-2026-12-006`).
- [ ] Re-check upstream chromadb releases or remove `chromadb` optional dependency together with frozen `layer6_memory` on/before `2027-01-31` (`E-1`), and re-run `pip-audit`.
