# R3 — Research Re-entry on Frozen Snapshot: Results

Date: 2026-08-21
Baseline HEAD: 267fcd2 (R2 = CLOSED_WITH_EXTERNAL_DATA_BLOCKER)

## Protocol

- Dataset: immutable snapshot `data/phase10c/snapshots/r0-20260821`
  (manifest + SHA-256 + fingerprint verified via `--snapshot`; certification-grade
  runner fails closed without it).
- Pre-registered hypotheses re-evaluated with the CURRENT certification logic;
  no historical result was inherited.
- Cost: canonical (fee/slippage assumptions + real funding); spread UNKNOWN
  (no L1) -> `venue_verified=False`, `cost_complete=False`, fail-closed.

## Result

```
wave2a cells            : 54 (SOL 1h + 19-symbol panel x 9 cells x 3 horizons)
certified               : 0
governance present      : true (evidence_id, snapshot_manifest_id, multiplicity,
                          cost_complete=False, venue_verified=False, leakage=none)
best OOS CI lower       : -8.74 bps (panel h6 TREND-L, n=89) << 22
```

```
R3 = NO-CANDIDATE
CERTIFIED_CANDIDATE = NONE
```

No hypothesis meets the 22 bps net-CI-lower certification contract; the venue
cost gate additionally remains UNKNOWN (L1 missing). R4 cannot start.

## Evidence provenance (closed chain)

snapshot fingerprint -> hypothesis -> evidence_id (includes dataset fingerprint)
-> multiplicity -> cost/venue -> verdict, all recorded per cell in
`data/phase10c/results.json`.

Reproduce: `python -m sigforge.layer7_evolution.research --snapshot
data/phase10c/snapshots/r0-20260821 --wave2a`
