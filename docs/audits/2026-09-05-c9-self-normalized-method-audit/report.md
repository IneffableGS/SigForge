# C9 Self-Normalized Fixed-b — Method Validity Audit

* 日期：2026-09-05（UTC）
* 模式：Superpowers spike / 独立方法有效性审计；严格只读 / fail-closed；
  不改 Contract / Governance / Research Unit；不采集；不实施。
* 对象：唯一通过 CI Sample-Size Feasibility acceptance 的候选
  **C9 = self-normalized fixed-b（实现参数 b=0.2，critical value 2.69）**。
* 问题：C9 的 synthetic calibration "PASS" 是否建立在数学定义与正确
  实现之上；coverage 好是否等于 method PASS。

---

## 1. Executive Verdict

```text
C9 METHOD VALIDITY = FAIL

根因：C9 使用的 fixed-b critical value = 2.69 与其声明的 b = 0.2 不匹配。
Kiefer-Vogelsang (2005) Bartlett kernel fixed-b 表（Table I）在 b = 0.2 下：
  95%（右尾 95th pct）  = 2.081
  97.5%（右尾 97.5th pct） = 2.553   <- 双侧 95% CI 应使用的值
  99%                   = 3.140
实现声称 "b = 0.2 ~ 2.69" 没有文献依据；2.69 约等于 97.5th pct 在
b ≈ 0.245 处的值（或 95th pct 在 b ≈ 0.46 处的值），不是 b = 0.2。

后果：C9 的 CI 比数学上正确的 fixed-b 95% CI 宽约 5.4%（2.69/2.553），
其 nominal 覆盖实质为 ≈96.5–97.5%，而不是 95%。calibration PASS
（24/24 cells ∈ [0.90,0.98]）主要来自 oversized critical value 的
implementation artifact + MC 边界效应，不构成可信的 95% 校准。

BINDING CONTRACT = BLOCKED（维持）
CI INFERENCE      = UNRESOLVED（维持；C9 的 statistical PASS 不成立）
```

不要因为 coverage 好而认可 C9；不要因本审计而降低 acceptance 或修改
任何既有报告/契约。

---

## 2. 数学定义审计

### 2.1 C9 声称的统计对象

三轮 evidence 仅记录方法名为 "self-normalized fixed-b t-interval"，
无公式、无参数（b、critical value、lag 约定均未写入 evidence.json）。
scratch 实现（两轮一致）实际做的是：

```text
statistic: t = sqrt(n) * xbar / sqrt(LRV_hat_b)
LRV_hat_b: Bartlett(Newey-West) 型 long-run variance
           gamma0 + 2 * sum_{l=1..q} (1 - l/(q+1)) * gamma_l
           q = max(1, floor(n * b)), b = 0.2, gamma_l = mean-cent. lag cov
CI:        xbar ± crit * sqrt(LRV_hat_b / n), crit = 2.69（双侧、对称）
```

### 2.2 与 Kiefer-Vogelsang (2005) fixed-b 的对应

KV(2005) 对位置模型（location model, y_t = θ1 + u_t，即均值检验）的
t*_b 统计量恰为上述形式：t*_b = sqrt(T)(θ̂−θ0)/sqrt(Ω̂_{M=bT})，其中
Ω̂ 为 Bartlett kernel（M = bT）的 HAC 估计。其极限分布非标准：
t*_b ⇒ B(1)/sqrt(Q1(b))，临界值依赖 kernel 与 b。

判定：

```text
统计对象概念上对应 KV fixed-b 均值检验：PARTIAL CORRECT
  - Bartlett kernel、M ∝ bT、均值/位置模型：对应正确；
  - "self-normalized" 命名不精确（KV 框架称 fixed-b）；三轮协议从未
    给出可引用的精确定义或公式；
  - candidates.py docstring 声称 "b = 1 (full-sample kernel)" 而代码为
    b = 0.2 —— 内部文档与实现漂移（见 §7）；
  - critical value 与其声称的 b 不匹配（见 §4）→ 作为“95% CI”不正确。
```

---

## 3. 实现审计（逐项）

