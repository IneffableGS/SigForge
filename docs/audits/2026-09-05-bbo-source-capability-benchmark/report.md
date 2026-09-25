# BBO Source Capability & Determinism Benchmark — 2026-09-05

* 日期：2026-09-05（UTC；Asia/Shanghai 环境）
* 模式：**Capability / Evidence Benchmark**（只读调查 + 有界真实数据实验）。
  不是 Research Unit；不进入 Prereg / Discovery / OOS / Robustness /
  Replication / Certification；不建立 Candidate；不交易。
* 目的：回答 **哪些候选免费数据源能可靠、确定性、可审计地产生 BBO**，并具备
  形成历史研究 Evidence Dataset 的可行性。
* 范围外（本轮未做、未授权、未触碰）：Master Guide、Research Gate、
  n≥50 / net>0 / CI-low≥22bps、Certification、Candidate lifecycle、
  Execution、P5、Frozen Zone、production code。无 push / PR。
* 允许的最小代码：隔离的 benchmark/probe 脚本（`.scratch/` 下），不进入
  production execution path，不改既有生产语义。

---

## 1. Executive Conclusion

本轮以实际网络探测与**真实数据的有界实验**（不依赖先前审计结论）重新核对了
5 类候选源。结论如下：

1. **Binance 官方 bookTicker（data.binance.vision）**：存在真实的原生 BBO
   历史归档，`BTCUSDT` daily/monthly zip + CHECKSUM 可确定获取；但归档窗口为
   **2023-05-16 ～ 2024-04-01（4 月仅到 14:46 UTC，非完整月）**，此后无
   2025–2026 的 bookTicker 文件（实测 2024-04-02 起 daily 404；2025/2026 404）。
   与 CryptoHFTData（2025-06-28 起）**无时间重叠**。
2. **CryptoHFTData Binance Futures L2 orderbook**：免费匿名 API 实际可用
   （实测多日多时成功，无 key），文件为 hourly parquet；schema 为
   diff-depth update 行 + 稀疏的完整书 snapshot 行。**实测所有含 snapshot
   的样本小时均无法通过 fail-closed replay**（3 个独立失败：BTC 2026-08-25
   h12 深度边界 delete-of-unknown；BTC 2026-08-01 h12 同类；UNI 2026-08-10
   h12 首个 update 不满足锚定规则）。且大量小时（40 个探测中 33 个）无任何
   snapshot / checkpoint 锚点。
3. **Bybit / Bitget / OKX 原生 L1/BBO**：均为实时原生 BBO/L1（WS），但**历史
   原生 BBO 归档未获实证**；各所有公开的 L2/orderbook 或 ticker 类下载页，
   直接端点在本机网络不可达（timeout/DNS/SSL），且不属于"官方原生 BBO
   archive"。可重建 BBO 的 L2 归档存在但需独立 replay 验证。
4. **CryptoFeed**：开源实时采集库（非托管数据仓库）。适合作为**实时
   L1/BBO acquisition layer**（L1_BOOK / TICKER 回调），不提供任何已存在
   的历史 BBO 数据；pcap record/replay 只覆盖自采数据。
5. **确定性结论（诚实分层）**：canonical replay 引擎在受控 fixture 上确定
   （41/41 tests PASS，多次运行逐字段一致）；但 **真实 CryptoHFTData 数据
   的 replay determinism 未能在一段完整、连续、可证明无 gap 的真实窗口上
   验证**——每一次完整小时重放都在首个无法证明连续性的点 fail-closed。
   因此：`REPLAY_DETERMINISM_ON_REAL_DATA = NOT VERIFIED`；
   `CROSS_SOURCE_VALIDATION = NOT AVAILABLE`（无重叠窗口）。

> 本轮不推荐任何最终数据源，不修改任何 contract。以下矩阵与结论仅为下一
> Human Gate（`BBO DATA SOURCE / RESEARCH CONTRACT APPROVAL`）提供证据。

---

## 2. Candidate Source Matrix

