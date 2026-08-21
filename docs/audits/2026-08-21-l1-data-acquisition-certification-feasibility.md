# L1 Historical Data Acquisition & Certification Feasibility Audit

日期：2026-08-21
基线 HEAD：`1efbaea`（未修改任何代码）
性质：只读审计 + 数据源可行性评估，最终只产出本报告

## 0. 结论摘要（先给答案）

**A. 存在可直接购买的真实历史 L1 数据源 —— Tardis.dev（Binance USDS-M Futures 的
`book_ticker`，自 2019-11-17 起，覆盖全部 19 个目标 perpetual）。**

因此，当前唯一外部 blocker 的定性需要修正：

- 不再是“**世界上不存在**可审计的历史 L1 数据”；
- 而是“**仓库尚未采购/接入**任何真实历史 L1，且 Certification 链路缺少一个明确的
  probe-sampling 协议、runner 尚未把 `venue_cost_verified` 从硬编码 `False` 接到真实
  provider”。

本审计不改变任何状态：

```
L1_STATUS             = DATA_INSUFFICIENT（仓库内无真实 L1 数据）
VENUE_COST_VERIFIED   = FALSE
RESEARCH_REENTRY      = BLOCKED_BY_EXTERNAL_DATA
ENGINEERING_READY     = TRUE
CERTIFIED_CANDIDATE   = NONE
REAL_TRADING          = NO
```

推荐路线：**PRIMARY = Tardis.dev Perpetuals 数据计划（book_ticker CSV/raw replay）；
BACKUP = Coin Metrics market-quotes 或 Kaiko L1；LONG-TERM = 自有 bookTicker 事件级采集
（只能服务未来窗口，无法回填 2025-2026 历史窗口）。**

---

## 1. 当前代码事实（实读证据）

### 1.1 venue 验证链

`src/sigforge/layer7_evolution/research/governance.py`：

- `venue_cost_verified_from_provider(provider, symbol, probe_ts_ms)`：**对每一个
  probe timestamp，provider 返回非 None 的真实 spread 才返回 True**；任何 None
  （UNKNOWN）直接 fail-closed。空 probe 列表或 None provider 也返回 False。
- `governance_meta()` 中 `cost_complete = venue_verified and cost_bps is not None`。
- `evidence_identity()` 的 payload 已包含 `dataset_fingerprint`（R1-B/C 已闭环），
  不同 snapshot 必然产生不同 evidence_id。

`src/sigforge/layer7_evolution/research/microstructure.py`：

- `MicrostructureStore` 表 `l1_snapshots(symbol, ts_ms, best_bid, best_ask,
  spread_bps, source)`，PK=(symbol, ts_ms)；
- `StoreSpreadProvider.spread_bps()` 使用 `latest_spread_bps`（前向查找 `ts_ms <= ?`，
  无未来泄漏），absent → None；
- `validate_row`：bid>0、ask>0、ask>bid、spread>0，非法行直接拒绝。

`src/sigforge/layer7_evolution/research/wave2d.py`：

- `run_wave2d_cell()` 的 `venue_verified: bool = False` 为硬编码默认；reasons 恒定以
  `SPREAD_UNKNOWN_FAIL_CLOSED` 开头；cell 中 `venue_cost_verified: False`。

即：**唯一验证函数已经存在且语义正确，但认证级 runner 目前没有任何真实 provider /
probe 生成逻辑被接线。**

### 1.2 认证合约门槛

- `production_contract.py`：`PRODUCTION_MIN_EDGE_BPS = 22.0`，
  `PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0`。
- `strategy_candidate.py::certify_candidate()`：net CI lower >= 22 bps、samples >= 50、
  net_edge > 0。
- `application/promotion/contract.py`：R4 exit_evidence 要求 `venue_verified_cost`、
  `dataset_fingerprint`、`reproducibility`。
- `application/readiness/small_live_readiness.py`：`venue_cost_verified: bool = False`
  是 small-live readiness 的独立字段。

### 1.3 当前数据集事实

- 19 symbols（均 Binance USDS-M USDT perpetual）：ADA、APT、ARB、ATOM、AVAX、BCH、
  BNB、BTC、DOGE、DOT、ETH、LINK、LTC、NEAR、OP、SOL、SUI、UNI、XRP。
- funding：`data/phase10c/funding/manifest.json`，2025-01-01 → 2026-08-21，
  每 symbol 1792 行，source=`binance_fapi_fundingRate`（真实）。
