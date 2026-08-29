# M2-A.1 — BBO Capability Validation Unit（BTCUSDT × R2 全窗口）：FAIL-CLOSED

* 日期：2026-08-29（UTC）
* 结果：**`BBO_CAPABILITY_VALIDATION_FAILED`**（blocker：storage）
* 模式：只读审计 + 存储可行性核验；**未下载任何数据**；未添加未经验证的代码；
  未改变 scope / Gate / 数据源；未创建 prereg；未执行 OOS/Discovery；未触碰 P5。
* 依据：Master Execution Guide（APPROVED）§4 M2 / §8 / §9 / §11 / §12 +
  本轮授权边界（尤其 #14：存储不可行 → 立即 fail-closed）。

## 1. Capability Audit（复用优先，确认最小缺口）

现有 BBO/bookTicker 能力可直接复用，与 M2-A blocker evidence 一致：

* `BinanceOfficialBookTickerProvider`、`CsvBookTickerProvider`、`QuoteSchema`
  （`l1_providers.py`）
* `l1_acquisition.py`（download / scan / ingest / manifest / coverage audit）
* `MicrostructureStore` + `StoreSpreadProvider`（`microstructure.py`）
* `r2_window.py`（窗口定义 `2023-06-01..2024-03-29`）
* R2 probe evidence（57 天 / 137,328,866 rows / venue_verified）
* `orderflow_dataset_finalize.py` canonical manifest/fingerprint 模式（F1==F2）

最小缺口 = 窗口级单 symbol 采集 orchestrator + canonical finalizer（镜像
orderflow 模式）。**按 M2-A.1 纪律未实现**：真实 E2E 不可能时，最小编排代码
只在真实 E2E 触发时增加（YAGNI；未经验证的代码无价值）。

## 2. 存储可行性（下载前置条件，决定性）

* BTCUSDT R2 窗口官方 archive：**303/303 文件，压缩后 47.08 GB**
  （min 45.6 MB / max 452.1 MB / avg 159.1 MB 每日）。
* 可用空间（当前实测）：

| 卷 | 可用 |
|---:|---:|
| C: | 4.0 GB |
| D:（工作区） | **24.91 GB** |
| S: | 24.11 GB |

* 结论：**没有任何单一可写卷 ≥ 47.08 GB**；工作区 D: 缺口 ≈ 22.17 GB；
  D+S 合计 49.02 GB 但分属两个卷，无法承载单一 canonical 数据目录。
* 按边界 #14：**不下载、不清理用户数据、不找第三方 fallback、不改 scope。**

## 3. 结果

`BBO_CAPABILITY_VALIDATION_FAILED`（storage blocker）

* 不转向 ETH/SOL；不缩短窗口；不进入 OI/Basis/Depth；不继续 Research。
* 未创建 prereg；未执行 Discovery/OOS；未产生 candidate；未改任何
  Gate/evaluator/validation/governance/Frozen Zone/evidence semantics。

## 4. 需要人工决策的选项（未执行）

* **A**：提供 ≥ ~50 GB 单一可写卷（或扩容 D:）→ 按原 scope 重试 M2-A.1；
* **B**：明确授权删除/迁移既有数据以释放工作区空间（破坏性操作）；
* **C**：批准不同的交付单元（如缩短窗口试点）→ 属于改变授权 dataset contract。

## 5. Git / Frozen / WIP

* HEAD：`58db2daf2957a0e3c155d03c0507927cd0b22d19`（本次 fail-closed evidence
  将独立 commit）
* Frozen Zone 0 diff；staged 空；USER WIP 原样（3 件既有 modified 未动）
* P5 `P5_IN_PROGRESS`（day-0 `2026-08-28T14:43:25Z`）零触碰；未 push/PR。