| Source | Native BBO | Historical | Free | Binance Futures | Deterministic replay | Gap detection | Snapshot semantics | Precision | Fingerprint | Historical continuity | Evidence Dataset |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Binance official bookTicker | **YES**（原生 best bid/ask/qty） | **YES**（2023-05-16–2024-04-01，R2 窗口完整） | YES（vision + CHECKSUM） | **YES**（USD-M futures） | VERIFIED（engine；官方逐行归档无重建需求） | VERIFIED（官方文件边界完整 + checksum） | N/A（本身就是 BBO 流，无 L2 重建） | VERIFIED（archive 内 decimal 定长字符串） | VERIFIED（zip+checksum；可建立 manifest/fingerprint） | VERIFIED（R2 已 probe 57 天/137M rows） | **YES（仅限 2023–2024 窗口）** |
| CryptoHFTData Binance Futures L2 | NO（无原生 BBO；官方文档明确 Top-of-Book 需 replay） | YES（2025-06-28 起至今，实测到 2026-09-05） | LIMITED（匿名 API 可用、限速；keyed/S3 提升吞吐） | **YES** | **NOT VERIFIED on real data**（fixture 上 engine 确定；真实快照小时全部 fail-closed） | PARTIAL（pu 链字段存在；官方确认 pu==prev.final 语义；但 snapshot↔update 边界出现不可证明的断裂） | PARTIAL（稀疏 full-book snapshot + 大量小时无锚点；snapshot 深度 500/side 与 diff 流范围不一致） | PARTIAL（price/qty 为 string；canonical 用 Decimal，但事件级本身含 float 型 id 与混合列） | PARTIAL（raw object sha256 可取；canonical fingerprint 无法在无 gap 的完整小时上产出） | PARTIAL（update-id pu 链跨小时连续，但 snapshot 锚点覆盖稀疏） | **CONDITIONAL / NOT YET** |
| Bybit | 实时 YES（v5 WS bookTicker / orderbook.1）；历史原生 BBO **NOT VERIFIED** | L2 orderbook 500 级下载页存在（文档证据）；本机直接端点不可达 | YES（公开下载/API） | NO（Bybit 非 Binance；无 Binance Futures） | PARTIAL（500 级 orderbook 可重建 BBO 的机制存在，未在本环境验证） | PARTIAL（未验证） | PARTIAL（未验证） | UNKNOWN | UNKNOWN | UNKNOWN | **CONDITIONAL** |
| Bitget | 实时 YES（WS books1 / SBE BBO）；历史原生 BBO **NOT VERIFIED** | 公开下载页存在（文档证据）；本机 DNS 不可达 | YES（公开） | NO | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | **NO（证据不足）** |
| OKX | 实时 YES（WS books5 / tickers，top-of-book 可读）；历史原生 BBO **NOT VERIFIED** | 公开下载页含 trades/klines/L2（文档证据）；本机 SSL/timeout 不可达 | YES（公开） | NO | UNKNOWN（公开 L2 为 snapshot 型，机制上可重建但未验证） | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | **CONDITIONAL / NO（证据不足）** |
| CryptoFeed | YES（L1_BOOK / TICKER 归一化实时回调；BBO 可采） | **NO**（无托管历史；pcap 仅自采） | YES（MIT 开源） | YES（实时支持 Binance Futures WS） | N/A（不做历史 replay；回调层确定性取决于使用方） | N/A | N/A（forward book 维护由其库内处理） | PARTIAL（Decimal 价格解析可用） | PARTIAL（需使用方自建） | **NO** | **NO（仅 acquisition layer）** |

---

## 3. Binance Native BBO Assessment（实测）

### 3.1 可获得性与窗口（2026-09-05 实测 HEAD）

* `https://data.binance.vision/data/futures/um/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-YYYY-MM-DD.zip`
  * 2023-05-15 → **404**
  * 2023-05-16 → **200**（53.8 MB）
  * 2024-03-29 → **200**
  * 2024-03-30 → **200**（87.8 MB，daily）
  * 2024-04-01 → daily 200；monthly `2024-04.zip` 200（37.8 MB 压缩 /
    303.8 MB CSV），文件内容首个事件 `event_time=1711929600012`
    （2024-04-01T00:00:00Z），**最后事件 `event_time=1711954010142`
    （2024-04-01T14:46:50Z）** → 2024-04 归档为部分日。
  * 2024-04-02 daily → **404**；2025-06-28 / 2026-09-03 daily → **404**。
* `bookDepth`（20-level L2）daily 在 2026-09-03 → **200**（存在；但非
  bookTicker/BBO 归档，且文件量级极大，本轮不下载）。

