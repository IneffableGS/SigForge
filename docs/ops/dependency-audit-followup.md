# Dependency Security Follow-up (E0/P1 P1-2)

**Created:** 2026-08-05
**Source:** CI run `31002460319` (PR #5, branch `codex/e0-p1-hardening`)
**Decision:** No automatic dependency upgrades in E0/P1. Vulnerabilities below
are tracked here and handled in a dedicated follow-up.

## Findings (pip-audit)

| Package | Installed | Advisory | Fix Versions | Status |
|---|---|---|---|---|
| chromadb | 1.5.9 | PYSEC-2026-311 | (none listed) | OPEN - review upstream advisory |
| setuptools | 79.0.1 | PYSEC-2026-3447 | 83.0.0 | OPEN - plan upgrade to >=83.0.0 |

Notes:
- `sigforge 0.6.0` is skipped by pip-audit (not published on PyPI) - expected.
- chromadb is a dev/memory extra dependency; setuptools is a build/transitive tool.

## Next Actions

- [ ] Review PYSEC-2026-311 (chromadb) upstream advisory and impacted usage.
- [ ] Plan setuptools upgrade to >=83.0.0 in a separate dependency change.
- [ ] Re-run `pip-audit` after any dependency change and confirm zero known vulns.
- [ ] Decide whether CI dependency-audit job should allow documented exemptions
      (none currently granted).
