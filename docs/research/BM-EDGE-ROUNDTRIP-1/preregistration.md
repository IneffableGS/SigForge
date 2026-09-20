# BM-EDGE-ROUNDTRIP-1 — Bootstrap Economic Edge Measurement (Preregistration)

> **Type:** Research Unit preregistration (governance artifact; no runtime, no code)
> **Research unit id:** `BM-EDGE-ROUNDTRIP-1`
> **Line:** `ECONOMIC_EDGE` (Bootstrap Measurement)
> **Schema:** RUAC v1 (`docs/governance/2026-09-research-unit-artifact-schema-v1.md`) + the minimal
> Economic Edge Tier-2 extension approved by HG-BM-07A **H2 = B**
> **Date (UTC):** 2026-09-20
> **Baseline HEAD:** `87f9eb2ee4e1c7671d41ccee1e54e124075758c7`

## 1. Purpose

Declare the independent Research Unit under which Bootstrap Measurement binds real,
human-authorized round trips into measured economic evidence:

~~~text
REAL_EXCHANGE_FILL -> ROUND_TRIP -> NET ECONOMIC RETURN / BPS -> DIRECTIONAL_TRADE_EDGE
~~~

This unit is a **measurement line**, not a factor / IC research line. It exists so that
T0..T5 (Research Unit LOCK -> Hypothesis identity -> Procedure freeze -> Authorization
scope -> Dataset declaration/identity -> ResearchRun) can be established with a fixed,
auditable provenance boundary before any real measurement.

## 2. Isolation from existing research objects (normative)

~~~text
RG-05 NOT INHERITED   RG-05 NOT REUSED   RG-05 NOT MODIFIED   RG-05 NOT REVIVED
RG-05 = historical research / Claim line, LOCKED, CLOSED, IMMUTABLE

H06 / H07 and any IC / IC-IR / factor-IC / hit-rate-only object are NOT used as this
unit's Economic Edge hypothesis.
factor_panel_phase13.db is NOT used as this unit's measurement dataset.
~~~

## 3. Evidence semantics (fixed)

~~~text
research_line        = ECONOMIC_EDGE
evidence_domain      = REAL_EXCHANGE_FILL
measurement_semantics= ROUND_TRIP
evaluation_target    = NET_ECONOMIC_RETURN
evidence_type        = DIRECTIONAL_TRADE_EDGE
measurement_source   = measured
economic_unit_version= hg09-economic-unit-v1
~~~

## 4. Canonical measurement procedure (T2, frozen by reference)

The procedure is defined by contract version `bm-economic-edge-roundtrip-v1`
(`src/sigforge/contracts/bootstrap_measurement_dataset.py::procedure_payload`) and its
canonical fingerprint is:

~~~text
measurement_procedure_identity = 47e217b38fdaad3450b1496459ced6239007adb64fbbda5780c1bd2ed46c541b
~~~

The procedure references already-approved contracts only — it introduces no new
economic rule:

~~~text
lifecycle            execution_fills -> lifecycle_consumption.declare_lifecycle
                     -> lifecycle_consumption.consume_lifecycle
sample contract      contracts/economic_sample.py @ economic_sample_v1
event contract       contracts/economic_execution_event.py @ economic_execution_event_v1
fee                  HG-01 / HG12-C (fee_usdt + fee_source; missing or incoherent => UNKNOWN)
slippage             HG-11 / HG12-B arrival BBO binding with the directional sign
funding              HG-11 ACCOUNTING_TRUTH attribution over [entry_ts, exit_ts)
net bps              (gross_pnl - fee - slippage - funding) / entry_notional * 10000
safety exit          HG-BM-06A: EXCLUDE from valid n (never COMPLETE, never INVALID)
attempt              HG-BM-04B: consumed at entry execution submission, never refunded
caps                 valid_sample_target=50, attempt_cap=60, maximum_open_measurement=1,
                     automatic_loop prohibited
~~~

Inclusion / exclusion / economic-contract identities (also canonical):

~~~text
inclusion_contract_identity            = d28c611b632552ed51184995e64b0d76a77f9b701ca34996fe9472469042c127
exclusion_contract_identity            = 3c00a5f2d5112856a7c76b93eba596e9896a1901f6be0a6511ba24142a263523
economic_measurement_contract_identity = 9c596df4d705b89911571496cb097692c159de7df877b2889515febab4d62cb4
~~~

## 5. Measurement universe and scope binding (H4 = B)

~~~text
market type of the real execution spine : binance spot
venue                                   : binance
symbol scope                            : NOT fixed here; bound by the T3 Measurement
                                          Authorization (BM-04 values are NOT authorized yet)
binding rule                            : the authorized symbol_allowlist must be a subset of
                                          the unit market class, and the canonicalized scope
                                          values enter the T4 dataset declaration bytes
~~~

The unit's data universe therefore declares the venue/market class and the binding rule,
and deliberately does **not** pre-commit BM-04 values (symbols / window / notional /
capital), which remain a separate Human Gate.

## 6. Timeframe semantics (Economic Edge extension)

~~~text
research_timeframe = EVENT_DRIVEN
strategy_timeframe = EVENT_DRIVEN
~~~

The measurement is driven by human-authorized entry/exit lifecycle events, not by bar
sampling. This is the minimal Economic Edge extension approved by H2 = B; it does not
reinterpret or extend any existing timeframe contract.

## 7. Failure condition and claim boundary

~~~text
claim_boundary    = measurement-only (IC Claim Plane semantics are NOT inherited and NOT
                    restated; this unit never claims alpha validity)
failure_condition = insufficient evidence / cost truth missing / account scope unproven /
                    safety-forced exit / any fail-closed governance condition
~~~

## 8. LOCK rules carried forward

~~~text
Human Admission decision is required before this directory exists (RUAC I1)
no placeholder / fabricated fingerprint / fabricated approval (RUAC I2, I3)
any change to an immutable field requires a NEW research_unit_id (RUAC I4)
after LOCK only append-only artifacts and state transitions (RUAC I5)
downstream artifacts cite lock_sha256 / identity_sha256 only (RUAC I7)
~~~

## 9. Explicit non-goals

~~~text
no runtime ResearchUnit class / DB / registry / CLI / scheduler
no Measurement Authorization, no ResearchRun, no real measurement in this preregistration
no Candidate / Certification / Strategy semantics
no modification of HG-13, RG-05, thresholds, EvidencePackage or Frozen Zone
~~~
