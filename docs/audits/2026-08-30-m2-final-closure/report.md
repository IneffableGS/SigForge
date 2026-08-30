# M2 Final Execution Checkpoint — FAIL-CLOSED（2026-08-30）

* 状态：**`M2 = BLOCKED`（M2-J contract 无法由 CryptoHFTData 满足）**
* 模式：只读探测 + 真实 E2E 验证；**未执行大规模 acquisition**（契约 Gate 前置
  判定不可满足，避免下载 21,840 个对象制造“看似完成”的 M2）；无代码修改。
* Evidence-first / Contract-first / Gate-first / Fail-closed。

## 1. M2-J Contract（人工批准）

```text
Provider: CryptoHFTData      Venue: binance_futures
Symbols:  {SOL, ADA, LINK, NEAR, UNI}
History:  Latest-6M  [2026-02-28T00:00Z, 2026-08-29T00:00Z)
Target:   5s BBO canonical    Model: Model 2
```

## 2. 已核验（真实证据）

### 2.1 对象可用性（匿名 API，无 key）

* `GET /download?file=binance_futures/{date}/{HH}/{SYMBOL}_orderbook.parquet`
  → 200 parquet；5 symbols 在 2025-11-01、2026-02-27/28、2026-08-28/29 等
  抽样日期全存在；单小时压缩大小 ≈ 1.2–13.5 MB（SOL 最大）。
* `/v1/status`：仅当前小时 availability 弱信号（`min_objects=5`），非历史清单
  ——与官方回复一致。

### 2.2 Schema（真实对象）

13 列：`event_time, event_type, first_update_id, final_update_id,
prev_final_update_id, last_update_id, order_count, price, quantity,
received_time, side, symbol, transaction_time`。snapshot 行 `first_update_id`
NaN 且 `last_update_id` 有值；update 行 `last_update_id` NaN。

### 2.3 Snapshot 锚点普查（决定性问题）

按 symbol × 日期 × 小时抽样解码 `event_type=="snapshot"` 行数：

| 日期/小时 | SOL | ADA | LINK | NEAR | UNI |
| --- | --- | --- | --- | --- | --- |
| 2026-02-25..03-04（00/23） | 0 | 0 | 0 | 0 | 0 |
| 2026-03-15..07-15（12:00） | 0 | 0 | 0 | 0 | 0 |
| 2026-07-16（12:00） | 0 | 0 | 0 | 0 | 0 |
| 2026-07-20..08-01（12:00） | 0 | 2000 | 2000 | 0 | 0 |
| 2026-08-03..08-09（12:00） | 0 | 0 | 0 | 0 | 0 |
| 2026-08-10（12:00） | 2000 | 2000 | 2000 | 2000 | 2000 |
| 2026-08-22..08-28（00/12/23 密集） | 部分 | 部分 | 部分 | 密集 | 密集 |

**结论**：窗口起点 2026-02-28T00:00Z 对全部 5 symbols **无任何 snapshot /
checkpoint 锚点**；最早锚点 ADA/LINK≈2026-07-20、SOL/NEAR/UNI≈2026-08-10。
未锚定跨度：SOL/NEAR/UNI ≈ 162/182 天（~89%），ADA/LINK ≈ 142/182 天（~78%）。

## 3. 真实 E2E（验证 fail-closed 语义）

* **SOL 2026-02-28/00（无锚）**：`replay_to_bbo` → 按契约 fail-closed
  （`update before any anchor (no snapshot and no prior hour)`）。
* **LINK 无锚跨小时链**：08-27/22 最后 `final u` == 08-27/23 首事件 `pu`
  （11408457102535 == 11408457102535，链本身连续）；但空 book 重放立即
  fail-closed（`delete-of-unknown level 13.033`）→ 证明无锚无法重建 book。
* **NEAR/SOL 08-27/23（有 checkpoint）**：真实文件行序为
  `checkpoint(23:00:00) → 前一小时尾部(22:59:59.888…)`，恰在原始行序 idx=1366
  处产生 1 个 event_time 回退 → 现行 replay 的 raw-order disorder 检查将其
  判失败。工程上需“先排序再校验链 + 跨小时 book carry”才能处理锚定尾部
  ——记录为工程 finding，**未执行**（dataset 已被契约 Gate 阻断，不制造改动）。

## 4. 为什么是 BLOCKED 而不是 COMPLETE

契约固定 Latest-6M 窗口；CryptoHFTData `binance_futures` orderbook archive
在该窗口内 **~78–89% 的小时无 book-state 锚点**，diff stream 无法从空簿重建
（官方亦明确：无起始 snapshot 的 hourly object 不能从空状态重建 full book）。
允许的补救路径（前序小时链）需要存在某个锚点 bootstrap；最早锚点远晚于窗口
起点。**不缩小窗口、不换源、不用 Binance 补洞、不从空簿伪造** → 契约不可满足
→ FAIL-CLOSED。

## 5. Evidence Level

```text
L0 metadata existence ......... SUPPORTED（对象存在/可枚举）
L1 schema/parse ............... SUPPORTED（13 列可解析）
L2 book-state invariants ...... NOT_ACHIEVED（窗口内 book 不可重建；仅锚定尾部可达）
L3 event completeness ......... NOT_PROVEN
L4 source completeness ........ NOT_PROVEN
L5 independent validation ..... NOT_PROVEN
```

## 6. 回归 / 代码

* 本轮 **0 行代码改动**（无 commit）；现有测试不受影响。
* M2-B validator 上一轮 re-validation（35 tests）与全仓库
  `4891 passed / 0 failed` 保持为最新基线。

## 7. Governance

* Frozen Zone / Master Guide / Current Technical Direction / Gate/evaluator /
  `data/r3_window` / P5 / `pilot_soak_daily_check.py`：**0 diff / 0 touch**。
* USER WIP 3 件原样；无 staged；未 push/PR。
* 未 acquisition（仅只读探测）、未 canonical build、未 prereg/Discovery/OOS、
  未 live。

## 8. 下一人工 Gate

`M2 = BLOCKED（FAIL-CLOSED）→ WAITING_FOR_HUMAN_DECISION`

可选方向（均需新的人工契约批准，本 checkpoint 不选）：

1. **重定窗口**为锚点可用子集（如 2026-08-10 起或按 symbol 分列），作为新的
   M2-J' contract；
2. 接受 `COMPLETE_WITH_DATA_LIMITATION` 语义并重新定义 deliverable（当前契约
   不允许）；
3. 请求 CryptoHFTData 提供/backfill 早期 checkpoint，或确认是否有未公开的
   snapshot 机制；
4. 放弃该 source 的 BBO Research（M2 终结）。
