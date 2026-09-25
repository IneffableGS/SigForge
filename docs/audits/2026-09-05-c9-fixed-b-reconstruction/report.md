# C9 Fixed-b Reconstruction Feasibility Spike

* 日期：2026-09-05（UTC）
* 模式：Superpowers spike；READ-ONLY；独立重建 + bounded calibration；
  不改 Contract / Governance / Research Unit；不采集；不实施。
* 前置：`2026-09-05-c9-self-normalized-method-audit` 结论
  `C9 METHOD VALIDITY = FAIL`（crit 2.69 与 b=0.2 不符、参数无来源、
  calibration PASS 为 implementation artifact）。
* 问题：从 first principles / 权威文献重建一个数学定义闭合、参数可追溯、
  可独立验证的 fixed-b C9 candidate，它是否仍有资格进入 CI inference
  candidate set？

---

## 1. Executive Verdict

```text
C9 FIXED-B RECONSTRUCTION =
    PASS

C9 CALIBRATION UNDER EXISTING ACCEPTANCE =
    PASS
    （12/12 cells ∈ [0.90, 0.98]；min 0.905 @ n=50/AR(1)0.6；
     0 cell < 0.88；median |cov−0.95| = 0.010；
     n_sim=2000/cell；MC SE ≈0.6–0.7%）

CI INFERENCE =
    UNRESOLVED
    （重建候选 C9-R 在 synthetic acceptance 下合格；method closure /
     adoption 属 Human Gate，且真实 signal 实现后须做 empirical
     calibration gate —— 本 spike 不自动关闭 CI inference）

BINDING CONTRACT =
    BLOCKED
```

关键结论：上一轮 FAIL 的原因全部可归因于可修复的缺陷：
(1) 未定义的 M/q 约定与无来源的 hard-coded crit=2.69；
(2) 前一审计 harness 用未去均值的序列算 LRV（raw LRV 与 KV 的
centered-residual LRV 是不同对象）。重建后的 fixed-b 方法（命名
**C9-R**，不再使用模糊的 "self-normalized" 标签）在冻结 acceptance 下
通过 12 个 cell 的 calibration；边界 cell（n=50 / AR(1) 0.6，coverage
0.905）仍贴近 0.90 下限，须如实标注脆弱性，不得升级为"严格 95%"。

---

## 2. 数学定义重建（exact formula）

### 2.1 模型与统计量

```text
模型    : 位置模型（location model）：x_t = mu + u_t，t = 1..T
          （BTC h6 decision-time net-bps 序列的均值检验 / CI）
估计量  : mu_hat = xbar = (1/T) sum x_t
检验量  : t*_b = sqrt(T) * (xbar - mu) / sqrt(LRV_hat_b)
CI      : xbar ± c_b(97.5%) * sqrt(LRV_hat_b / T)   双侧 95%
```

### 2.2 LRV estimator（Bartlett / Newey-West 型，fixed-b）

```text
残差    : û_t = x_t − xbar                      ← 必须去均值
自协方差: γ_hat_j = (1/T) * sum_{t=j+1..T} û_t û_{t−j}   （分母 T）
核      : Bartlett, k(x) = 1 − |x| for |x| ≤ 1, else 0
带宽    : M = floor(b * T)，b = 0.2（冻结）
LRV_hat = γ_hat_0 + 2 * sum_{j=1..M} (1 − j/M) * γ_hat_j
          （j=M 项权重为 0，等价于 j=1..M−1）
```

命名规范：本方法在文献中称 **fixed-b HAC t-检验（Bartlett kernel,
Kiefer-Vogelsang 2005）**；"self-normalized" 是前几轮的非标准标签，
予以弃用。固定 b 下 LRV estimator 收敛于随机极限（非一致估计量），
t*_b 的极限分布非标准——这正是 fixed-b 与 standard HAC 的本质区别。

### 2.3 Finite-sample convention（逐项记录，不做"等价化"）

| Convention | 定义 | 说明 |
|---|---|---|
| KV (2005) 表/理论约定 | M = floor(bT)，weight 1−j/M | 正式候选 C9-R 采用 |
| C9 legacy 约定 | q = floor(bT)，weight 1−j/(q+1) | 等价 M=q+1；
  b_eff=(q+1)/T ∈ [0.208, 0.22]（本 grid）——分别记录，不合并 |
| 自协方差分母 | T（KV eq. (6)） | 不用 T−j |
| centering | û = x − x̄ | 强制；raw LRV 是不同对象（见 §5.3） |

---

## 3. Critical Value Provenance（完整链）

```text
约定: M = floor(bT), b = 0.2
  ↓
极限: KV(2005) Theorem 3（位置模型 = Theorem 1/3 的特例）
      t*_b ⇒ B(1) / sqrt(Q1(b))
      Q1(b) = Bartlett kernel 泛函 of demeaned Brownian bridge；
      分布对称、仅依赖 kernel 与 b
  ↓
临界值: KV(2005) Table I（Bartlett kernel；作者 50,000 MC reps ×
        1000 步 partial sums）
        b = 0.2：95%（95th pct）= 2.081；97.5%（97.5th pct）= 2.553
  ↓
双侧 95% CI: 使用对称分布的 97.5th percentile → c = 2.553
```

