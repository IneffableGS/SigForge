# CI Block Size 8 vs 12 — Statistical Justification

* 日期：2026-09-05（UTC）
* 模式：只读统计分析（synthetic probes on existing machinery）；不改
  Contract、不实施、不采集、不创建 Research Unit、不 LOCK。
* 范围：为 BTC-only h6 × 60d Validation（decision timestamps ≈ 59）的
  `time_block_bootstrap_mean_ci` block size 候选 {8, 12} 提供统计依据。

---

## 1. 结论摘要

```text
STATISTICAL RECOMMENDATION = BLOCK 8（若必须在 8/12 中选择）

但：现有 time_block_bootstrap_mean_ci 在 n_ts≈59 下两种 block size 均
显著 under-cover（empirical coverage 83–86% vs nominal 95%），方差被
系统性低估（bootstrap SD ≈ 0.79–0.87 × 理论 SD）。这是
BLOCKER —— CI machinery 在目标样本量下未校准，需在 Binding Contract
前解决（实现修正或校准验证）；block 8/12 的选择本身不是最终问题。
```

---

## 2. 测试条件

* n_ts = 59（60 clean days × 1 decision/day @h6，`sampling_interval =
  horizon = 6 bars`；现有 evaluator 语义）；
* 数据：iid N(0,1) 与 AR(1)（phi ∈ {0, 0.2, 0.4, 0.6}）synthetic
  returns；null mean = 0；percentile CI 2.5/97.5；
* machinery：`wave2b.time_block_bootstrap_mean_ci`（未修改）；
* 对比基线：`bootstrap_mean_ci`（naive）与 t-CI（n=59）；
* n_sim = 250–400 per cell；seed 固定；scratch 位于 gitignored 目录。

---

## 3. 结果

### 3.1 校准（iid，目标 95%）

| Method | Coverage @n_ts=59 | Coverage @n_ts=120 |
|---|---:|---:|
| t-CI（baseline） | 94.3% | — |
| naive bootstrap | 94.0% | ~93% |
| block 8 | 85.6% | 92.7% |
| block 12 | 83.2% | 89.7% |

### 3.2 方差（bootstrap SD / theoretical SD，iid）

| block | @n_ts=59 | @n_ts=120 |
|---|---:|---:|
| 8 | 0.87 | 0.89 |
| 12 | 0.79 | 0.87 |

### 3.3 依赖结构（AR(1)，n_ts=59；coverage）

| phi | block 8 | block 12 |
|---|---:|---:|
| 0.0 | 81.3% | 82.0% |
| 0.2 | 77.7% | 78.0% |
| 0.4 | 67.0% | 73.3% |
| 0.6 | 57.0% | 66.0% |

---

## 4. 解读

1. **两种 block size 在 n_ts≈59 均未校准**：under-coverage 10–17
   percentage points（iid），dependence 下更大；
2. 根因（机制级）：截断式块重采样（draw ceil(n/b) blocks, truncate to
   n）系统性低估方差；低估随 block size 增大而加重（SD ratio 0.87 →
   0.79）。这不是 simulation artifact——n=120 仍存在（0.89/0.87）；
3. 交叉验证：repo tests 只断言 "CI contains mean" / "adaptive block
   keeps variance"——**无 empirical coverage 断言**，故未捕获该缺陷；
4. block 8 vs 12 的方向性：
   * iid 下 block 8 更接近校准（85.6% vs 83.2%）且方差低估更小；
   * 强依赖下 block 12 相对更稳（phi=0.6：66.0% vs 57.0%），但仍远低于
     95%；
   * 期望中"更大 block → 更保守 CI"的机制被方差低估掩盖（block 12 的
     CI 反而更窄——SD 0.79 vs 0.87）；
   * 由于未知真实信号依赖结构，且在目标 n 下两种选择都不满足 95%
     校准，**block 8 是两者中更可辩护的选择**（更小偏差、更窄的
     校准差距），但前提是 CI machinery 本身先被修正/校准。

---

## 5. Contract 影响

```text
HUMAN GATE REQUIRED（维持）：
  - 若采用现有 machinery：统计证据建议 block 8（不替 Human 做最终决定）；
  - BLOCKER：time_block_bootstrap_mean_ci 在 n≈59 下未校准 → Binding
    Contract 前必须解决（修正实现 / 换用已校准方法 / 证明真实依赖结构
    下该偏差可接受）。
```

不改动 Contract Draft；本报告作为该 Human Decision 的统计输入。

---

## 6. Git / Safety

```text
HEAD = 6c674fb · branch = master · staged = none
modified（本轮）= none
untracked（新增）= docs/audits/2026-09-05-ci-block-size-8-vs-12/
  （report.md）+ evidence.json
Contract / Governance / M2 / M2′ / Track F / P5 / Frozen / Execution /
Production = 全部 unchanged
NO DATA ACQUISITION · NO DISCOVERY · NO LOCK · NO TRADE
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
