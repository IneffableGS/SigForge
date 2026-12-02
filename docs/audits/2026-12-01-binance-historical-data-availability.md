# Binance Historical Data Availability & PIT Feasibility Audit

- 日期：2026-12-01
- 基线 HEAD：`7b4939083b6baa417b08a455ec540a3908a74722`
- 性质：独立的数据能力审计。不是 Phase 0–5 的延伸阶段，不改变那五份关闭结论。
- 执行：只读盘点本地数据，并对少量官方校验文件和一次 `exchangeInfo` 做内存探测。没有下载或补全 K 线，没有改代码、配置、数据库、证据或治理记录。本文件是这次审计的留存。
- 边界：本文件不授权历史数据下载、数据管道或存储改造、PIT 宇宙实现、研究策略、回测，或 Phase 0–5 之后的新研究阶段。
- 覆盖身份保持 `LOCAL_STORE_ONLY`。六项结论都是 `PARTIAL`，不是官方历史完整覆盖。

本次只回答三个问题：数据是否可得，数据是否可验证，现有数据是否足以支持 PIT 多合约宇宙重建。

## 1. Executive Summary

- **数据是否可得：** USDⓈ-M 的标准 K 线与 Funding Rate 可以从 Data Vision 和 REST 取得。COIN-M K 线、Mark Price K 线、Index Price K 线、Premium Price K 线也有官方归档。历史交易状态、下架时刻和交易规则沿革没有官方历史接口。
- **数据是否可验证：** 本地已入库的日线和 1 分钟线可以按文件 SHA-256、时间跨度、缺口和抽样聚合验证。没有本地文件的合约 × 粒度，不能给出 bar 级结论，记为 `NOT_VERIFIABLE`。
- **现有数据是否足以重建 PIT 多合约宇宙：** 不足以重建完整宇宙。本地日线可以支撑 2020-01 以后、ASCII USDT 合约的“有 K 线即在册”近似。不能还原每个时点的可交易状态、全部粒度、改名映射，以及决策当时已经可见的数据。

| 评价项 | 状态 | 置信度 |
|---|---|---|
| 1. 官方历史数据源可得性 | PARTIAL | 高（已探测的 URL）；中（外推到全部合约） |
| 2. 历史合约名录可重建性 | PARTIAL | 中 |
| 3. K 线历史覆盖能力 | PARTIAL | 高（已测本地库）；低（未入库粒度的完整性） |
| 4. Funding Rate 历史覆盖能力 | PARTIAL | 中 |
| 5. PIT 多合约宇宙可重建性 | PARTIAL | 中 |
| 6. 当前数据资产可用性 | PARTIAL | 高（盘点）；中（作为 PIT 宇宙） |

抽样结果不外推为全市场完整性。未打开的 zip 内部、未探测的合约和未入库粒度保持 `NOT_VERIFIABLE`。

## 2. Binance 官方数据源能力矩阵

站点 `https://data.binance.vision/`，说明仓库 `binance/binance-public-data`。日文件次日发布，月文件在次月第一个周一发布。归档文件日后可能被重写，每个 zip 旁有 `.CHECKSUM`。官方 K 线列：open time、open、high、low、close、volume、close time、quote volume、trade count、taker buy base、taker buy quote、ignore。open time 标识这根 K 线。期货示例时间戳是毫秒；现货自 2025-01-01 起为微秒。SigForge 的 1 分钟解析器把 `>= 10**14` 的时间戳除以 1000。

REST 限制来自官方 market-data 文档：

- `GET /fapi/v1/klines`：limit 最大 1500，默认 500。权重按 limit：`[1,100)=1`，`[100,500)=2`，`[500,1000]=5`，`>1000=10`。
- `GET /fapi/v1/fundingRate`：字段 `symbol, fundingRate, fundingTime, markPrice, rateType`。limit 最大 1000，默认 100。`limit≤200` 与 `/fapi/v1/fundingInfo` 共享 500/5min/IP；更大则 100/5min/IP。
- `GET /fapi/v1/exchangeInfo`：权重 1。本次在内存中解析，没有落盘。它是当前规则快照。