| 项目 | C9 实现 | 审计结果 |
|---|---|---|
| statistic | mean ± crit·SE；SE = sqrt(LRV/n) | 与固定-b t-区间结构一致 |
| centering | dev = x − mean | 正确（位置模型 residual 语义） |
| kernel | Bartlett weights 1 − l/(q+1) | 标准 Bartlett；注意分母用 q+1 |
| lags | q = max(1, floor(n·b))，b=0.2 | q ∈ {10..48} for n=50..240 |
| 约定差异 | KV 表用 M=floor(bT)、weight 1−l/M | C9 等价 M=q+1（b_eff≈0.20–0.22），
  asymptotically 一致，finite-n 临界值需按 b_eff 微调 |
| df / 有限样本修正 | 无 | 未记录；无 finite-sample correction 声明 |
| critical value | **crit = 2.69（硬编码）** | **BLOCKER：与 b=0.2 的 KV 值不符
  （2.553 双侧95%；2.081 为 95th pct）** |
| 数值保护 | var 下限 1e-12 | 可接受（负 LRV 截断惯例，未违反） |
| 确定性 | 无随机性；同输入同输出 | Level-1 确定性成立（本审计复现成功） |

```text
IMPLEMENTATION = INCONSISTENT WITH DECLARED MATH
BLOCKER #1: critical value 2.69 ↔ b=0.2 不匹配，无来源记录
BLOCKER #2: b / critical value / M 约定从未写入任何 evidence artifact
```

---

## 4. Fixed-b Critical Value 审计

### 4.1 权威表值

引用：Kiefer, N.M. & Vogelsang, T.J. (2005), "A New Asymptotic Theory for
Heteroskedasticity-Autocorrelation Robust Tests", Econometric Theory 21(6),
1130–1164；CAE Working Paper 05-08, Cornell, Table I: *Asymptotic Critical
Values for t*_b Using Bartlett Kernel*（模拟 50,000 reps，partial sums 1000）。

Table I @ b = 0.2（右尾累计分位数；分布对称）：

```text
90%    = 1.563
95%    = 2.081
97.5%  = 2.553   ← 双侧 95% 使用 97.5th pct
99%    = 3.140
```

（Vogelsang 缺失数据讲义亦确认：双侧 5% 检验使用 standard fixed-b
分布的 97.5th percentile。）

### 4.2 与 C9 使用的 2.69 对账

```text
C9 crit = 2.69
  ≠ 2.553（b=0.2 的 97.5th pct）
  ≠ 2.081（b=0.2 的 95th pct）
  2.69 对应 97.5th pct 的 b ≈ 0.245（内插 2.678@0.24 / 2.736@0.26）
  或 95th pct 的 b ≈ 0.46
即使按 C9 的 M=q+1 约定取 b_eff≈0.22（n=50），正确值 ≈ 2.617，仍 < 2.69
```

不存在任何已记录来源支持 "b=0.2 → 2.69"。candidates.py 注释声称
"fixed-b 95% critical value approx for Bartlett kernel, b=0.2 ~ 2.69"
—— 与 KV Table I 直接矛盾。

```text
FIXED-B CRITICAL VALUE = INCORRECT（与声称方法不一致）
```

---

## 5. 独立验证

### 5.1 MC 预算（审计前声明）

```text
DGP（沿用预注册）: iid N(0,1) / AR(1) 0.4 / AR(1) 0.6 / GARCH(1,1) (0.1,0.1,0.8)
n: 50 / 60 / 120
data seeds: 9000+i（与 sample-size 轮完全一致，便于 parity 复核）
n_sim: 500/cell（SE ≈1.3–1.5%）；parity 复核 n_sim=200
实现: ① C9 原实现（crit=2.69）② C9 估计量 + KV crit 2.553
      ③ KV 约定估计量（M=floor(bn), w=1−l/M）+ 2.553 ④ ② 的 b_eff 内插 crit
不新增 DGP、不新增方法族、不改 acceptance
```

### 5.2 Parity（Level-1/2 确定性复核）

用 sample-size 轮同代码、同 seeds（9000+i）、n_sim=200 复跑 C9@2.69，
12 个 cell（n=50/60/120 × 4 DGP）与
`2026-09-05-ci-sample-size-feasibility/evidence.json` 的 coverage
**逐 cell 完全一致**（如 n50/ar1_0.6 = 0.910、n120/garch = 0.970）。

→ C9 实现级确定性（raw 相同 → 结果相同）成立；问题不在随机种子机制，
而在参数与数学定义本身。

### 5.3 Coverage：2.69 vs 正确 KV 临界值（n_sim=500）

