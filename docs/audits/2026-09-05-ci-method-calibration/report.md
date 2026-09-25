# CI Method Calibration / Replacement Spike

* 日期：2026-09-05（UTC）
* 模式：只读 synthetic simulation（machinery calibration）；不改 Contract、
  不实施、不采集、不创建 Research Unit、不 LOCK。
* 目的：解决 `time_block_bootstrap_mean_ci` 在目标小样本（n_ts≈59）下
  nominal 95% CI under-cover 的问题——先诊断，再比较候选方法。

---

## 1. Executive Summary

```text
DIAGNOSIS（根因）：
  - 现实现为截断式 moving-block bootstrap：draw ceil(n/b) blocks → 截到 n
    → 系统性 variance attenuation（bootstrap SD ≈ 0.75–0.87 × 理论 SD，
    早前 probe）；且随 block 增大加重；
  - 更根本：n≈59 下任意短窗 block bootstrap 在强 AR(1)（phi=0.6）都无法
    捕获 long-run variance——bootstrap CI 宽度比 long-run 理论宽度窄
    ~7–9%（observed width ~0.93–0.95 vs theoretical ~1.02）→ 结构性
    under-coverage，不是单一实现 bug；

CALIBRATION（n_sim=200，MC SE ≈ ±3.5% per cell）：
  n=59：
    iid        : current b8 92.5% / b12 93.0%（≈calibrated）
    phi=0.4    : current b8 89.0% / b12 87.0%（under-cover ~6–8pt）
    phi=0.6    : current b8 83.5% / b12 81.0%（under-cover ~12–14pt）
    circular b8: 92.0 / 89.0 / 85.5（略优于 current，非显著）
    naive      : 96.0 / 79.5 / 62.0（phi>0 时严重 under-cover → 排除）

RECOMMENDATION：
  PRIMARY   = time_block_bootstrap_mean_ci, block_size = 8
  FALLBACK  = circular block bootstrap, block_size = 8（实现级修正，
              消除 truncation attenuation；覆盖率接近，机制更干净）
  REJECTED  = naive iid bootstrap（dependence 下严重失效）；
              stationary bootstrap（与 block 近似，不增加价值）；
              block 12（任何实现下均不比 block 8 更准）

  注意：没有任何方法在 n≈59 + 强 AR(1) 下达到 95% 校准——
  BLOCK SIZE 仍须 HUMAN GATE；且须在真实信号实现后做 empirical
  calibration gate（synthetic calibration ≠ market validity）。
```

---

## 2. 方法候选与排除理由

| Method | 是否测试 | 结论 |
|---|---|---|
| A. current `time_block_bootstrap_mean_ci` | 是 | 主候选（b8） |
| B. 修正 block bootstrap（circular/wrapped） | 是 | fallback（b8）；消除截断衰减 |
| C. moving block（truncated） | = current（A） | — |
| D. stationary bootstrap（几何块长） | 是 | 与 block 8/12 覆盖相近；不增加价值（排除） |
| E. naive（iid）bootstrap | 是 | dependence 下严重 under-cover（排除） |

排除理由：naive 忽略串行相关（phi=0.6 时 coverage 62%）；stationary
与 block 方法重复；block 12 无校准优势。

---

## 3. 校准结果（coverage / width / MC 不确定性）

n_sim=200/cell；MC SE ≈ sqrt(0.95×0.05/200) ≈ 1.5%（iid）至
sqrt(0.85×0.15/200) ≈ 2.5%（phi=0.6）→ 方法间差值 <5pt 处解释需谨慎。

### n=59（目标场景）