本次对校验文件做了存在性探测，没有下载 zip。

| 源 | 探测 | 结果 |
|---|---|---|
| USDⓈ-M 月 K 线，BTCUSDT，2024-01 | `1m 3m 5m 15m 30m 1h 2h 4h 6h 8h 12h 1d 3d 1w` | 全部 200，均有 SHA-256 |
| 同上，`1mo` | `BTCUSDT-1mo-2024-01` | 404 |
| 同上，`1mo` | `BTCUSDT-1mo-2020-01` | 200 |
| 同上，目录名 `1M` | `BTCUSDT-1M-2024-01` | 404 |
| USDⓈ-M 日 1m | `LTCUSDT-1m-2022-02-26`、`2022-02-27`、`2022-04-01` | 200 |
| USDⓈ-M 月 1d | BTCUSDT `2019-09` 至 `2019-12` | 全部 404 |
| 同上 | BTCUSDT `2020-01` | 200 |
| 同上 | LUNAUSDT `2022-05` / `2022-06` | 200 / 404 |
| Funding 月文件 | BTCUSDT `2020-01`、`2024-01` | 200 |
| Funding REST | `startTime=2020-01-01`，limit 1 | 200，`fundingTime=1577836800000`，`fundingRate=-0.00012359`，`markPrice` 为空 |
| COIN-M 1m | `BTCUSD_PERP` 2024-01 | 200 |
| Mark / Index / Premium 1h | BTCUSDT 2024-01 | 全部 200 |
| metrics 日文件 | BTCUSDT `2021-06-01` / `2020-08-01` | 200 / 404 |
| bookDepth 日文件 | BTCUSDT `2021-06-01` | 404 |
| `openInterestHist` | 带 30 天前或 400 天前的 `startTime` | 400，`startTime is invalid` |
| 同上 | 不带 `startTime`，limit 1 | 200，只返回最新一条 |

`exchangeInfo` 在 `2026-12-01 03:05:27 UTC` 返回 958 个符号：`TRADING` 819、`SETTLING` 138、`PENDING_TRADING` 1。USDT 永续 659 个，全部带 `onboardDate`，范围 `2019-09-08 17:55:00` 至 `2026-10-25 08:15:00`。其中 `TRADING` 522、`SETTLING` 136、`PENDING_TRADING` 1。`deliveryDate=4133404800000` 是永续合约的远未来占位，不是下架日。响应里没有历史状态时间线，也没有下架时刻字段。

已知缺口：2019 年 BTCUSDT 月度 1d 文件不在探测路径上；`1mo` 不是每个探测月份都有；metrics 在 2020-08 不存在、在 2021-06 存在；`openInterestHist` 的历史深度本次无法测出；交易规则和交易状态只有当前快照。

官方下载器使用的粒度名是 `1s, 1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 3d, 1w, 1mo`。`1mo` 对应请求里的 `1M`。本次 `1M` 目录名返回 404，`1mo` 目录在 2020-01 存在、在 2024-01 不存在。

## 3. SigForge 现有数据资产清单

只读打开，`mode=ro` 且 `query_only=ON`。SHA-256 是整库哈希。路径相对于 `data/`。

