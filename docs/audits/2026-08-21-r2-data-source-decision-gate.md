# R2 Data Source Decision Gate — Binance Venue First（只读审计）

日期：2026-08-21
基线 HEAD：`a7ec991`
性质：**只读审计**，仅新增本报告；不修改任何 production code / contract / strategy /
risk / safety / HITL / execution / data store / credentials；不购买、不输入 API key、
不调用需授权的商业接口、不下载真实 L1；不推进 R3-R7。

最高约束：**SigForge 最终真实交易 venue = Binance USDS-M Futures**，因此认证级历史
L1 / venue-cost / TCA 数据必须优先来自同一 Binance venue，且 Binance 官方渠道优先于
第三方。

---

## 0. 结论摘要（先给答案）

1. **Binance 官方公开渠道无法满足当前 Certification 对 2025-01-01 → 2026-08-21 窗口的
   历史 L1 需求**：官方 archive 的 `bookTicker`（真实 BBO）仅覆盖
   **2023-05-16 → 2024-03-30**（本次实测 2024-03-31 起全部 404）；其余官方渠道为
   深度聚合（无 bid/ask）、tick trades、OHLCV，均不是 L1。
2. **Tardis `binance-futures` `book_ticker` 是当前最佳第三方**：对应 Binance USDS-M
   Futures 原生 BBO 通道，2019-11-17 起覆盖全部 instruments（含 19 个目标 symbol 的
   2025-2026 窗口，原则成立）。
3. **不建议现在就购买 Tardis**：购买是外部资金/授权动作；必须先由人工确认 Tardis
   官方报价、entitlement、license（research/trading/retention/redistribution）与存储
   方案，本审计只把决策收敛到“Tardis = 推荐的第三方 PRIMARY”。
4. 结论优先级：
   **PRIMARY = Tardis book_ticker（Binance USDS-M，第三方）**
   → **BACKUP-1 = Coin Metrics market-quotes（NEEDS_VENDOR_CONFIRMATION）**
   → **BACKUP-2 = Kaiko L1 / CoinAPI Flat Files（NEEDS_VENDOR_CONFIRMATION）**
   → **LONG-TERM = 自采 bookTicker 事件流（仅未来窗口，无法回填）**
   辅助：Binance 官方 archive bookTicker（免费、真实 venue、窗口错位，仅作交叉验证）。

---

## 1. 当前代码事实：Certification 对 L1 的真实需求

### 1.1 关键代码（均已在 HEAD `a7ec991` 实读）

- `research/governance.py::venue_cost_verified_from_provider(provider, symbol,
  probe_ts_ms)`：**对每一个 probe timestamp，provider 返回非 None spread 才 True**；
  provider None / probe 空 / 任一 None → False（fail-closed）。
- `research/microstructure.py`：`MicrostructureStore.l1_snapshots(symbol, ts_ms,
  best_bid, best_ask, spread_bps, source)`，PK=(symbol, ts_ms)；
  `StoreSpreadProvider.spread_bps` 用 `latest <= ts_ms`（无未来泄漏），absent → None；
  `validate_row` 拒绝 bid<=0 / ask<=0 / ask<=bid。
- `research/wave2d.py::run_wave2d_cell`：已接线 provider + probe manifest；dataset
  symbol 缺 probe 或任一 probe None → `venue_cost_verified=False`，reasons 为
  `SPREAD_UNKNOWN_FAIL_CLOSED`；通过则 `VENUE_COST_VERIFIED`。
- `research/l1_acquisition.py`：`generate_probe_manifest`（seed 绑定 dataset
  fingerprint；默认 3 probes/symbol × 19 = 57 ≥ 50 sample gate；整秒对齐；最后 stratum
  强制落在 OOS 窗口；`missing_tolerance="none"`）；`coverage_audit`（逐 symbol × 逐日
  存在性/行数/单调性/重复/crossed/gap）；`build_acquisition_manifest`（逐文件
  SHA-256，不记录 secret）。
- `research/governance.py`：`evidence_identity` payload 已含 `dataset_fingerprint`；
  governance block 记录 `snapshot_manifest_id` / `probe_manifest_id` / `l1_snapshot_id` /
  `cost_complete = venue_verified and cost_bps is not None`。
- `alpha/production_contract.py`：`PRODUCTION_MIN_EDGE_BPS=22.0`、
  `PRODUCTION_CONSERVATIVE_TCA_BPS=17.0`（未改）。