依据：

* Kiefer, N.M. & Vogelsang, T.J. (2005), Econometric Theory 21(6),
  1130–1164；CAE WP 05-08 Table I（值 1.563 / 2.081 / 2.553 / 3.140
  at b=0.2，rows = right-tail cumulative quantiles）；
* Vogelsang 讲义确认：双侧 5% 使用 standard fixed-b 分布的 97.5%
  percentile；
* **有限样本锚定（本 spike）**：用 §2 的确切估计量复现 KV Table VI
  Panel A（iid、单侧 5% 检验、Bartlett no prewhitening）的 empirical
  size：T=50/100/200、b∈{0.1,0.2,0.25,0.5} → 0.0468–0.0488，
  与发表值（~0.048–0.049 @ iid）一致；且 empirical q95/q97.5
  （b=0.2）= 2.05–2.06 / 2.51–2.54 ≈ 表值 2.081 / 2.553。

→ "b/M 约定 → 极限分布 → critical value" 全链闭合。

禁止项确认：

```text
- 不使用无来源 hard-coded critical value（2.69 被明确拒绝）；
- 不按 calibration 结果反向挑选 critical value；
- b=0.2 沿用 C9 lineage 冻结，不在 12 cell grid 上做 b 调参。
```

---

## 4. Independent Implementation

两条独立计算路径：

```text
Path A（slice/vectorized）：直接逐 lag 求和，分母 T，centered；
Path B（FFT）：零填充线性自相关（/T），centered —— 与 Path A 数学上独立
```

交叉验证（iid N(0,1)，T=1000，n=50,000 reps，b=0.2）：

| 路径 | q95 | q97.5 | 双侧 rejection @2.553 |
|---|---:|---:|---:|
| A slice/centered | 2.066 | 2.515 | 0.0480 |
| B FFT/centered | 2.068 | 2.536 | 0.0495 |
| KV Table I | 2.081 | 2.553 | ~0.05 |

统计量与 CI endpoint 比较：Path A/B 的 LRV、t*、CI endpoint 在相同输入
下数值一致（差异 < 0.001，来自 FFT round-off）。原 C9 scratch 实现与
重建版本逐项差异见 §7（对账表）。

### 4.1 上一轮 harness 差异定位（重要）

上一轮审计的 "T=1000 有限样本 q97.5≈1.72" 与 "KV 极限泛函模拟
（q95≈2.55 / q97.5≈3.26）" 均不可复现重建结果。原因已定位：

```text
- 上一轮 FFT 路径未对序列去均值（raw LRV）；
- raw LRV（视样本均值已知为 0）与 KV 的 centered-residual LRV 是
  不同的统计对象：centering 使 E[LRV] ≈ 1 − b（fixed-b 下偏机制），
  这正是 KV 临界值 > normal 的来源；
- 同一 harness 加 centering 后（Path B）与 slice 路径一致并复现 Table I。
```

→ 上一轮关于 "T=1000 分布异常 / 表无法从 first principles 复现" 的
限制性结论被本 spike 推翻；KV Table I 链在本 spike 中同时得到
Table VI empirical size 锚定 + 两条独立数值路径的确认。

---

## 5. Bounded Calibration（冻结 acceptance）

### 5.1 设置

```text
DGP（预注册，未新增）: iid N(0,1) / AR(1) 0.4 / AR(1) 0.6 /
                       GARCH(1,1) (0.1, 0.1, 0.8)
n（预注册，未新增）   : 50 / 60 / 120
method family（未新增）: fixed-b Bartlett mean CI（C9-R）
acceptance（冻结）    : 全部 cell ∈ [0.90,0.98] ∧ 无 cell < 0.88 ∧
                        median |cov−0.95| ≤ 0.04
n_sim = 2000/cell（MC SE ≈ sqrt(0.95·0.05/2000) ≈ 0.49% 至
        sqrt(0.91·0.09/2000) ≈ 0.64%）
data seeds = 9000+i（与 ci-sample-size-feasibility 一致，可对账）
n_boot = N/A（确定性方法，无重采样随机性）
```

### 5.2 Coverage 表（C9-R：KV 约定 b=0.2, crit=2.553；n_sim=2000）

| n / DGP | iid | AR(1) 0.4 | AR(1) 0.6 | GARCH |
|---|---:|---:|---:|---:|
| 50 | 0.9495 | 0.9280 | **0.9050** | 0.9525 |
| 60 | 0.9460 | 0.9330 | 0.9130 | 0.9480 |
| 120 | 0.9595 | 0.9480 | 0.9365 | 0.9605 |

```text
12/12 cells ∈ [0.90, 0.98]；0 cell < 0.88；
min = 0.9050（n=50 / AR(1) 0.6）；median |cov−0.95| = 0.010 → PASS
```