| 路径 | 字节 | SHA-256 | 本次读到的内容 |
|---|---:|---|---|
| `research/studies/minute_klines.db` | 4180553728 | `d06f54bccddd5a2df60467e351e4ff740d375345b81889f5751a8ea7eb97b453` | 20 个 USDⓈ-M 永续，仅 1m |
| `research/universe100/perp_daily.db` | 61952000 | `e57a37ae2ca9bd6a9b1c40fad11a9b10ff14ec878e7744f70b365ecf468176b2` | 913 个符号的 1d close 与 quote volume |
| `research/universe100/perp_daily_ohlc.db` | 63111168 | `17c4f530d2e5771ebc285d1381bbd94e92dbe8715c834dd4f3d7b79b0c5c3347` | 385 个符号的 OHLC，至 2026-11-09 |
| `research/universe100/derivatives.db` | 63340544 | `348af54bc179b2be9135decca7c8f0d2b954764f28269ba760095216ac0de890` | 391 个符号的 funding；日频 metrics 只到近期 |
| `derivatives_history.db` | 439447552 | `51f4c5744ce78296016d6878e8ced2c69b41545c45c71305e1916194a0b80f13` | 36 个符号的近期 REST funding；35 个符号的近期 OI |
| `binance_vision/vision.db` | 543600640 | `cfb489047b8345583b2e3ebf04684f2988b45080b5d37f4ebae3ba7bdaea53e6` | 37 个符号的 5m metrics / bookDepth |
| `research/studies/timeframe_klines.db` | 3133440 | `1e07887a2cf5c054b97b5e56ed52bb200452e4ccd1e1063a317ad10807761cfc` | 只有 JUPUSDT 15m |
| `research/holdout_b2/bars_4h.db` | 36208640 | `e1cde44f0a87c96805c74fc8fb9bf8b0f5bb3910da2c668925f3cd5c75b4bff3` | 20 个现货 + 20 个 USDⓈ-M，只有 close / volume / taker，止于 2025-09-30 |
| `panels_v2/ohlcv_v2.db` | 130912256 | `6f6504c87aec2b81545eb3228a62fb7a54103ad7d13f8a5b04c87247db8a2633` | 20 个现货，ccxt，1d / 1h / 4h |
| `universe/binance_index20_v1.json` | 114362 | `eb94be469b37d180c1adfba7f5e449a8c56dbf85677e7598afae385e08a2fccc` | 20 名指数的逐月成员合同，不是全市场宇宙 |
| `announcements/binance.db` | 933888 | 本次未重算整库哈希 | CMS 公告：Delisting 447、Listing 2307、News 103 |

1 分钟库 `files`：月文件 1196、日文件 580（`2026-11-01` 至 `2026-11-29`，每期 20 个符号）、REST 240。月文件与日文件带内容 SHA-256。REST 行的 `sha256` 字面量是 `fapi-rest-1m`，不是内容哈希。`SUM(rows)=SUM(stored)=53504220`，`SUM(malformed)=0`。主键是 `(symbol, ts)`，库内重复键为 0。

日线 `files`：`klines` 22956 个（913 符号，SHA 齐全）；`klines_daily` 25903 个，其中 889 个 SHA 为空（已结算的 404）；`klines_rest` 889 个，其中 13 个仍为空。OHLC 侧库只在 close 与 quote volume 和日线库一致时入库；被拒的重发布行：月文件 6、日文件 6、REST 4。OHLC 不是 913 个符号的完整 OHLC。

`contract_types` 958 行，`last_seen` 全部是 `2026-12-01T01:03:39.046068+00:00`，与本次 `exchangeInfo` 的符号数相同。它保存的是这一次快照的 `contractType / underlyingType`，没有 `onboardDate` 和 `status`。这里的 `COIN` 是 USDⓈ-M 的标的类型，不是 COIN-M。

本地日线构建器只收录 `^[A-Z0-9]+USDT$` 且通过 `eligible_symbol` 的符号。`listing.first_month` 是桶里第一份月度 K 线的月份，不是官方上市时刻。构建起点是 `2020-01`。

`ohlcv_v2.db` 是现货：`binance_ccxt`，20 个符号。`1d` 从 `2022-10-26` 至 `2026-11-30`；`1h` 从 `2024-10-25 16:00` 至 `2026-12-01 03:00`；`4h` 从 `2025-10-25 12:00` 至 `2026-12-01 00:00`。它不是永续 PIT 宇宙。

## 4. 历史合约宇宙覆盖及重建分析

### 官方证据

