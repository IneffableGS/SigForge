# M2-I — Symbol Universe Optimization

* 日期：2026-08-30（UTC）
* 模式：sizing/评估（只读）；不批准任何方案。

## 1. 输入（实测）

* Canonical 5s 每 symbol/day 大小固定（17,280 rows ≈ 0.58 MB）→ **存储不再是
  symbol 区分因素**。
* API 对象数 = days × 24 × symbols（线性）；**每个对象 fetch 耗时≈对象大小**
  （free-tier 实测）。
* 流动性/活跃度代理 = 每小时 raw orderbook 对象大小（2026-08-28 h12 实测）：
  ETH ~19.3MB、SOL ~12.7MB、LINK ~4.0MB、ADA ~3.7MB、UNI ~3.2MB、
  AVAX ~2.6MB、NEAR ~2.7MB。
* OOS h12 legs（top-1/bottom-1，≥2 symbols）与 symbol 数无关：6M=68、12M=140。
* Evidence level：所有 symbol 均被 update-id 语义问题限制在 **L2**。

## 2. 维度

| symbol | 活跃度代理 | 相对 API 成本 | BBO 相关性 |
|---|---:|---:|---|
| ETH | 最高 | 7× | 主流通缩 spread，信号小 |
| SOL | 高 | 4.7× | 主流通缩 spread |
| ADA/LINK | 中 | 1.4–1.5× | 中等 |
| UNI/AVAX/NEAR | 低 | 1× | 小币宽 spread，噪声大 |

## 3. 方案（仅建议）

| 方案 | symbols | 说明 | research value | 统计力 | storage | 风险 | evidence |
|---|---|---|---|---|---|---|---|
| **minimum sufficient** | {SOL, NEAR, UNI} | 1 主力 + 2 小币 | 中高 | h12 68 legs (6M) | 低 | 中 | L2 |
| **recommended** | {SOL, ADA, LINK, NEAR, UNI} | 主力+多档 | 高 | 68 legs (6M) / 140 (12M) | 低 | 中 | L2 |
| **expanded** | 7 symbols | 全覆盖 | 最高 | 同 legs | 低 | 高（API 成本/噪声） | L2 |
| **backup** | {AVAX, NEAR, UNI} | 最低 API 成本 | 中 | 68 legs (6M) | 低 | 中 | L2 |

* API 成本排序：backup < minimum < recommended < expanded（≈对象数 × 平均大小）。
* **任何方案均不改变 evidence 上限（L2）**；M2-B 未解决前无 acquisition-ready。

## 4. 结论

推荐（sizing 层面）：**{SOL, ADA, LINK, NEAR, UNI} × 6M–12M × 5s**；最终选择
待 M2-B 语义解决 + 人工批准。

## 5. Git / Frozen / WIP / 合规

* HEAD：`841f341…`（本阶段独立 commit）
* Frozen 0 diff；P5 0 touch；USER WIP 原样；acquisition/canonical/prereg/
  Discovery/OOS：NO；push/PR：NO。