- `alpha/trade_attribution.py`：`total_cost` 在 fee/funding/slippage 任一 UNKNOWN 时为
  None（UNKNOWN 永不转 0）；`cost_complete` 需 fee/slippage/funding/spread 全已知。
- `application/promotion/contract.py`：R4 exit_evidence 要求 `venue_verified_cost`、
  `dataset_fingerprint`、`reproducibility`。
- snapshot `data/phase10c/snapshots/r0-20260821`：datasets = panel_19x4h /
  sol_1h_funding / sol_1h_klines，**无 L1 数据集**（fingerprint 1548cbfb…）；旧 snapshot
  不得作为认证级 L1 研究数据源。

### 1.2 A. Certification 到底需要什么？

**答案：既不是 (1) 全研究窗口逐 tick L1，也不是 (4) 每个 research cell 全 tick 重建；
而是 (3) 独立 probe-based venue-cost validation，且 probe 必须取自 Candidate
evaluation window。**

- contract 代码只接受 `probe_ts_ms` 列表；对每个 probe 要求真实 spread 非 None。
- probe 协议（已实现）把 probe 绑定 dataset fingerprint，并强制落在评估窗口内
  （含 OOS 部分）。
- 因此“全窗口逐 tick L1”不是 contract 的字面要求；真正要求是“**每一个认证 probe
  都能用同一 Binance venue 的真实 bid/ask 回答**”。

### 1.3 B. probe 的最小真实数据要求

- 每个 probe：store 中该 symbol 存在 `ts_ms <= probe_ts` 的真实 quote 行
  （bid>0、ask>0、ask>bid），即 `provider.spread_bps(...) != None`。
- 时间对齐：`latest <= ts` 查找天然无未来泄漏；匹配 quote 的 `matched_ts` /
  `staleness_ms` 作为 evidence 记录（不是额外 gate）。
- 数量：协议默认 `max(1, ceil(50/19)) = 3/symbol`（共 57 ≥ 50），这是由 certification
  sample gate 推导的结构性下限；**不得机械假设 57 永远足够**——coverage audit 必须
  逐 symbol × 逐日通过，且任一 probe 缺失即 fail-closed。
- 缺失容忍：`missing_tolerance="none"`。

### 1.4 C. 当前代码是否已具备真实 provider 接入后的认证级验证能力？

**是。** `MicrostructureStore → StoreSpreadProvider → venue_cost_verified_from_provider`
链路完整；`wave2d` 已接线；probe 协议已实现；snapshot 已支持 L1-inclusive 扩展；
targeted + integration + adversarial 回归（122 项）在 `a7ec991` 通过。缺的只有：
真实凭据、真实数据、存储——即外部前置条件，不是代码。

---

## 2. Binance 官方数据源系统性审计

目标窗口 2025-01-01 → 2026-08-21；universe = 19 symbols（ADA/APT/ARB/ATOM/AVAX/BCH/
BNB/BTC/DOGE/DOT/ETH/LINK/LTC/NEAR/OP/SOL/SUI/UNI/XRP，来自
`data/phase10c/funding/manifest.json`，均 Binance USDS-M USDT perpetual）。

| 官方渠道 | 真实 Binance venue | L1/BBO | tick 级 | 19 symbols | 2025-26 覆盖 | bid/ask 真实 | 可用于 probe | immutable snapshot | provenance 可审计 | 缺口 | 账户/付费 | 当前可获取 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| data.binance.vision `futures/um/daily\|monthly/bookTicker` | ✅ | ✅ 原生 BBO | ✅ 每次最优价变化 | ✅（抽查 BTC/SUI/OP/ARB 一致） | ❌ **仅 2023-05-16 → 2024-03-30**（实测 2024-03-31 起 404） | ✅ | 仅该窗口 | ✅ | ✅（S3 + CHECKSUM + SHA-256） | 2025-2026 整窗口缺失 | 免费/无需账户 | ✅ 公开 |
| data.binance.vision `bookDepth` | ✅ | ❌ 深度百分位聚合 | ❌ | ✅ | ✅（实测至 2026-08-20） | ❌（列 = timestamp,percentage,depth,notional） | ❌ | ❌ | ✅ | 无 bid/ask | 免费 | ✅ |
| data.binance.vision `aggTrades` | ✅ | ❌ tick trade（B 类） | ✅ 成交级 | ✅ | ✅（2025-01-01 实测 200） | ❌ | ❌ | ❌ | ✅ | 无 bid/ask | 免费 | ✅ |
| data.binance.vision `klines` | ✅ | ❌ OHLCV（C 类） | ❌ | ✅ | ✅ | ❌ | ❌ | ❌ | ✅ | 无 bid/ask | 免费 | ✅ |
| 官方 Futures REST API | ✅ | ❌ | ❌ | ✅ | ❌（klines/aggTrades/funding/markPrice/premiumIndex/openInterest/depth 均无历史 BBO；depth 仅当前快照） | ❌ | ❌ | ❌ | ✅ | 无历史 BBO | 免费/限频 | ✅（仅实时/近端数据） |
| 官方 WebSocket | ✅ | ✅ 实时 bookTicker | ✅ | ✅ | ❌ 无官方历史回放/归档 | ✅（实时） | ❌（历史不可取） | ❌ | ✅（实时采集可自证） | 需自行从今日起采集 | 免费 | ✅（仅实时） |
| 官方企业级历史 L1 数据产品 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | **NEEDS_VENDOR_CONFIRMATION**（Binance 未公开此类产品） | 需商务 | 未知 |