- 仍在 `exchangeInfo` 中的合约有当前 `onboardDate` 和当前 `status`。BTCUSDT 的 `onboardDate` 是 `2019-09-08 17:55:00`。ENA、TAO、WLD 的 1 分钟首根与 `onboardDate` 相同。PUMPUSDT 是 `2025-07-10 07:30:00`。
- LUNAUSDT 已不在 `exchangeInfo`。CMS 公告 `2022-05-12 14:59:01` 的标题是 “Binance Futures Will Delist LUNA USDT-Margined Contract”。更早一条是 `2021-01-28` 的 U 本位永续上线公告。
- Delisting 目录本地最早到 `2022-02-17 03:47:56`，标题含 Perpetual 的有 71 条。这是公告，不是逐分钟可交易窗口。

### 多源推断

- 日线库 913 个符号，29 个已不在当前 `exchangeInfo`，其中包括 `LUNAUSDT`、`LENDUSDT`、`MATICUSDT`、`YFIIUSDT`。它们的历史 K 线仍在本地。当前存续集合不能代替这 29 个名字。
- LUNAUSDT 日本地范围为 `2021-01-28` 至 `2022-05-13`；`2022-05` 月文件存在，`2022-06` 为 404。下架落在 5 月 13 日这根日线之内或当日收盘。分钟边界没有本地 1m，记 `NOT_VERIFIABLE`。
- `ANTUSDT`、`NUUSDT` 的旧日线已经结束，但当前 `exchangeInfo` 把同一代码标成 `TRADIFI_PERPETUAL / EQUITY`，`onboardDate` 分别是 `2026-11-17` 和 `2026-11-12`。旧序列与新股票永续共用代码。
- 现货到 `1000` 前缀永续的映射只存在于 index20 合同（PEPE、BONK、FLOKI、LUNC、SHIB、XEC）。LEND/AAVE、BTT/1000BTTC 在日线里是前后两段独立代码。本次没有官方改名表。MATICUSDT 的后继映射本次没有核实。

### 无法验证

- 每个历史时点的 `TRADING / HALT / SETTLING`。
- 下架的最后一笔成交时间，公告时间以外的部分。
- 完整改名、迁移、规则变更表。
- 2019-09-08 至 2019-12 的 BTCUSDT：月度 1d 为 404，REST 是否仍返回这段没有探测。
- 当前 5 个中文代码永续：被构建器的 ASCII 正则排除，官方月文件是否存在本次未探测。

当前仍在交易、但不在日线库的 ASCII USDT 永续是 `JUPUSDT`、`PAXGUSDT`、`SYRUPUSDT`、`USDCUSDT`、`USTCUSDT`。JUPUSDT 的 `onboardDate` 是 `2024-01-31 18:30:00`，本地有 15m、没有 1d。原因本次没有还原。`USDCUSDT` 与 `USTCUSDT` 是否落在 `eligible_symbol` 的稳定币排除名单里，本次没有打开该名单逐项核对。

幸存者偏差是实在的：1 分钟库的 20 个名字到 `2026-11-30 23:59:00` 都还在，且当前状态都是 `TRADING`。用这 20 个名字充当历史宇宙，会丢掉全部已下架合约。

## 5. 合约 × 粒度 K 线覆盖矩阵

全市场 × 15 个粒度的 bar 数没有本地文件，本次不估计。下面是已经逐行测量的部分。

1 分钟库的时间戳是 UTC open time，最后一根全部是 `2026-11-30 23:59:00`。`invalid_bars=0`，`duplicate_bars=0`。`expected_bars = (last-first)/60000+1`。

| symbol | first_open_time | actual_bars | missing_bars | coverage_ratio | longest_gap |
|---|---|---:|---:|---:|---|
| AAVEUSDT、ADAUSDT、BNBUSDT、BTCUSDT、DOGEUSDT、ETHUSDT、LINKUSDT、UNIUSDT | 2020-12-01 00:00:00 | 3155040 | 0 | 1 | 0 |
| LTCUSDT、NEARUSDT、SOLUSDT、TRXUSDT、XRPUSDT、ZECUSDT | 2020-12-01 00:00:00 | 3147840 | 7200 | 0.997717937 | 4320 分钟 |
| SUIUSDT | 2023-05-03 16:00:00 | 1882560 | 0 | 1 | 0 |
| 1000PEPEUSDT | 2023-05-05 16:30:00 | 1879650 | 0 | 1 | 0 |
| WLDUSDT | 2023-07-24 12:00:00 | 1764720 | 0 | 1 | 0 |
| ENAUSDT | 2024-04-02 12:30:00 | 1400370 | 0 | 1 | 0 |
| TAOUSDT | 2024-04-11 14:30:00 | 1387290 | 0 | 1 | 0 |
| PUMPUSDT | 2025-07-01 00:00:00 | 745470 | 450 | 0.999396718 | 450 分钟 |

