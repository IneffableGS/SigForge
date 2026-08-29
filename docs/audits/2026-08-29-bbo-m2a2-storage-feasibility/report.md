# M2-A.2 — Storage-Efficient Acquisition Feasibility Audit（只读）

* 日期：2026-08-29（UTC）
* 结论：**INFEASIBLE（当前 evidence semantics 下）→ FAIL-CLOSED**
* 模式：只读；未下载数据；未实现 production code；未创建 prereg；未改
  Gate/evaluator/evidence semantics；未触碰 P5。
* 依据：真实现有代码 + Binance archive S3 元数据 + R2 probe evidence。

## 1. 问题与四种机制

能否通过：① 逐日/逐文件 checksum 验证、② 流式解压解析、③ canonical 增量写入、
④ 临时文件生命周期控制，把 R2 × 19 symbols 全窗口峰值磁盘降到当前环境可承受？

## 2. 真实代码事实（决定机制效果）

* `BinanceOfficialBookTickerProvider._read_zip_text`：**整份 CSV 读入内存**
  （`f.read().decode()`）；`scan_quote_text` 用 Python `set` 保留全部时间戳
  （BTC 级单日 12–35M 行 → 内存数 GB）。现有解析**并非内存有界流式**，
  真正的“流式”需要改写现有 scan/parse（工程缺口，超出纯编排）。
* `MicrostructureStore`：SQLite 逐行 `l1_snapshots`（PK symbol+ts_ms），实测
  **≈173 B/row**（r2_l1.db 23.79 GB / 137,328,866 rows）——是**最不省空间**的形态。
* `orderflow_dataset_finalize.py` 的 canonical 语义：manifest 记录**保留在盘上的
  原始 zips 的 sha256**，`F1==F2` = 对保留的原始 zips 连续两次 `build_manifest`
  指纹一致 → **离线重建依赖原始 zip 保留**。

## 3. 真实数据事实（archive 元数据 + R2 probe）

* R2 全窗口：5,757 文件，压缩 **246.5 GB**（19 symbols）；BTCUSDT **47.08 GB**
  （303 文件，单日 45.6–452.1 MB）。
* BTCUSDT 单日行数（R2 probe 实测）：2023-06-27 = 12,962,625；
  2023-11-02 = 12,248,266；2024-02-20 = 35,229,445 → 全窗口约 **59 亿行**。
* 面板逐 symbol-day 平均 ≈ 240.9 万行（137,328,866 / 57）→ 全窗口约
  **139 亿行**。

## 4. 四种机制的效果（量化）

| 机制 | 降低什么 | 对 canonical 保留的影响 |
|---|---|---|
| 逐日 checksum | 只保证完整性 | 无（zip 须保留至校验完成） |
| 流式解压解析 | 内存/工作集峰值（≤ 单日最大 zip 452 MB + 行缓冲） | 无（且需先改写现有非流式 parse） |
| canonical 增量写入 | 决定 canonical 形态 | SQLite 逐行 ≈ 173 B/row → BTC ~1.0 TB / 19s ~2.4 TB（不可行）；紧凑列式 ~5–8 B/row → BTC 30–47 GB / 19s 70–111 GB（仍超容量） |
| 临时文件生命周期（删 zip） | 释放原始占用 | **改变 F1==F2 语义**（离线重建依赖原始 zip 保留） |

## 5. 结论

* **当前 evidence semantics 下（canonical = 保留原始 zips；F1==F2 离线重建）**：
  峰值 = 总量 = **47.08 GB（BTCUSDT）/ 246.5 GB（R2×19）**；四种机制均无法
  降低 canonical 保留 → **当前环境（最大单卷 24.91 GB / 合计 53.0 GB）不可行**。
* 任何“删 zip + 紧凑规范化存储”的方案：
  1. 需要改变 dataset contract 与 F1==F2/evidence semantics；
  2. 即便改变语义，19 symbols 紧凑列式估算 70–111 GB 仍超总容量 53 GB；
     BTCUSDT 单 symbol 30–47 GB 对 24.91 GB 亦不可行或勉强边缘。
  → 按指令**立即 FAIL-CLOSED**（不得改变 dataset contract / evidence semantics）。
* **最低峰值空间**（当前语义）：47.08 GB（单 symbol）/ 246.5 GB（19 symbols）。
* **最小编排能力**：当前语义下仅需 download+checksum+manifest+F1==F2 finalizer
  （镜像 orderflow），但**不足以解决保留量**；新语义下需要完整管线
  （下载+校验+内存有界流式解析+增量紧凑写入+删 zip+新指纹协议）——本轮未实现。

## 6. Evidence / Semantics 影响

* 未提出或实现任何 evidence/fingerprint 语义变更；现行语义保持不变。
* 触发 FAIL-CLOSED 的正是“存储可行路径必须改变 dataset contract/evidence
  semantics”这一条件。

## 7. Git / Frozen / WIP

* HEAD：`d662dcc62af3a949654e14c0fd05556bc8e24ba5`（本审计将独立 commit）
* Frozen Zone 0 diff；staged 空；USER WIP 原样（3 件既有 modified 未动）
* P5 `P5_IN_PROGRESS`（day-0 `2026-08-28T14:43:25Z`）零触碰；未 push/PR。

## 8. 需要人工决策（未执行）

* **A**：提供 ≥ ~50 GB（单 symbol）或 ≥ ~260 GB（19 symbols）单一可写卷；
* **B**：明确批准**新的 canonical contract**（如紧凑规范化存储 + 删原始 +
  重新下载重建或 store-only 指纹）——改变 evidence semantics，须人工批准；
* **C**：批准不同交付单元。
