# PRODUCTION GOVERNANCE HARDENING REPORT

ARCH-RESET post-Phase-9 / pre-Research re-entry. All three Phase 9 GAPs closed
with runtime enforcement and adversarial tests. No candidate created, no
research run, no Mainnet, no push.

## 1. Root causes

| GAP | Root cause |
|---|---|
| A — Certification freshness | CertificationDecision is append-only with an issue timestamp only; DEC-CERTAUTH left lifetime OPEN; no runtime evaluator ever compared any clock, so a historical CERTIFIED artifact would bind forever |
| B — candidate<->decision identity | The canonical verifier checked refs + fingerprints + CERTIFIED flag but never compared the candidate's identity fields against the decision; correct fingerprints alone allowed wrong-candidate/wrong-strategy bindings (proven by the old fixtures themselves: strategy_id="s1" against candidate_id="cand-1") |
| C — Production Strategy Registry | CertifiedStrategyVersion was an in-memory binding with no durable store and no caller in the trade path, so "which certified strategy version is production-authorized" had no machine-verifiable answer |

## 2. Files changed (this hardening, commits 368e0b2 / f11744a / df7d413)

- NEW `src/sigforge/application/production_strategy_registry.py`
- `src/sigforge/application/certification_provenance.py`
- `src/sigforge/application/strategy_engine/strategy_intent_resolver.py`
- `src/sigforge/application/strategy_engine/intent_adapter.py`
- `src/sigforge/application/strategy_engine/contract.py`
- `src/sigforge/application/certified_candidate.py`
- `src/sigforge/application/trade_service.py`
- `src/sigforge/contracts/first_order_candidate.py`
- NEW `config/production/strategy_registry.json` (EMPTY = no authorization)
- NEW `tests/test_production_strategy_registry.py` + updates to certauth
  helpers and the certification/resolver/e2e/wiring/hourly test suites

## 3. Contract changes

- `FirstOrderCandidate.candidate_id: str = ""` (additive, default empty).
- `StrategyDecision.strategy_id: str | None = None` (additive).
- `TradeIntent.strategy_source` now carries `candidate_id` (certification
  candidate id), `strategy_id` (hypothesis/strategy identity),
  `certification_id`, `certification_decision_fingerprint`, plus the existing
  evidence/model/feature/edge fields.
- `ProductionStrategyRecord`: fingerprint-stamped durable record
  (strategy_id, strategy_version, candidate_id, certification ref+fingerprint,
  evidence fingerprint, status, effective_from, expires_at, superseded_by,
  created/updated timestamps). Additive only; no existing artifact touched.

## 4. Registry design

- Durable JSON store, default `config/production/strategy_registry.json`
  (mirrors DecisionStore.default() cwd convention); missing or corrupt store
  = no authorization (fail closed).
- Stored statuses: ACTIVE / SUPERSEDED / REVOKED. EXPIRED is DERIVED from the
  validity window and is never a stored state (no invented status semantics).
- `record_fingerprint` = sha256 over the canonical payload; tamper fails closed.
- Upsert is identity-keyed (strategy_id, strategy_version, certification ref)
  and re-verifies integrity before persisting.
- The registry is NOT an execution engine, never produces intents, and has no
  imports from layer5/OMS/exchange.

## 5. Runtime enforcement (production binding path)

```text
Candidate binding
  -> verify_certification_provenance (artifact exists, tamper-checked,
     decision CERTIFIED, fingerprints + evidence + candidate_id + strategy_id bound)
  -> ProductionStrategyRegistry.find_active (exact identity: strategy_id /
     candidate_id / strategy_version / certification refs+fingerprints /
     evidence fingerprint)
  -> canonical freshness rule (ACTIVE within [effective_from, expires_at], UTC)
  -> StrategyDecision -> Strategy TradeIntent -> existing Execution Spine
```

`trade_service` passes `app.production_strategy_registry`; when absent the
production default store is used (currently EMPTY -> every binding fails
closed). The freshness/status rule exists in exactly ONE module; no caller
implements its own expiry check.

## 6. Fail-closed matrix (all enforced + tested)

CERTIFIED+ACTIVE+fresh -> bind; expired -> reject; superseded -> reject;
revoked -> reject; NOT_CERTIFIED -> reject; missing artifact -> reject;
fingerprint mismatch -> reject; candidate_id missing/mismatch -> reject;
strategy_id mismatch -> reject; strategy_version mismatch -> reject;
registry missing/corrupt -> reject; registry record not ACTIVE -> reject;
proposal/intent mismatch -> reject. No fallback to in-memory authority,
last_proposal, or generic L4.

## 7. Tests

16 registry tests (freshness/status/tamper/persistence/exact-identity);
4 new provenance adversarial tests (missing/wrong candidate id, wrong strategy
id, correct pair); 4 new resolver registry tests (missing/expired/superseded/
wrong-version); updated e2e + runtime chains + wiring for the registry gate.

## 8. Adversarial results

(a) no certified candidate -> no intent (gate + certified flag) PASS
(b) uncertified -> no intent PASS
(c) stale/expired certification -> no intent PASS
(d) mismatched certification -> no intent PASS
(e) wrong candidate -> no intent PASS
(f) wrong strategy -> no intent PASS
(g) wrong strategy version -> no intent PASS
(h) tampered certification/record -> no intent PASS
(i) stale registry -> no intent PASS
(j) inactive registry -> no intent PASS
(k) last_proposal contamination -> PROPOSAL_INTENT_MISMATCH fail-closed PASS
(l) L4 advisory contamination -> no publish from trade mainline PASS
(m) L7 execution -> none (source scan unchanged) PASS
(n) Research execution -> none PASS
(o) second execution seam -> none (security_boundary PASS) PASS
(p) Policy/Risk/HITL bypass -> none (Frozen Zone untouched; OPEN always HITL) PASS

BYPASS = NONE.

## 9. Frozen Zone status

0 diff under layer5_execution / binance_env / secrets / live_preflight /
small_live / soak_demo. `frozen_zone_integrity` unchanged at 144 pre-existing
findings.

## 10. Governance status

`python -m sigforge.governance check` after the final commit: verdict=PENDING,
exit 0, no new findings; pre-existing pending items unchanged (P5 continuity
chain gap, post-p5 readiness audit — both fail-closed, pre-dating this work).
Change Ledger rows: CHG-2026-09-026..028.

## 11. Commits

```text
0ff6517 feat(strategy): ARCH-RESET Option A strategy execution contract + production wiring (checkpoint of Phases 2-4/8-9)
368e0b2 feat(governance): enforce certification freshness via canonical registry status rule
f11744a feat(governance): bind certification to candidate identity
df7d413 feat(strategy): add durable production strategy registry wired into the binding path
(this commit) docs: hardening report
PUSH = NO
```

## 12. Remaining Human Gates

1. Certification LIFETIME VALUE (how long a registry record may stay ACTIVE) —
   deliberately NOT invented; set at the first human-authorized registration.
2. Any future real registration act requires the Candidate/Certification
   Human Gates per the Development Constitution (TYPE E/H).
3. Pre-existing P5 continuity day-0 chain approval (unchanged).

## Final state

```text
ARCHITECTURE            = PROVEN
PRODUCTION GOVERNANCE   = HARDENED / PROVEN
CERTIFIED_CANDIDATE     = NONE
QUALIFICATION           = NOT QUALIFIED (no new research run)
REAL_TRADING_ELIGIBLE   = FALSE
STRATEGY-DRIVEN LIVE    = NOT PROVEN
```