六个老合约的两段缺口完全相同：`2022-02-26` 至 `2022-02-28`（4320 根），`2022-04-01` 至 `2022-04-02`（2880 根）。LTCUSDT `2022-02` 月文件本地 SHA-256 与官方 CHECKSUM 全字相同：`723676240ecd91378677ba0835e29a3798b50ebafcadbbfd37abf63ff35d8565`。BTCUSDT 同月也全字相同，且是满月 40320 根。短文件是官方月归档本身，不是本地解析截断。

这几日的 LTC 日线有大额 quote volume（约 1.81 亿至 2.49 亿），所以不是无成交。官方日度 1m zip 对 `2022-02-26`、`2022-02-27`、`2022-04-01` 返回 200。月文件缺、日文件在。本地 1 分钟管道没有把这些日文件补进 `minute_klines.db`。另外五个符号的日度 1m 本次没有逐个 HEAD，归入同一日历模式的交叉推断。`bars_4h.db` 已经为 LTC、NEAR、SOL、XRP 的这五天各存了 6 根 4h。

PUMP 的 450 分钟是 `2025-07-10 00:00:00` 至 `07:29:00`，下一根是 `2025-07-10 07:30:00`，与 `onboardDate` 相同。在此之前有 12960 根，`2025-07-01 00:00:00` 至 `2025-07-09 23:59:00`，volume 与 quote volume 都是 0。这是归档里的零成交价格，不是可交易历史。`onboardDate` 起的 1440 根合计 volume 为 `42391936796.0`。

上市边界：

- 与 `onboardDate` 对齐：ENA `2024-04-02 12:30`、TAO `2024-04-11 14:30`、WLD `2023-07-24 12:00`、PUMP 的第一根有成交分钟 `2025-07-10 07:30`。
- 本地晚于 `onboardDate`：SUI 的 `onboardDate` 是 `2023-05-03 00:00:00`，第一根在 `16:00:00`。1000PEPE 的 `onboardDate` 是 `2023-05-05 00:00:00`，第一根在 `16:30:00`。官方 zip 内部有没有这几小时，本次没有打开，`NOT_VERIFIABLE`。
- BTC 1m 从 `2020-12-01` 才开始，日线从 `2020-01-01` 才开始，共 2524 根，首尾之间连续。官方 `onboardDate` 是 `2019-09-08`，而 2019 年四个月的月度 1d 为 404。

下架边界：这 20 个名字都还在交易。`2026-11-30 23:59` 是下载截止，不是下架。日线库止于 `2026-11-28`，新鲜度与 1 分钟库不同。

其他粒度：

- 1d：913 符号，`2020-01-01` 至 `2026-11-28`，709926 行。911 个在自身首尾之间连续。只有 ICPUSDT 缺 5 天、MDTUSDT 缺 8 天。
- 15m：只有 JUPUSDT，37248 根，`1761955200000` 至 `1795477500000`，即 `2025-11-01 00:00:00` 至 `2026-11-23 23:45:00` UTC。首尾与根数满足连续。它的上市日是 `2024-01-31`，这段 15m 不覆盖上市边界。没有对应 1m。
- 4h：`bars_4h` 的 um 市场 20 个名字，`2020-01-01` 至 `2025-09-30 20:00:00`，212299 行，没有 open/high/low。成员是 ADA、APT、ARB、ATOM、AVAX、BCH、BNB、BTC、DOGE、DOT、ETH、LINK、LTC、MATIC、NEAR、OP、SOL、SUI、UNI、XRP。与当前 1 分钟 20 名不是同一集合。
- `3m 5m 30m 2h 6h 8h 12h 3d 1w 1mo`：本地研究库没有这些 USDⓈ-M 序列。BTCUSDT 2024-01 的官方月文件除 `1mo` 外都存在。bar 级覆盖记 `NOT_VERIFIABLE`。

