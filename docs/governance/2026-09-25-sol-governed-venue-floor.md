# SOLUSDT Governed Venue Floor — Decision Record

> **Type:** Governance decision record (governed measurement symbols)
> **Decision date (UTC):** 2026-09-25 · **Recorded at (UTC):** 2026-09-25T16:32Z
> **Human approver:** human-operator (HG-1 A-path decision, 2026-09-25)
> **Affected boundary:** futures measurement contract / research measurement scope (no Frozen Zone)

## 1. Decision

```text
SOLUSDT joins the GOVERNED venue floors of the USDⓈ-M measurement contract.
Governed venue floor (minimum notional) = 5 USDT.
```

```text
governed_symbols      = BTCUSDT 50 · ETHUSDT 20 · SOLUSDT 5      (USDT, per USDⓈ-M contract)
decision              = add SOLUSDT to GOVERNED_MIN_NOTIONAL under the EXISTING Gate-1
                        "governed venue floor = fresh venue MIN_NOTIONAL observation" semantics
scope                 = futures measurement contract support (symbol acceptance + floor validation)
effective             = 2026-09-25 (HG-1 A-path decision), materialized in this commit
single_source_of_truth= SUPPORTED_FUTURES_SYMBOLS = frozenset(GOVERNED_MIN_NOTIONAL)
```

## 2. Source (no re-guessing)

```text
source_type   = fresh Binance USDⓈ-M mainnet exchangeInfo read (MIN_NOTIONAL), read-only
observed_value= 5 USDT for SOLUSDT (venue filter also observed: minQty 0.01, stepSize 0.01, status TRADING)
recorded_in   = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json
                → dataset_provenance.venue_minimum_notional = {"SOLUSDT": "5"}   (fingerprint 40a56014…04705)
prior_blocker = docs/audits/2026-09-25-hg1-fresh-preview-blocker.md
                (real preview failed closed with UNSUPPORTED_FUTURES_SYMBOL; options (A)/(B)/(C) recorded)
human_choice  = option (A): extend the contract additively with the SOLUSDT governed floor
governance_precedent = docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md §1/§6
                (GOVERNED_MIN_NOTIONAL is a governance constant, not a caller choice)
```

## 3. What this is NOT

```text
NOT an economic minimum: the 5 USDT value is the venue's exchange minimum, NOT a claim about
    economic significance, and NOT a research threshold.
NOT a widening of the Gate-1 default research universe: DEFAULT_RESEARCH_UNIVERSE stays
    ("BTCUSDT", "ETHUSDT"); SUPPORTED_FUTURES_SYMBOLS != DEFAULT_RESEARCH_UNIVERSE.
NOT a measurement authorization, attempt, window or declaration.
NOT a change to REAL_TRADING_ELIGIBLE, Production Strategy Authority, Certification or any
    candidate/evidence semantic.
NOT a modification of any Gate-1 materialized artifact (see §5).
```

## 4. Unit scope supersession (HG-1 measurement scope)

```text
FACT the unit BM-EDGE-FUTURES-ROUNDTRIP-1 was admitted (Gate 1, 2026-09-23) with
     data_universe.symbols = ["BTCUSDT", "ETHUSDT"], symbol_source = T3_MEASUREMENT_AUTHORIZATION_BM-AUTH-2
     (docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/admission.json · authorization.json · dataset_declaration.json ·
      t4_final_declaration.json)
FACT the later Human-approved HG-1 declaration (r3, 2026-09-25, authorization HG-1-SOLUSDT-1) declares
     symbol_allowlist = ["SOLUSDT"] for this unit, i.e. the Human has already authorized a SOLUSDT
     measurement scope for this unit under the declaration plane.
DECISION (this record) the HG-1 measurement scope of this unit INCLUDES SOLUSDT, as authorized by the
     Human-approved declaration r3. This record supersedes the *measurement-scope* statement for the
     declaration plane only; it does NOT rewrite the Gate-1 materialized artifacts, and the Gate-1
     BM-AUTH-2 path (BTC/ETH) remains governed by its own unchanged artifacts.
REQUIRES HUMAN CONFIRMATION IF the intent is to widen the unit's *admitted* universe (admission.json) or the
     BM-AUTH-2 authorization allowlist itself: that needs its own Human Decision and a superseding artifact,
     which this record does not perform and does not claim.
```

## 5. Immutability statement

```text
These historical artifacts are UNCHANGED by this decision and by its implementation:
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/admission.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/authorization.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/t4_final_declaration.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity.json · identity_binding.json · lock.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/evidence/sample1.json
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-{1,2,3}.json
  → verified by `git status` / `git diff` being empty for those paths in the implementing commit
No historical JSON is edited to "add SOL", "add attempt", "add direction" or "add execution".
```

## 6. Implementation (this commit)

```text
src/sigforge/contracts/futures_measurement.py
  · GOVERNED_MIN_NOTIONAL += "SOLUSDT": Decimal("5")
  · SUPPORTED_FUTURES_SYMBOLS = frozenset(GOVERNED_MIN_NOTIONAL)      (single symbol source)
  · DEFAULT_RESEARCH_UNIVERSE = ("BTCUSDT", "ETHUSDT")               (Gate-1 default universe, unchanged)
  · VenueFilter._symbol / FuturesScope._symbols validate against SUPPORTED_FUTURES_SYMBOLS
  · FuturesScope default symbols = DEFAULT_RESEARCH_UNIVERSE
src/sigforge/application/futures_research_identity.py   default symbols = DEFAULT_RESEARCH_UNIVERSE
                                                        floor lookup reuses GOVERNED_MIN_NOTIONAL
src/sigforge/application/futures_bbo_deployment.py      DEFAULT_SYMBOLS = DEFAULT_RESEARCH_UNIVERSE
src/sigforge/application/futures_preflight.py           protocol-fact rows use SUPPORTED_FUTURES_SYMBOLS;
                                                        report scope default = DEFAULT_RESEARCH_UNIVERSE
tests/test_futures_measurement_symbol_support.py        contract + floor + default-universe distinction
```

## 7. Non-effects

```text
no declaration (r4) · no authorization · no measurement window · no attempt
no live preview · no order endpoint call · no order · no EconomicSample
Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
```