| n / DGP | C9@2.69 | C9 估计量@2.553 | KV 估计量@2.553 |
|---|---:|---:|---:|
| 50 iid | 0.950 | 0.936 | 0.942 |
| 50 AR(1)0.4 | 0.926 | 0.916 | 0.922 |
| 50 AR(1)0.6 | **0.904** | **0.892** | **0.896** |
| 50 GARCH | 0.948 | 0.938 | 0.944 |
| 60 AR(1)0.6 | 0.924 | 0.914 | 0.910 |
| 120 AR(1)0.6 | 0.944 | 0.932 | 0.930 |

对全部 12 个审计 cell：

```text
C9@2.69      : min 0.904；12/12 ∈ [0.90,0.98]；0 cell < 0.88；median|dev|=0.007
C9@2.553     : min 0.892（n50/AR0.6）；11/12 ∈ 带内；0 cell < 0.88；
               median|dev|=0.013 → 违反 acceptance（<0.90 cell 存在）
KV 约定@2.553 : min 0.896；11/12 ∈ 带内 → 同样不满足 acceptance
```

用正确 KV 临界值后，最低 cell（n=50、强 AR(1)）落到 acceptance band
之下；coverage 全面下降约 1.2–2.2pt。宽度：2.69/2.553 = 1.054，即
C9 的 CI 系统性宽 ~5.4%（实测 mean_width 同比例：0.6616 vs 0.6279）。

### 5.4 独立 first-principles 临界值复核（限制说明）

审计尝试了两条独立计算路径复算 KV 极限分布分位数：

1. 有限样本 t*（T=1000、FFT 线性自协方差 /T、M=bT）→ q97.5 ≈ 1.72，
   明显不等于表值 2.553：说明"实现 fixed-b 估计量后直接引用 KV 表"并非
   平凡——有限样本 iid 下 t* 尾部与极限分布并不自动一致；
2. Brownian bridge 泛函直接离散化（B(1)/√Q1(b)，demeaned partial sums）
   → q95 ≈ 2.55 / q97.5 ≈ 3.26，与 Table I 不能逐行吻合，且分母 Q1 近零
   时数值不稳定。

```text
结论：审计预算内未能从 first principles 复现 KV Table I 的精确模拟配方；
临界值判定以作者发表表值为准（2.553）。这是 independent verification 的
明确限制——忠实实现 fixed-b 需要一个可追溯的官方/文献模拟配方，
该配方未出现在 C9 的任何 evidence 链中。
```

---

## 6. 理论一致性：为什么 C9 "看起来" 优于 HAC / block bootstrap

三层机制，均为区间宽度工程而非校准优势：

1. **更大的有效带宽**：b=0.2 → q=10（n=50）~ 24（n=120）lags，显著大于
   NW rule-of-thumb（n=50 → max_lag≈3）与 block8。强 AR(1) 的长程方差
   被捕获得更好 → dependence 下裸 HAC/block 的 under-coverage 被部分修复；
2. **Oversized critical value**：2.69 比正常/t 临界（≈1.96–2.01）大 34–37%，
   比正确 KV 95% 临界（2.553）大 5.4% → 每个区间无条件加宽；
3. **粗 acceptance band**：[0.90,0.98] 允许 ±3–5pt；n_sim=200 时
   SE≈2.1–3.5%，band 边界附近的 PASS/FAIL 基本是 MC 噪声 + 临界值偏移
   决定。

因此 C9 的"24/24 PASS"不能解释为在 95% nominal 下正确校准；
更接近"更宽名义覆盖（≈96.5–97.5%）+ 更大带宽的保守区间"。

---

## 7. 三轮 evidence 对账

| 维度 | ci-inference-candidates | ci-sample-size-feasibility | 审计结论 |
|---|---|---|---|
| C9 代码 | b=0.2, crit=2.69, w=1−l/(q+1) | 同左（逐行一致） | 无实现漂移 |
| evidence.json 参数 | 未记录 b/crit | 未记录 b/crit | **定义漂移/不可冻结**：方法名无参数化 |
| 内部文档 | candidates.py docstring: "b=1...large-b correction" + 代码 b=0.2 | 无 docstring | 文档-实现矛盾 |
| data seeds | 5000+i | 9000+i | 轮间 seed 漂移（各轮内部可复现） |
| n50 AR(1)0.6 coverage | **0.865（FAIL：1 cell <0.88）** | **0.910（PASS）** | 同代码同 cell 跨 seed 翻转；
  acceptance 边界脆弱 |