## 6. 时间覆盖与缺失区间

日线内部缺口是全库普查，不是抽样外推。只有两个符号在首尾之间缺日：

| 符号 | 缺失日 | 日文件 | REST | 分类 |
|---|---|---|---|---|
| ICPUSDT | 2022-09-22 至 2022-09-26 | 404，已记账 | 无 bar | 两个官方源都没有这根 1d。停牌还是无打印，`NOT_VERIFIABLE`。合约之后继续交易到 2026-11-28 |
| MDTUSDT | 2026-10-13 至 2026-10-20 | 404，已记账 | 无 bar | 同上 |

`2026-10-28` 在 USDⓈ-M 1d 归档中整日缺失，本地用 `GET /fapi/v1/klines` 补上，文件种类是 `klines_rest`。这一天的来源是 REST，不是 Vision。BTCUSDT 当天 close `81308.8`。

1 分钟缺口按原因分开：

1. 尚未上市：PUMP 在 `2025-07-10 07:30` 之前没有可交易分钟。SUI、1000PEPE 首日早晨本地没有 bar，zip 内部未打开。
2. 无成交：PUMP `2025-07-01` 至 `2025-07-09` 的 12960 根 volume 为 0。bar 存在，不能记成下载缺失。
3. 官方月文件缺失、日文件仍在：LTC、NEAR、SOL、TRX、XRP、ZEC 的两段共 5 天。LTC 月文件哈希与官方短文件一致，且同日 1d 有大额成交。
4. 本地下载未补：上述日度 1m 已确认存在的 LTC 三天，没有进入 `minute_klines.db`。
5. 时间戳或解析错误：已测 1m 与 1d 没有发现。`malformed=0`，open time 按 60000 对齐。

31 个日线序列在 `2026-11-28` 之前结束。其中 29 个已不在 `exchangeInfo`；`ANTUSDT` 与 `NUUSDT` 仍在，但是 2026-11 的股票永续。结束早的例子：`LENDUSDT` `2020-07-23` 至 `2020-11-10`，`LUNAUSDT` `2021-01-28` 至 `2022-05-13`，`YFIIUSDT` `2020-09-03` 至 `2022-04-12`。这些结束日是最后一根日线，不是官方下架时间戳。

## 7. K 线跨粒度一致性

抽样日是 `2024-01-15`。选择理由：BTC 在这一天远离 2022 年的月文件缺口，1m 连续，且 OHLC 侧库有同日官方 1d。

1m 聚合为 1d，与 `perp_daily_ohlc` 的 BTCUSDT 对比：

| 字段 | 1440 根 1m 聚合 | 官方 1d |
|---|---:|---:|
| open | 41734.9 | 41734.9 |
| high | 43376.0 | 43376.0 |
| low | 41720.0 | 41720.0 |
| close | 42515.0 | 42515.0 |
| volume | 240059.14099999986 | 240059.141 |
| quote volume | 10237828482.800858 | 10237828482.80086 |

OHLC 相同。volume 的差别是浮点求和。当天 96 个 15 分钟窗口都对齐且满 15 根。本地没有 BTC 的原生 15m / 1h，所以 1m→15m / 1h 只证明了窗口可切，没有和 Binance 原生高周期文件对账。

同一天 `00:00` 起的 4 小时：240 根 1m 的 close `42571.8`、volume `36398.917`，与 `bars_4h` 的 um BTCUSDT 相同。该库没有 high/low/open，对账只覆盖 close 和 volume，并且库止于 `2025-09-30`。

这两次对账不能外推成全部合约、全部粒度一致。零成交 bar 和月文件整日缺失都会让聚合与原生文件不同。

## 8. Funding Rate 完整性与时间对齐

三个时间必须分开：

