# Binance Historical L1 Vendor Confirmation Gate（只读审计）

日期：2026-08-21
基线 HEAD：`a7ec991`
性质：**只读 Vendor Confirmation**。不修改任何 production code / contract / strategy /
risk / safety / HITL / execution / data store / credentials；不购买、不配置凭据、不下载
商业数据、不创建 L1 snapshot、不进入 R3-R7、不制造空 commit。

最高约束：SigForge 最终交易 venue = **Binance USDS-M Futures**；认证级历史 L1 /
venue-cost / TCA 必须来自同一 Binance venue；Binance 官方优先于第三方；真实 bid/ask
优先；tick/event-level 优先于 snapshot；不得把 Binance Spot 覆盖当作 Futures 覆盖；
不得把 reconstructed / estimated spread 当作真实 L1。

---

## 0. 结论摘要（先给答案）

- **Binance 官方公开渠道：CONFIRMED_UNAVAILABLE**（对 2025-01-01 → 2026-08-21 认证
  窗口）。官方 archive `bookTicker` 已于 **2024-03-30 后停止**（GitHub
  binance/binance-public-data#372 公开确认 + 本次 HEAD 实测一致），且仅 Futures 有过；
  其余官方渠道无历史 BBO。未公开的企业级历史 L1 产品无任何公开证据，按不可得处理
  （如存在须由 Binance 商务书面告知，属“必须向销售确认”项）。
- **Tardis = PRIMARY（第三方，证据充分）**：`binance-futures` = Binance USDS-M
  Futures；`book_ticker` 为交易所原生 BBO；Perpetuals 计划含全部 USDS-M perpetual；
  yearly 计费（Solo/Pro 4 年或 Business 全历史）覆盖 2025-2026 窗口；CSV 数据集含
  book_ticker；内部研究/交易用途在 ToS 的 Permitted Use 内。
- **停在“人工采购决策 Gate”**：Tardis 为最优方案，但价格/entitlement/license 细节与
  存储方案必须先经人工批准并由 Tardis 官方书面确认；本 Wave 不采购、不配置。
- 排序：**PRIMARY = Tardis** → **BACKUP-1 = Coin Metrics market-quotes**（需确认
  Binance USDS-M futures + tick 级 + 19 symbols + 窗口）→ **BACKUP-2 = Kaiko L1**
  （需同样确认）→ **LONG-TERM = 自采 bookTicker**（仅未来窗口）；CoinAPI / Amberdata
  为第二梯队（快照级，不满足 tick-level 认证 L1，除非确认存在 tick 级产品）。

---

## 1. 判定标准（CONFIRMED / PROBABLE / NEEDS_VENDOR_CONFIRMATION / UNSUITABLE）

- **CONFIRMED**：公开一手资料（官方文档/官方仓库/实测）可证明。
- **PROBABLE**：存在强公开迹象，但缺逐项书面证据。
- **NEEDS_VENDOR_CONFIRMATION**：必须向供应商书面确认后才能采信。
- **UNSUITABLE**：数据形态或窗口/粒度不满足认证 L1 定义。

---

## 2. Binance 官方

### 2.1 data.binance.vision（实测 + 官方仓库佐证）

| 数据集 | 判定 | 证据 |
|---|---|---|
| `futures/um/daily\|monthly/bookTicker` | **真实 BBO 但 UNSUITABLE（窗口错位）** | 本次实测：BTCUSDT 2023-05-16 = 200、2024-03-30 = 200、2024-03-31 起 = 404、2025-01-01 = 404；SUI/OP/ARB 同窗口存在。GitHub `binance/binance-public-data#372`：“bookTicker data has stopped being offered… last bookTicker daily data for BTCUSDT was in March… only offered for Futures products and not Spot.” |
| `bookDepth` | **UNSUITABLE（非 L1）** | 实测列 = `timestamp,percentage,depth,notional`（深度百分位聚合），无 bid/ask。 |
| `aggTrades` | **UNSUITABLE（tick trades，非 L1）** | 2025-01-01 实测存在；无 bid/ask。 |
| `klines` | **UNSUITABLE（OHLCV，非 L1）** | 官方提供；无 bid/ask。 |

