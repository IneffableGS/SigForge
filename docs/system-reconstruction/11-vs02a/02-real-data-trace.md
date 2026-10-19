# 第一条线：REAL BINANCE HISTORICAL DATA

## 5.1 数据来源（分类）

- CANONICAL（L1 合约层）：`layer1_data/sources/ohlcv.py`（CcxtOHLCVSource 真实 klines；StaticOHLCVSource 显式静态）、`public_binance.py`、`binance_derivatives.py`、`funding_history.py`、`hub.py`（MarketDataHub 注册/订阅/快照）；provider 身份（`l1_provider_identity`）、采集方式、DatasetIdentity kinds/state（`l1_dataset_identity_kind/state/truth`）。
- LEGACY（功能完整但非 canonical）：`analyze`/`forecast-walkforward` 经 Hub 取 mainnet 行情（`analyze BTC/USDT` 满血 L1→L4）；`forecast-train` 产出模型 artifact。
- EXPERIMENTAL：orderbook/BBO、coinglass/ETF/CryptoQuant（degraded 档）、RSS 新闻。
- 身份：DatasetIdentity（byte+logical、kind、state、provider、window、fingerprint）可为真实 dataset 生成稳定 canonical identity；DatasetTruth 为纯引用聚合（不 mint identity，`l1_dataset_truth.py`）；ReplayManifest 绑定本地 artifact（`l1_replay_manifest.py`，replay 源必须本地、deterministic 可重放）。

## 5.2 是否真实

REAL VENUE DATA：CcxtOHLCVSource（CCXT 现网 klines）、bookticker 采集、mainnet 行情（analyze 路径）。
REPLAY DATA：ReplayManifest（本地源，可复现）。
DERIVED DATA：forecast 模型输出、AlphaEvidence 统计量（Research 统计面，非 venue truth）。
FIXTURE/MOCK：tests/ 内 fixture（与生产隔离）。
结论：真实数据接入存在且可用，但 canonical Research（ResearchRun→Evidence）没有生产调用链消费它们——analyze 产出进 legacy L2→L4，不进 Qualification。