- **结算时间：** Vision 列 `calc_time`，REST 字段 `fundingTime`。本地研究库只存 `funding_time` 和 `rate`，两套来源写进同一列。
- **数据可获得时间：** REST 在结算当时可得。Vision 日文件次日、月文件次月第一个周一才发布。本地行没有记录自己来自哪一个。
- **历史决策可使用时间：** 只有结算时间不晚于决策时点的事件。月文件在决策当时还不存在。研究因子代码里的 10 分钟可用性滞后是代码约定，本次没有测量交易所的实际发布延迟。

`derivatives.db`：391 个符号，869020 行，`2020-08-01 00:00:00` 至 `2026-12-01 00:00:00`。官方 BTC 月文件和 REST 都能回到 `2020-01-01`，本地 BTC 从 `2020-08-01` 开始。`fundingRate` 文件 7502 个、385 个符号，39 个 SHA 为空；`fundingRate_rest` 224 个、117 个符号。主键防止同一符号的重复结算时刻。费率最小 `-0.03`，最大 `0.01240169`，空费率 0 条。`abs(rate)>0.0075` 有 1027 条，没有超过 `0.03` 的正费率。没有逐合约封顶表，不能把这些记成坏数据。

间隔不是全局 8 小时。约 163 个符号以 8 小时为主，212 个以 4 小时为主，15 个两种都有实质数量。ENAUSDT 5477 个间隔里 5476 个是 4 小时。BTCUSDT 是 8 小时，但大量时间戳偏离整点 1–7 毫秒。把 `funding_time` 与 K 线边界做精确相等比较，会把边界那一根分错。这是毫秒抖动，不是提前数小时可知。

`derivatives_history.db` 只有 36 个符号、51050 行，从 `2025-10-24 16:00:00` 起。payload 保留 `markPrice` 和 `rateType`。它不是历史资金费档案。同一库的 `open_interest`、`global_long_short`、`taker_ratio` 也只有约 35 个符号，时间落在 2026 年 10 月以后。

`vision.db` 的 metrics 从 `2025-10-26` 起，37 个符号；bookDepth 从 `2026-09-26` 起，37 个符号。官方 metrics 日文件至少在 `2021-06-01` 存在。本地 OI 是近期切片。

周频回测把持有周内的资金费记入该周损益。这是持有期会计，不是周一决策时已经知道的信号。若把本周稍后才结算的费率当作周一特征，就是前视。

## 9. PIT 可重建性

| 样本 | 依据 | 观察 |
|---|---|---|
| BTCUSDT `2024-01-15` | 成熟、连续、远离已知月文件缺口 | 1m 与官方 1d OHLC 一致；4h close/volume 与 holdout 一致 |
| LTC 等 6 个符号，2022-02-26..28 与 2022-04-01..02 | 1 分钟库仅有的成片内部缺口 | 1d 有大额成交；月度 1m 官方文件本身是短的；LTC 日度 1m 存在 |
| PUMPUSDT 上市 | 1 分钟库中最晚上市的名字 | 上市前 9 天为零成交 bar；第一根可交易分钟等于 `onboardDate` |
| ENA、TAO、WLD | 上市边界阳性对照 | 第一根 1m 等于当前 `onboardDate` |
| SUI、1000PEPE | 同日但不是 00:00 的第一根 | 本地分别晚 16 小时和 16.5 小时；zip 内部未打开 |
| LUNAUSDT 下架 | 日线库中证据最完整的已消失合约 | 上线公告、下架公告、末日线 `2022-05-13`、次月 404、当前接口不存在。无 1m |
| ANTUSDT、NUUSDT | 代码复用 | 旧日线已结束；当前同名是 2026-11 上线的股票永续 |
| ICP、MDT | 日线库全部内部缺日 | 两个官方源都没有 bar。这是普查，不是抽样 |
| BTC 8h 与 ENA 4h | 资金费网格 | 不能用单一 8 小时网格对齐全部合约 |

能够还原的是：2020-01 之后，本地 913 个 ASCII USDT 合约“这一天有没有 1d K 线”。