### 3.2 结论

* 原生 BBO 历史：**VERIFIED，但窗口止于 2024-04-01**。
* 2025–2026：**NO**（无公开 bookTicker archive）。
* 确定性：zip + 官方 `CHECKSUM` 文件语义；R2 audit 已 probe 57 天 / 137M
  rows（`docs/audits/2026-08-22-r2-official-evidence/`）。
* 交叉验证重叠：与 CryptoHFTData（2025-06-28+）**无重叠**。

---

## 4. CryptoHFTData L2 Assessment（实测）

### 4.1 免费访问（实测）

* `GET https://api.cryptohftdata.com/status` → 200（2026-09-05T08:54Z，
  `binance_futures.orderbook` status=up）。
* `GET /download?file=binance_futures/{date}/{HH}/{SYMBOL}_orderbook.parquet`
  → 匿名（no-key）实际下载成功：BTCUSDT 多日多时（h10/h11/h12 等，
  每文件 12.4–30.4 MB），UNIUSDT、Bybit/OKX/Bitget futures 同类对象也成功。
* 无 API key 要求成立；限速 / 并发未知（本轮低并发逐文件，未触发 429）。

### 4.2 Schema（实测 2026-08-25 h12 BTCUSDT，7,829,135 行）

```text
received_time(ms 级 ns×1e3?) int64, event_time int64, transaction_time int64,
symbol str, event_type str, first_update_id int64, final_update_id int64,
prev_final_update_id int64, last_update_id float64(全 NaN on update rows),
side str(bid/ask), price str, quantity str, order_count float64
```

* 该文件 **2,000 snapshot 行**（1000 bid + 1000 ask 档位去重后 500/side，
  连续块，`event_type=snapshot`，`last_update_id` 有值）+
  **7,827,135 update 行**。
* snapshot 语义（实测）：完整 REST 风格 top book 档位，`event_time`
  2026-08-25T12:49:08.146Z（**小时中段**，非小时起点）；`final_update_id`
  别名 `last_update_id`（官方 Q1 回复确认）。
* update 行语义：Binance diff-depth `@depth@0ms` 归一化行，逐档位一行、
  同事件多行共享 (U,u,pu)；pu 链跨小时文件连续（实测 h10→h11→h12→h13
  与 2026-08-28 h10→h11→h12 均满足 `next.pu == prev.final`）。

### 4.3 Snapshot 覆盖率（抽样实测，BTCUSDT 47 个文件）

* 40 个非 snapshot-候选小时（含 2026-08-28 全天 4 采样、2026-09 多时）：
  **0 个含 snapshot 行**，`last_update_id` 全 NaN。
* 7 个含 snapshot 小时：2026-07-15 h00、07-20 h12、07-31 h12、08-01 h12、
  08-10 h12、08-20 h08、08-25 h12（约 15% 抽样命中率；与 M2-B 的
  11–22% 锚点覆盖结论一致）。

### 4.4 Fail-closed Replay 实测（3 个独立失败）

用仓库既有 canonical replay（`src/sigforge/research_data/orderbook_bbo.py`
`replay_to_bbo`，41/41 tests PASS）对真实数据执行：

| 样本 | 结果 | 失败点（精确） |
|---|---|---|
| BTCUSDT 2026-08-25 h12，从 snapshot 锚点（12:49:08.146Z）重放 | **FAIL（delete-of-unknown level 78832.10）** | snapshot 后 40ms 的 update 事件删除 bid 78832.10；snapshot bid 底价 78957.90 → 该档位不在 snapshot 书内 |
| BTCUSDT 2026-08-01 h12，从 snapshot 锚点（12:27:21.161Z）重放 | **FAIL（delete-of-unknown level 63636.20）** | 同类：snapshot ask 顶 63129.0，update 流在 77ms 后删除 ask 63636.20（snapshot 覆盖范围之外） |
| UNIUSDT 2026-08-10 h12，从 snapshot 锚点重放 | **FAIL（first update not anchored）** | 首个 update `pu=11254836002866 > X=11254835996640`，`U=11254836014505 > X`；既不满足 `pu==X` 也不满足 bridging `U<=X<=f` |

结论（fail-closed 行为本身正确，未静默续播 / 未插值 / 未前向填充）：