- `tests/test_r0_data_audit.py`：`data/orderbook_timeseries.db` 中 `l1_snapshots`
  0 行；仓库内只有实时 binance_ws diffDepth，无历史 L1 acquisition primitive。
- immutable snapshot `data/phase10c/snapshots/r0-20260821` 已存在（manifest + SHA-256 +
  fingerprint），认证级 runner 强制 `--snapshot`。
- R3（`docs/audits/2026-08-21-r3-research-reentry-results.md`）= NO-CANDIDATE，
  best OOS CI lower = -8.74 bps << 22 bps。

---

## 2. 数据源逐项评估

### 2.1 Binance 官方历史数据（data.binance.vision）——本次审计有新的实测发现

之前 R2 审计的结论是“官方 archive 无 bookTicker”。本次重新实测后需要修正：

- **官方 archive 确实存在 `futures/um/daily/bookTicker/`**（真实 BBO，属于 A 类），
  但只有**有限窗口**：
  - 实测 HEAD：`BTCUSDT-bookTicker-2023-05-16.zip` = 200；
  - `BTCUSDT-bookTicker-2024-03-30.zip` = 200；
  - `2024-03-31` / `2024-04-01` / `2025-01-01` = 404；
  - monthly `bookTicker-2024-03.zip` = 200，`2025-01` = 404。
  - 即 **2023-05-16 → 2024-03-30**（约 10.5 个月），OP/ARB/SUI 抽样同为 200。
  - **不覆盖当前研究窗口 2025-01-01 → 2026-08-21**。
- **`futures/um/daily/bookDepth/`**：2023-01-01 起，实测至 **2026-08-20 仍存在**；
  但下载样本核实 CSV 列 =
  `timestamp,percentage,depth,notional`（距离 mid 的深度分布聚合，按百分位），
  **无 bid/ask、无 spread**。按用户分类学它既不是 A（L1），也不是 F（真实 orderbook
  snapshot），只能算“深度聚合类”，**不能用于 spread**。
- `aggTrades`（tick trade，B 类）与 klines（OHLCV，C 类）在 2025-01-01 均存在，
  但不能作为 spread 证据。
- spot 侧 bookTicker 同样 404。

结论：Binance 官方免费 archive 提供**真实历史 L1 但窗口错位**（2023-05 → 2024-03），
可作辅助验证样本或 future-window 交叉验证，不能单独满足当前 2025-2026 窗口的
venue-cost 证据。

### 2.2 Tardis.dev（PRIMARY，强候选）

已核实（官方文档 + API 元数据）：

- `binance-futures` = Binance USDS-M Futures；官方文档：
  “historical data for all its instruments is available since **2019-11-17**”；
  API 显示 `btcusdt` perpetual `availableSince=2019-11-17T00:00:00Z`。
- 归一化数据类型 `book_ticker`（best bid/ask，来自交易所原生 WS BBO 通道；
  Binance 侧即 `bookTicker` 流），区别于由 L2 重建的 `quote`。
  - 关键优势：book_ticker 是**独立流**，可从任意时点 replay，不依赖初始 snapshot，
    天然适合 probe-timestamp 查询。
- CSV 数据集按 exchange/data type/symbol 分日提供；raw replay（HTTP API /
  tardis-machine）提供 exchange-native 原始消息。
- timestamps：Tardis 采集时钟 100ns 精度；exchange 原生字段原样保留。
- 覆盖：Perpetuals 数据计划包含 Binance USDS-M 全部 perpetual（含生存偏差免疫：
  已下架/改名合约也在）。
- 19 个目标 symbol 均在 2025-01-01 前上市（最新为 SUI 2023-05-03），因此
  **整个 2025-01 → 2026-08 窗口理论上全覆盖**，逐日/逐 symbol 需采购后做覆盖审计。
- 许可/窗口：Business yearly = 全部历史；Academic/Solo/Professional yearly = 4 年；
  quarterly = 12 个月；monthly = 4 个月。4 年窗口足以覆盖 2025-2026。
- 成本：未取得官方正式报价（需询价）；第三方信息最低约 $300/月级别，**报告标注为
  未证实线索**。
- 缺陷/注意事项：
  - Tardis 记录的是交易所 WS 实际发布内容（“as-is”），含断连、乱序、瞬时 crossed
    book 等真实行为；不做事后修正；
  - 每日 00:00 UTC 重订阅会带来微小 gap（book_ticker 独立流无 snapshot 依赖，
    影响可审计）；
  - symbol 可能被交易所复用，需额外做 token 身份验证（价格区间 + 上市公告）。

