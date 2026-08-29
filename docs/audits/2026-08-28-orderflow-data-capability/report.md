# Order-Flow / Microstructure Data Capability — Research Window Complete + Verified

* Module: deterministic Binance futures aggTrades acquisition + validation +
  normalization + manifest/fingerprint + causal order-flow features, plus
  Binance official monthly fundingRate archives for the frozen cost/funding
  contract (18.1 bps + real funding).

## PHASE 1 — Capability Audit（复用，不重复开发）

* R2 bookTicker archive path REUSABLE (download/sha256/manifest/coverage);
  aggTrades provider/normalizer/features were MISSING -> implemented
  (`src/sigforge/layer7_evolution/research/orderflow.py`).

## PHASE 2 — Full Research Window Acquired + Hard Verified

* Window：`2023-06-01T00:00:00Z .. 2023-08-01T00:00:00Z`（exclusive），61 天，366 个 4h bar。
* AggTrades：**1159/1159** daily archives，19/19 symbols，sha256 全部校验；
  missing=[]，corrupt=[]；total rows = **299,574,025**；
  first_event_ms=1685577600033，last_event_ms=1690847999956。
* Deterministic rebuild：manifest fingerprint `F1` 与重建 `F2` 完全一致：
  `f69dde853ffd51bfcf025afa6d560fad7f2cb48c16d7219c7545fcc6208ed782`；
  canonical 副本写入 dataset root（manifest.json + fingerprint.txt，data/ 不入库）。
* Funding（冻结 cost contract 要求，官方月度 fundingRate archive）：
  **38/38** files，19 symbols × 2 months；total funding rows = **3,477**（19×183）；
  rebuild deterministic：`bda4aa979712c983c34e25de9cb4a392e89d6ad5c0aca074b13d5d465cae6013`。
* 组合 OFLOW dataset fingerprint（prereg 将冻结）：
  **`46d08129624bd847d026acff841220a6c22da5d4bf11a311ec8493bd1f30ae97`**
  （aggtrades 组件指纹与 funding 组件指纹分别与上两项一致）。
* Audit：366/366 公共 4h bars（19/19 symbols 每 bar 均有成交，bars_missing_trades=0）；
  funding 对齐 366/366 bars/symbol；feature 可用 timestamps = 354/symbol（t=12..365）。
* OOS feasibility（n=366，wave2a._window_bounds，非结果）：
  h6 oos_start=231 → 22 events / 132 legs；h12 oos_start=243 → 10 events / **60 legs**（≥50 可达）；
  h24 oos_start=267 → 4 events / 24 legs（**reporting-only，结构上 <50**，如实记录、不可提升）。
* Storage footprint：3.96 GB（zips）。
* evidence：`evidence_full.json`（machine-readable）；verdict=PASS。
* 注：采集会话末尾 feature_capability 段因 BTC 全量 concat 内存压力退出（OOM 型失败）；
  正式 audit 使用内存有界逐日增量聚合（与模块语义逐值等价，已在小窗口验证 0 mismatch），
  不影响 manifest/fingerprint/coverage 结论。

## PHASE 3 — Feature Capability（复核通过）

* signed volume / buy-sell volume / order-flow imbalance / CVD /
  trade-count imbalance；离线测试现为 **16/16**（原 6 项 + funding 解析/网格、
  4h bar 构建、因果 funding 对齐、trailing imbalance、signal 方向/平局/fail-closed、
  组合 manifest 确定性）。
* 增量 audit 与模块 `orderflow_feature_series` 在 BTC 3 天窗口逐值等价（0 mismatch）。

## PHASE 4 — Restricted Opportunity Audit（完整数据复核）

* 唯一 family：**`H-OFLOW-CHD-2026-08-R1`** — 横截面短期订单流不平衡反转：
  long 最低净主动买入压力（bottom-3）/ short 最高（top-3），trailing k=12 4h bars，
  primary h12，M=3，PRIMARY_ONLY_PROMOTION。
* 经济来源独立：信号可观测量为 aggTrades 的**方向性主动订单流不平衡**（buy−sell 成交量，
  按总成交量归一化），不使用价格收益（≠H-XSEC）、funding（≠H-FUNDREV）、
  波动率（≠H-VOLX）、成交量**水平**（≠H-LIQX）。
* 数据支撑：366 公共 bar × 19 symbols；真实 funding 对齐完整；primary h12 OOS 60 legs 可达。

## PHASE 5 — Preregistration

* 状态：**已完成**（`docs/research/2026-08-28-h-oflow-cryptohftdata-preregistration.md`
  + independent lock + signal unit tests + independent prereg verifier）。
* dataset fingerprint（冻结）：`46d08129624bd847d026acff841220a6c22da5d4bf11a311ec8493bd1f30ae97`
* 结果：`READY_FOR_DISCOVERY_APPROVAL`；execution flags = false；
  不执行 OOS / Discovery / Gate / Robustness / Replication / Certification / trading。

## Provenance

* Source：`https://data.binance.vision`（官方 archive，仅此来源；无第三方镜像）。
* 该 OFLOW dataset 与 canonical OHLCV/funding dataset
  `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a` 严格区分。
* 不修改 Frozen Zone / Gate / evaluator / evidence semantics / USER WIP；
  不 push / 不 PR / 不交易。