### 2.1 分类判定

- **真正 L1/BBO**：官方 archive `bookTicker`（窗口错位）；官方 WS `bookTicker`（仅实时）。
- **L2 snapshot / L2 event stream**：官方无历史；实时 depth 快照存在。
- **depth aggregation**：官方 archive `bookDepth`（无 bid/ask，连 L2 snapshot 都不算）。
- **trades**：`aggTrades`（B 类）。
- **OHLCV**：`klines`（C 类）。
- **estimated/reconstructed spread**：官方渠道无此形态；本审计一律不使用。

### 2.2 结论

**Binance 官方公开渠道不存在满足 2025-01 → 2026-08 认证 L1 的路线。** 官方 `bookTicker`
是真实 Binance BBO（venue 身份与 provenance 完美），但窗口错位，只能作为辅助/交叉验证
样本；唯一变数是“Binance 未公开的企业级历史 L1 产品”，须商务确认（标记 UNKNOWN）。

---

## 3. Tardis Feasibility（公开资料 + 当前代码层面，不购买/不认证/不下载）

| 维度 | 事实 / 结论 |
|---|---|
| venue identity | `binance-futures` = Binance USDS-M Futures；官方文档：
“historical data for all its instruments is available since 2019-11-17”；API 元数据
`btcusdt` perpetual `availableSince=2019-11-17T00:00:00Z` |
| book_ticker 来源 | 交易所**原生 BBO**（Binance `bookTicker` WS 通道），区别于由 L2
重建的 `quote`；独立流，可从任意时点 replay，不依赖初始 snapshot |
| 2025-01-01 → 2026-08-21 覆盖 | 原则 ✅（2019-11-17 起全 instrument；19 symbols 均在
2025-01-01 前上市，最新为 SUI 2023-05-03）；逐日实际覆盖**采购后 audit** |
| 19 symbols | ✅（Perpetuals 计划含全部 USDS-M perpetual，生存偏差免疫） |
| symbol reuse 风险 | Tardis 原样透传交易所 symbol；需 token 身份验证（价格区间 +
上市公告）。2025-2026 窗口内 19 个 symbol 连续上市，风险低但仍须审计 |
| timestamp / alignment | CSV：exchange `timestamp`（µs epoch）+ `local_timestamp`
（采集时钟 100ns）；store 为 ms 分辨率，可满足 probe alignment；staleness 可计算 |
| raw vs normalized | CSV 为归一化（列已确认：symbol,timestamp,local_timestamp,
ask_amount,ask_price,bid_price,bid_amount）；raw replay（HTTP/tardis-machine）保留
exchange-native 原始消息；两者均可入 evidence |
| provenance 进 evidence chain | ✅：`source="tardis:binance-futures:book_ticker"`、
逐文件 SHA-256、provider/venue 字段、可绑定 dataset fingerprint |
| license（research/trading/retention/redistribution） | **UNKNOWN**，需官方确认 |
| 官方价格 | **UNKNOWN**，需官方报价（不使用第三方报价冒充） |
| 缺口/风险 | 每日 00:00 UTC 重订阅微 gap；WS 发布内容“as-is”不做事后修正；数据量
大（单日 BTC zip 实测约 50–500 MB）→ 存储需另计 |

### 3.1 结论

