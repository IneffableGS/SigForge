# R8 Measurement-Plane Canonicalization — Human Governance Decision

> **Type:** Additive governance decision (Measurement Plane canonicalization semantics)
> **Date (UTC):** 2026-09-26
> **Decision ID:** `HG-R8-CANONICAL-MEASUREMENT-001`
> **Status:** ADOPTED (records the canonicalization rule already implemented for the R8 campaign)
> **Approved by:** Lyn · **Approved at (UTC):** 2026-09-26T09:20:00Z
> **Effective at (UTC):** 2026-09-26T09:25:00Z
> **Affected contract:** `bm-economic-edge-roundtrip-v1` (Measurement Plane canonicalization semantics)
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` > this document.
> Prior decisions stay in force: `HG-MQ-THRESHOLD-2026-09-26`, `HG-MQ-AGGREGATE-2026-09-26`,
> `HG-MQ-OPTION-A-2026-09-26`, `HG-MQ-MEASUREMENT-2026-09-26-R8`.

## 1. Decision

The Measurement Plane of `bm-economic-edge-roundtrip-v1` gets ONE deterministic canonical
slippage quantization rule, in this exact order:

```text
raw arrival-BBO / fill-derived slippage_bps
  -> quantize(slippage_bps, 0.000001, ROUND_HALF_EVEN)
  -> canonical slippage_bps
  -> canonical slippage_usdt          (canonical bps / 10000 * entry_notional)
  -> canonical net_pnl                (gross_pnl - fee - canonical slippage - funding)
  -> existing net_bps quantization    (net_pnl / entry_notional * 10000, 1e-6, ROUND_HALF_EVEN)
```

```text
canonical slippage quantum = 0.000001  (1e-6 bps)
rounding mode              = ROUND_HALF_EVEN
```

Why this rule exists (FACT): `slippage_bps = (benchmark_bbo - fill_price)/benchmark_bbo * 10000`
is a quotient of venue prices and can be a non-terminating decimal (R8#3:
`-0.829737802854298041818785263848157…` bps -> `-0.004099659807500829737802854298` USDT,
28 significant digits). `canonical_decimal` bounds identity-bearing decimals at
`MAX_SIGNIFICANT_DIGITS = 18`, so the raw value could not enter a canonical artifact.

## 2. Raw / canonical separation (mandatory)

```text
RAW MEASUREMENT  !=  CANONICAL MEASUREMENT
```

* the raw measurement value keeps full precision in the append-only measurement evidence;
* the canonical value is recomputable from the raw evidence by the fixed rule above;
* canonicalization never modifies raw order data, fill prices, arrival-BBO, fee, funding,
  slippage, net_pnl, and never overwrites append-only evidence or rewrites history.

## 3. Application boundary (recorded as implemented)

```text
applies to : the Futures measurement calculation path
             src/sigforge/application/futures_provenance.py
               SLIPPAGE_BPS_QUANTUM = Decimal("0.000001")
               canonical_slippage_bps()      quantize(1e-6, ROUND_HALF_EVEN)
               canonical_slippage_usdt()     deterministic bps -> USDT conversion
               bind_trade_fill_arrival()     canonicalizes the bps before the USDT conversion
does NOT touch : global canonical_decimal / MAX_SIGNIFICANT_DIGITS / the shared canonical
             serialization semantics; the rule is NOT implemented by widening precision
```

## 4. Invariants recorded as UNCHANGED

```text
global canonical_decimal precision        unchanged (prec 28 context, MAX_SIGNIFICANT_DIGITS 18)
MAX_SIGNIFICANT_DIGITS                    unchanged
EconomicSample identity rule              unchanged (identity excludes the economic numbers)
net_bps canonicalization                  unchanged (1e-6, ROUND_HALF_EVEN)
raw evidence                              preserved (append-only, full precision)
raw -> canonical provenance trace         preserved (both values retrievable)
historical sample / R8#1 / R8#2           unchanged (their canonical values equal their raw values)
Frozen Zone                               unchanged (ZERO-DIFF)
qualification threshold / aggregate       NOT modified by this decision
sample target / candidate / certification / authority / execution semantics   NOT modified
```

## 5. Approved scope

```text
APPROVED by this decision:
  · the measurement-plane canonicalization semantics above;
  · the canonical re-materialization of R8 snapshot-4 from the already recorded raw evidence
    (docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-4/);
  · deterministic measurement-result processing under this rule going forward.
```

## 6. Explicitly NOT approved (separate Human Gates)

```text
R8 Attempt #4 and any further real measurement attempt
any new Binance / Mainnet order, any real-funds action
Certification approval
Production Strategy Authority
REAL_TRADING_ELIGIBLE
Candidate creation
StrategyDecision
TradeIntent
```

`approved_by = Lyn` on this record authorizes the canonicalization semantics only. It is
**not** a live-trading approval, not an order authorization and not a funds authorization;
those remain behind their own, separate Human Gates.

## 7. Canonical re-materialization record (not a new measurement)

```text
snapshot-4 = canonical re-materialization under this decision, NOT a re-measurement
  valid samples 4 (historical Attempt #5 + R8#1 + R8#2 + R8#3)
  run sequence      = c5b6c783c01d85645e45068e00ecf7f961f4034f611bcd0261be4a935452ea39
  ResearchResult    = eb3176612ff4d63a1c600f71e54345128a7702406b21a6dce412b9d72283cc57
  MeasurementQualificationResult = 2c9393ddd0d16a2c932d9fb0419e37d23e41d85cc61a4ae7506cce73d421bd73
     NOT_QUALIFIED · sample_count 4 · aggregate_net_pnl −0.21006793921842
     aggregate_entry_notional 197.7758 · aggregate_net_bps −10.621519
  determinism: a rebuild into a fresh data root produced identical sequence / result /
     evidence / qualification identities and the identical aggregate.
R8 campaign accounting is unchanged: consumed(R8) = 3 / 55, unit-wide 8 / 60, valid 4 / 50.
```

## 8. Rollback

```text
Withdrawing this decision = delete this document, its Change Ledger row, the two helper
functions in futures_provenance.py (and restore the raw-bps conversion at the call site),
the two focused tests and the snapshot-4 artifacts. The raw append-only evidence, the
historical samples, the threshold/aggregate decisions and the R8 declaration are unaffected.
```