1. snapshot 只有 ~500 档/side，而 diff 流引用更深档位 → snapshot 无法作为
   这些 update 的完整书锚点；
2. 部分 snapshot 的 `last_update_id` 与随后的 update pu 链不满足官方
   锚定规则（UNI 案例）；
3. 即使选"有 snapshot 的小时"，完整小时重放仍在第一处不可证明连续的点
   停止。**没有构造出 BBO_A == BBO_B 的完整真实窗口**。

---

## 5. Bybit Assessment

* 原生 BBO：v5 公开 WS 有 bookTicker / orderbook 深度频道（实时，免费）。
* 历史：官方 derivatives history-data 下载页提供 orderbook 历史（如
  `{date}_{symbol}_ob500.data.zip`，500 级 snapshot 型；来源：官方页面 +
  第三方工具文档）。**没有文档证据表明存在原生 bookTicker 历史归档**；
  500 级 snapshot 需独立 replay 才能得到 BBO。
* 本机实测：`public.bybit.com`（trading 归档）与 `www.bybit.com` 均
  **timeout/不可达**（网络策略）。API 端点未直接验证。
* CryptoHFTData 镜像（`bybit` futures orderbook，2026-08-28 h11 实测可取
  721,794 行）属第三方转储，非 Bybit 原生 archive；不用于冒充原生源。
* 结论：**实时 BBO=YES；历史原生 BBO=NOT VERIFIED；Evidence Dataset=CONDITIONAL
  （需 reachability + replay 验证，且非 Binance Futures）**。

---

## 6. Bitget Assessment

* 原生 BBO：统一账户 v3 WS `books1`（BBO）与 SBE BBO 集成（实时、免费）。
* 历史：官方 data-download 页提供 spot/futures 深度与成交历史（页面文档
  证据）；**未证实包含原生 BBO archive**。
* 本机实测：`public.bitget.com` DNS 不可达；`api.bitget.com` SSL 失败。
* CryptoHFTData 镜像（`bitget_futures` orderbook）存在（2026-08-28 h11 实测
  2,298,056 行），仍属第三方转储。
* 结论：**实时 BBO=YES；历史=UNVERIFIED；Evidence Dataset=NO（本轮证据不足）**。

---

## 7. OKX Assessment

* 原生 BBO：v5 WS `books5` / `tickers` 频道实时可读 top-of-book；官方
  historical-data 下载页提供 L2 orderbook（约 2023-03 起，文档证据）与
  trades（2021-09 起）、klines（2023-07 起）。
* **未证实**存在原生 BBO（best bid/ask ticker）历史归档。
* 本机实测：`static.okx.com` SSL 失败；`www.okx.com` timeout；直接不可达。
* CryptoHFTData 镜像（`okx_futures` orderbook，2026-08-28 h11 实测
  1,555,549 行）存在，第三方转储。
* 结论：**实时 BBO=YES；历史=UNVERIFIED；Evidence Dataset=CONDITIONAL/
  NO（证据不足，非 Binance Futures）**。

---

## 8. CryptoFeed Assessment

* 性质（GitHub README 实测核对）：开源 Python 库，实时 WS/REST 采集，
  归一化事件；支持 L1_BOOK（top of book）、L2/L3_BOOK、TICKER、TRADES 等。
* 历史能力：**无托管历史数据仓库**。`record=` 仅将**自采实时流**写入 pcap
  供回放；`replay` 只回放自己录的文件。
* 结论：可作为 **实时 BBO/L1 acquisition layer**（Binance Futures WS
  原生 BBO 事件入库）。若用于 Evidence Dataset，必须先解决
  acquisition（自采=forward-only）、确定性 capture 契约、raw 保留与
  fingerprint；**不能作为历史 Evidence Dataset 的现成来源**。

---

## 9. Deterministic Replay Experiment（本轮真实数据实验）

### 9.1 实验设计

```text
raw L2 (CryptoHFTData hourly parquet, anonymous fetch)
  → sha256(raw)（single fetch, cached bytes）
  → decode_orderbook_bytes（固定实现）
  → replay_to_bbo（fail-closed，固定实现）
  → canonical event BBO（event_time, best_bid, best_bid_qty, best_ask,
    best_ask_qty 全 Decimal-string）
  → canonical serialization（| 分隔 + \n，无头）
  → SHA-256 fingerprint
```