### 2.2 官方 API / WebSocket

- REST Market Data：klines / aggTrades / ticker / depth（当前快照）/ bookTicker（当前
  BBO）等，**无历史 BBO 端点**（developers.binance.com 官方文档确认）。
- WebSocket：`bookTicker` 仅实时；**无官方历史回放/归档**。

### 2.3 官方商业/企业级历史 L1 产品

- 公开检索未发现 Binance 官方出售的历史 BBO / bookTicker / market-data replay 产品
  （无官方产品页、无公开价格）。Binance.US 提供的历史下载仅为
  Candlestick/Trade/AggTrade（现货）。
- 判定：**CONFIRMED_UNAVAILABLE（公开渠道）**；未公开/未广告的企业级产品 → 无证据，
  按不可得处理，唯一例外是 Binance 商务主动书面告知存在此类产品
  （NEEDS_VENDOR_CONFIRMATION，且不得影响当前决策）。

### 2.4 结论

**Binance 官方不存在满足 2025-01-01 → 2026-08-21 认证 L1 的公开路线。** 官方
`bookTicker` 是真实 Binance venue 数据（身份与 provenance 完美），但窗口错位，只能作
交叉验证样本，不能作为认证 probe 数据源。

---

## 3. Tardis（PRIMARY 候选）

### 3.1 公开资料已确认项（CONFIRMED）

| 项目 | 证据 |
|---|---|
| venue identity | 官方文档：`binance-futures` = Binance USDS-M Futures，“historical data for all its instruments is available since 2019-11-17”；API 元数据 `btcusdt` perpetual `availableSince=2019-11-17` |
| book_ticker 真实性 | 官方文档：book_ticker 来自交易所**原生 WebSocket BBO 通道**（Binance bookTicker），区别于 L2 重建的 quote；独立流可任意时点 replay |
| 数据形态 | CSV 归一化（列：symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount；µs epoch）；raw replay（Pro/Business）保留 exchange-native 消息 |
| 19 symbols | Perpetuals 计划官方说明：“Binance USDS-M Futures: all perpetual swaps instruments”；19 个目标 symbol 均为此类且 2025-01-01 前上市（最新 SUI 2023-05-03） |
| 2025-2026 窗口覆盖所需套餐 | yearly 计费：Solo/Pro = 4 年历史；Business = 全部历史（2019-03-30 起大多数交易所）。quarterly = 12 个月、monthly = 4 个月 —— **均不足以覆盖 2025-01 → 2026-08，必须 yearly** |
| 许可（内部研究+交易） | ToS：Permitted Use = “internal business, research, educational or personal use by the Customer and Customer Users only”；服务定位为 business/professional/research/institutional 用途 |
| 再分发/转售 | 原始数据再分发/转售**禁止**（Permitted Use 仅内部；Derived Data 转售仅限 Clause 9.2 且需明示授权） |
| 订阅终止后留存 | ToS：终止/到期后“不得从产品/应用/服务中移除此前依约并入的 Data 或 Derived Data”——内部产品已并入数据可留存（**语义需书面确认**，见下） |
| API 发放 | 付费后经邮箱下发 API key；订阅存续期内有效；Solo/Pro = 1 key、Business ≤10 key；单 key 单 IP |
| 报价流程 | 官方提供 REQUEST QUOTATION / order form 报价单流程 |

### 3.2 必须向 Tardis 销售书面确认（NEEDS_VENDOR_CONFIRMATION）

1. **官方价格**：Perpetuals 计划 + yearly 的 Solo / Pro / Business 实际价格
   （当前无公开价目，不采用第三方报价）。
2. **逐 symbol 覆盖审计前提**：19 个 symbol × 2025-01-01 → 2026-08-21 每日
   `book_ticker` 文件的起止与行数（原则覆盖已确认，逐日需采购后 audit）。
