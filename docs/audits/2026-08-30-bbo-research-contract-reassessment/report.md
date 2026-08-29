# M2-D — BBO Research Contract Reassessment（只读）

* 日期：2026-08-30（UTC）
* 模式：只读；不改 Master Guide / BBO contract / Gate / evaluator / validation。
* 依据：仓库真实状态（M2-B BLOCKED / SEMANTICS_UNRESOLVED；M2-C 已提交待官方回复）；
  现有 pipeline（orderbook_bbo.py）与 M2-A.3 sizing 实证。

## 1. Dataset Contract Audit

| 项 | 现状 |
|---|---|
| Source | CryptoHFTData orderbook API（binance_futures，hourly parquet） |
| Source status | **update-id semantics UNRESOLVED**（M2-B BLOCKED）；官方澄清已提交（M2-C，HTTP 200，待回复） |
| Symbols | 候选 7：ADA/AVAX/ETH/LINK/NEAR/SOL/UNI |
| Window | Latest-3M/6M/9M/12M（均以 2026-08-29T00:00Z 为终点；覆盖 2025-06-28 起，12M 完整） |
| Timezone | UTC |
| Frequency | event → 5s BBO → 4h research bar |
| Coverage | 日/小时对象存在性抽查通过；**per-symbol-hour 完整性 NOT PROVEN** |
| Completeness | **UNRESOLVED** |

## 2. BBO 字段：source-native vs derived

* **source-native：NONE**（orderbook 为 level-by-level snapshot/update；无原生 best
  bid/ask）。
* **derived（重建后）**：best_bid、best_ask、bid_qty、ask_qty、mid_price、
  spread_bps、microprice、imbalance（top-of-book）。

## 3. Research Aggregation 语义（逐级明确）

* **event-level**：每 depthUpdate 事件应用全部 level 行后取 best bid/ask（as-of）；
  snapshot 锚点 + book 不变量校验；update-id 连续性 **UNRESOLVED**。
* **5s BBO**：bucket `[t, t+5s)`，取桶内最后事件的 as-of 状态；空桶 carry-forward；
  首个事件前无 book 状态 → fail-closed；`bucket_start_ms=t`。
* **hour boundary**：整点 snapshot 重锚；`event_time < hour_start` 的上一小时尾部
  跳过；小时文件独立处理。
* **4h research bar**：由 5s 序列 as-of 导出；entry t+1 open / exit t+1+h close
  （冻结 evaluator 语义）。
* **Timezone**：所有边界均为 UTC。

## 4. OOS 结构（wave2a._window_bounds；top-1/bottom-1 ⇒ 2 legs/event）

| Window | n(4h) | h6 oos_start/events/legs | h12 oos_start/events/legs | h12 ≥50 |
|---|---:|---:|---:|---|
| 3M | 540 | 336 / 33 / 66 | 348 / 15 / **30** | NO |
| 6M | 1092 | 671 / 69 / 138 | 679 / 34 / **68** | YES |
| 9M | 1638 | 1004 / 105 / 210 | 1010 / 52 / **104** | YES |
| 12M | 2190 | 1341 / 141 / 282 | 1347 / 70 / **140** | YES |

* **结论**：h12 primary OOS N≥50 仅对 ≥6M 窗口可达；3M h12 = 30 < 50。
  **不得为满足 N 事后调整**窗口/horizon/ranking/symbol/threshold——在 contract
  中固定后执行。

## 5. 结论

Contract reassessment 完成（只读）。关键约束不变：completeness 仍 UNRESOLVED；
任何最终 Dataset Contract 必须先解决（或人工批准豁免）M2-B 语义问题。

## 6. Git / Frozen / WIP / 合规

* HEAD：`85fd048e639d6e86d0b9cbd52ffce3dd79f2dfec`（本阶段将独立 commit）
* Master Guide / BBO contract / Gate / evaluator / validation：未改；
  P5 0 touch；Frozen 0 diff；USER WIP 原样；acquisition/canonical/prereg/
  Discovery/OOS：NO；push/PR：NO。