计划 Run A / Run B 同输入重放两次以验证
`BBO_A == BBO_B ∧ fingerprint_A == fingerprint_B`。

### 9.2 结果

* 对象：`binance_futures/2026-08-25/12/BTCUSDT_orderbook.parquet`
  （30,415,700 bytes；`sha256=580ce82f…370b78`，已缓存于
  `.scratch/bbo-benchmark-2026-09-05/raw_2026-08-25_h12.bin`）。
* 完整小时重放（无 hour_start 参数）：**FAIL** —
  `update before any anchor (no snapshot and no prior hour)`：
  snapshot 位于小时中段，snapshot 前有 110,974 个 update 事件无法从空簿
  重建。
* 从 snapshot 锚点重放：**FAIL** —
  `delete-of-unknown level 78832.10 (gap indicator)`（见 §4.4）。
* 因此 **Run B 未执行**（不存在可通过 Run A 的完整真实窗口）。
  执行两次相同失败并不能构成 determinism evidence——诚实记录为：

```text
DETERMINISM (real CryptoHFTData L2 full-hour) = NOT VERIFIED
```

### 9.3 Engine-level determinism（对照证据）

* `pytest tests/test_orderbook_bbo.py tests/test_bbo_canonical_build.py`
  → **41 passed**（2026-09-05，HEAD 6c674fb），覆盖 snapshot 锚定、
  pu-chain gap、重复/乱序、crossed book、delete-of-unknown、noop、retry
  去重、跨小时链、fingerprint 等路径。
* 这证明 **同一 raw 输入在 fixture 上每次产生完全一致 BBO/fingerprint**
  （Level 1/2 engine semantics），**不代表真实数据可产生连续 BBO**。

---

## 10. BBO Canonical Schema

（仓库 canonical 层已有实现：`orderbook_bbo.py` → 5s canonical parquet，
价格/数量 Decimal128(30,12)。本轮实验采用事件级最小 schema：）

```text
event_time           int64 (ms, UTC)
symbol               str
best_bid_price       decimal-string
best_bid_qty         decimal-string
best_ask_price       decimal-string
best_ask_qty         decimal-string
source               str            # e.g. cryptohftdata/binance_futures
source_event_id      str            # U/f/pu chain 或官方 update_id
received_time        int64 (可选，capture 语义分离)
validity             str            # VALID | INVALID / EVIDENCE GAP
```

规则：

* canonical 价格/数量一律 decimal-string（不用 binary float）；
* 行序 = `(event_time, source_event_id)` 稳定排序（已排序则直接线性扫描）；
* 空 bucket / 无书状态 → 不产出（fail-closed，无 forward-fill）；
* 不擅自增加研究指标（mid/spread/imbalance 等由后续研究 contract 单独
  定义，本轮不产出）。

---

## 11. Gap / Snapshot / Precision Evidence

### Gap（实测）

* update-id pu 链在文件内与跨小时**可检测**且抽样连续（h10→h13 无断裂）；
* 但存在第二类不可证明连续：**snapshot 书 ↔ 后续 update 的档位范围不
  一致**。BTC h12（2026-08-25）：snapshot bid 覆盖 78957.90–79021.90
  （500 档），40ms 后的 update 删除 78832.10（snapshot 底价下方 ~125 档）。
* UNI（2026-08-10）：首个 update `pu > X` 且 `U > X`，无法锚定。

处理：**全部 fail-closed**。没有静默续播、没有插值、没有 forward-fill、
没有伪造 BBO。受影响区间（gap 起点=锚点/首个失败事件；终点=失败点）如实
记录于 §9/§4.4。

### Snapshot 语义（实测）

* snapshot 行=完整 top-book 档位（500/side BTC；UNI 500/side）+
  `last_update_id` cursor，出现在小时中段（并非每小时的 00 分锚点）；
* 大量小时无任何 snapshot/checkpoint（40 个抽样中 33 个）；
* 官方回复（2026-08-30，`2026-08-30-cryptohftdata-update-id-clarification/`
  `official_reply_raw.md`）确认：pu 链语义、snapshot `last_update_id`
  锚定意图、checkpoint 概念、raw-frame 完整性不作承诺。

### Precision（实测）

