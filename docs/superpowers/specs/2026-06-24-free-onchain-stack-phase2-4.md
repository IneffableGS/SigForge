# Free On-Chain Stack — Phase 2–4 (CryptoQuant)

**Date:** 2026-06-24  
**Status:** Implemented  
**Scope:** Add CryptoQuant netflow; remove Coinglass/Glassnode legacy stack.

## Phase 2 — CryptoQuant netflow

| Field | Source |
|-------|--------|
| `exchange_netflow_proxy` | CryptoQuant `/btc|eth/exchange-flows/netflow` |
| `exchange_balance_change_24h_usd` | Same value (native-unit proxy) |
| `whale_activity` | `whale_from_netflow(netflow)` |

- **Key:** `CRYPTOQUANT_API_KEY` (Bearer auth)
- **Config:** `data_providers.onchain.providers` includes `cryptoquant`
- **Exchange filter:** `onchain.cryptoquant_exchange` (default `all_exchange`; e.g. `binance`)

## Phase 3 — Stack composition

Default provider order:

```yaml
onchain:
  providers: [derived, mempool, etherscan, cryptoquant]
  cryptoquant_exchange: all_exchange
```

Merge rule unchanged: first non-null wins per field; CryptoQuant is the sole netflow contributor when keyed.

## Phase 4 — Legacy removal

Removed:

- `sources/coinglass/*`
- `sources/glassnode/*`
- `data_providers.coinglass_enabled` / `glassnode_enabled`
- `COINGLASS_API_KEY` / `GLASSNODE_API_KEY` from integrations registry

Derivatives: Binance public API only (`BinanceDerivativesSource`).

## Testing

- `tests/test_cryptoquant_onchain.py` — client parse, mock netflow, stack merge
- `tests/test_free_onchain_stack.py` — existing P1 coverage
- Registry/doctor tests updated for CryptoQuant status