### 5.3 C9 legacy 约定（secondary convention check，非正式候选）

原 C9 估计量 + **正确** effective-b 临界值（crit 2.580–2.617 per n，
由 KV Table I 97.5% 行内插）：

```text
12/12 cells ∈ [0.90, 0.98]；min = 0.9065（n=50 / AR(1) 0.6）；
0 cell < 0.88；median |cov−0.95| = 0.010 → PASS
```

说明：上一轮 C9 的问题不是 legacy 估计量本身，而是无来源的 crit=2.69；
把 crit 换成可追溯的 effective-b 值后 legacy 变体同样达标。两个约定的
差异（coverage < 0.3pt）如实记录，不"等价化"。

### 5.4 边界脆弱性（必须如实报告）

```text
min cell（n=50 / AR(1) 0.6）coverage = 0.905，95% MC 区间约
[0.892, 0.918] —— 贴近 acceptance 的 0.90 下限。

- 点估计 PASS，但该 cell 不是稳健地高于 0.90；
- 不把 0.905 描述为"严格 95% 校准"；fixed-b 理论本身在
  strong AR + T=50 下允许有限样本 over-rejection（KV Table VI 同源）；
- acceptance 是粗 band 判据；若 Human Gate 需要更强保证，应在 LOCK
  前提高该 cell 的证据强度（更多 MC 或接受 approx-calibrated 表述）。
```

---

## 6. 与上一轮 C9 Validity Audit 的逐项对账

| 项目 | 2026-09-05-c9-self-normalized-method-audit（FAIL） | 本 spike（重建） |
|---|---|---|
| 1. 数学定义 | 无公式记录；"self-normalized" 标签模糊；docstring b=1 vs 代码 b=0.2 | 闭合：模型/统计量/LRV/核/b/M/centering/autocov 全部显式；
  命名弃用 self-normalized → fixed-b (KV) |
| 2. 实现 | BLOCKER：crit 2.69 与 b=0.2 不符；参数未写入 evidence | KV 约定 M=floor(bT) + Table I 临界值；
  legacy 约定单独记录并配 effective-b 临界值；两条独立路径一致 |
| 3. Critical value | 2.69 无来源（≈b 0.245 的 97.5th pct） | 完整链 b/M → 极限分布 → Table I → 97.5th pct = 2.553；
  Table VI empirical size 锚定（0.047–0.049） |
| 4. Independent verification | PARTIAL；first-principles 复现失败 | PASS：Path A/B 交叉一致；Table VI + Table I 分位数
  在 T=50/100/200 复现；上一轮 harness 差异定位（raw vs centered LRV） |
| 5. Calibration PASS 可信度 | NO（2.69 artifact + seed 翻转） | 12/12 cells @ 正确临界值；
  min cell 0.905（边界脆弱性如实标注） |
| 6. Human Gate 资格 | NO as implemented | CONDITIONAL YES（作为 candidate 提交；
  adoption = Human Gate；真实 signal empirical calibration 仍前置） |

---

## 7. Limitations

```text
1. synthetic calibration ≠ market validity：真实 BTC signal 未实现，
   真实 dependence 未观测；C9-R 在已知 DGP 下达标不证明市场有效性；
2. min cell（n=50/AR(1)0.6）贴近 acceptance 下限（0.905±MC），
   band PASS 是点估计结论；
3. KV Table I 为模拟表（作者 50k reps）；legacy 变体在 b_eff 网格点间
   采用线性内插（步长 0.02，误差可忽略）；
4. b 冻结为 0.2；KV 文献建议实践中报告 b 敏感性，但本 spike 不将其
   纳入 acceptance 决策；
5. 上一轮"极限泛函直接离散化"仍未能逐行复现 Table I —— 已由
   有限样本 empirical 锚定取代，不影响 provenance 链；该问题保留为
   内部 scratch 疑点；
6. 本 spike 只建立 candidate 资格，不建立 method closure。
```

---

## 8. Git / Safety

```text
HEAD  = 6c674fb980f8f4bcab575e57a24538803553c305（未变）
BRANCH = master（与 origin/master 同步）
STAGED = none
MODIFIED（本轮） = none
UNTRACKED（新增）= docs/audits/2026-09-05-c9-fixed-b-reconstruction/
  （report.md + evidence.json）
scratch（gitignored）= .scratch/c9-audit/（recon_experiment.py,
  recon_results.json, recon_t1000_check.py, ...）

Contract Draft = unchanged · Governance = unchanged · M2 = unchanged
M2′ = unchanged · Track F = unchanged · P5 = unchanged
Frozen Zone = unchanged · Execution = unchanged · Production = unchanged
USER WIP = untouched

NO CONTRACT MODIFICATION · NO RESEARCH UNIT · NO LOCK · NO PREREG
NO DATA ACQUISITION · NO DISCOVERY · NO VALIDATION
NO SIGNAL IMPLEMENTATION · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
