# C07-R Production Canonical Provenance Assembly Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Assemble a cold-start, read-only, fail-closed C07 resolver over persisted EvidenceIdentity, foundation artifacts, StrategyDefinition, Authority, and StrategyDecision stores.

**Architecture:** Add one canonical EvidenceIdentity JSONL reader with exact-one lookup and integrity verification. Compose existing stores into `FoundationProvenanceResolver` and `TradeIntentProvenanceResolver`; live/testnet factories receive this gate by default while explicit test injection remains supported.

**Tech Stack:** Python 3.11, Pydantic contracts, JSON/JSONL stores, pytest.

**Spec:** `docs/governance/2026-09-22-core-convergence-c07-semantic-human-gate.md` plus the task-issued C07-R production provenance assembly authorization.

## Global Constraints

- Resolver reads canonical artifacts only and never materializes EvidenceIdentity, Candidate, Certification, Authority, StrategyDefinition, StrategyDecision, or TradeIntent.
- Missing, malformed, duplicate, tampered, ambiguous, inactive, or mismatched artifacts fail closed.
- Empty Production Strategy Authority is valid and must not create a synthetic authority.
- No changes to Frozen Zone, ExecutionPipeline, OMS, Binance, `REAL_TRADING_ELIGIBLE`, C08, or legacy-to-canonical mappings.
- No commit or push.

### Task 1: Canonical EvidenceIdentity loader

**Files:**
- Create: `src/sigforge/application/evidence_identity_store.py`
- Modify: `src/sigforge/application/foundation_provenance.py`
- Test: `tests/test_c07r_production_provenance_assembly.py`

- [x] Add read-only JSONL exact-one loading with schema/version, stored identity id, and recomputed fingerprint checks.
- [x] Add missing, duplicate, malformed, and tampered tests and run the focused file.

### Task 2: Production provenance composition root

**Files:**
- Create: `src/sigforge/application/production_provenance_assembly.py`
- Modify: `src/sigforge/application/factory.py`
- Test: `tests/test_c07r_production_provenance_assembly.py`

- [x] Compose existing canonical stores under `data/canonical` and production registries under `config/production`.
- [x] Return a C07 gate without creating directories or writing artifacts.
- [x] Wire live/testnet defaults while preserving explicit gate injection.

### Task 3: Regression and governance verification

**Files:**
- Modify: `tests/test_bootstrap_measurement_governance.py`
- Modify: `tests/test_core_convergence_remediation.py`

- [x] Update the stale IntentSource governance expectation to include approved `STRATEGY_DECISION`.
- [x] Exercise FoundationProvenanceResolver through the persisted EvidenceIdentity loader.
- [ ] Run focused, cross-phase, governance, compile, diff, and Frozen Zone checks before closure.