| Method | iid cov / width | phi=0.4 cov / width | phi=0.6 cov / width |
|---|---:|---:|---:|
| current b8 | 92.5% / 0.457 | 89.0% / 0.695 | 83.5% / 0.948 |
| current b12 | 93.0% / 0.452 | 87.0% / 0.703 | 81.0% / 0.982 |
| circular b8 | 92.0% / 0.450 | 89.0% / 0.682 | 85.5% / 0.928 |
| circular b12 | 89.0% / 0.428 | 86.5% / 0.664 | 82.5% / 0.923 |
| naive | 96.0% / 0.493 | 79.5% / 0.533 | 62.0% / 0.597 |
| stationary mean8 | — | — | —（相近，略） |

### n=120（参考）

| Method | iid | phi=0.6 |
|---|---:|---:|
| current b8 | 92.5% | 87.5% |
| current b12 | 92.0% | 89.5% |
| circular b8 | 93.5% | 87.0% |
| circular b12 | 93.0% | 88.5% |

### Variance 机制（诊断）

* current（截断）：bootstrap SD/理论 SD = 0.75（b8）/ 0.60（b12）
  （早前 20k-boot 探针）；同一数据上函数 CI 与手工复现一致（机制确认）；
* circular（环绕）：衰减较小（~1.25×理论，n=59 iid 下轻微膨胀）；
* 强 AR(1)（phi=0.6）：observed CI 宽度 ~0.93–0.95 vs long-run 理论
  ~1.02 → 差 ~7–9% → **结构性 under-coverage**：n≈59 下 block bootstrap
  无法用有限块捕获长程方差。

---

## 4. Calibration 分类（明确措辞）

```text
iid / n=59-120           : statistically calibrated（92–93%，MC 内≈95%）
weak dependence phi≈0.2  : approximately calibrated（~90%）
moderate phi≈0.4         : under-covering（~87–89%）
strong phi≈0.6           : under-covering（~81–86%）
真实信号 dependence     : methodologically unresolved（未实现前不可测）
```

---

## 5. Contract Impact（只报告，不修改）

* 95% CI：仍可使用，但须接受"≈95%"而非严格 95%；
* `time_block_bootstrap_mean_ci`：仍可使用（PRIMARY，b8），但须加
  empirical calibration gate；
* 替代：circular block（fallback）——实现级修正，需新增 machinery
  （不在本 Spike 实施）；
* block size：仍 HUMAN GATE REQUIRED（统计证据建议 8）；
* LOCK 冻结 CI 参数：method + block_size + seed + confidence + n_boot；
* 新增测试：empirical coverage calibration test（iid + AR(1) 0.4/0.6 +
  n∈{59,120}）应加入 CI machinery tests / governance；
* 若未来真实 signal 显示强 dependence → CI 在 n≈59 下不可达 95% →
  需在 LOCK 前重新评估（block 更大 / n 更长 / 方法更换）。

---

## 6. 限制

```text
synthetic calibration ≠ market validity
```

模拟只验证 machinery 在已知 DGP 下的校准；不能证明 BTC 未来信号收益的
真实 dependence 结构已被正确建模。真实 BBO signal 未实现 → 真实数据
calibration 不可观测。

---

## 7. 模拟参数（可复现）

* n ∈ {50, 59, 60, 120}（报告以 59/120 为主表）
* DGP：iid N(0,1)；AR(1) phi ∈ {0.2, 0.4, 0.6}；null mean=0
* n_sim = 200/cell（主表）；n_boot = 999；data seeds 0..n_sim-1；
  bootstrap seed = 7；percentile 2.5/97.5
* scratch：`.scratch/ci-method-calibration/`（gitignored，sim.py +
  results/calib.json）

---

## 8. Git / Safety

```text
HEAD = 6c674fb · branch = master · staged = none
modified（本轮）= none
untracked（新增）= docs/audits/2026-09-05-ci-method-calibration/
  （report.md + evidence.json）

Contract Draft = unchanged · Governance = unchanged · M2 = unchanged
M2′ = unchanged · Track F = unchanged · P5 = unchanged
Frozen Zone = unchanged · Execution = unchanged · Production = unchanged
NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO DATA ACQUISITION
NO DISCOVERY · NO VALIDATION · NO TRADE · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