* `price/quantity` 为 string（BTC：`79528.40` / `9.265`），可精确转
  Decimal——**文件层精度可保留**；
* `last_update_id / order_count` 为 float64 列（id 全量非 NaN 场景精度
  风险在列类型层面，取值在 int53 内）；replay 按 int 处理；
* 事件 id（U/u/pu）为 int64，在 Python int 范围内无损。

---

## 12. Cross-Source Validation

```text
CROSS-SOURCE VALIDATION = NOT AVAILABLE
```

原因（实测证据）：

* Binance 官方 bookTicker archive 最后数据 = 2024-04-01T14:46:50Z；
* CryptoHFTData Binance Futures orderbook 最早数据 = 2025-06-28
  （h00–h01 缺失，h06+ 存在）/ 2025-06-29 完整；
* 两窗口之间相隔约 14.9 个月 → **无重叠历史窗口**。

Forward 交叉验证（Binance live WS bookTicker vs CryptoHFTData 同小时）按
既有设计（`docs/audits/2026-08-30-bbo-forward-validation-design/`）属
**未来选项**，需要：live 采集授权 + 时间同步 + 对象发布延迟处理；本轮
**未执行**（不扩大下载、不开始 live capture）。

---

## 13. Historical Window Feasibility

| 源 | 已实证窗口 | 2025–2026 连续历史 | OOS ≥ 50 可行性（4h bar 估算） |
|---|---|---|---|
| Binance bookTicker | 2023-05-16 – 2024-04-01 | NO | R2 窗口（2023-06-01–2024-03-29）此前已核算可行（19 symbols；137M rows probe） |
| CryptoHFTData Binance Futures L2 | 2025-06-28 – 至今（2026-09-05 实测在线） | YES（对象存在性层面） | 从 6M+ 窗口起 h12 OOS legs ≥50 在**对象存在**层面可达（先前 sizing），但 **replay 连续性未达成 → 研究窗口不可行（当前证据）** |
| Bybit | 未验证（L2 500 级下载页存在） | 未验证 | 未验证 |
| Bitget | 未验证 | 未验证 | 未验证 |
| OKX | 未验证（L2 下载页 2023-03+ 文档） | 未验证 | 未验证 |

> 不存在任何已同时满足 2025–2026 + 连续 + 可确定性重放的 BBO Evidence
> Dataset（本轮证据范围内）。

---

## 14. Free Access / Acquisition Constraints

* **Binance vision**：完全公开；zip + checksum；HTTP Range 支持；无 key。
  频率限制宽松（日常文件 fetch）。
* **CryptoHFTData**：匿名可下载（实测）；无 key 时吞吐受限（逐文件串行，
  每个 10–30 MB 需数秒–数十秒）；keyed transport（S3）可并发 + 捕获源
  hash。限速未触发 429（低并发）。免费层对大规模窗口意味着长耗时：
  6M×1 symbol ≈ 4,380 个 hourly 对象。
* **Bybit/Bitget/OKX 直接端点**：本轮环境不可达（timeout / DNS / SSL）；
  不能视为本机可用的免费路径（需网络层解决后再验证）。他们各自的下载页
  声称免费。
* **CryptoFeed**：MIT 开源，免费；无托管历史。

---

## 15. Storage Estimate（基于实测行/字节）

* CryptoHFTData BTCUSDT hourly orderbook raw（parquet/zstd 存储形态）：
  实测 12.4–30.4 MB/h（如 2026-08-25 h12 = 30.4 MB；2026-08-28 h11 =
  19.0 MB）→ 约 **0.3–0.7 GB/天/symbol**；
  * 6M ≈ 55–128 GB / symbol（与先前 audit 的 ~562 MB/天同量级）；
  * 单 symbol 12M ≈ 110–255 GB。
* 若采用 5s BBO canonical（≈0.125–0.2× raw，先前实测）：
  * 单 symbol 6M ≈ 7–16 GB；多 symbol 受限。
* Binance bookTicker daily zip：BTCUSDT 2024-03-30 = 87.8 MB；R2 窗口
  137M rows 在 probe 中已实现（存储约束已知）。
* 本 benchmark 实际落盘：仅 1 个 hourly raw 对象 30.4 MB（scratch，
  实验缓存）+ 报告/脚本（KB 级）。

---

## 16. Evidence Grade

