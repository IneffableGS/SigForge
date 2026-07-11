# L1 Crypto Data Deepen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deepen L1 crypto inputs in order A (liquidations) → B (ETF + stablecoin flow) → C (netflow quality), with keyed true sources and keyless degraded signals — no new DataKind mega-refactor, no Factor Lab gate.

**Architecture:** Enhance existing `DerivativesStack` / DefiLlama / onchain merge; register ETF source into production DERIVATIVES path; mark `status`/`degraded` in payloads and sources meta.

**Tech Stack:** Python 3.11+, httpx, existing DataHub Producer, pytest.

**Spec:** `docs/superpowers/specs/2026-07-12-l1-crypto-data-deepen-design.md`

---

## File map

| File | Action |
|------|--------|
| `src/sigforge/layer1_data/sources/binance_derivatives.py` | Modify — stronger degraded liquidation signal when possible |
| `src/sigforge/layer1_data/sources/derivatives_stack.py` | Modify — merge ETF; ensure degraded flags |
| `src/sigforge/layer1_data/sources/etf_flow.py` | Create — httpx ETF flow source |
| `src/sigforge/layer1_data/sources/defillama.py` | Modify — short-window stablecoin proxy field |
| `src/sigforge/layer1_data/sources/onchain/derived.py` (+ merge) | Modify — better netflow proxy + degraded |
| `src/sigforge/layer1_data/sources/registry.py` | Modify — wire ETF; doctor status |
| `src/sigforge/core/config/settings.py` | Modify — `EtfFlowSettings` under data_providers |
| `config/sigforge.yaml` | Modify — etf_flow block |
| `src/sigforge/layer1_data/sources/static_alt_data.py` | Modify — document test-only; not in prod registry |
| `tests/test_coinglass_sources.py` / new phase tests | Modify/Create |
| `tests/test_etf_flow_source.py` | Create |
| `tests/test_defillama_source.py` | Modify |
| `tests/test_free_onchain_stack.py` / `test_cryptoquant_onchain.py` | Modify |
| `docs/ops` or README short note | Modify |
| design spec status | Modify → 已实现 |

---

### Task 1: Phase A — liquidation degraded path

**Files:** `binance_derivatives.py`, `derivatives_stack.py`, `tests/test_coinglass_sources.py` (+ optional `test_binance_derivatives.py`)

- [x] **Step 1: Failing tests**
- [x] **Step 2: Implement**
- [x] **Step 3: PASS + Commit** `feat(l1): harden liquidation degraded path without Coinglass`

---

### Task 2: Phase B — ETF true source + stablecoin short window

**Files:** `etf_flow.py`, `settings.py`, `sigforge.yaml`, `registry.py`, `derivatives_stack.py` or registry merge, `defillama.py`, tests

- [x] **Step 1: Failing tests**
- [x] **Step 2: Implement ETF source**
- [x] **Step 3: DefiLlama short window**
- [x] **Step 4: Commit** `feat(l1): add ETF flow source and stablecoin short-window proxy`

---

### Task 3: Phase C — netflow quality

**Files:** `onchain/derived.py`, `merge.py`, maybe `etherscan.py`, tests

- [x] **Step 1: Tests**
- [x] **Step 2: Implement**
- [x] **Step 3: Commit** `feat(l1): improve onchain netflow degraded quality marking`

---

### Task 4: Config, doctor, docs, regression

- [x] yaml `data_providers.etf_flow`
- [x] `provider_status` / doctor shows etf_flow + coinglass + cryptoquant
- [x] Spec status 已实现; short README/ops note on keys + degraded
- [x] Regression
- [x] Commit `docs: mark L1 crypto data deepen design implemented`

---

## Spec coverage

| Spec | Task |
|------|------|
| Phase A liquidations / bias | 1 |
| Phase B ETF + stablecoin | 2 |
| Phase C netflow quality | 3 |
| No Static in prod ETF | 2, 4 |
| Degraded marking | 1–3 |
| No Factor Lab gate | all |

## Notes

- Gap field / ETF provider may need web search at implement time for a stable JSON endpoint; isolate behind `provider` switch.
- Never register Static ETF on mainnet diverse path.
- Prefer small commits per phase for revertibility.
