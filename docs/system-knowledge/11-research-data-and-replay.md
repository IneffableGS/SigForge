# 11 — Research Data & Replay

> VERIFIED_AT_HEAD · HEAD `6068a87`

## 数据四态（§4.1）

- REAL DATA：CcxtOHLCVSource 现网 klines（公开，无 auth）、bookticker 采集、mainnet 行情。
- REPLAY DATA：ReplayManifest 绑定的本地 artifact（永不重新联网）。
- DERIVED DATA：forecast 输出、AlphaEvidence 统计量（Research 统计面）。
- FIXTURE：tests/ 内（与生产隔离；只许在测试存在）。

## 关键 contracts

- DatasetIdentity（byte+logical，`dataset_identity.py`）+ kinds/state/truth（L1 CLOSED）。
- DatasetTruth = 纯引用聚合，不 mint identity（`l1_dataset_truth.py`）。
- ReplayManifest（`l1_replay_manifest.py`）：replay 源必须本地；L1 持 authority，L2 只做 Run→Manifest binding。
- Provider identity、clock ≤1.0s NTP、eligibility（L1 CLOSED）。

## 为什么 Research 不直连实时（§5）

实时不可复现。Replay 保证同一 dataset → 同一 input → 可审计重跑；
可重生成的是 measurement artifact，不可重 mint 的是 identity（fingerprint 绑定 bytes）。

## 信息链 L1–L5 与数据源成本（2026-10-19，对齐 Hyper-Alpha-Arena）

- L1 行情：Binance（public/vision/ccxt/bybit/CoinGecko fallback）+ Hyperliquid 公开
  info API（`sources/hyperliquid.py`）。全部免费。
- L2 因子：`layer2_forecast`（ohlcv/extended features + `flow_features.py`）。派生，免费。
- L3 新闻：RSS 默认 6 源（CoinDesk/Cointelegraph/crypto.news/news.bitcoin.com/
  Decrypt/CoinJournal，均免费）+ CryptoPanic/Santiment（freemium）+ Tavily（freemium）。
- L4 资金流：funding/OI fallback 链（Binance/bybit/Gate/Hyperliquid，免费）+
  aggTrades taker notional/CVD（免费）；Coinglass/Coinalyze 栈需付费 API key。
- L5 大资金：aggTrades 大单统计（`whale_trade_threshold_usdt`，默认 100k USDT）+
  liquidation feed 栈（Coinglass/Coinalyze 部分付费）+ Santiment 链上（freemium）。