**Tardis 足以作为 Binance 官方数据缺失时的认证级 PRIMARY（第三方）。** 它是 Binance
venue-native 的真实历史 BBO，覆盖窗口与 universe，provenance 可审计，与当前
`MicrostructureStore → StoreSpreadProvider → venue_cost_verified_from_provider`
链路直接兼容。采购前必须人工确认：官方报价、entitlement（exchange/market/data
type/window/symbols）、license 条款。

---

## 4. 替代供应商评估（核心问题，未证实的项目一律 NEEDS_VENDOR_CONFIRMATION）

| 供应商 | Binance USDS-M Futures | 真实 L1/BBO | tick/event 级 | 19 symbols | 2025-26 | 可审计 provenance | 认证适配 | license/商业用途 | 成本 | 待确认 |
|---|---|---|---|---|---|---|---|---|---|---|
| Kaiko | Binance **spot** 确定；futures 需确认 | ✅ top-of-book tick（ts_exchange 纳秒） | ✅ | 未知 | 未知 | 需评估（含 exchange code + ts） | 潜在 ✅ | 企业级付费；条款需确认 | UNKNOWN（需报价） | futures 覆盖、symbol、窗口 |
| Coin Metrics | 声称含 Binance futures | ✅ market-quotes BBO | ✅ | 未知 | 文档起止被截断，疑似 gap | 需评估 | 潜在 ✅ | Market Data Pro；条款需确认 | UNKNOWN | futures 逐 symbol、窗口、起始日期 |
| CoinAPI | 归一化 BINANCE_PERP_*；futures 需确认 | REST = top-20 快照（快照级）；Flat Files = full-depth 事件 | REST ❌；Flat Files ✅ | 未知 | 逐 symbol 需询证 | 需评估 | 快照级只能作 BACKUP（若接受快照级 probe）；Flat Files 可事件级 | 需确认 | UNKNOWN | futures、symbol、窗口、Flat Files 起止 |
| Amberdata | 有 Binance futures orderbook snapshots 示例 | ❌ 快照级（F 类） | ❌ | 未知 | 单请求 ≤18 个月 | 需评估 | 仅交叉验证 | 需确认 | UNKNOWN | 覆盖频率、逐 symbol、窗口 |
| CryptoCompare / CoinDesk | 未知 | 有 order book / L1 但 bulk 基本 enterprise-only | 未知 | 未知 | 未知 | 未知 | 未知 | 需商务 | UNKNOWN | 全部 |

注：任何供应商都必须先证明“Binance USDS-M Futures + 19 symbols + 2025-01-01 →
2026-08-21 + 真实 bid/ask”，否则不采信“支持 Binance”的笼统声明。

---

## 5. Data Source Decision Matrix

| Source | Venue Match | L1/BBO | Tick Level | 19 Symbols | 2025-26 Coverage | Provenance | Certification Fit | Cost | Access | Confidence |
|---|---|---|---|---|---|---|---|---|---|---|
| Binance 官方 archive bookTicker | ✅ 原生 | ✅ | ✅ | ✅ | ❌ 窗口错位（2023-05→2024-03） | ✅ 高 | ❌ 本窗口 | 免费 | 公开 | 高（窗口缺陷已实测） |
| Binance 官方 bookDepth | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ | ❌ | 免费 | 公开 | 高（非 L1 已实测） |
| Tardis book_ticker | ✅ 原生 BBO | ✅ | ✅ | ✅ | ✅（原则） | ✅ | ✅（首选第三方） | UNKNOWN | 需订阅/凭据 | 高（采购后逐日审计） |
| Kaiko L1 | 待确认 | ✅ | ✅ | 待确认 | 待确认 | 待确认 | 潜在 | UNKNOWN | 付费 | 中低 |
| Coin Metrics market-quotes | 待确认 | ✅ | ✅ | 待确认 | 待确认 | 待确认 | 潜在 | UNKNOWN | 付费 | 中低 |
| CoinAPI Flat Files | 待确认 | ✅（事件级重建） | ✅ | 待确认 | 待确认 | 待确认 | 潜在 BACKUP | UNKNOWN | 付费 | 中低 |
| CoinAPI REST top-20 | 待确认 | 快照级 | ❌ | 待确认 | 待确认 | 待确认 | 仅快照级 BACKUP | UNKNOWN | 付费 | 低 |
| Amberdata snapshots | 待确认 | 快照级 | ❌ | 待确认 | 待确认 | 待确认 | 交叉验证 | UNKNOWN | 付费 | 低 |
| CryptoCompare | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | UNKNOWN | 商务 | 低 |
| 自采 bookTicker | ✅ 原生 | ✅ | ✅ | ✅ | ❌ 只能未来窗口 | ✅（自证） | 未来窗口可认证 | 工程+存储成本 | 自建 | 中（无法回填） |