不能还原的是：当时的订单规则、停牌、最后成交分钟、改名后的连续身份、决策当时已经发布的数据版本，以及 1 分钟库以外的多粒度全市场成员。index20 逐月合同是 20 名指数的 PIT 成员，不是这个宇宙。

## 10. 数据缺口、风险及不可验证事项

- 用当前 20 个 1 分钟名字或当前 `exchangeInfo` 代替历史宇宙，会系统性排除已下架合约。
- `ANTUSDT`、`NUUSDT` 的代码复用会把 2026 年股票永续的类型贴到更早的日线上。
- PUMP 上市前的零成交 K 线如果进入收益或成交量计算，会制造一段不存在的可交易历史。
- 1 分钟月文件可以少掉日文件里存在的整天。只检查月文件会把官方日文件误判成永久缺失。
- `2026-11-30` 的 1 分钟 REST 尾部没有内容哈希，日后无法证明它仍是当时的响应。
- 资金费行没有来源标记，也丢掉了结算间隔字段。4 小时与 8 小时合约混在一个 `rate` 列里。
- Vision 文件会重发布。OHLC 库已拒绝少量不一致行。本次匹配的是探测当时的 CHECKSUM。
- 2019-09 至 2019-12 的 BTC 月度 1d、`openInterestHist` 深度、bookDepth 起点、SUI/1000PEPE 首日早晨的 zip 内容、JUP/PAXG/SYRUP 为何没有日线、中文代码的官方归档，本次都是 `NOT_VERIFIABLE`。
- 本地 OI 只是近期切片。官方 metrics 至少在 `2021-06-01` 已有日文件。

## 11. 六项最终评价及置信度

1. **官方历史数据源可得性：PARTIAL。** 标准 USDⓈ-M K 线、Funding、Mark/Index/Premium，以及抽到的 COIN-M 文件，探测当时能按 URL 取到。历史状态、规则、下架时刻，以及均匀的 `1mo` 和 OI REST 深度，没有同等来源。置信度：已探测 URL 为高，全市场外推为中。
2. **历史合约名录可重建性：PARTIAL。** 月度文件名录、当前 `onboardDate` 和 2022-02 以后的公告，能做文件存在性名录。不能做官方可交易状态时间线。置信度中。
3. **K 线历史覆盖能力：PARTIAL。** 官方主粒度可取。本地 1d 在 913 个符号上接近连续。本地 1m 只有 20 个名字，并且有已定位、可由日文件补上的缺口。其余粒度的 bar 级完整性是 `NOT_VERIFIABLE`。置信度对已测库为高。
4. **Funding Rate 历史覆盖能力：PARTIAL。** 官方可回到 2020-01。本地研究库从 2020-08 起、391 个符号，间隔因合约而异，来源未逐行标记。置信度中。
5. **PIT 多合约宇宙可重建性：PARTIAL。** 可以重建有边界的日频文件存在性集合。不足以重建完整的历史时点多合约、多粒度、无幸存者偏差、无前视的可交易宇宙。置信度中。
6. **当前数据资产可用性：PARTIAL。** 日线库和 20 名 1 分钟库身份清楚，够支撑已经关闭的 index20 周频研究和有限的单合约分钟研究。不够充当未来的 PIT 多合约宇宙。置信度对盘点为高。

## 12. 后续数据建设建议

后续数据建设值得单独评估，但本文件不启动它。若以后另有批准，优先核对的事项是：

- 把已经确认存在的日度 1m 补进 2022-02-26 至 2022-02-28、2022-04-01 至 2022-04-02 这一类月文件缺口。
- 把零成交、上市前的 bar 标成不可交易。PUMP `2025-07-01` 至 `2025-07-09` 是已测到的例子。
- 给资金费保留来源和结算间隔，避免把 4 小时与 8 小时事件写成同一种 8 小时网格。
- 用文件存在性名录做历史宇宙，保留已下架的 29 个代码，不用当前 20 名或当前 `exchangeInfo` 代替。
- 单独核对仍在交易但日线库没有的 `JUPUSDT`、`PAXGUSDT`、`SYRUPUSDT`。

这些是建议，不是实施授权。