3. **数据转换后写入内部 immutable snapshot 的许可**：ms 分辨率 quote store + manifests
   属“重新格式化/采样”的类原始数据（ToS 明示此类**不属于 Derived Data**），内部研究
   存储大概率允许，但“订阅终止后继续留存该类数据”需书面确认。
4. **交易用途**：明确书面确认内部 real-trading 决策链使用数据符合许可（Permitted Use
   内，但建议留痕）。
5. **entitlement 限额**：下载 ~100–300 GB 数据所需的带宽/API 限额与单 key 限制。

### 3.3 结论

**Tardis 足以作为 Binance 官方缺失时的认证级 PRIMARY（第三方）**：venue identity 与
数据真实性公开可证、窗口/套餐可覆盖、provenance 可审计、内部研究+交易用途在许可范围
内。采购前唯一缺的是官方报价与上述书面确认——这是人工采购决策 Gate。

---

## 4. 替代供应商

| 供应商 | Binance USDS-M Futures | 真实 L1/BBO | tick/event 级 | 19 symbols | 2025-2026 | provenance | license | 官方价格 | 判定 |
|---|---|---|---|---|---|---|---|---|---|
| Coin Metrics | **PROBABLE**（文档示例 market 名 `binance-BTCUSDT-future`；Market Data Feed 覆盖 30+ spot/derivatives 交易所） | PROBABLE（`/timeseries/market-quotes` BBO） | **NEEDS_VENDOR_CONFIRMATION**（粒度未证实，可能为聚合级） | NEEDS_VENDOR_CONFIRMATION | NEEDS_VENDOR_CONFIRMATION（逐 market 起始需查 catalog/market-metrics） | PROBABLE（catalog + ts） | NEEDS_VENDOR_CONFIRMATION（Market Data Feed 付费层） | UNKNOWN | **BACKUP-1 候选** |
| Kaiko | **NEEDS_VENDOR_CONFIRMATION**（spot 确定，futures 未逐项证明） | CONFIRMED 产品存在（L1 & L2：best bids/asks top-of-book，tick 级，日 CSV / REST / 云交付） | CONFIRMED（产品定义 tick 级） | NEEDS_VENDOR_CONFIRMATION | NEEDS_VENDOR_CONFIRMATION | PROBABLE | NEEDS_VENDOR_CONFIRMATION | UNKNOWN | **BACKUP-2 候选** |
| CoinAPI | PROBABLE（归一化 `BINANCE_PERP_*`） | REST = top-20 快照（快照级，**UNSUITABLE**）；Flat Files = full-depth 事件（L2 派生 quote） | REST ❌；Flat Files ✅（L2 事件级，非原生 BBO） | NEEDS_VENDOR_CONFIRMATION | NEEDS_VENDOR_CONFIRMATION | PROBABLE | NEEDS_VENDOR_CONFIRMATION | UNKNOWN | 第二梯队；原生 BBO 要求下 **UNSUITABLE**（除非 contract 接受 L2 派生 quote，此为 contract 解读问题，不在此修改） |
| Amberdata | PROBABLE（futures order-book snapshots 示例为 Binance perp） | 快照级（F 类） | ❌ | NEEDS_VENDOR_CONFIRMATION | 单请求 ≤18 个月（覆盖 20 个月需多次请求） | PROBABLE | NEEDS_VENDOR_CONFIRMATION | UNKNOWN | **UNSUITABLE**（tick-level 认证 L1；除非确认存在 tick 级产品） |
| CryptoCompare/CoinDesk | UNKNOWN | 有 order book / L1 但 bulk 基本 enterprise-only | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | **UNSUITABLE / 未证实** |

---

## 5. Decision Matrix

