# M2-A — BBO/bookTicker Capability & Data Acquisition：FAIL-CLOSED（存储 blocker）

* 日期：2026-08-29（UTC）
* 状态：**`FAIL_CLOSED_BLOCKED_STORAGE`** — M2-A 未完成；未下载任何数据；
  未改变 scope / Gate / 数据源 / 研究契约；未创建 prereg；未执行 OOS/Discovery；
  未触碰 P5；未产生 candidate。
* 依据 Master Execution Guide（APPROVED）M2 授权边界与 M2-A DoD。

## 1. Capability Audit（先审计，后实现）

现有 BBO/bookTicker 能力**基本完备**，可直接复用：

* `BinanceOfficialBookTickerProvider`（`src/sigforge/layer7_evolution/research/l1_providers.py`）
  — 官方 `data.binance.vision` bookTicker 解析；
* `CsvBookTickerProvider` + `QuoteSchema` — 通用 CSV 报价 schema；
* `l1_acquisition.py` — download / scan / ingest / manifest / coverage audit /
  probe alignment；
* `MicrostructureStore` + `StoreSpreadProvider`（`microstructure.py`）— spread bps
  存储与真实 spread 读取；
* `r2_window.py` — R2 窗口定义 `2023-06-01..2024-03-29`；
* R2 official evidence — probe-day 采集 57 天 / 137,328,866 rows /
  `venue_verified=true`；
* orderflow 数据集 finalize 模式（manifest.json + fingerprint.txt + F1==F2）
  可作为 BBO canonicalization 模板。

最小缺口（仅编排层）：窗口级采集 orchestrator（5,757 文件，checksum+sha256+resume）
与 canonical manifest/fingerprint finalizer（镜像 `orderflow_dataset_finalize.py`）。
**本轮未实现**：存储 blocker 使端到端验证不可能，避免产出未经真实数据验证的代码。

## 2. Archive Coverage（只读 S3 元数据验证，未下载）

* R2 窗口官方 bookTicker archive **完整存在**：`5,757 / 5,757` 文件
  （19 symbols × 303 天，逐 symbol 303/303）。
* 压缩总量：**≈ 246.5 GB**（BTC 47.1、ETH 39.0、SOL 21.5、XRP 15.0、
  DOGE 12.2，其余 4.3–9.7 GB）。
* 单日样本：BTC 51–285 MB、ETH 73–198 MB、SOL 22–211 MB（2023-06..2024-03
  期间持续增大）。

## 3. 存储可行性（决定性 blocker）

| 卷 | 可用 |
|---|---:|
| C: | 4.0 GB |
| D:（工作区） | 24.9 GB |
| S:（R2 数据卷） | 24.1 GB |
| **合计** | **53.0 GB** |

* 需求：**246.5 GB**（压缩后），缺口 ≈ **193.5 GB**。
* 既有 `S:\sigforge\r2_l1\r2_l1.db` 已占 23.79 GB（用户数据，未经授权不得删除）。
* 时间：5,757 文件 × 60–120 s（archive 限流 + 大文件）≈ **96–192 小时连续采集**，
  即使存储解决也是多日连续运行（需 resume/fail-closed 设计）。

## 4. Fail-Closed 结论

授权范围内的“R2 全窗口 × 19 symbols”BBO canonical dataset 在**当前环境存储下
无法落地**。按 M2-A 纪律：不缩小窗口、不删减 symbol、不换数据源、不修改 Gate、
不自行扩大范围 → **停止 M2-A，记录证据**。

## 5. 需要人工决策的选项（未执行）

* **A**：提供额外存储（≥ ~260 GB 可用）后按原 scope 重试；
* **B**：人工批准缩小窗口 / symbol 子集作为新的 M2-A dataset contract；
* **C**：人工批准 M2-A 分解（如“能力 + 单 symbol 全窗口试点”作为交付单元）；
* **D**：人工授权删除/迁移既有数据释放空间（破坏性操作）。

## 6. 状态

* `M2-A BLOCKED / WAITING_FOR_HUMAN_DECISION`（storage）
* Git HEAD：`c663ca6260750d013f9d3c162a61524167bc0bba`（本次 blocker evidence 将
  独立 commit）
* Frozen Zone 0 diff；USER WIP 原样；P5 `P5_IN_PROGRESS` 零触碰；未 push。