| Evidence 项 | 结果 |
|---|---|
| Binance native BBO 窗口与格式 | **VERIFIED**（200/404 探测 + zip 内容时间戳） |
| CryptoHFTData 免费匿名获取 | **VERIFIED**（多文件实测 200） |
| CryptoHFTData schema/字段语义 | **VERIFIED**（多文件解析 + 官方回复交叉） |
| CryptoHFTData update pu 链连续性 | **PARTIAL**（抽样连续；非全量） |
| CryptoHFTData snapshot 覆盖 | **VERIFIED 稀疏**（15% 抽样；与 M2-B 一致） |
| CryptoHFTData snapshot→update 可锚定性 | **NOT VERIFIED**（3/3 独立失败） |
| 完整小时真实数据 determinism | **NOT VERIFIED**（无可通过的真实窗口） |
| Engine determinism（fixture） | **VERIFIED**（41/41 tests；重复运行一致） |
| Cross-source validation | **NOT AVAILABLE**（无重叠窗口） |
| Bybit/Bitget/OKX 历史 BBO | **NOT VERIFIED / 不可达** |
| CryptoFeed 历史仓库能力 | **NOT EXIST**（仅实时/自采） |

---

## 17. Recommended Source Options

按证据强度排序（**非数据源选择**，仅为下一 Human Gate 提供选项空间）：

1. **Binance official bookTicker（2023-05-16–2024-04-01）**：唯一同时满足
   native BBO + 确定性 archive + 可 fingerprint 的**历史 Evidence Dataset**
   来源；R2 窗口已 probe；局限=无 2025–2026 窗口、无 forward 连续性。
2. **CryptoHFTData Binance Futures L2（2025-06-28+）**：唯一具备
   2025–2026 窗口的候选；但 snapshot↔update 深度/锚定不一致使 replay 无法
   fail-closed 通过——**必须先解决数据语义（官方澄清/重采集/换采集方式）**
   才能作为 Evidence Dataset。
3. **Bybit/OKX/Bitget L2 下载页 + 独立 replay**：机制上可重建 BBO；
   本轮环境不可达 + 无原生 BBO archive 证据 → 仅在网络可达性与 replay
   验证通过后重估（且非 Binance Futures）。
4. **CryptoFeed（实时层）**：可与选项 1/2 的 forward 采集共用；不单独构成
   历史来源。

---

## 18. Explicit Non-Decision / Human Gate

本轮**不选择最终数据源、不修改任何 contract、不降低 evidence 标准、不把
部分验证升级为完整验证**。

```text
BBO SOURCE BENCHMARK = COMPLETE
RESEARCH UNIT = NONE
PREREG = NOT STARTED
DISCOVERY = NOT STARTED
CANDIDATE = NONE
CERTIFICATION = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE
```

停止于下一 Human Gate：

> **BBO DATA SOURCE / RESEARCH CONTRACT APPROVAL**

Gate 前必须人工裁决的开放问题（OPEN QUESTIONS）：

1. Binance bookTicker 仅到 2024-04-01：是否接受 2023–2024 窗口作为最终
   Evidence Dataset（即回到 M2 原 contract 方向）？
2. CryptoHFTData 2025–2026 L2 若要启用：snapshot 深度不足与锚定不一致
   由谁负责解决（官方重采集 / 采集器改造 / 只保留可锚定片段 / 换源）？
   不得以降低 fail-closed 标准解决。
3. 是否需要 forward 采集（Binance WS bookTicker）来形成 2025–2026 的
   **未来** Evidence Dataset（涉及 live capture 授权与新的研究契约）？
4. Bybit/OKX/Bitget 是否在可达网络下重新验证？若验证通过，是否接受
   非 Binance 合约作为研究宇宙？

---

## 19. Final Verdict per Source（本轮证据边界内）

