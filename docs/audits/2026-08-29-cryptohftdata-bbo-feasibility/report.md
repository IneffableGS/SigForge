# CryptoHFTData BBO/L2 Feasibility & Research Dataset Replanning（只读）

* 日期：2026-08-29（UTC）
* 状态：**`CRYPTOHFTDATA_BBO_L2_FEASIBILITY → WAITING_FOR_HUMAN_APPROVAL`**
* 模式：只读；未大规模下载（仅 headers-only 探测 + 4 个内存级 schema 样本，
  未落盘）；未创建 prereg；未 Discovery/OOS；未触碰 P5；未改 Gate/evaluator/
  evidence semantics；未 push/PR。

## 1. CryptoHFTData Capability Audit

* 来源：`api.cryptohftdata.com`；SDK `cryptohftdata==0.7.0`（pin）；仓库适配器
  `src/sigforge/research_data/cryptohftdata.py`；S3/R2 transport（需 API key，
  当前环境 **无 key**）。
* orderbook 数据类型存在：`binance_futures` 856 symbols、`binance_spot` 1996；
  **7 个研究 symbol + BTC 全部存在**（futures 与 spot）。
* 对象布局：`{exchange}/{YYYY-MM-DD}/{HH}/{symbol}_orderbook.parquet`
  （2026-08-19 前为 `.parquet.zst`，下载 API 别名 + SDK 解压）。
* **实测 schema（重要，与 SDK 文档不符）**：列为
  `received_time, event_time, transaction_time, symbol, event_type,
  first_update_id, final_update_id, prev_final_update_id, last_update_id,
  side, price, quantity, order_count`；`price/quantity` 为 **string**；
  `event_type` 样本均为 **"update"**（Binance diff-depth 增量流，逐 level 行），
  **首个覆盖文件（2025-06-28）含 "snapshot"** 锚点。
* **跨小时连续性已验证**：UNI 2026-08-28 h11 `final_update_id=11413078712267`
  == h12 `prev_final_update_id` → 小时文件 update-id 链连续。
* 行数/小时：UNI 275,931；ETH 3,644,463；BTC 首个覆盖文件 5,830,161。

## 2. Binance vs CryptoHFTData 数据路径

| | Binance 官方 bookTicker | CryptoHFTData orderbook |
|---|---|---|
| 覆盖 | 2023-05-16..2024-03-30（daily） | **2025-06-28..2026-08-29（当前）** |
| 内容 | BBO 报价流 | diff-depth 增量更新 + 起始 snapshot |
| 粒度 | 逐报价事件 | 逐 level × 逐 depthUpdate 事件 |
| 文件 | daily zip | hourly parquet |
| 结论 | **两者无重叠日期 → 历史交叉验证不可行** | |

## 3. 最新数据覆盖

* 起始：**2025-06-28**（06-27 404，06-28 存在）。
* 最新：**2026-08-29**（当前）；建议以最新已闭合小时为 dataset 终点。
* 完整性抽查：BTC 2026-08-28 24/24 小时存在（562.1 MB/天）；连续性抽查日期
  均存在。全量小时级完整性留待采集时 fail-closed 验证。

## 4. Latest-3M / 6M / 12M Sizing（raw L2，压缩 parquet，估算）

* per-symbol 日均（MB，2026-08-28 采样 + BTC 全天校准 ×1.18）：
  ADA 119 / AVAX 76 / ETH 533 / LINK 123 / NEAR 79 / SOL 348 / UNI 98 / BTC 562。
* 7 symbols：**3M ≈ 123 GB；6M ≈ 208 GB；12M ≈ 367 GB**（+BTC 再增 ~40%）。
  → **任何全 7-symbol 组合在任何窗口都远超 D: 预算（19.9 GB）。**

## 5. 7-Symbol Sizing 结论

7 symbols raw L2（任何窗口）不可行；ETH/BTC/SOL 单 symbol 也超过预算
（3M：ETH ~49 / BTC ~52 / SOL ~32 GB）。仅小型 symbol 单/双 symbol 可行。

## 6. Symbol Subset Optimization

* raw 单 symbol：AVAX/NEAR ~7 GB（3M）、~12 GB（6M）；UNI 9/15；ADA 11/17；
  LINK 11/18 → 6M 单 symbol 在 conservative 预算内。