### 2.3 Kaiko

- 提供 L1 tick 级 “Best bids and asks (top of book)”：全部 best bid/ask 更新，
  含 `ts_exchange`（epoch 纳秒）、exchange code、bid/ask price+size。
- Binance **spot** 覆盖确定；**Binance Futures 覆盖需商务确认**（厂商材料称覆盖
  100+ 衍生品/现货交易所，但未逐 symbol 验证）。
- 属于企业级付费数据，成本高；可询价/试用 API。

### 2.4 Coin Metrics

- `market-quotes`（真 BBO，bid/ask price+size）与 `market-orderbooks`。
- 声称覆盖 Binance futures；文档中 derivatives 起始日期被截断，需逐资产确认
  （疑似 2021-2023 段存在 gap）。
- tick 级 market-quotes 大概率属于 Market Data Pro 付费层；社区版是否含需确认。

### 2.5 Amberdata

- `markets/futures/order-book-snapshots/{instrument}`：**历史 orderbook snapshot**
  （F 类，示例为 Binance `BTCUSD_PERP`），含多档 bid/ask、`exchangeTimestamp`(ms)、
  sequence。
- 快照含真实 bid/ask，**某一时刻的真实 spread 可算**；能否命中每个 probe timestamp
  取决于快照频率/覆盖（通常非事件级）。
- API 单次请求最大 18 个月时间范围；需 key/订阅。

### 2.6 CoinAPI

- REST 历史 orderbook：L2 snapshot top-20 bids/asks（2×20），T+1，
  归一化符号如 `BINANCE_PERP_BTC_USDT`。
- 文档明确 REST snapshots 不是 raw event stream、无法 tick-perfect 重建，
  因此**不是 A 类事件级 L1**；但 top-20 的 best bid/ask 可算出**快照级真实 spread**。
- Flat Files 才有 full-depth 事件级重建；逐 symbol 起止日期需询证。

### 2.7 CryptoCompare / CoinDesk

- 有 order book / 历史 L1，但 bulk/flat-file/深度历史基本为 enterprise-only；
  公开 API 覆盖有限，需商务洽谈。

### 2.8 其他（列为 remaining 待询，不做深挖）

- Dune（无 Binance L1）；Blockchain.com、Lumino、Tensorchord 等第三方采集服务；
  Bybit/OKX 自营数据（**不可证明 Binance venue identity**）；
  TickSmith、Crux 等企业采集商。

---

## 3. 数据源分类表（按用户定义 A-G）

| 类别 | 定义 | 谁满足 |
|---|---|---|
| A | 真正历史 L1（tick 级 BBO） | **Tardis book_ticker（2019-11-17 起）**；
Kaiko L1；Coin Metrics market-quotes；Binance 官方 archive bookTicker
（仅 2023-05-16 → 2024-03-30） |
| B | tick trade data | Binance 官方 aggTrades；Tardis trades |
| C | OHLCV | Binance 官方 klines；Tardis 可本地聚合 |
| D | estimated spread | **不可接受**（本报告一律不使用） |
| E | reconstructed spread | **不可接受**（本报告一律不使用） |
| F | orderbook snapshot | Amberdata futures order-book snapshots；
CoinAPI REST top-20（快照级）；Tardis book_snapshot |
| G | orderbook event stream | Tardis depth（L2 增量）；Binance 官方 bookDepth
（实为深度百分位聚合，**无 bid/ask**，连 F 都算不上） |

关键纪律：**B/C/D/E/G 一律不得冒充 A**；spread 只能来自真实 bid/ask。

---

## 4. Certification Contract 第一性原理分析

### 4.1 contract 的真实证据要求

以代码为准（`venue_cost_verified_from_provider`），contract 的语义是：

> 对**每一个认证 probe timestamp**，provider 必须返回真实 spread（非 None），
> 否则 `venue_verified=False` → `cost_complete=False` → 认证 fail-closed。

对照用户提出的四种解读：

1. **整个研究窗口都有历史 L1** —— 不是 contract 的字面要求；contract 是
   probe-based，不是全窗口逐 tick 覆盖。
2. **Candidate evaluation window 有足够 L1** —— **最接近代码语义**：probe 应来自
   candidate 评估窗口（即 2025-01-01 → 2026-08-21 冻结快照窗口）。
