# H-BBO-CD-BTCUSDT-H6 — Research Unit Initialization

* created_at_utc：2026-09-05T16:10:45Z
* status：**INITIALIZED / NOT STARTED**
* Human Gate：RESEARCH UNIT INITIALIZATION + PREREG PREPARATION +
  TRACK F READINESS CLOSURE（2026-09-05/06，user-approved scope）
* 性质：Binding Contract activation 之后的最小 Unit registration
  artifact；非 Discovery / LOCK / Validation / Signal；无 Data。

## Canonical record

```json
{
  "research_unit_id": "H-BBO-CD-BTCUSDT-H6",
  "contract_identity": "docs/research/2026-09-05-btc-only-current-data-contract-draft.md",
  "contract_sha256": "8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8",
  "status": "INITIALIZED / NOT STARTED",
  "scope": "BBO Current-Data-Only per-symbol temporal research",
  "symbol": "BTCUSDT",
  "source": "Binance Official USD-M Futures bookTicker (WebSocket, keyless)",
  "evaluation_mode": "per-symbol temporal",
  "horizon": "h6",
  "discovery_window": "60 clean UTC days",
  "validation_window": "60 clean UTC days (post-LOCK)",
  "n_gate": "n_eligible validation legs (counting criterion; T = n_gate at 1 leg/timestamp)",
  "ci_method": "C9-R (KV 2005 fixed-b Bartlett mean CI, b=0.2, M=floor(0.2T), crit=2.553)",
  "multiplicity_policy": "Option A / PRIMARY_ONLY / NO automatic Bonferroni",
  "research_budget": "H20/C9/P50/U3",
  "retention_mode": "Mode B (GATE-DISCOVERY-RAW-DELETE independent)",
  "claim_boundary": "current-validation-only",
  "created_at_utc": "2026-09-05T16:10:45Z",
  "initialization_human_gate": "approved 2026-09-05/06 (Research Unit Initialization + Prereg Preparation + Track F Readiness Closure)"
}
```

## Frozen constraints

```text
no ETH / SOL / 19 symbols / BTC+ETH panel / cross-sectional ranking /
Historical Evidence
state is INITIALIZED / NOT STARTED — not ACTIVE / RUNNING / DISCOVERY /
VALIDATING / LOCKED
no Data / Discovery timestamps are fabricated
```

Any mutation of this record (unit id / scope / horizon / contract binding)
= new Research Unit + new prereg + new Human Gate + new multiplicity
accounting。