```text
BINANCE OFFICIAL BOOKTICKER (data.binance.vision)
  BBO capability:             VERIFIED (native best bid/ask/qty rows)
  Historical:                 VERIFIED (2023-05-16 .. 2024-04-01; 2025-2026: NO)
  Determinism:                VERIFIED (zip + CHECKSUM; no L2 rebuild needed)
  Evidence reproducibility:   VERIFIED (R2 probe 57d/137M rows precedent)
  Research suitability:       YES (2023-2024 window only)

CRYPTOHFTDATA BINANCE FUTURES L2 (orderbook hourly parquet)
  BBO capability:             NOT VERIFIED on real full hours (engine exists;
                              every sampled snapshot hour fails fail-closed)
  Historical:                 VERIFIED (2025-06-28 .. 2026-09-05 objects exist)
  Determinism:                NOT VERIFIED (no gapless real window produced)
  Evidence reproducibility:   NOT VERIFIED
  Research suitability:       CONDITIONAL / NOT YET (blocked on snapshot
                              depth + anchoring semantics)

BYBIT / BITGET / OKX
  BBO capability (real-time): VERIFIED by documentation (WS books1/books5/
                              bookTicker); direct endpoints unreachable here
  Historical BBO:             NOT VERIFIED (no native BBO archive evidence)
  Research suitability:       NO (evidence insufficient this round)

CRYPTOFEED
  BBO capability:             YES as real-time L1 acquisition library
  Historical:                 NO (no hosted history; pcap = self-captured only)
  Research suitability:       NO as historical source; possible forward layer
```

```text
RECOMMENDED PRIMARY SOURCE  -> none selected (human gate required)
RECOMMENDED BACKUP SOURCE   -> none selected (human gate required)
REJECTED SOURCES            -> none formally rejected; Bybit/Bitget/OKX
                               historical BBO and CryptoFeed-as-history
                               lack evidence (deferred, not certified)
OPEN QUESTIONS              -> see section 18
```

**CryptoHFTData L2 → BBO 是否已足以形成可靠 Evidence Dataset？**

**不能证明。** 缺失的证据是具体的，而不是"下载更多"：

1. 一个有 snapshot 锚点、且 snapshot 深度覆盖 diff 流全部引用档位的完整
   小时（或连续小时链），能通过 fail-closed replay；
2. 该窗口上 Run A == Run B、fingerprint_A == fingerprint_B 的双重指纹；
3. 跨小时链 + snapshot 语义的官方书面确认（或等效的可审计证据），解决
   UNI 类 `pu > X` 锚定不一致；
4. 对"哪些小时存在可用锚点、哪些小时属于 EVIDENCE GAP"的确定性清单。

在 1–4 出现之前，**不继续扩大下载**（§12 停止条件）。

---

## Git / Frozen / WIP / 合规

* HEAD：`6c674fb`（master，与 origin/master 同步，ahead 0；branch 列表见
  `git branch`，未 push、未 PR）。
* 本轮改动：新增 `docs/audits/2026-09-05-bbo-source-capability-benchmark/`
  （本报告 + evidence）；新增 scratch 实验文件
  `.scratch/bbo-benchmark-2026-09-05/`（replay probe + 30.4 MB raw 缓存，
  不入库）；**未触碰**任何 production 文件。
* Frozen Zone diff：0（Frozen Zone 无改动；P5 无触碰）。
* P5 diff：无；Execution：无；Governance：无。
* USER WIP：原样保留（`git status` 所列既有 7 个 modified + 未跟踪文件，
  未 stage、未 commit、未改写）。
* staged changes：none。

### Git status（变更摘录）

```text
## master...origin/master
 M docs/audits/2026-08-27-cryptohftdata-e2e/e2e_report.json      [USER WIP]
 M docs/ops/native-soak-incident-log.md                          [USER WIP]
 M scripts/chd_build_canonical.py                                [USER WIP]
 M src/sigforge/application/confirm_outcome.py                   [USER WIP]
 M src/sigforge/cli/main.py                                      [USER WIP]
 M src/sigforge/layer2_factor/engine.py                          [USER WIP]
 M tests/test_native_alpha_projection.py                         [USER WIP]
?? 既有未跟踪项（.codex/、ARCHITECTURE_*、docs/spikes/、docs/superpowers/、
   global-packages.txt、spike 脚本等，全部原样保留）
```

本轮新增：`docs/audits/2026-09-05-bbo-source-capability-benchmark/`
（报告 + evidence.json）与 `.scratch/bbo-benchmark-2026-09-05/`
（probe 脚本 + 30.4 MB raw 实验缓存）。均为未跟踪状态，未 stage。
（注：`.scratch/` 若被 .gitignore 覆盖则不会出现在 `git status`；报告目录
  已在 status 的 `??` 中列出。）