3. **独立真实 venue cost validation sample** —— 部分成立：probe 列表就是独立验证
   样本；但样本必须取自评估窗口（evidence 链绑定 dataset fingerprint），不能是
   无关窗口。
4. **每个 research cell 做真实 spread reconstruction** —— **不是当前代码要求**；
   只有把 contract 重新解读为“全量逐 tick 重建”才需要（Tardis 仍可满足，但成本与
   数据量显著上升）。

结论：**当前 contract 的证据要求介于 (2)+(3) 之间，且 Tardis book_ticker 完全可满足。
真正的结构性缺口不是“没有数据源”，而是：**

- contract/code 未定义 **probe_ts 抽样协议**（数量、间距、symbol 覆盖、缺失容忍、
  时间对齐、fail-closed 阈值）；
- 认证 runner（wave2d 等）**未接线** `venue_cost_verified_from_provider`，
  `venue_verified` 目前是硬编码 `False`；
- 19-symbol 逐日覆盖与 token 身份验证须在采购后执行，作为 evidence 的一部分。

### 4.2 对 22 bps / venue gate 的影响

- 本审计**不改动** 22 bps、`venue_cost_verified_from_provider`、R4 exit_evidence、
  readiness 字段等任何 gate 语义；
- 真实 L1 接入后，唯一验证链
  `MicrostructureStore → StoreSpreadProvider → venue_cost_verified_from_provider`
  **无需修改即可返回 True**（前提：每个 probe 都能命中真实 spread）。

---

## 5. 长期自采方案（Self-Collection）

### 5.1 可行性结论

- 自采**完全可行**，能形成 immutable snapshot；
- 但**无法回填历史**：今天（2026-08-21）开始采集，最早只能积累 2026-08-21 之后的数据；
- 若认证仍绑定 2025-2026 冻结窗口，自采**不能**服务该窗口；只服务未来重新定义的研究
  窗口。

### 5.2 参数估算

- 目标窗口量级：19 symbols × 598 天（2025-01-01 → 2026-08-21）。
- Certification 门槛：≥50 有效 OOS samples；实际需更多 OOS trades 及每个 symbol
  覆盖足够 probe timestamps。
- bookTicker 事件频率：BTC 约 1-10 msg/s 量级（Binance 原生 BBO 每次最优价变化都发）；
  19 symbols 聚合约数万~数十万事件/天。
- 数据量：Binance 官方 archive 单日 BTC bookTicker zip 实测约 50-500 MB
  （2023-05-16 = 53 MB；2024-02-29 = 474 MB）；19 symbols × 598 天压缩后粗估
  **数百 GB ~ 1+ TB**（取决于 alt 活跃度），需采购后按实际行数审计。
- 字段：`symbol, exchange_ts_ms(E), best_bid, best_ask, bid_qty, ask_qty,
  receive_ts`；建议另存 `U/u` sequence 用于去重/乱序校验。
- bookTicker 足够算真实 spread；**depth 非必需**；若未来要 impact/深度模型，
  另采 diffDepth + 重建。
- 采样策略：bookTicker 是事件流，**事件级全录**（不下采样）；另按需落
  1s/10s/1m 快照用于 probe 查询。
- 存储：按 day/symbol 分片 parquet/CSV + manifest；每月 SHA-256 manifest；
  只进不删 / 对象存储 WORM；symbol identity 校验（防交易所复用）。
- QA：bid<ask、bid/ask>0、ts 单调性、无静默 gap（事件计数 + 心跳）、缺失审计表。

### 5.3 最短时长

- 若未来认证允许“未来窗口”，建议连续采集 ≥12 个月、稳健 ≥24 个月再作认证级评估；
- 若仍要求与既有 2025-2026 funding/OOS 窗口对齐，自采最早在 2027 年后才有可比历史。

---

## 6. 最终结论与推荐路线

### 6.1 五选结论

- **A. 有可直接购买/获取的数据源**：**Tardis.dev**（Binance USDS-M `book_ticker`，
  2019-11-17 起，真实历史 L1，Perpetuals 计划；Business 全历史 / Solo-Pro 4 年
  均覆盖 2025-2026）。另：Binance 官方 archive bookTicker 免费但只覆盖
  2023-05-16 → 2024-03-30，窗口错位。
- **B. 可行但昂贵**：Kaiko L1、Coin Metrics market-quotes、CoinAPI Flat Files
  （或 REST top-20 快照级）、Amberdata futures orderbook snapshots（F 类快照级）、
  CryptoCompare enterprise。
