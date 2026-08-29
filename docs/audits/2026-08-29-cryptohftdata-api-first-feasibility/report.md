# M2-A.3 — CryptoHFTData API-First / Zero-Raw-Retention Feasibility Audit

* 日期：2026-08-29（UTC）
* 状态：**`CRYPTOHFTDATA_API_FIRST_FEASIBILITY → WAITING_FOR_HUMAN_APPROVAL`**
* Verdict：**`API_FIRST_FEASIBLE_WITH_ADAPTER`**（生产采用仍需 `PROPOSED CONTRACT
  CHANGE`：zero-raw-retention 改变 F1==F2/evidence 语义）。
* 模式：只读；未向磁盘写入任何数据（仅内存级探测/实验）；未创建 prereg；
  未 Discovery/OOS；未改 Gate/evaluator/validation/Master Guide/BBO contract；
  未删除迁移数据；未触碰 Frozen Zone / P5；未 push/PR。

## 1. API/SDK/Adapter 行为核验（不是看文档，是实测）

* **hourly fetch**：`GET /download?file={exchange}/{date}/{HH}/{symbol}_orderbook.parquet`
  单小时可取（no-key worker 可行；API key / S3 提供吞吐与 hash 捕获）。
* **HTTP Range 支持**：实测 `206 Partial Content` + `Accept-Ranges: bytes` →
  parquet footer / row-group 字节范围流式读取**技术上可行**（pyarrow/duckdb）。
* **SDK 缓存**：纯内存 LRU（`_file_cache`，有字节上限）——**无隐式磁盘缓存**。
* **SDK 全量 materialization**：`_download_single_file` 把整个 hourly 对象
  `response.content → zstd 解压 → pd.read_parquet(BytesIO)`；
  **`get_orderbook()`/`_download_date_range()` 会把整个请求范围 concat 成一个
  DataFrame**（6M/12M 必须绕过）。
* 无分页/服务端查询 API；对象按 key 直取。

## 2. L2→BBO 确定性（实测 schema + 重放语义）

* `event_type ∈ {"update","snapshot"}`；**"snapshot" 行是完整盘口锚点**
  （AVAX 2026-08-28 h12 有 1,975 行 snapshot，update_id 为 NaN、event_time 对齐
  边界）——即周期快照 + 增量更新流。
* update 行带 `first/final/prev_final_update_id`；跨小时链连续已实测
  （UNI h11.final == h12.prev_final）。
* 重放语义：`snapshot 锚点 → 有序 updates（event_time, first_update_id）→ book →
  逐事件 best bid/ask`。
* **FAIL-CLOSED 校验清单**：update-id 连续 / 重复 / 乱序 / 缺小时 / 缺 snapshot /
  crossed book / bid≥ask / qty=0 删除 / price·qty 精度（string→Decimal）/
  小时边界连续 / gap 时 reset 语义。任何无法证明确定性 → FAIL-CLOSED。

## 3. 三种架构对比

| | A：Raw Retention | B：Streaming BBO | C：Remote/API-backed |
|---|---|---|---|
| 磁盘 | raw 全窗口（3s×6M ≈39 GB，超预算） | **BBO canonical + 小缓冲（6.7–10 GB @3s×6M）** | manifest+hash+BBO（同 B，最小） |
| 内存峰值 | 单小时 df | 单小时 df / row-group 缓冲 | 同 B |
| 可重建性 | 离线 F1==F2 ✅ | 重拉取+重推导（需网络） | 无离线重建 |
| Evidence | 现行语义 | **需 PROPOSED CONTRACT CHANGE** | **需 PROPOSED CONTRACT CHANGE** |

## 4. 真实 Sizing 模型（内存实验，未落盘）

BBO canonical 实测 ≈ **0.125–0.201× raw**（逐事件 best bid/ask parquet）。
每小时：UNI 543KB / AVAX 447KB / NEAR 538KB / ADA 753KB / LINK 643KB / SOL 1.6MB。

| 组合 | conservative | expected | worst |
|---|---:|---:|---:|
| 3s×6M {AVAX,NEAR,UNI} | 8.7 GB | **6.7 GB** | 10.0 GB |
| 4s×6M (+ADA) | 13.0 | 10.0 | 15.0 |
| 5s×6M (+LINK) | 16.6 | 12.8 | 19.2 |
| 3s×12M | 17.4 | 13.4 | 20.0 |
| 4s×12M | 26.0 | 20.0 | 30.0 |
| 7s×6M | 53 | 41 | 62 |

**零 raw 保留、只存 BBO canonical：Latest-6M × {AVAX, NEAR, UNI} ≈ 6.7 GB
（expected）/ 8.7（conservative）/ 10.0（worst）。** 峰值磁盘 ≈ BBO canonical +
≤13 MB 临时缓冲；峰值 RAM ≈ 单小时对象（SDK 30–150 MB；流式 <20 MB）。

