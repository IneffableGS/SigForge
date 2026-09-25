# Free Binance L1 Market-Data Discovery

- Date: 2026-08-21
- Baseline HEAD: `a7ec991`
- Task type: Research / Discovery (read-only)
- Scope: Free (no-API-key / no-payment) Binance L1 market-data options for SigForge, with live verification performed 2026-08-21. No code changed; no purchase; no credentials read.
- Companion gates: `docs/audits/2026-08-21-binance-l1-vendor-confirmation.md`, `docs/audits/2026-08-21-r2-data-source-decision-gate.md`

## 0. Executive Verdict

1. **No free route satisfies certification L1 (real Binance USDS-M BBO, 2025-01-01 → 2026-08-21).** The only free official archive that is true BBO — `data.binance.vision` `futures/um/.../bookTicker` — covers **2023-05-16 → 2024-03-30** only and has been discontinued (GitHub `binance/binance-public-data#372`; re-verified live 2026-08-21: `2024-03-31.zip` and `2025-01-01.zip` are 404). Every other free official channel (klines, aggTrades, bookDepth, depth snapshot, REST ticker) is not BBO.
2. **Free Binance data is excellent for everything except historical BBO:** realtime BBO via WebSocket `bookTicker` (and REST `bookTicker`), plus free OHLCV / aggTrades / funding / OI / long-short ratios / depth snapshots for spot and USDT-M futures — all keyless, subject only to IP rate limits.
3. **Realtime self-collection is the only free path that can satisfy a *future* certification window** (start collecting `bookTicker` today; it cannot backfill 2025–2026).
4. **Actionable defect found:** Binance migrated futures WebSocket to routed `/public`, `/market`, `/private` base URLs; legacy `wss://fstream.binance.com/ws/...` was decommissioned **2026-04-23**. SigForge's `aggTrade` and `forceOrder` listeners still use the legacy URL and subscribe to `/market`-category streams, so they currently receive no data. See §7.
5. Free third-party mirrors (CCXT, CoinGecko, CoinCap, CryptoCompare free tiers) cannot substitute for historical Binance futures BBO; they confirm the "Tardis (paid) = PRIMARY" conclusion of the companion gates.

## 1. Free Binance surfaces (official, verified 2026-08-21)

All of the following were probed from this machine on 2026-08-21 and returned HTTP 200 without any API key:

| Surface | Host(s) | What it serves | Key required |
|---|---|---|---|
| Spot REST market data | `https://api.binance.com` (also `api1/api2/api3`) | `/api/v3/*` klines, ticker, bookTicker, depth, aggTrades, trades, exchangeInfo, ping/time | No |
| USDT-M futures REST market data | `https://fapi.binance.com` | `/fapi/v1/*` + `/futures/data/*` (see §2) | No |
| Spot Vision REST mirror | `https://data-api.binance.vision` | Subset of `/api/v3/*` market-data endpoints, no auth, geo-restriction fallback | No |
| Spot Vision WebSocket mirror | `wss://data-stream.binance.vision` | Same spot streams as `stream.binance.com`; **no user-data streams** | No |
| Spot WebSocket | `wss://stream.binance.com:9443` (`/ws` or `/stream`) | aggTrade, kline, ticker, bookTicker, depth, etc. | No |
| Futures WebSocket (routed) | `wss://fstream.binance.com/public` / `/market` | Public = bookTicker, partial/diff depth; Market = aggTrade, kline, markPrice, ticker, forceOrder, etc. | No |
| Bulk data portal | `https://data.binance.vision/` | Daily/monthly zip/CSV archives: spot + USD-M + COIN-M klines, aggTrades, trades; USD-M bookTicker (2023-05→2024-03 only), bookDepth | No |