- **C. 只能自采**：未来窗口的事件级 L1（历史窗口无法回填）。
- **D. 结构性结论**：**“历史 L1 不可得”不成立**——Tardis 可提供 2020+ 的真实历史
  L1；真正的缺口是 contract 的 probe 抽样协议未定义、runner 未接线 provider、
  以及采购后的逐 symbol/逐日覆盖审计。若未来把 contract 解读为“每个 cell 全 tick
  重建”，Tardis 全量 archive 仍可满足，但成本显著更高。

### 6.2 推荐路线

```
PRIMARY    Tardis.dev Derivatives/Perpetuals 计划
           （Business yearly 全历史，或 Solo/Pro yearly 4 年窗口已够 2025-2026）
           下载 book_ticker CSV → MicrostructureStore ingest →
           StoreSpreadProvider → venue_cost_verified_from_provider → 新 immutable snapshot

BACKUP     Coin Metrics market-quotes（若社区版可用）或 Kaiko L1；
           CoinAPI Flat Files 作为预算替代（事件级重建）；
           Amberdata 仅作为快照级交叉验证

LONG-TERM  自采 bookTicker 事件流 + 1s/10s 快照 + manifest + WORM 存储
           （不能回填 2025-2026，服务未来认证窗口）
```

### 6.3 采购后必须完成的证据审计（不属于本 Wave，需单独执行）

1. 19 symbols × 每日 book_ticker 文件存在性与行数审计（缺失率）；
2. timestamp 对齐与 gap 审计（每日 UTC 重订阅、断连）；
3. token 身份验证（价格区间 + 上市公告，防 symbol 复用）；
4. probe 抽样协议落地（数量、间距、symbol 覆盖、缺失容忍、fail-closed）；
5. runner 接线（把 `venue_verified` 从硬编码 False 改为 provider 输出）；
6. 新 immutable snapshot（manifest + SHA-256 + fingerprint + L1 coverage 字段）；
7. expected vs realized TCA 闭环（spread 入 attribution，UNKNOWN 继续 fail-closed）。

---

## 7. 结构性风险与未决问题

1. **probe 抽样协议未定义**：contract 只接受 `probe_ts_ms` 列表，但没有规定如何生成
   （数量、间距、按 symbol 覆盖、缺失容忍、时间对齐）——这是最需要先做的治理决定，
   且**不需要修改 contract**（属于协议定义）。
2. **runner 未接线 provider**：`venue_cost_verified` 在 wave2d 中硬编码 False；
   接入真实数据时需修改 runner（未来 Wave，本报告未改代码）。
3. **覆盖审计成本**：19 symbols × 598 天 × 事件级 BBO 的数据量与校验工作量很大，
   需预算与批次下载策略。
4. **许可/商业用途**：Tardis/Kaiko/Coin Metrics 的 license 是否允许研究+交易场景、
   redistribution、下游存储，需采购前确认。
5. **venue identity**：Tardis/官方 archive 均自称 Binance USDS-M；证据链需含
   provider 身份 + 采集方式 + 符号映射，不能仅凭厂商自述。
6. **impact 假设**：spread 只是 TCA 的一部分；impact/slippage 的 source 必须显式记录，
  不能把“有真实 spread”误当作“所有成本都已真实”。
7. **contract 解读分歧**：若未来被解释为“每个 research cell 全 tick 重建 spread”，
   数据量与成本显著上升（Tardis 仍可满足）——这是 governance 解读决策，不是代码修改。

---

## 8. 合规确认（本 Wave 未做任何被禁止的事）

- 未修改任何代码、`production_contract.py`、`strategy_candidate.py`、22 bps、
  Certification / Risk / Safety / HITL / venue gate；
- 未产生 Candidate、未运行 Paper/Shadow/Demo/Testnet/Mainnet；
- 未把 UNKNOWN 转 0、未使用 high-low/ATR/固定 spread/估算 spread 代理；
- 未下载真实 L1 入库（仅对公开 archive 做了 HEAD/极小样本探测，未写入仓库数据）；
- 未修改交易凭据。

本审计后状态不变：

```
L1_STATUS             = DATA_INSUFFICIENT
VENUE_COST_VERIFIED   = FALSE
RESEARCH_REENTRY      = BLOCKED_BY_EXTERNAL_DATA（但 blocker 已可操作：采购 Tardis）
CERTIFIED_CANDIDATE   = NONE
REAL_TRADING          = NO
```