## 5. 核心问题回答（Q1–Q6）

* Q1 能否按小时取 `2026-xx-xx HH symbol`：**YES**。
* Q2 `request hour → process → discard → next`：**YES**（实测逐小时 GET，内存处理）。
* Q3 隐式磁盘缓存：**NO**（SDK 仅内存 LRU）。
* Q4 隐式全量内存化：**SDK YES**（get_orderbook 全量 concat）→ 必须走逐小时路径。
* Q5 REST → zstd/parquet stream → bounded parser：**技术上 YES**（Range/206 已证），
  SDK 未暴露，需 adapter。
* Q6 是否只需 SigForge adapter、不改研究语义：**YES（最小缺口）**；但 zero-raw 改变
  evidence/rebuild 语义 → **PROPOSED CONTRACT CHANGE**。

## 6. Reproducibility / Evidence 模型

* **Model 1 raw-retained fingerprint**：离线 F1==F2 ✅（现行语义）；磁盘=raw（目标
  窗口不可行）。
* **Model 2 source-object fingerprint + BBO canonical fingerprint**：取数时捕获
  每个源对象 sha256 + manifest；BBO canonical 独立指纹；离线重建需 API 重拉取
  （网络依赖）；tamper 检测强。**这是 API-first 最低可行证据模型 → PROPOSED
  CONTRACT CHANGE**。
* **Model 3 API provenance + metadata + BBO fingerprint**：无源内容 hash → tamper
  检测弱；不满足现行证据要求。
* 不自行选择新语义；任何采用都需人工批准。

## 7. Research Value 重估（API-first 扩容）

* API-first BBO-only 使 4–5 symbol × 6M 或 3 symbol × 12M 均可落入 19.9 GB：
  * **5s×6M {AVAX,NEAR,UNI,ADA,LINK} ≈ 12.8 GB（expected）**：5-symbol 横截面 +
    h12 OOS ≈68 legs ≥50 ✅；
  * 3s×12M ≈ 13.4 GB：2190 bars、h12 OOS ≈150 legs ✅（symbol 少）。
* 原 minimum sufficient（3s×6M）仍合理；API-first 可升级到 5s×6M 或 3s×12M。

## 8. Recommended Architecture

```text
CryptoHFTData API
  → bounded hourly fetch（单对象内存 / Range row-group 流）
  → streaming parquet decode
  → L2 replay（snapshot 锚点 + 有序 updates + 链校验）
  → BBO extraction（best bid/ask/qty, mid, spread, microprice, imbalance）
  → compact BBO canonical（per-symbol hourly parquet）
  → manifest / provenance / fingerprint（Model 2）
```

* 最大临时磁盘：0–0.02 GB；最大 RAM：<20 MB（流式）或 30–150 MB（SDK 逐小时）；
* 最终 canonical（3s×6M）：6.7 / 8.7 / 10.0 GB；
* API key：非必需（no-key worker 可用但限速），**推荐**（S3 并发 + hash 捕获）；
* 限速影响：free tier 逐请求限速；3s×6M = 13,104 个 hourly 对象，keyed 并发必要；
* 断点续跑：YES（manifest 跳过已完成小时）；小时失败：fail-closed，不 partial；
* 小时数据 hash 变化：取数时捕获 sha256，重取不一致 → FAIL-CLOSED；
* API 不可用：fail-closed + manifest 支持 resume；离线复现：**NO**（BBO 重建需 API）。

## 9. 核心结论

> **不需要把 CryptoHFTData 几十 GB 的 raw L2 放进电脑。**
> API-first 逐小时 bounded fetch → 内存 L2 replay → 只存 BBO canonical，
> 3s×6M ≈ 6.7–10 GB、5s×6M ≈ 12.8–19.2 GB，均落在 D: 预算内。
> 采用需：① SigForge adapter（最小代码缺口，本轮未实现）；
> ② **PROPOSED CONTRACT CHANGE**（evidence/rebuild 语义，Model 2）→ 人工批准。

## 10. Git / Frozen / WIP / 合规

* 未落盘任何数据；未改 production code；Frozen Zone 0 diff；P5 0 touch；
  USER WIP 原样；未 push/PR。
* HEAD：`f9d96555a2e7f8d57ae7ec040dcfc1484340542d`（本 evidence 将独立 commit）。

## 11. 下一人工 Approval Gate

批准：① API-first BBO-only Dataset Contract（PROPOSED，Model 2 证据语义）；
② SigForge streaming adapter 实现授权；③ CryptoHFTData 采集（API key 配置）。
此后才进入 canonical build → prereg → Discovery。**本审计不构成任何授权。**