Sources: [Market Data Only URLs (Binance docs)](https://developers.binance.com/en/docs/products/spot/faqs/market_data_only) / [GitHub mirror](https://raw.githubusercontent.com/binance/binance-spot-api-docs/master/faqs/market_data_only.md); [Binance Public Data README](https://raw.githubusercontent.com/binance/binance-public-data/master/README.md); [Futures WS Change Notice](https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice); live probes 2026-08-21.

## 2. Endpoint inventory: already used vs free candidates

### Already wired in `src/sigforge/layer1_data/sources/public_binance.py`

- `/fapi/v1/klines`, `/fapi/v1/premiumIndex`, `/fapi/v1/openInterest`, `/fapi/v1/depth`, `/fapi/v1/aggTrades`
- `/api/v3/klines` (spot), `data-api.binance.vision/api/v3/klines` (Vision spot fallback)
- `src/sigforge/layer1_data/sources/funding_history.py` additionally uses `/fapi/v1/fundingRate` and `/futures/data/openInterestHist`

### Free endpoints not yet used (all verified live 2026-08-21, keyless)

| Endpoint | Data | Notes |
|---|---|---|
| `/fapi/v1/ticker/bookTicker` | Real-time BBO (single/all symbols) | The free realtime L1 source; weight-light |
| `/fapi/v1/ticker/24hr` | 24h stats | Whole-market `!ticker` variants exist |
| `/fapi/v1/continuousKlines` | Perpetual continuous klines | `contractType=PERPETUAL` |
| `/fapi/v1/markPriceKlines` | Mark-price klines | verified 200 |
| `/fapi/v1/indexPriceKlines` | Index-price klines | |
| `/fapi/v1/fundingRate` | Funding-rate history | already used |
| `/fapi/v1/fundingInfo` | Funding schedule/interval info | |
| `/fapi/v1/trades`, `/fapi/v1/historicalTrades` | Recent/last-1000 trades | historicalTrades needs no key (unlike spot) |
| `/futures/data/openInterestHist` | OI history (5m–1d periods) | already used; max ~500 rows/request |
| `/futures/data/takerlongshortRatio` | Taker buy/sell volume ratio history | verified 200 |
| `/futures/data/topLongShortPositionRatio` | Top-trader position ratio | |
| `/futures/data/topLongShortAccountRatio` | Top-trader account ratio | |
| `/futures/data/globalLongShortAccountRatio` | Global account ratio | |
| `/futures/data/basis` | Basis history | |
| `/fapi/v1/assetIndex` / `indexInfo` / `constituents` | Multi-assets-mode index data | niche |

Inventory source: [official `binance-futures-connector-python` `um_futures/market.py`](https://raw.githubusercontent.com/binance/binance-futures-connector-python/main/binance/um_futures/market.py); live probes 2026-08-21.

### Historical bulk (data.binance.vision) — what is free

Official README ([binance/binance-public-data](https://raw.githubusercontent.com/binance/binance-public-data/master/README.md)):

- Spot: `klines` (all intervals `1s`…`1mo`), `aggTrades`, `trades` (from `/api/v3/historicalTrades`).
- USD-M futures: `klines`, `aggTrades`, `trades`; COIN-M same.
- Cadence: daily files next day; monthly files first Monday of the month; coverage from 2020-01-01 via helper scripts.
- **Note:** spot timestamps are **microseconds from 2025-01-01** — a parsing pitfall for ingestion.
- URL patterns (verified 200 on 2026-08-21):
  - `data/spot/monthly/klines/{SYM}/{IVL}/{SYM}-{IVL}-{YYYY-MM}.zip`
  - `data/futures/um/daily/klines/{SYM}/{IVL}/{SYM}-{IVL}-{YYYY-MM-DD}.zip`
  - `data/futures/um/daily/aggTrades/{SYM}/{SYM}-aggTrades-{YYYY-MM-DD}.zip`
  - `data/futures/um/daily/bookTicker/{SYM}/{SYM}-bookTicker-{YYYY-MM-DD}.zip` — **only 2023-05-16 → 2024-03-30**
  - `data/futures/um/daily/bookDepth/{SYM}/{SYM}-bookDepth-{YYYY-MM-DD}.zip` — depth percentile aggregation, **not** L1

## 3. Historical L1 (BBO) — the certification-relevant question

Re-verified with HEAD requests on 2026-08-21:

| File | Result |
|---|---|
| `futures/um/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-2023-05-16.zip` | 200 (~54 MB) |
| `futures/um/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-2024-03-30.zip` | 200 (~88 MB) |
| `futures/um/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-2024-03-31.zip` | **404** |
| `futures/um/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-2025-01-01.zip` | **404** |
| `spot/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-2024-03-30.zip` | **404** (spot never offered) |

GitHub issue [binance/binance-public-data#372](https://github.com/binance/binance-public-data/issues/372) (open): "bookTicker data has stopped being offered… last bookTicker daily data for BTCUSDT was in March [2024]… only offered for Futures products and not Spot."

Conclusion: **official free archive = CONFIRMED_UNAVAILABLE for 2025-01-01 → 2026-08-21 certification.** It remains valid as a genuine-Binance-venue cross-check sample for the 2023-05 → 2024-03 window.

Realtime `bookTicker` (REST `/fapi/v1/ticker/bookTicker` or WS `bookTicker`) is the free true-BBO feed, but it has **no official history/backfill** — self-collection from today onward is the only free way to build a future certification window.

## 4. Rate limits and connection rules (official)

### REST

- **Spot `/api/*`**: shared per-IP weight pool, **6,000 weight/min** (increased from 1,200 on 2023-08-25; [announcement](https://www.binance.com/en/support/announcement/binance-spot-api-to-increase-request-weight-limits-9820396bf54644c39e666b4780622846)); each response carries `X-MBX-USED-WEIGHT-(intervalNum)(intervalLetter)`.
- **USD-M futures `/fapi/*`**: **2,400 weight/min per IP**, shared with COIN-M (`/dapi/*`) since the UM/CM integration ([CM-UM Integration Notice](https://developers.binance.info/legacy-docs/derivatives/coin-margined-futures/Important-CM-UM-Integration-Notice); [Exchange Information](https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information) `rateLimits.limit=2400`).
- Exceed limit → `429`; repeated violation / not backing off → IP ban `418` (2 min → 3 days escalation). Limits are IP-based, not API-key-based ([futures general info](https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/general-info); [spot limits](https://developers.binance.info/legacy-docs/binance-spot-api-docs/testnet/rest-api/limits)).
- **Vision mirror** (`data-api.binance.vision`) applies the same request-weight accounting (verified live: responses include `X-MBX-USED-WEIGHT` / `X-MBX-USED-WEIGHT-1M` headers).
- **Bulk portal** (`data.binance.vision` static files): no documented rate limit; use sparingly (bandwidth-heavy: ~50–90 MB/day per symbol for bookTicker zips).

### WebSocket

- Spot: **1,024 streams per connection**, **300 connection attempts / 5 min / IP**, max 5 incoming messages/sec ([spot WS docs](https://developers.binance.info/legacy-docs/binance-spot-api-docs/web-socket-streams)).
- Futures: single connection valid **24 h**; server pings every 3 min, disconnect if no pong within 10 min; same 1,024-stream / 300-connections rules apply ([futures WS Connect](https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams)).
- Official guidance: prefer WebSocket over REST polling to reduce weight pressure ([futures general info](https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/general-info)).

## 5. Free vs paid / licensing boundary

- Keyless public market-data endpoints (REST + WS) are free to use, with IP rate limits; `data-api.binance.vision` / `data-stream.binance.vision` exist explicitly for access **without any API key** and for geo-restricted regions.
- Binance's API Service Terms grant a personal, limited, revocable licence for API use; reselling/redistributing platform access without Binance's consent is not permitted ([Binance API Service Terms](https://www.binance.com/en-AE/legal/api-terms)). Binance Developer Community responses (as of 2024-11) note there is no specific policy governing use of public market data beyond fair-use principles ([dev.binance.vision](https://dev.binance.vision/t/public-rest-api-for-commercial-use-case/23067/2)).
- SigForge's use (internal research/analysis/trading inputs, no redistribution) is within the free keyless regime. Bulk redistribution of data.binance.vision archives would require separate consent.
- SBE (binary) market-data streams are the only public-data surface that **requires an API key**; not needed for the free path ([SBE docs](https://developers.binance.com/en/docs/products/spot/sbe-market-data-streams)).

## 6. Free third-party options — and why none fill the certification gap

| Provider | Free tier (official) | Binance USDS-M futures BBO? | Verdict for certification L1 |
|---|---|---|---|
| CCXT | Free MIT library ([docs.ccxt.com](https://docs.ccxt.com/#/README)) | No — it wraps the same keyless Binance public endpoints | No new data; useful as a client layer |
| CoinGecko | Keyless ~5/min (unstable) or Demo 30/min free with registration ([docs.coingecko.com](https://docs.coingecko.com/docs/keyless-public-api), [support](https://support.coingecko.com/hc/en-us/articles/4538771776153)) | No — aggregated spot prices/OHLCV | Fallback for spot OHLCV only |
| CoinCap | Free keyless API ([docs.coincap.io](https://docs.coincap.io/), ~200 req/min) | No | Spot price/OHLCV fallback only |
| CryptoCompare / CoinDesk | Free tier ~100K calls/month ([pricing](https://developers.coindesk.com/pricing/)) | No — L1/order-book bulk is enterprise-only | Not suitable |

None of these offer historical Binance USDS-M futures BBO, which is why the companion gates correctly land on **Tardis (paid) = PRIMARY** for the 2025–2026 certification window.

## 7. Actionable: futures WebSocket base-URL migration (deadline passed)

Binance split futures WS into routed endpoints ([Important WebSocket Change Notice](https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice)):

- `wss://fstream.binance.com/public` — high-frequency: `bookTicker`, `!bookTicker`, `@depth<levels>`, `@depth`
- `wss://fstream.binance.com/market` — regular: `@aggTrade`, `@markPrice`, `@kline_*`, `@ticker`, `!forceOrder@arr`, etc.
- `wss://fstream.binance.com/private` — user data

Legacy `wss://fstream.binance.com/ws` / `/stream` were **permanently decommissioned on 2026-04-23**; unrouted connections now only receive `/public` streams.

SigForge impact (verified in source, HEAD `a7ec991`):

| File | Current URL | Stream category | Status |
|---|---|---|---|
| `src/sigforge/layer1_data/sources/trades/binance_ws.py` | `wss://fstream.binance.com/ws/{pair}@aggTrade` | **market** | **Broken** — must migrate to `wss://fstream.binance.com/market/ws/{pair}@aggTrade` |
| `src/sigforge/layer1_data/sources/liquidation/binance_ws.py` | `wss://fstream.binance.com/ws/!forceOrder@arr` | **market** | **Broken** — must migrate to `wss://fstream.binance.com/market/ws/!forceOrder@arr` |
| `src/sigforge/layer1_data/sources/orderbook/binance_ws.py` | `wss://fstream.binance.com/ws/{pair}@depth` | public | Still works (unrouted = public only) but should migrate to `/public/ws/...` |

Recommended new URLs for future self-collection of L1 BBO:
- `wss://fstream.binance.com/public/ws/{pair}@bookTicker` (per-symbol)
- `wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker/ethusdt@bookTicker` (combined)
- Spot equivalent: `wss://data-stream.binance.vision:443/ws/{pair}@bookTicker` (keyless mirror)

## 8. Recommendations (recorded; no code changed)

1. **Certification L1 (2025-01-01 → 2026-08-21):** no free route. Keep the gates' conclusion — Tardis PRIMARY (paid, human approval gate), Coin Metrics / Kaiko as confirmed backups; use the free official `bookTicker` archive (2023-05 → 2024-03) strictly as a cross-check sample.
2. **Fix the two broken WS feeds** (`aggTrade`, `forceOrder`) to the `/market` routed URL; move the orderbook feed to `/public`. Low-risk, high-value, free.
3. **Self-collect `bookTicker` now** (both spot and USDT-M futures, routed `/public` endpoints + periodic REST snapshot + manifest/WORM storage) so future certification windows have a free venue-native record.
4. **Add free endpoints to L1 sources at zero cost:** `ticker/bookTicker`, `markPriceKlines`, `continuousKlines`, `takerlongshortRatio`, `topLongShortPositionRatio`, `globalLongShortAccountRatio`, `fundingInfo` — all keyless, verified live.
5. **Respect rate limits:** budget for 2,400 weight/min futures + 6,000/min spot (shared per IP); prefer WS streams over REST polling; handle 429/418 with backoff and `Retry-After`.
6. **Watch the microsecond-timestamp change** in spot bulk data from 2025-01-01 when ingesting `data.binance.vision` archives.

## 9. Source list

- Binance Vision "Market Data Only" FAQ — https://developers.binance.com/en/docs/products/spot/faqs/market_data_only (GitHub: https://raw.githubusercontent.com/binance/binance-spot-api-docs/master/faqs/market_data_only.md)
- Binance Public Data (data.binance.vision) — https://github.com/binance/binance-public-data (README: https://raw.githubusercontent.com/binance/binance-public-data/master/README.md)
- bookTicker archive discontinuation — https://github.com/binance/binance-public-data/issues/372
- Spot rate limits (6,000/min) — https://www.binance.com/en/support/announcement/binance-spot-api-to-increase-request-weight-limits-9820396bf54644c39e666b4780622846 ; limits/429/418 — https://developers.binance.info/legacy-docs/binance-spot-api-docs/testnet/rest-api/limits
- Futures rate limits (2,400/min, UM+CM shared) — https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/general-info ; https://developers.binance.info/legacy-docs/derivatives/coin-margined-futures/Important-CM-UM-Integration-Notice ; https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information
- Spot WS limits — https://developers.binance.info/legacy-docs/binance-spot-api-docs/web-socket-streams ; Futures WS connect/limits — https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams
- Futures WS routed URLs / migration deadline — https://developers.binance.info/legacy-docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice
- Futures market-data endpoint inventory — https://raw.githubusercontent.com/binance/binance-futures-connector-python/main/binance/um_futures/market.py
- Binance API Service Terms — https://www.binance.com/en-AE/legal/api-terms
- CoinGecko free tiers — https://docs.coingecko.com/docs/keyless-public-api ; https://support.coingecko.com/hc/en-us/articles/4538771776153
- CoinCap — https://docs.coincap.io/ ; CryptoCompare/CoinDesk pricing — https://developers.coindesk.com/pricing/ ; CCXT — https://docs.ccxt.com/#/README

---

## 10. 补充检索：HF / Kaggle / Internet Archive / Zenodo / GitHub（2026-08-21 实查）

任务要求的高价值公开渠道逐项核查（数据集 API / 页面 / HTTP 实测）：

| 候选 | URL | venue / market | symbols | ts 分辨率 | 真实 bid/ask | native vs reconstructed | 历史范围 | license | certification fit | 分类 |
|---|---|---|---|---|---|---|---|---|---|---|
| Binance 官方 archive `bookTicker` | data.binance.vision `futures/um/daily/bookTicker/` | Binance USDS-M Futures | archive 期内全 USDS-M | 事件 | 是 | native BBO | **2023-05-16 → 2024-03-30**（实测 2024-03-31 / 2025-01-01 均 404） | 公开、无 key | 窗口外；仅作 2023-24 交叉验证样本 | INSUFFICIENT_WINDOW / FREE_CROSS_VALIDATION_ONLY |
| Binance 官方 archive `bookDepth` / `aggTrades` / `klines` / `trades` | 同上 | Binance USDS-M Futures | 全部 | 100ms 快照 / 事件 | 部分（bookDepth 含多档；aggTrades/klines 无 bid/ask） | native 但非 BBO 流 | 2025-01-02 实测存在 | 公开、无 key | 按约束明确排除（bookDepth=L2 快照、aggTrades/klines 非 L1） | NOT_L1 |
| Binance 官方 REST/WS `bookTicker` | `GET /fapi/v1/ticker/bookTicker`；`wss://fstream.binance.com/public/ws/{sym}@bookTicker` | Binance USDS-M Futures | 全部（单次请求全 symbol） | 事件 ms / 实时 | 是 | native BBO | **仅实时，无历史回填**（无 startTime/endTime 参数） | 免费、无 key | 不能回填 2025-26；只能作为未来自采来源 | NOT_REPRODUCIBLE（对历史）/ 自采基础 |
| HF `Torch-Trade/btcusdt_perp_bookticker_features_1m_05_2023_to_03_2024` | huggingface.co/datasets/Torch-Trade/... | Binance UM Futures | 仅 BTCUSDT | 1m 聚合 | 是（聚合后 spread） | 派生自官方 archive | 2023-05 → 2024-03 | MIT | 非原始 tick BBO；窗口外；单 symbol | INSUFFICIENT_WINDOW / FREE_CROSS_VALIDATION_ONLY |
| HF `Mindbyte-89/btcusdt_perp_bookticker_features_1m_05_2023_to_03_2024` | huggingface.co/datasets/Mindbyte-89/... | Binance UM Futures | 仅 BTCUSDT | 1m 聚合 | 同上 | 同上 | 2023-05 → 2024-03 | MIT | 同上 | INSUFFICIENT_WINDOW / FREE_CROSS_VALIDATION_ONLY |
| HF `Goooddy/crypto-lob-stream` | huggingface.co/datasets/Goooddy/crypto-lob-stream | Binance（README 未标明 spot/futures） | BTC/ETH/SOL | 事件（depth diff） | 含多档（L2） | native L2 diff + 快照 + trades | 月度持续（在更，需逐月核实） | MIT | L2 非 L1（约束排除）；3 symbols；需 reconstruct 才取 BBO | NOT_L1 / FREE_CROSS_VALIDATION_ONLY |
| HF `predict-quant/binance-future-orderbook` | huggingface.co/datasets/predict-quant/binance-future-orderbook | Binance futures（depth20 parquet） | BTC/ETH/SOL/XRP | 快照（按日文件） | 多档（L2） | native L2 快照 | 仅 2026-03 上旬（实测文件列表） | Apache-2.0 | L2；2025-01→2026-02 缺失；仅 4 symbols | NOT_L1 / INSUFFICIENT_WINDOW |
| HF `mad0g4/l2_orderbook_binance` | huggingface.co/datasets/mad0g4/l2_orderbook_binance | Binance spot（含 USDC 对） | 6 symbols | 事件 | 多档（L2） | native L2 | 仅 2026-04-15 数小时（实测文件名） | 无 README | spot 非 futures；加密 `.enc` 文件 | WRONG_VENUE / NOT_REPRODUCIBLE |
| HF `mrochk/binance` | huggingface.co/datasets/mrochk/binance | 未知（BTCUSDT/ETHBTC/ETHUSDT CSV） | 3 | 未知 | 未知 | 未知 | 未知 | 无 README/license 标注 | 无法核实内容/许可 | LICENSE_UNCLEAR / NOT_REPRODUCIBLE |
| HF `jescy525/binance-trading-272gb` | huggingface.co/datasets/jescy525/binance-trading-272gb | Binance | 多 | 多 | 否（klines/aggTrades/markPriceKlines/metrics/fundingRate） | native 镜像 | 镜像官方 archive | 未标注 | 无 BBO | NOT_L1 |
| Kaggle `krrdev1/binance-btcusdt-l3-market-microstructure-data` | kaggle.com/datasets/krrdev1/binance-btcusdt-l3-market-microstructure-data | Binance（spot/futures 未明确） | 仅 BTCUSDT | 事件/100ms | 含多档（depth）+ trades | native（@depth@100ms + 快照） | **2026-03-22 起**（实时采集） | 页面标 isAccessibleForFree | 单 symbol；不覆盖 2025-01→2026-03；L2 非原生 BBO | FREE_PARTIAL（单 symbol）/ NOT_L1 |
| Kaggle `megaproes/binance-futures-5-years-of-data-ohlcv` | kaggle.com/datasets/megaproes/... | Binance Futures | 550+ | 1m | 否 | native OHLCV | 约 2019-2024 | 未标注 | OHLCV 非 L1 | NOT_L1 |
| Kaggle `maxisoft/binance-futures-stats` | kaggle.com/datasets/maxisoft/binance-futures-stats | Binance Futures | 多 | 周期 | 否（比值/OI） | native | 2025-03 发布 | 未标注 | 非 bid/ask | NOT_L1 |
| Internet Archive | archive.org advancedsearch（binance AND bookTicker） | — | — | — | — | — | **numFound=0**，无任何 bookTicker 镜像 | — | 无候选 | NONE |
| Zenodo | zenodo.org/api/records?q=binance+order+book | — | — | — | — | — | 仅无关论文，无数据集 | — | 无候选 | NONE |
| GitHub `intcpu/binance-gate-bookticker-data` | github.com/intcpu/binance-gate-bookticker-data | 采集脚本仓库（binance/gate） | 无历史数据、无 release | — | — | 采集器而非数据集 | 无 | Apache-2.0 | 不能提供历史 BBO | NOT_REPRODUCIBLE |
| QuantConnect Binance Crypto Future Price Data | quantconnect.com/docs/.../binance-crypto-future-price-data | Binance Futures（经 QC 平台） | 718 pairs，2020-08 起 | tick → daily（QuoteBar/QuoteTick） | 是（quote tick） | **QC 采集/转售，非 Binance 原生 raw；provenance 在 QC 侧** | 2020-08 → 今 | 平台订阅；导出/留存许可不明 | 平台绑定、不可作 venue-native 原始证据；免费导出不成立 | LICENSE_UNCLEAR / NOT_REPRODUCIBLE |
| 第三方免费层（CCXT/CoinGecko/CoinCap/CryptoCompare） | 各官方 docs | 非 Binance futures BBO | — | — | — | — | — | — | 无历史 Binance futures BBO | NOT_L1 |
| 官方公开接口免费“重建”历史 BBO | — | Binance USDS-M Futures | — | — | — | 不可行 | — | — | 无历史 bookTicker 端点；depth 仅当前快照；klines/aggTrades 无 bid/ask；trade-print+depth 重建 = reconstructed，约束排除 | NOT_REPRODUCIBLE / CONFIRMED 不可重建 |

## 11. Probe 最小证据分析（回应“不要默认必须覆盖 598 天 × 19 symbols 全量原始”）

按当前代码（`l1_acquisition.generate_probe_manifest` + `governance.venue_cost_verified_from_provider`）：

- 认证实际要求：每个 **deterministic probe**（≥50 total；19 symbols 全覆盖；每 symbol ≥3 层跨整个 2025-01-01 → 2026-08-21 窗口；OOS 至少 1 个）在 `MicrostructureStore` 命中真实 quote（`ts_ms <= probe` 且 spread 非 None）。
- **部分窗口来源必然失败**：probe 分布在完整窗口的每层 strata；任何只覆盖子窗口的免费来源（如 2026-03+ 的社区采集、2023-24 的官方 archive）都会在其余 strata 的 probe 上返回 None → 该 symbol `venue_verified=False` → 整体 FALSE。
- **组合方案缺口**：官方 2023-24 bookTicker + 2026-03+ 社区/自采的并集仍留下 2025-01 → 2026-02（及 2026-03 前部分 symbol）空档，probe 必失败。
- **Gate 技术性观察（不改代码）**：gate 仅要求 `ts_ms <= probe` 返回非 None，无 staleness 下界；理论上每个 symbol 只需一撮真实 quote 即可翻转布尔 gate。但 probe 对齐证据（`max_staleness_ms=60_000`）会显示跨天/跨月 staleness，违反认证意图；把该行为当捷径 = 伪造 venue verification，明确禁止。
- 结论：免费来源无法满足当前窗口认证；唯一免费路径是自采形成**未来**窗口，且自采覆盖必须完整覆盖未来认证窗口的每个 probe 层。

## 12. 长期免费自采方案（结论 C 的落地方案）

- **数据源**：Binance USDS-M Futures `bookTicker` WebSocket（keyless）。**2026-04-23 起旧 URL 已退役**（官方公告 2026-03-06；`Important WebSocket Change Notice` 确认：Public=`wss://fstream.binance.com/public`，Market=`/market`，Private=`/private`），必须使用 routed URL：
  - 单 symbol：`wss://fstream.binance.com/public/ws/{symbol}@bookTicker`（public = 高频公共行情：bookTicker/depth）
  - 组合：`wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker/...`
  - 交叉校验：定期 `GET /fapi/v1/ticker/bookTicker` 快照；`data-api.binance.vision` 为无 key 镜像可选。
- **universe**：19 symbols（ADA APT ARB ATOM AVAX BCH BNB BTC DOGE DOT ETH LINK LTC NEAR OP SOL SUI UNI XRP），24/7 事件驱动**全量捕获，不降采样**。
- **字段**：`symbol`、`best_bid_price`、`best_bid_qty`、`best_ask_price`、`best_ask_qty`、`exchange_event_time_ms`（UTC）、`local_receive_time`（UTC）、（可选）`transaction_time_ms`。
- **timestamp**：exchange event time（ms，UTC）作为对齐主键；local receive time 用于延迟审计；对齐证据默认 `max_staleness_ms=60_000` 可直接复用。
- **存储**：每日每 symbol 文件（Parquet/zstd 或 CSV.gz），append-only/WORM；每日 SHA-256 manifest；**直接复用现有 `l1_acquisition` 的 coverage_audit / generate_probe_manifest / verify_probe_alignment 与 `snapshot.create_snapshot(l1_db=..., probe_manifest=..., coverage_audit=..., acquisition_manifest=...)`**，无需新增认证链路开发。
- **coverage audit**：复用现有逻辑——每日存在性、行数、首尾 ts、单调性、重复、非法 bid/ask、crossed book、gap、symbol/venue identity、window boundary。
- **provenance**：`provider=binance-official-ws`、`venue=binance-usds-m-futures`、`data_type=book_ticker`、acquisition timestamp、接收端代码 fingerprint；无 secret。
- **最低时长**：未来认证窗口 = 数据集窗口。要认证一个 ~598 天型窗口，自采必须从该窗口起点持续到窗口结束 + 边界缓冲。**自采无法回填 2025-01-01 → 2026-08-21。**
- **规模预估**：先运行 7 天 × 19 symbols 实测 tick 率，再线性外推（参考 BTC 单日 zip ~50–500 MB；19 symbols 全年预计数百 GB 量级，需实测）。raw retention 与 certification snapshot 分层保留。
- **风险**：symbol 下线/停牌、WS 断流重连、bookTicker 无序列号（靠 event_time + receive_time 连续性检测 gap）、多连接拼接去重、毫秒级 event time 精度限制。
- **何时满足认证**：下一个 R3 研究窗口完全落在自采覆盖内，且所有 probe 命中真实 quote（staleness ≤ 60s 对齐证据成立）时，venue-cost 认证才可成立。

## 13. 严格结论

**C. 当前公开世界不存在满足条件的免费来源。**

证据链：官方 archive `bookTicker` 窗口外（2023-05-16 → 2024-03-30，实测 404 + GitHub #372）；官方实时 `bookTicker` 无历史；HF/Kaggle/Archive.org/Zenodo/GitHub 上的社区数据集要么是 klines/aggTrades/L2 depth（非 L1），要么窗口/symbol 覆盖严重不足，要么许可不明/不可复现；官方接口无法免费重建过去真实 BBO。

因此：

- `L1_STATUS = DATA_INSUFFICIENT`（维持）
- `VENUE_COST_VERIFIED = FALSE`（维持）
- 当前 2025-01-01 → 2026-08-21 窗口的认证级 L1 只能来自付费供应商（Tardis `binance-futures` `book_ticker` = PRIMARY，Coin Metrics / Kaiko = BACKUP）；采购决策仍停在人工 Gate，**不因“免费不存在”自动改为购买**。
- 唯一免费长期路线：**从 2026-08-21 起自采 `bookTicker`**，用于未来认证窗口；需在完成 7 天实测后固化采集/审计/快照 pipeline（复用现有 `l1_acquisition` + `snapshot` 代码，零认证链路改动）。

All live probes (REST ping/klines/bookTicker/markPriceKlines/continuousKlines/fundingRate/openInterestHist/takerlongshortRatio and bulk-portal HEAD checks) were performed 2026-08-21 from the SigForge environment and returned 200 where noted.
