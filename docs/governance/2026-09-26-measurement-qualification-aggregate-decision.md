# Measurement Qualification Aggregate Definition — Human Decision

> **Type:** Additive governance decision (crosses the `Aggregate Economic Edge` Human Gate)
> **Date (UTC):** 2026-09-26 · **Decision ID:** `HG-MQ-AGGREGATE-2026-09-26`
> **Status:** ADOPTED (Human Decision, 2026-09-26)
> **Machine-readable artifact:** `docs/governance/2026-09-26-measurement-qualification-aggregate-decision.json`
> (`aggregate_fingerprint = 84cdeb965b5f6410b7309e9ede752f1247f7b1ee27e6bb60edbb54cd7c845d23`)
> **Precedence:** unchanged. The Measurement Qualification threshold artifact
> (`HG-MQ-THRESHOLD-2026-09-26`, 50 samples / 0 bps) is NOT modified by this decision.

## 1. Human Decision

```text
decision_id            = HG-MQ-AGGREGATE-2026-09-26
plane                  = MEASUREMENT_QUALIFICATION
applies_to             = MEASUREMENT_ONLY
aggregate_definition   = cumulative_net_pnl_over_cumulative_entry_notional_x10000
aggregate_formula      = SUM(net_pnl) / SUM(entry_notional) * 10000
economic_edge_unit     = bps
authority              = Human Governance Decision — SigForge Measurement Qualification
effective_at_utc       = 2026-09-26T00:00:00Z
```

## 2. Semantics (strict)

```text
aggregate_net_economic_edge_bps = SUM(net_pnl) / SUM(entry_notional) * 10,000

for N valid samples:
    aggregate_net_pnl           = SUM(sample.net_pnl)
    aggregate_entry_notional    = SUM(sample.entry_notional)
    aggregate_net_bps           = aggregate_net_pnl / aggregate_entry_notional * 10000

qualification rule (unchanged threshold):
    sample_count >= 50  AND  aggregate_net_bps >= 0  -> economic_edge_threshold = PASS
    otherwise                                        -> economic_edge_threshold = FAIL
```

## 3. Explicitly NOT permitted

```text
simple mean(net_bps) · median(net_bps) · trimmed mean · weighted mean(net_bps)
best-N · worst-N · positive-only · successful-sample-only
deleting or filtering negative samples · reselecting the sample set after seeing results
replacing the full valid-sample set with a subset
```

Every valid EconomicSample enters the aggregate. The same 1e-6 bps /
`ROUND_HALF_EVEN` quantization as the canonical per-sample `net_bps` is used, and the
aggregate is built only on the existing `bm-economic-edge-roundtrip-v1` field
semantics (`net_pnl`, `entry_notional`).

## 4. Single-sample compatibility

```text
For exactly one valid sample the aggregate is mathematically identical to that
sample's own net_bps; the producer verifies this equality and fails closed
(AGGREGATE_SINGLE_SAMPLE_MISMATCH) if it ever does not hold.
```

## 5. What this decision does NOT do

```text
no threshold change (50 samples / 0 bps stay as adopted)
no change to EconomicSample / ResearchResult / ResearchEvidence / historical measurements
no Candidate, Certification, Production Strategy Authority, StrategyDecision, TradeIntent,
REAL_TRADING_ELIGIBLE or Mainnet authorization
```

## 6. Rollback

```text
Withdrawing this decision = delete this document, the machine-readable aggregate
artifact, its Change Ledger row and the qualification artifact produced under it.
Upstream canonical artifacts and the threshold artifact are unaffected.
```
