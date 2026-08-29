# M2-H — Dataset Window / Frequency Sizing（API-first）

* 日期：2026-08-30（UTC）
* 模式：sizing（离线实测 canonical 字节 + 既有 API 实测）；不 acquisition。
* 完整 48-cell matrix 见 `evidence.json`。

## 1. 实测基础

* Canonical parquet（zstd）bytes/row：**1s=29.2、3s=31.2、5s=33.8 B/row**（离线实测）。
* API 对象数 = symbols × days × 24；free-tier 实测 ~11–42s/object（估算取 12s）。
* 内存：逐小时有界（~30–150MB）；临时存储 ≤0.02 GB。

## 2. 关键结果（精选）

| 组合 | canonical expected | objects | free-tier runtime | h12 OOS legs |
|---|---:|---:|---:|---:|
| 6M × 5sym × 5s | 0.40 GB | 21,840 | ~73 h | 68 ✅ |
| 6M × 3sym × 5s | 0.30 GB | 13,104 | ~44 h | 68 ✅ |
| 12M × 5sym × 5s | 0.81 GB | 43,800 | ~146 h | 140 ✅ |
| 12M × 7sym × 1s | 3.06 GB | 61,320 | ~204 h | 140 ✅ |
| 3M × 5sym × 5s | 0.24 GB | 10,800 | ~36 h | 30 ❌ |

* **存储不再是约束**（canonical 0.15–3.06 GB，远低于 19.9 GB）；
* **API free-tier 运行时间是约束**（22–204h；keyed/S3 未测但预期大幅下降）。

## 3. Pareto Frontier（Research value × Evidence × Storage × API cost）

* 统计可行（h12 OOS≥50）仅限 **≥6M** 窗口；
* 5s 频率在保持 4h bar 能力下 canonical 最小（≈1/5.8 of 1s）；
* symbol 数影响 runtime 线性，对 h12 legs（top-1/bottom-1）无影响；
* **证据上限仍为 L2**（update-id UNRESOLVED）——在 M2-B 解决前，任何 cell 均
  不可 acquisition-ready。

## 4. 结论

候选 Pareto 前沿（sizing 层面）：**6M–12M × 3–5 symbols × 5s**；
最终选择须待 M2-B 语义解决 + 人工批准。

## 5. Git / Frozen / WIP / 合规

* HEAD：`d27bd86…`（本阶段独立 commit）
* Frozen 0 diff；P5 0 touch；USER WIP 原样；acquisition/canonical/prereg/
  Discovery/OOS：NO；push/PR：NO。