| 轮间结论 | UNRESOLVED（C9 13/16） | CONDITIONAL（C9 24/24 → statistical YES） | 翻转主因 =
  seed/MC + band 粗度；C9 参数缺陷未在任一轮被检查 |

```text
CROSS-ROUND DRIFT = CONFIRMED（参数级：b/crit 从未记录于 artifact；
acceptance 结论随 seed/MC 在边界翻转）
```

---

## 8. Fail-closed 判定

```text
C9 METHOD VALIDITY = FAIL

失败原因分类：
  - critical value 特殊性      : 无来源、与 KV Table I 矛盾 → 非正确 KV 值
  - implementation artifact    : oversized crit（+5.4% 宽度）解释 PASS → FAIL
  - simulation setup artifact  : 同 cell 跨 seed 0.865 ↔ 0.910 → PASS 非稳健

不成立项：
  - coverage PASS ≠ method PASS
  - 不得将 "C9 24/24 cells" 提交 Human Gate 作为 95% calibrated 方法
  - sample-size feasibility 的 "statistical feasible = YES" 依赖 C9 →
    本审计使其失效；overall feasibility 回落为
    CI SAMPLE-SIZE FEASIBILITY = UNRESOLVED（统计维度）

保留项（不作为 PASS）：
  - KV fixed-b 本身是真实、可引用的方法族；若未来重建为
    “显式统计量 + KV 临界值来源 + M 约定 + n≈50 有限样本复核 +
     全部参数写入 evidence”，可作为新 candidate 重新审计
```

---

## 9. 六个问题的明确回答

1. **C9 的数学定义是否正确？**
   NO（作为已实现/已声称对象）。概念对应 KV fixed-b 均值检验，但
   "self-normalized fixed-b" 无精确公式记录、内部 docstring（b=1 vs 0.2）
   自相矛盾；实例化参数 b/crit 无来源。
2. **C9 的实现是否正确？**
   NO。centering/kernel/lag 结构与 fixed-b 兼容，但 hard-coded
   crit=2.69 与 b=0.2 不匹配 → BLOCKER。
3. **fixed-b critical value 是否正确？**
   NO。KV Table I (Bartlett, b=0.2)：双侧 95% → 2.553（97.5th pct）；
   95th pct = 2.081。2.69 无依据，约为 b≈0.245 的 97.5th pct。
4. **是否存在 independent verification？**
   PARTIAL。独立有限样本 coverage 路径（含 KV 约定估计量 + FFT
   diagnostics）完整复现既有结果并证明正确临界值下 acceptance 不成立；
   从 first principles 复现 KV Table I 的精确模拟配方未成功（限制如实记录）。
5. **C9 的 calibration PASS 是否可信？**
   NO。PASS 由 oversized critical value（+5.4% 宽度 → 实质 nominal
   ≈96.5–97.5%）与 seed/MC 边界（0.865↔0.910）构成；正确 2.553 下
   n=50/AR(1)0.6 降到 0.892，落在 acceptance band 之下。
6. **C9 是否有资格进入 Human Gate 作为 Binding Contract 候选？**
   NO（as implemented）。必须重建为可追溯、参数化的 fixed-b 方法并
   重新审计后方可提交；在此之前 BINDING CONTRACT 保持 BLOCKED。

---

## 10. Git / Safety

```text
HEAD  = 6c674fb980f8f4bcab575e57a24538803553c305（未变）
BRANCH = master（与 origin/master 同步）
STAGED = none
MODIFIED（本轮） = none
UNTRACKED（新增）= docs/audits/2026-09-05-c9-self-normalized-method-audit/
  （report.md + evidence.json）
scratch（gitignored）= .scratch/c9-audit/（audit_c9.py, diag_fft.py,
  kv_limit_sim.py, summarize.py, audit_results.json, kv2005-wp.pdf/.txt,
  vogelsang-notes.pdf/.txt, vw2014-tables.pdf/.txt, fixedcv_data.R）

Contract Draft = unchanged · Governance = unchanged · M2 = unchanged
M2′ = unchanged · Track F = unchanged · P5 = unchanged
Frozen Zone = unchanged · Execution = unchanged · Production = unchanged
USER WIP = untouched

NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO DATA ACQUISITION
NO DISCOVERY · NO VALIDATION · NO SIGNAL IMPLEMENTATION
NO PRODUCTION MODIFICATION · NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