| Source | Venue Match | L1/BBO | Tick Level | 19 Symbols | 2025-26 Coverage | Provenance | Certification Fit | Cost | Access | Confidence |
|---|---|---|---|---|---|---|---|---|---|---|
| Binance 官方 archive bookTicker | ✅ 原生 | ✅ | ✅ | ✅ | ❌（2023-05→2024-03，已确认停止） | ✅ 高 | ❌ 本窗口 | 免费 | 公开 | CONFIRMED（不满足） |
| Binance 官方 bookDepth/aggTrades/klines | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ | ❌ | 免费 | 公开 | CONFIRMED（UNSUITABLE） |
| Binance 官方企业级历史 L1 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | 未知 | CONFIRMED_UNAVAILABLE（公开渠道）/ 商务待询 |
| Tardis book_ticker | ✅ 原生 | ✅ | ✅ | ✅ | ✅（yearly） | ✅ | ✅ PRIMARY | UNKNOWN（待官方报价） | 需订阅 | CONFIRMED（主体）/ 采购后逐日审计 |
| Coin Metrics market-quotes | PROBABLE | PROBABLE | 待确认 | 待确认 | 待确认 | PROBABLE | 潜在 BACKUP-1 | UNKNOWN | 付费 | NEEDS_VENDOR_CONFIRMATION |
| Kaiko L1 | 待确认 | ✅ | ✅ | 待确认 | 待确认 | PROBABLE | 潜在 BACKUP-2 | UNKNOWN | 付费 | NEEDS_VENDOR_CONFIRMATION |
| CoinAPI Flat Files | PROBABLE | 派生 quote | ✅（L2 事件） | 待确认 | 待确认 | PROBABLE | 第二梯队 | UNKNOWN | 付费 | NEEDS_VENDOR_CONFIRMATION |
| CoinAPI REST top-20 / Amberdata snapshots | PROBABLE | 快照级 | ❌ | 待确认 | 待确认 | PROBABLE | 不适合 tick 认证 | UNKNOWN | 付费 | UNSUITABLE（除非 tick 级产品确认） |
| 自采 bookTicker | ✅ 原生 | ✅ | ✅ | ✅ | ❌（仅未来窗口） | ✅（自证） | 未来窗口可认证 | 工程+存储 | 自建 | CONFIRMED（无法回填） |

### 严格排序

1. **PRIMARY**：Tardis `binance-futures` `book_ticker`（Perpetuals + yearly；
   CSV 即可满足 probe 认证；raw replay 非必需，除非需要 exchange-native 字段）。
2. **BACKUP-1**：Coin Metrics `market-quotes`（书面确认 Binance USDS-M futures +
   tick 级 + 19 symbols + 2025-2026 起止后）。
3. **BACKUP-2**：Kaiko L1（书面确认 futures 覆盖后）。
4. **LONG-TERM SELF-COLLECTION**：自采 bookTicker 事件流（无法回填 2025-2026，
   服务未来认证窗口）。
5. **辅助（非认证）**：Binance 官方 archive bookTicker 作真实 venue 交叉验证。

---

## 6. Binance First 决策树

```
Binance Official
   │
   ├── 存在满足 2025-2026 的历史 BBO 产品？  →  NO（公开渠道 CONFIRMED_UNAVAILABLE；
   │                                           企业级产品无公开证据，商务待询）
   │
   ▼
Tardis（binance-futures, book_ticker, Perpetuals + yearly）
   │
   ├── 满足 venue identity / 真实性 / 窗口 / 19 symbols / 可审计性？
   │      →  YES（公开资料 CONFIRMED）
   │      →  停止在【人工采购决策 Gate】：需官方报价 + entitlement/license 书面确认 + 存储
   │
   └── 若确认不满足（价格/许可/覆盖审计失败）
         │
         ▼
      Coin Metrics market-quotes（书面确认 futures+tick+窗口）→ BACKUP-1
         │
         ▼
      Kaiko L1（书面确认 futures 覆盖）→ BACKUP-2
         │
         ▼
      CoinAPI Flat Files / Amberdata：第二梯队（L2 派生/快照级，原生 BBO 要求下不适用）
```

注：本树未预设 Tardis 胜出；Tardis 因公开资料满足全部关键维度而胜出，若其价格/许可/
采购后覆盖审计任一不满足，则降级。

---

## 7. 对当前 R2 实现的只读评估

