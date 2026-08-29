# BBO Current-Market Dataset Sizing & Research Replanning（只读规划）

* 日期：2026-08-29（UTC）
* 状态：**BBO CURRENT-MARKET SIZING → WAITING_FOR_HUMAN_APPROVAL**
* 模式：只读（S3 元数据 + 代码/evidence 审计）；未下载任何数据；未修改
  production code；未创建 prereg；未执行 Discovery/OOS；未触碰 P5。
* 依据：Master Execution Guide（APPROVED）§4 M2 / §8 / §9 / §11 / §12；
  既有 BBO/R2 evidence；`BinanceOfficialBookTickerProvider`；`r2_window.py`；
  canonical/fingerprint 实现。

## 1. 关键事实：官方 archive 没有“当前市场”BBO 数据

* daily bookTicker：**2023-05-16 .. 2024-03-30**（7 个 symbol 各 320 文件，
  之后无任何文件）。
* monthly bookTicker：**2023-05 .. 2024-04**（2024-04 为部分日，
  provider docstring：partial 2024-04-01）。
* **结论：官方 BBO 历史档案止于 2024-04；不存在 2024-04 之后的任何 BBO 数据。**
  “最新可用历史窗口”只能以 **2024-03-30** 为终点；真正“当前市场”BBO 只能
  走 forward self-collection（另一条数据路径，无历史），不在本 sizing 范围。

## 2. 固定 7-symbol Universe 与候选窗口

* Universe：ADAUSDT, AVAXUSDT, ETHUSDT, LINKUSDT, NEARUSDT, SOLUSDT, UNIUSDT。
* 候选窗口（以 archive 真实日期为准）：
  * **W3M** 2024-01-01..2024-03-30（90 天，540×4h bar）
  * **W6M** 2023-10-01..2024-03-30（182 天，1092×4h bar）
  * **WFULL** 2023-05-16..2024-03-30（320 天，1920×4h bar）
  * 18m / 24m 窗口**在 archive 中不存在**（档案总长仅 ~10.5 个月）。
* 所有窗口 × symbol：缺失日期 = 无（完整覆盖）。

## 3. Per-symbol 尺寸（压缩字节，S3 元数据精确统计）

| symbol | W3M GB | W6M GB | WFULL GB |
|---|---:|---:|---:|
| ADAUSDT | 3.96 | 6.84 | 9.99 |
| AVAXUSDT | 3.83 | 7.07 | 8.74 |
| ETHUSDT | 19.21 | 28.74 | 40.30 |
| LINKUSDT | 3.60 | 7.06 | 9.94 |
| NEARUSDT | 2.89 | 4.59 | 6.10 |
| SOLUSDT | 10.72 | 17.32 | 21.89 |
| UNIUSDT | 1.74 | 3.15 | 4.38 |
| **7 symbols 合计** | **45.96** | **74.77** | **101.35** |

## 4. D: 存储预算

* D: 当前可用 **24.91 GB**。
* 建议安全余量 ≥ 5 GB → **conservative budget ≈ 19.9 GB**；
  极限（2 GB 余量）≈ **22.9 GB**（tight budget）。

## 5. Universe × Window Sizing Matrix（重点组合）

| 组合 | W3M GB | W6M GB | WFULL GB | 保守预算内? |
|---|---:|---:|---:|---|
| 7 symbols | 45.96 | 74.77 | 101.35 | NO |
| ETH+SOL | 29.93 | 46.06 | 62.19 | NO |
| ETH+SOL+ADA/AVAX/LINK/NEAR/UNI | 31.67–33.89 | 49.21–53.13 | 66.57–72.18 | NO |
| **SOL+ADA+NEAR+UNI** | **19.31** | 31.90 | 42.36 | **W3M YES** |
| **SOL+AVAX+NEAR+UNI** | **19.18** | 32.13 | 41.11 | **W3M YES** |
| SOL+ADA+AVAX | 18.51 | 31.23 | 40.62 | W3M YES |
| SOL+NEAR+UNI | 15.35 | 25.06 | 32.37 | W3M YES |
| SOL alone | 10.72 | 17.32 | 21.89 | W3M/W6M YES |
| ETH alone | 19.21 | 28.74 | 40.30 | 仅 W3M（1 symbol） |
| **ADA+LINK+NEAR** | 10.45 | **18.49** | 26.03 | **W3M/W6M YES** |
| ADA+NEAR+UNI | 8.59 | 14.58 | 20.47 | W3M/W6M YES |
| ADA+LINK+UNI | 9.30 | 17.05 | 24.31 | W3M/W6M YES |
| ADA+AVAX+NEAR | 10.68 | 18.50 | 24.83 | W3M/W6M YES |

* ETH 无法与任何其它 symbol 在 ≤19.9 GB 内组合（ETH 任何窗口都吃掉预算主体）。

## 6. 统计样本可行性（重要约束）

* 冻结 Gate：primary OOS samples ≥ 50。
* 小面板（3–4 symbol）用 top-1/bottom-1（2 legs/event）时：
  * **W6M（n=1092，3 symbol）**：h12 OOS ≈ **68 legs ≥ 50** ✅
  * **W3M（n=540，4 symbol）**：h12 OOS ≈ **30 legs < 50** ⚠️
    （h6 可 ≥50，但改变 primary 约定；或需更长窗口）
* 结论：统计可行性是 BBO prereg 设计的硬约束；**推荐方案必须能支撑 n≥50**。

## 7. 推荐（仅建议，未批准未执行）

### 主方案（PROPOSED CONTRACT CHANGE）
**W6M × {ADA, LINK, NEAR} = 18.49 GB**（546 files）
* 理由：保守预算内唯一同时满足 ①完整覆盖 ②3-symbol 横截面 ③h12 OOS ≈68 legs≥50
  的方案；archive 终点对所有选项同为 2024-03-30，W3M 的“更新”收益有限。

### 备选 1（PROPOSED CONTRACT CHANGE）
**W3M × {SOL, ADA, NEAR, UNI} = 19.31 GB**（360 files）
* 最新尾部 + 最高 symbol 多样性（含 SOL）；统计 caveat：h12 OOS ≈30 legs<50，
  prereg 设计必须处理（如 h6 primary 或加长窗口）。

### 备选 2（PROPOSED CONTRACT CHANGE，仅 tight budget）
**W6M × {SOL, UNI} = 20.47 GB**（364 files）
* 含 SOL、182 天、h12 OOS ≈68 legs；仅 2 GB 余量下可行；2-symbol 横截面。

> 三者均改变 Master Guide M2 现有 BBO dataset contract（R2 窗口 × 19 symbols
> 2023-06-01..2024-03-29）→ **标记为 PROPOSED CONTRACT CHANGE，等待人工批准**。

## 8. 下一人工 Approval Gate

人工批准任一（或修改后）方案后，才进入对应的 acquisition 授权（数据下载仍按
§11 单独批准）；prereg / Discovery 各自再批准。**本 sizing 不构成任何授权。**

## 9. Git / Frozen / WIP

* HEAD：`bfe3e9053f24be021798b3739041bac8eaf89f60`（本次 sizing evidence 将
  独立 commit）
* 本轮下载数据：**NO**；修改 production code：**NO**；Frozen Zone 0 diff；
  P5 0 touch；USER WIP 原样；未 push/PR。