### 5.1 严格排序（按 venue identity → 真实性 → 可审计性 → 覆盖 → provenance → 成本）

1. **PRIMARY**：Tardis `binance-futures` `book_ticker`（Binance 原生 BBO、2019-11-17+、
   19 symbols、raw+normalized、可审计；成本待官方报价）。
2. **BACKUP-1**：Coin Metrics `market-quotes`（若确认 Binance USDS-M futures + 窗口 +
   symbol）。
3. **BACKUP-2**：Kaiko L1（若确认 futures 覆盖）；或 CoinAPI Flat Files（事件级，若
   确认起止）。
4. **LONG-TERM SELF-COLLECTION**：自采 bookTicker 事件流 + 日快照 + manifest/WORM
   （仅服务未来重新定义的研究窗口；无法回填 2025-2026）。
5. **辅助（非认证）**：Binance 官方 archive bookTicker 作为真实 venue 交叉验证样本。

---

## 6. Binance First 决策树

```
Binance Official
   │
   ├── 满足 Certification？  →  NO（bookTicker 仅 2023-05-16→2024-03-30；
   │                            无其他官方历史 BBO；企业级产品 UNKNOWN）
   │
   ▼
Tardis Binance Futures（binance-futures, book_ticker）
   │
   ├── 满足？  →  YES（venue-native BBO、2019-11-17+、19 symbols、可审计）
   │              →  PRIMARY（第三方）— 采购前需官方报价/entitlement/license 确认
   │
   └── 不满足（如 license/价格/覆盖审计失败）
         │
         ▼
      Kaiko（L1 tick）→ 需确认 Binance USDS-M Futures 覆盖
         │
         ▼
      Coin Metrics market-quotes / CoinAPI Flat Files / Amberdata（逐级降级，
      每个都需 NEEDS_VENDOR_CONFIRMATION；快照级仅作 BACKUP/交叉验证）
```

说明：本决策树**没有预设 Tardis 胜出**——Tardis 能胜出是因为公开资料证明它满足
venue identity + 真实性 + 可审计性 + 覆盖；若其 license/价格/采购后覆盖审计任一不满足，
则按树降级。

---

## 7. Provider-neutral 架构评估（只读，只记录建议）

### 7.1 当前实现是否过度绑定 Tardis？

**没有整体过度绑定。** 分层如下：

- **provider-neutral（与数据源无关）**：`MicrostructureStore` / `StoreSpreadProvider` /
  `venue_cost_verified_from_provider` / probe 协议 / coverage audit / immutable
  snapshot（逐文件 SHA-256）/ evidence identity / TCA / risk-safety-HITL。
- **Tardis 特定耦合（仅 acquisition 前端）**：`TARDIS_DATASETS_BASE`、
  `TARDIS_EXCHANGE=binance-futures`、`TARDIS_BOOK_TICKER`、URL 构造、
  `download_tardis_book_ticker`、CSV 列名（`BOOK_TICKER_FIELDS`）、`source` 值
  `tardis:binance-futures:book_ticker`。

### 7.2 若未来 PRIMARY 改为 Binance 官方，改动范围

只需新增一个 acquisition adapter：把官方文件/接口映射到同一行 schema
（symbol, ts_ms, best_bid, best_ask, source），并复用现有 ingest/audit/probe/verify。
**certification gate、venue_cost_verified_from_provider、evidence identity、immutable
snapshot、TCA、risk/safety/HITL 全部无需改动。**

### 7.3 建议（记录，不修改代码）

1. 定义 provider-neutral `BookTickerAcquirer` 协议（`acquire(symbol, day) -> rows` +
   `source_id`），Tardis 与未来 Binance 官方各为实现；
2. 将 CSV 列映射做成 per-source 显式映射（Tardis schema 与未来 Binance schema 不同）；
3. 在 acquisition manifest 中强化 provider/venue identity（现有 `provider`/`venue`
   字段已具备，扩展字段名即可）；
4. 保持 `l1_snapshots.source` 作为 venue-proof 关键字段。

---

## 8. 最终结论（8 个明确回答）