- `l1_acquisition.py`：Tardis 特定耦合仅限 acquisition 前端（URL、CSV 列名、source
  标记）；store / coverage / probe / verification 均 provider-neutral。
- 若未来 PRIMARY 改为 Binance 官方：只需新增官方文件→同一行 schema 的 adapter，
  **certification gate、venue_cost_verified_from_provider、evidence identity、
  immutable snapshot、TCA、risk/safety/HITL 均无需改动**。
- 建议（只记录，不改代码）：定义 provider-neutral `BookTickerAcquirer` 协议；per-source
  列映射；acquisition manifest 中强化 provider/venue identity；保留
  `l1_snapshots.source` 作为 venue-proof 字段。

---

## 8. 最终结论

1. **Binance 官方是否存在满足当前 Certification 的可行历史 L1 路线？** → **公开渠道
   CONFIRMED_UNAVAILABLE**（bookTicker 2024-03-30 后停止，GitHub #372 + 实测一致；
   其余非 L1）；未公开企业级产品无证据，按不可得处理。
2. **Tardis 是否是最优第三方？** → **是**（公开证据充分：原生 BBO、2019-11-17+、
   全部 USDS-M perpetual、raw+normalized、可审计、内部研究+交易用途在 Permitted Use
   内）。
3. **是否现在购买 Tardis？** → **否**。停在【人工采购决策 Gate】：需官方报价与
   entitlement/license 书面确认 + 存储方案，由人工批准后执行。
4. **最终推荐优先级**：PRIMARY=Tardis；BACKUP-1=Coin Metrics；BACKUP-2=Kaiko；
   LONG-TERM=自采；辅助=Binance 官方 archive（交叉验证）。
5. **是否修改 R2？** → 不需要修改代码；R2 维持 CLOSED_WITH_EXTERNAL_DATA_BLOCKER。
6. **下一步是否进入真实 acquisition？** → 否；先完成人工采购决策与书面确认。

---

## 9. 采购前必须向 Tardis 书面确认的事项

1. Perpetuals 计划 + yearly（Solo/Pro/Business）**官方报价**与包含的 data type 列表
   （确认 book_ticker CSV 含于所选档位；raw replay 是否纳入）。
2. **逐 symbol 可用性**：19 个 USDS-M perpetual 在 2025-01-01 → 2026-08-21 的每日
   book_ticker 文件存在性与起止（含 SUI/OP/ARB/APT 等新上市 symbol）。
3. **窗口范围**：该套餐的固定历史起点（4 年 vs 全历史），确保覆盖 2025-01-01。
4. **license 书面确认**：内部 research + real-trading 使用；将数据转换为 ms 分辨率
   quote store 并写入内部 immutable snapshot 的存储/留存；订阅终止后的留存；原始数据
   不再分发。
5. **entitlement 限额**：API key 数量、单 key 单 IP、下载 ~100–300 GB 的带宽/限流。

---

## 10. 未决问题（UNKNOWN / NEEDS_VENDOR_CONFIRMATION）

- Tardis 官方价格 → UNKNOWN（报价流程 CONFIRMED）。
- Tardis 许可细节（留存/派生数据边界）→ 部分 CONFIRMED，关键点书面确认。
- Coin Metrics / Kaiko 的 Binance USDS-M futures 逐 symbol + tick 级 + 窗口 → 全部
  NEEDS_VENDOR_CONFIRMATION。
- CoinAPI / Amberdata 是否存在 tick 级 Binance futures BBO → NEEDS_VENDOR_CONFIRMATION；
  当前公开形态（快照/L2 事件）不满足原生 BBO。
- 19 symbols × 598 天逐日文件行数/体积 → 采购后首批真实下载核算（BTC 单日 zip 实测
  50–500 MB）。

---

## 11. 停止条件确认

本 Wave 未购买、未配置凭据、未读取任何 API secret、未下载商业数据、未创建 L1
snapshot、未进入 R3-R7、未修改任何代码/合约/凭据、未产生 commit。唯一新增文件：
本报告。
