# Free On-Chain Stack (Phase 1) — Design Spec

**Date:** 2026-06-24  
**Status:** Approved for P1 implementation  
**Scope:** Replace Coinglass/Glassnode defaults with free providers for BTC + ETH.

## Goal

Keep `snapshot.onchain` field contract stable while swapping L1 data sources to:

- **Derived** (CoinGecko BTC dominance) — existing
- **Mempool.space** (BTC network stress, no key)
- **Etherscan** (ETH activity proxy, free API key)
- **Blockchain.com charts** (BTC unique addresses, embedded in mempool module, no key)

Coinglass/Glassnode remain in codebase as deprecated; default config disables them.

## Stable output fields

| Field | P1 source |
|-------|-----------|
| `btc_dominance_pct` | Derived |
| `active_addresses_24h` | Blockchain charts (BTC), Etherscan dailytx proxy (ETH) |
| `exchange_netflow_proxy` | null (Bitquery/Dune in Phase 2) |
| `whale_activity` | Rule-based from mempool fees / netflow proxy |
| `status` | merged from partial sources |

## Architecture

```
registry._register_diverse_data()
  → build_free_onchain_stack(settings.data_providers.onchain)
      → [DerivedOnChainSource, MempoolBtcOnChainSource, EtherscanOnChainSource]
  → merge_onchain(parts)
  → MarketDataHub ONCHAIN
```

Derivatives: `BinanceDerivativesSource` only (no Coinglass without key).

## Configuration

- `.env`: `ETHERSCAN_API_KEY` (optional but recommended for ETH)
- `config/sigforge.yaml`: `data_providers.onchain.providers: [derived, mempool, etherscan]`

## Phase 2 (implemented — CryptoQuant)

- CryptoQuant exchange netflow for BTC/ETH (`exchange_netflow_proxy`)
- See `docs/superpowers/specs/2026-06-24-free-onchain-stack-phase2-4.md`

## Phase 3–4

- Configurable `cryptoquant_exchange`; Coinglass/Glassnode code removed

## Testing

- Unit tests with httpx mocks per source
- Merge test for BTC and ETH symbols
- Registry builds stack without Coinglass keys
