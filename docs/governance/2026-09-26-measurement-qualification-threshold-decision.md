# Measurement Qualification Threshold — Human Decision

> **Type:** Additive governance decision (crosses the `Measurement Qualification Threshold` Human Gate)
> **Date (UTC):** 2026-09-26 · **Decision ID:** `HG-MQ-THRESHOLD-2026-09-26`
> **Status:** ADOPTED (Human Decision, 2026-09-26)
> **Machine-readable artifact:** `docs/governance/2026-09-26-measurement-qualification-threshold.json`
> (`threshold_fingerprint = db4d30899ef5c55b020688245be8cd55dd9dc8de6b198c243baae88d7eb149f1`)
> **Precedence:** unchanged. This decision adds the threshold that the OPTION A
> measurement-only qualification contract requires; it changes no other plane.

## 1. Human Decision

```text
minimum_sample_count      = 50
minimum_net_economic_edge = 0
economic_edge_unit        = bps
threshold_authority       = Human Governance Decision — SigForge Measurement Qualification
effective_at_utc          = 2026-09-26T00:00:00Z
```

## 2. Plane and binding

```text
plane                  = MEASUREMENT_QUALIFICATION
applicability          = MEASUREMENT_ONLY
measurement_contract   = bm-economic-edge-roundtrip-v1
```

## 3. Semantics

```text
minimum_sample_count = 50
    measurement qualification requires at least 50 valid measurement samples
minimum_net_economic_edge = 0 bps
    the canonical economic measurement's net economic edge must be >= 0 bps
economic_edge_unit = bps
    strictly the bm-economic-edge-roundtrip-v1 canonical economic-edge measurement unit
```

## 4. Non-derivation (explicit)

```text
This threshold is NOT derived from, and must never be interpreted as:
  · the certification plane thresholds in config/governance.yaml (22 bps / n >= 50)
  · the claim plane thresholds (sample_n_min = 200 per cycle, min_oos_cycles = 3)
  · the unit admission budget (valid_sample_target = 50, measurement_attempt_cap = 60)
This decision establishes the Measurement Qualification threshold independently.
```

## 5. What the decision does NOT grant

```text
Candidate · Certification · Production Strategy Authority · StrategyDecision ·
TradeIntent · REAL_TRADING_ELIGIBLE · Binance/Mainnet trading authority
It is not a real-funds authorization.
```

## 6. Non-goals and prohibitions

```text
no change to existing EconomicSample / ResearchResult / ResearchEvidence / historical measurement values
no re-measurement, no re-capture, no re-derivation of the measurement
no threshold adjustment to force a status
no NOT_RUN -> PASS, no NOT_APPLICABLE -> PASS
no cross-plane threshold reuse
no Frozen Zone change
```

## 7. Rollback

```text
Withdrawing this decision = delete this document, the machine-readable threshold
artifact, the Change Ledger row and the qualification artifact produced under it.
The upstream canonical chain is unaffected either way.
```
