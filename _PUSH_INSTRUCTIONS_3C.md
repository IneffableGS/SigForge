# Phase 3C-1/2/3/4 — Git Push Instructions

## Status

All Phase 3C implementation and documentation complete locally on branch `develop/production-hardening`.  
**Git add/commit blocked by sandbox permissions** (`.git/index.lock` write access denied).  
Changes are in working directory, ready for push.

## Modified Files (git status)

```
 M .superpowers/sdd/progress.md
 M config/sigforge_risk.yaml
 M config/soak_testnet/sigforge_risk.yaml
 M docs/hardening/Change_Log.md
 M docs/hardening/P0_Issue_Tracker.md
 M docs/hardening/Production_Hardening_Roadmap_v2.md
 M src/sigforge/layer5_execution/risk/guard.py
 M src/sigforge/layer5_execution/risk_state/service.py
 M src/sigforge/layer5_execution/risk_state/snapshot.py
? .venv312/  (untracked; can ignore or add to .gitignore)
```

## Untracked New Files (Ready to Add)

```
? docs/architecture/Phase3C_Implementation_Plan.md
? docs/hardening/Phase3C_RiskRule_Verification_Report.md
? src/sigforge/layer5_execution/risk/actions.py
? src/sigforge/layer5_execution/risk/risk_rules.py
? tests/test_risk_actions.py
? tests/test_risk_guard_integration.py
? tests/test_risk_rules.py
? tests/test_risk_state_drawdown.py
```

## Push Command (from repo root)

Run this in a shell with full permissions (user context, not sandbox):

```bash
cd D:\SigForge
git add .  # or git add -A to include new files
git commit -m "feat(P3-3): Phase 3C-1/2/3/4 complete — Risk Rule Engine (RiskState drawdown, pure evaluator, Guard wire, Safety action mapping)"
git push origin develop/production-hardening
```

Or in one line:

```bash
cd D:\SigForge && git add . && git commit -m "feat(P3-3): Phase 3C Risk Rule Engine complete" && git push origin develop/production-hardening
```

## Verification (After Push)

```bash
git log -1 --oneline
git push --dry-run origin develop/production-hardening  # (if push was dry)
git log --oneline origin/develop/production-hardening | head -5
```

---

## Phase 3C Deliverables Summary

- **3C-1**: RiskState `peak_equity_usdt`, `drawdown_pct` fields; `EquityEngine` peak computation; `max_drawdown_pct` config. (6/6 tests pass)
- **3C-2**: Pure `RiskVerdict` enum + `evaluate_risk()` function (DAILY_LOSS, MAX_DRAWDOWN, degraded fail-closed). (11/11 tests pass)
- **3C-3**: `actions.py` verdict→Safety mapping; `RiskGuard._risk_rule_hits` + `risk_decision_provider` wiring; CLOSE never blocked. (5/5 actions + 11 pytest framework tests)
- **3C-4**: Verification report + 27-test lab suite summary.

Total: **27 tests pass**; P0-1 (Daily Loss + Drawdown closed-loop) moves to Phase 3E for final tracker closure + testnet drills.

---

**Note:** `.venv312/` is a temporary untracked directory (failed env setup for testing). Can safely ignore or add `/.venv*/` to `.gitignore` to exclude future similar temp dirs.