1. **现在是否应该购买 Tardis？** → **不立即购买。** 决策已收敛到“Tardis 是推荐的第三方
   PRIMARY”，但购买是外部资金/授权动作，必须先由人工批准并取得官方报价、entitlement
   确认与 license 确认；本 Wave 未购买。
2. **Binance 官方是否存在满足当前 Certification 的可行历史 L1 路线？** → **公开渠道：
   不存在。** 官方 archive bookTicker 窗口错位（2023-05-16 → 2024-03-30）；其余为深度
   聚合/交易/OHLCV。唯一变数：未公开的企业级历史 BBO 产品 → NEEDS_VENDOR_CONFIRMATION。
3. **如果 Binance 官方不能满足，Tardis 是否是最佳第三方？** → **是（基于公开资料）**：
   Binance venue-native BBO、2019-11-17+、19 symbols、raw+normalized、可审计；优于
   Kaiko/Coin Metrics/CoinAPI/Amberdata（后者或需 futures 确认、或仅快照级）。
4. **如果 Tardis 不是最佳，谁是？** → Coin Metrics `market-quotes`（若确认 Binance
   USDS-M futures + 窗口 + symbol），其次 Kaiko L1；均为 NEEDS_VENDOR_CONFIRMATION。
5. **最终推荐数据源优先级**：PRIMARY=Tardis book_ticker；BACKUP-1=Coin Metrics；
   BACKUP-2=Kaiko / CoinAPI Flat Files；LONG-TERM=自采；辅助=Binance 官方 archive
   （交叉验证）。
6. **当前是否需要修改 R2？** → **不需要修改代码。** R2 维持
   CLOSED_WITH_EXTERNAL_DATA_BLOCKER；仅记录 provider-neutral adapter 建议。
7. **下一步是否应该进入真实 acquisition？** → **是，但以 Phase 0 重新通过为前提**：
   人工批准采购（或选定替代并获厂商确认）+ 提供凭据 + 存储就绪。
8. **下一步唯一需要人工决策/采购的是什么？** → ①批准 Tardis 订阅采购并取得官方
   报价/entitlement/license 确认（或先让 Coin Metrics/Kaiko 提供 Binance USDS-M
   futures + 19 symbols + 2025-2026 覆盖证明）；②准备 ≥300 GB 独立存储（或合法归档
   策略）。

---

## 9. 未决问题（UNKNOWN / NEEDS_VENDOR_CONFIRMATION）

1. Tardis 官方价格、entitlement（binance-futures + book_ticker + 2025-01→2026-08 +
   19 symbols）、license（research/trading/retention/redistribution）→ UNKNOWN。
2. Binance 是否存在非公开企业级历史 L1 产品 → NEEDS_VENDOR_CONFIRMATION。
3. Kaiko / Coin Metrics / CoinAPI / Amberdata 对 Binance USDS-M Futures 的逐 symbol
   与窗口覆盖 → NEEDS_VENDOR_CONFIRMATION。
4. 19 symbols × 598 天逐日文件的实际行数/体积 → 采购后首批真实下载核算（当前仅有
   BTC 单日 zip 50–500 MB 的实测参考）。
5. Tardis 逐 symbol 每日起始/结束、UTC 午夜重订阅 gap 的量化 → 采购后 coverage audit。
6. 自采方案的“未来认证窗口”时长（≥12 个月稳健 ≥24 个月）需在研究窗口重新定义后确定。

---

## 10. 下一步人工决策（唯一动作）

**批准数据采购路线并执行其一：**

- 路线 A（推荐）：批准 Tardis Perpetuals 订阅采购 → 向 Tardis 取得官方报价与
  entitlement/license 书面确认 → 提供凭据 + 存储 → 重新 Phase 0 → 真实 acquisition；
- 路线 B：不选 Tardis → 先让 Coin Metrics / Kaiko 提供“Binance USDS-M Futures +
  19 symbols + 2025-01-01 → 2026-08-21 + 真实 BBO”书面覆盖证明，再评估采购；
- 无论哪条路线，后续均须：真实下载 → coverage audit → probe → venue 验证 → 新
  L1-inclusive immutable snapshot → R3（不继承历史结果）→ 依真实 Gate 决定 R4-R7。

本 Wave 严格停止条件已满足：未购买、未配置凭据、未下载真实数据、未创建 snapshot、
未推进 R3-R7、未修改任何代码/合约/凭据。