* raw 双 symbol × 3M（≤19.9）：{AVAX,NEAR} 14.3、{ADA,NEAR} 18.3、
  {LINK,NEAR} 18.6、{AVAX,UNI} 16.0、{LINK,AVAX} 18.3。
* BBO-derived（~0.5×）可容纳 3-symbol × 6M：{AVAX,NEAR,UNI} ~19.7 GB。

## 7. L2→BBO Feasibility

* **可行但有前提**：snapshot 锚点（2025-06-28）+ update-id 跨小时连续 → 可从
  snapshot 确定性重放重建 book；BBO/mid/spread/microprice/imbalance 可在每个
  depthUpdate 后计算。
* **必须验证/风险**：snapshot 完整性；任一小时缺失会打破链（fail-closed）；
  SDK 文档与实测 schema 不一致；price/qty 为 string（需精度处理）；
  `.parquet.zst`/`.parquet` 双拼写。

## 8. Architecture A vs B

| 维度 | A：保留完整 L2 | B：流式重建 BBO-only |
|---|---|---|
| 磁盘 | raw L2（见 sizing） | ~0.5× raw（BBO parquet） |
| 内存峰值 | 单小时文件 + book 状态（有界） | 同流式；输出更小 |
| 可重建性 | 离线 F1==F2（保留 raw） | 需重下载/重推导 或 store-only 指纹 |
| evidence 强度 | 与现行 canonical 语义一致 | **改变 evidence/rebuild 语义** |
| Governance | 现有语义可容纳 | **PROPOSED CONTRACT CHANGE** |

## 9. D: Storage Feasibility

* D: 可用 24.91 GB；conservative 19.9 / tight 22.9；S: 不可用；不删除/迁移。
* 可行组合见 §6/§11；**全 7-symbol 不可行**。

## 10. OOS Statistical Feasibility

* 冻结 Gate：primary OOS ≥ 50。窗口 4h bars：3M 540 / 6M 1092 / 12M 2190。
* top-1/bottom-1 小面板 h12 OOS legs 估算：3M 30 / **6M 68** / 12M 150。
* → **6M 或更长窗口才能在小面板下满足 n≥50（h12）**。

## 11. Binance Overlap Validation

* CryptoHFTData 起始 2025-06-28 vs Binance 官方 bookTicker 止于 2024-03-30：
  **无重叠** → 历史交叉验证不可行。
* 替代方案（PROPOSED）：内部确定性验证（snapshot→replay 不变量、update-id
  连续、单调性、bid<ask、缺失小时 fail-closed）+ forward 实时交叉核对
  （Binance WS bookTicker vs CryptoHFTData，需另行批准）。

## 12. Primary + Backup Dataset Contracts（均 PROPOSED CONTRACT CHANGE）

* **Primary（minimum sufficient）**：**Architecture B × Latest-6M ×
  {AVAX, NEAR, UNI} ≈ 19.7 GB（BBO-only）**；1092×4h bars；h12 OOS ≈68 legs
  ≥50；3-symbol 横截面；conservative 预算内（边际）。
* **Backup #1**：Architecture B × Latest-6M × {AVAX, NEAR} ≈ 12.1 GB；
  余量充足、统计可行、多样性较低。
* **Backup #2**：Architecture A（保留 raw） × Latest-6M × {NEAR} ≈ 12.4 GB；
  保持现有离线 F1==F2 语义；单 symbol（能力验证/兜底，无横截面）。

## 13. Contract Changes（全部 PROPOSED，未批准）

所有方案均替换 Master Guide M2 的 BBO contract（R2 窗口 × 19 symbols）：
新数据源（CryptoHFTData orderbook）+ 新窗口（2026）+ symbol 子集 +（Arch B）
新 canonical/rebuild 语义。**未经人工批准不得实施。**

## 14. 下一人工 Approval Gate

批准 Primary / Backup 之一（或修改方案）→ 才进入：CryptoHFTData orderbook
采集授权（需 API key 配置，另按 §11 批准）→ L2→BBO 重建管线（新代码）→
canonical/prereg → Discovery。**本审计不构成任何授权。**

## Git / Frozen / WIP

* HEAD：`d9ab514fd31a56e738f75f87d33fb3dea07b85fe`（本 evidence 将独立 commit）
* 本轮下载数据：NO（仅 headers-only 探测，未落盘）；修改 production code：NO
* Frozen Zone 0 diff；P5 0 touch；USER WIP 原样；未 push/PR。
