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

- [ ] **Step 1: Failing tests**

```python
def test_stack_without_coinglass_key_has_heatmap_bias():
    # DerivativesStackSource(coinglass_api_key="") 
    # mock Binance ratios → liquidation_heatmap_bias in {"long","short","neutral"} or non-None
    # liquidation_* may be None

def test_stack_with_coinglass_mock_fills_liquidation_usd(monkeypatch):
    # mock Coinglass fetch → liquidation_24h_usd set; source contains coinglass
```

- [ ] **Step 2: Implement**

- Ensure no-key path always runs `derive_liquidation_heatmap_bias` when LS available (already partially there — harden status to `degraded` when liq USD null but bias present).
- Optionally estimate crude `liquidation_24h_usd` **only if** a defensible public heuristic exists; else keep null but document bias-as-signal (YAGNI: prefer bias + `status=degraded` over fake USD).
- Set payload `status=degraded` when operating without Coinglass liquidations.

- [ ] **Step 3: PASS + Commit** `feat(l1): harden liquidation degraded path without Coinglass`

---

### Task 2: Phase B — ETF true source + stablecoin short window

**Files:** `etf_flow.py`, `settings.py`, `sigforge.yaml`, `registry.py`, `derivatives_stack.py` or registry merge, `defillama.py`, tests

- [ ] **Step 1: Failing tests**

```python
# tests/test_etf_flow_source.py
@pytest.mark.asyncio
async def test_etf_flow_httpx_parses_flow(monkeypatch):
    # mock httpx → etf_flow_24h_usd float, source != static_alt_data

def test_production_registry_not_static_etf():
    # assert StaticDerivativesSource not registered in attach_mainnet / diverse path
    # OR etf field comes from etf_flow source when enabled
```

```python
# defillama
async def test_stablecoin_change_24h_proxy(monkeypatch):
    # when 24h history unavailable, derive from 7d/7 + status degraded OR real 24h if API allows
```

- [ ] **Step 2: Implement ETF source**

```python
class EtfFlowSource:
    source_id = "etf_flow"
    data_kind = DataKind.DERIVATIVES  # or merge into stack
    async def fetch(self, query) -> dict:
        # return etf_flow_24h_usd, source, status
```

- Prefer **httpx JSON** public API. If only HTML available, isolate parser; on failure return degraded proxy (e.g. None + status degraded — **not** Static 150M constant).
- Settings:

```python
class EtfFlowSettings(BaseModel):
    enabled: bool = True
    provider: Literal["auto", "http", "disabled"] = "auto"
```

- Wire into `DerivativesStackSource.merge` or registry so **production** snapshot can carry `etf_flow_24h_usd`.
- Keep `StaticDerivativesSource` for `static_data=True` tests only.

- [ ] **Step 3: DefiLlama short window**

Add `stablecoin_change_24h_pct` (or `stablecoin_flow_proxy`) — from API if present else `change_7d/7` with `degraded=True` in payload.

- [ ] **Step 4: Commit** `feat(l1): add ETF flow source and stablecoin short-window proxy`

---

### Task 3: Phase C — netflow quality

**Files:** `onchain/derived.py`, `merge.py`, maybe `etherscan.py`, tests

- [ ] **Step 1: Tests**

```python
def test_merge_without_cryptoquant_sets_degraded_proxy():
    # derived/mempool provide non-null exchange_netflow_proxy OR explicit degraded marker
    # status degraded when not cryptoquant

def test_merge_with_cryptoquant_source_tag(monkeypatch):
    # mock CQ → source includes cryptoquant, status available
```

- [ ] **Step 2: Implement**

- Improve `derived` (or mempool) to emit a **documented** proxy when possible (e.g. from fee/pressure heuristics already in stack — read existing free-onchain design); if still impossible, set `exchange_netflow_proxy=None` but `netflow_quality="unavailable"` rather than silent empty.
- `merge_onchain_payloads`: if winning netflow not from cryptoquant → `status=degraded` and `netflow_source=...`.
- Do not invent random netflow numbers.

- [ ] **Step 3: Commit** `feat(l1): improve onchain netflow degraded quality marking`

---

### Task 4: Config, doctor, docs, regression

- [ ] yaml `data_providers.etf_flow`
- [ ] `provider_status` / doctor shows etf_flow + coinglass + cryptoquant
- [ ] Spec status 已实现; short README/ops note on keys + degraded
- [ ] Regression:

```text
pytest tests/test_coinglass_sources.py tests/test_etf_flow_source.py tests/test_defillama_source.py tests/test_free_onchain_stack.py tests/test_cryptoquant_onchain.py tests/test_diverse_data_hub.py -q
```

- [ ] Commit `docs: mark L1 crypto data deepen design implemented`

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
