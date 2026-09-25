# C9-R Adoption / CI Inference Closure

* 日期：2026-09-05（UTC）
* 模式：Human Gate 批准后的 adoption formalization + Contract Draft
  一致性审计。只读；不激活 Binding Contract；不创建 Research Unit；
  不 LOCK；不 prereg；不采集；不 Discovery；不 Validation。
* Human Gate 决策（2026-09-05，用户授权记录）：
  > 批准将 **C9-R（Kiefer–Vogelsang 2005 fixed-b Bartlett mean CI，
  > b=0.2，双侧 95% critical value = 2.553）作为当前 BBO
  > Current-Data-Only Research Unit 的 CI inference candidate**。

---

## 1. Executive Verdict

```text
C9-R ADOPTION = PASS
    （方法 spec 已写入 binding-evidence 形式；critical value / confidence /
     convention 全部可追溯；synthetic acceptance PASS 已核对）

CI INFERENCE CLOSURE = PASS
    （statistical method-selection closure：C9-R 为唯一合格候选，由 Human
     Gate 批准；方法族不再开放搜索）
    保留前置：真实 BBO signal 实现后、LOCK 前必须完成 empirical
    calibration gate（synthetic ≠ market；若有强 AR 形态需 LOCK 前重估）

BINDING CONTRACT = NOT READY
    （Contract Draft §12 / §17 / §28 仍为 bootstrap-era 内容，需按 §6
     修改 proposal 更新并经最终 Human Gate 批准；另有既有 open gates：
     Mode B、h6、D/V=60、budget、deletion authority）

RESEARCH UNIT = NONE
LOCK = NONE
DATA = NONE
DISCOVERY = NONE
VALIDATION = NONE
```

---

## 2. C9-R Binding Method Spec（供 Research Contract 直接引用）

```text
METHOD_ID        = C9-R
FAMILY           = fixed-b HAC t-interval（Bartlett kernel），
                   Kiefer & Vogelsang (2005)
MODEL            = 位置模型：x_t = mu + u_t, t = 1..T
INPUT            = decision-time 序列 x_1..x_T
                   T = Validation 窗口内合格 decision timestamp 数
                   BTC-only per-symbol temporal：1 leg/timestamp
                     → T = n_gate = n_eligible（§11 计数语义不变）
                   若未来同 timestamp 多 leg：先取 timestamp cluster mean；
                   禁止 pooled legs 直接作为序列元素
STATISTIC        = t*_b = sqrt(T) * (xbar − mu) / sqrt(LRV_hat_b)
RESIDUAL         = û_t = x_t − xbar          （centered-residual 强制）
AUTOCOVARIANCE   = γ_hat_j = (1/T) * Σ_{t=j+1..T} û_t û_{t−j}  （分母 T）
KERNEL           = Bartlett：k(x) = 1 − |x| for |x| ≤ 1
BANDWIDTH        = M = floor(b·T)，b = 0.2（冻结；不在结果后调整）
LRV              = γ_hat_0 + 2·Σ_{j=1..M} (1 − j/M)·γ_hat_j
CI               = xbar ± 2.553 · sqrt(LRV_hat_b / T)   （双侧 95%）
CRITICAL VALUE   = 2.553 = KV(2005) Table I（Bartlett kernel）@ b=0.2
                   的 97.5th percentile；双侧 95% 使用 97.5th pct
PROVENANCE       = b/M 约定 → Theorem 3 极限 B(1)/√Q1(b) → Table I
                   → 有限样本锚定（Table VI empirical size 复现 +
                   本机两条独立数值路径；见
                   docs/audits/2026-09-05-c9-fixed-b-reconstruction）
CONFIDENCE       = nominal 95%，双侧对称
DETERMINISM      = 确定性；无重采样；SEED / N_BOOT = N/A
EDGE CASES       = T < 2 → 不产出 CI（fail-closed）；
                   LRV ≤ 0 → floor 1e-12（实现约定，validation 时
                   如实记录）
SYNTHETIC CAL    = 12/12 cells ∈ [0.90,0.98]（n_sim=2000；
                   DGP iid/AR0.4/AR0.6/GARCH；n 50/60/120）
BOUNDARY CELL    = n=50 / AR(1) 0.6 coverage = 0.905
                   （95% MC 区间 ≈ [0.892, 0.918]；贴近 0.90 下限；
                   不表述为严格 95% 校准）
CAL ≠ MARKET     = synthetic calibration PASS ≠ 真实市场 calibration
                   PASS；LOCK 前 empirical calibration gate 强制保留
```

---

## 3. Contract Draft 一致性审计

审计对象：`docs/research/2026-09-05-btc-only-current-data-contract-draft.md`
（STATUS = DRAFT / PROPOSED / NOT APPROVED）。

| # | Dimension | Draft 现状 | 与 C9-R 一致性 | 处置 |
|---|---|---|---|---|
| 1 | n 定义 | §11 n_raw/n_eligible/n_gate；counting criterion；n_effective 不用 | ✅ 一致。T = n_gate（BTC-only 1 leg/timestamp）；
  C9-R synthetic grid 覆盖 T=50/60/120，T=59 介于 50–60 采样范围内 | 无修改 |
| 2 | decision-timestamp dependence | closure 术语：legs 按 timestamp 分组；cluster；CI unit = decision timestamp | ⚠️ 需改写。C9-R 无 resampling/block；
  CI 对象 = decision-time 序列（每 timestamp 一个值）；
  串行依赖由 fixed-b LRV 处理；同刻多 leg（未来）→ 先 cluster mean | §12 改写 |
| 3 | CI inference method | §12 CI_METHOD = time_block_bootstrap_mean_ci；block 8/12 gate | ❌ 过时。Human Gate 已批准 C9-R；
  block bootstrap 不再为 CI 候选 | §12 改写 |
| 4 | 95% nominal / synthetic acceptance 表述 | §12 CONFIDENCE_LEVEL=95%；无 synthetic-vs-market 条款 | ⚠️ 需补充。写明 nominal 95% 双侧；
  synthetic coverage 表 + min cell 0.905 边界脆弱性；
  synthetic ≠ market；LOCK 前 empirical calibration gate | §12 改写 |
| 5 | 22bps acceptance | §19 CI-low < 22 bps → FAIL | ✅ 一致。CI-low 现由 C9-R 下界计算；
  判定语义不改变 | 无修改（加指针） |
| 6 | single-look / multiplicity | §13 Option A；PRIMARY_ONLY；alpha 0.05；
  tests_conducted 记账 | ✅ 一致。C9-R 为确定性方法、无重采样随机性；
  method-family 变更属 Human Gate 治理决策（synthetic、无真实数据），
  不消耗 formal test；ledger 记录治理决策即可 | 无修改 |
| 7 | temporal isolation | §7 Discovery ≤ LOCK 数据；§10 Validation =
  LOCK 后新 clean days；Validation 数据不可见 | ✅ 一致。C9-R 无额外 lookback；
  方法在 Discovery 前已冻结（Human Gate 批准），不产生泄漏 | 无修改 |
| 8 | Mode B retention | §16 state machine；§18 22GB 预算；purge 仅经
  Human Gate | ✅ 一致。C9-R 不需要额外 raw/evidence；
  不影响 storage 预算 | 无修改 |
| 9 | Human Gates | §17 GATE 6 "CI block size 8/12"；§28 item 6 同 | ❌ 过时。
  GATE 6 语义改为 C9-R adoption（2026-09-05 APPROVED）+
  LOCK 前 empirical calibration gate | §17 / §28 改写 |

结论：n / multiplicity / temporal isolation / Mode B / 22bps 维度
与 C9-R 兼容且无需语义修改；CI 方法表述（§12）、gate 列表（§17/§28）
与 nominal/synthetic 措辞需要修改 → 修改 proposal 见 §6（未应用）。

---

## 4. 不改变项（明确列出）

```text
acceptance criterion（synthetic band + 22bps + n≥50 + CI-low≥22bps）
   = 全部不变
n 定义（§11）               = 不变
multiplicity（§13）          = 不变（Option A / PRIMARY_ONLY）
temporal isolation（§7/§10） = 不变
Mode B retention（§16/§18）  = 不变
Claim boundary（§4）          = 不变
Research budget（§14）       = 不变（仍 HUMAN GATE）
Robustness/Replication/Certification（§20–22）= 不变
Track F boundary（§23）       = 不变
M2 / M2′ boundary（§24）      = 不变
Production handoff / live auth（§25/§26）= 不变
```

---

## 5. Synthetic Calibration vs Market Calibration（强制区分）

```text
C9-R 在冻结 acceptance 下的 synthetic PASS 只证明：
  在 4 个预注册 DGP（iid / AR(1) 0.4 / AR(1) 0.6 / GARCH(1,1)）×
  n ∈ {50,60,120} 的网格上，12/12 cell ∈ [0.90,0.98]，min = 0.905，
  median |cov−0.95| = 0.010（n_sim=2000/cell）。

不证明：
  - 真实 BTC decision-time 序列的 dependence 与任一 DGP 相同；
  - 真实市场下 coverage 达到 0.95；
  - 任何市场有效性 / 盈利能力。

边界脆弱性（必须随 spec 一起记录）：
  n=50 / AR(1) 0.6 cell coverage = 0.905；95% MC 区间 ≈
  [0.892, 0.918] —— 点估计 PASS，但贴近 0.90 acceptance 下限；
  若真实 signal 的 dependence 呈强 AR 形态，LOCK 前须重估
  （触发既有 empirical calibration gate，而不是事后改临界值）。
```

---

## 6. Contract Draft 修改 Proposal（diff；未应用、未激活）

文件：`docs/research/2026-09-05-btc-only-current-data-contract-draft.md`

### P1 — §12 CI Contract（整节替换）

```diff
## 12. CI Contract（沿用 closure）

-CI_METHOD  = time_block_bootstrap_mean_ci
-CONFIDENCE_LEVEL = 95%
-RESAMPLING_UNIT = decision timestamp block
-SEED       = LOCK 冻结
-BLOCK_SIZE = HUMAN GATE REQUIRED（候选 8 / 12；LOCK 前冻结；
-             禁止看 Validation 结果后选择/更改）
+CI_METHOD  = C9-R：Kiefer–Vogelsang (2005) fixed-b Bartlett mean CI
+              （location model；确定性；无重采样；SEED/N_BOOT = N/A）
+CONFIDENCE = nominal 95%，双侧对称
+INPUT      = decision-time 序列 x_t, t=1..T；T = Validation 窗口
+              合格 decision timestamp 数；BTC-only per-symbol：
+              1 leg/timestamp → T = n_gate（§11 不变）；
+              未来同刻多 leg → 先取 timestamp cluster mean，
+              禁止 pooled legs 直接入序列
+FORMULA    = CI = xbar ± 2.553·sqrt(LRV_hat/T)
+             LRV_hat = γ_0 + 2·Σ_{j=1..M} (1 − j/M)·γ_j
+             γ_j = (1/T)·Σ_{t=j+1..T} û_t·û_{t−j}，û_t = x_t − xbar
+             M = floor(0.2·T)，b = 0.2（冻结）
+CRIT       = 2.553 = KV(2005) Table I（Bartlett）97.5th pct @ b=0.2；
+             双侧 95% 使用 97.5th pct；provenance 见
+             docs/audits/2026-09-05-c9-fixed-b-reconstruction
+CALIBRATION= synthetic acceptance PASS（12/12 cells；min 0.905 @
+             n=50/AR(1)0.6；n_sim=2000）—— synthetic ≠ market；
+             LOCK 前真实 signal empirical calibration gate 强制保留
+BOUNDARY   = n=50/AR(1)0.6 coverage=0.905 贴近 0.90 下限；脆弱性随
+             spec 记录，不表述为严格 95%
+CI-LOW GATE = C9-R 区间下界 ≥ 22 bps（§19 语义不变）
```

### P2 — §17 Human Gates（GATE 6 替换）

```diff
-GATE 6  CI block size（8 或 12）
+GATE 6  CI method = C9-R（Human Gate 2026-09-05 APPROVED candidate；
+          LOCK 前 empirical calibration gate 仍保留）
```

### P3 — §28 Open Human Decisions（item 6 替换）

```diff
-6) CI block size = 8 或 12
+6) CI method = C9-R（Human Gate 2026-09-05 已批准 candidate；
+   Draft §12/§17/§28 更新待最终批准 —— 批准后 GATE 6 视为满足，
+   不重新开放方法搜索）
```

上述 diff 仅作为 proposal；本 audit 不修改 Draft 文件，不激活 Binding
Contract。Draft 的最终批准与更新属于下一 Human Gate。

---

## 7. Git / Safety

```text
HEAD  = 6c674fb980f8f4bcab575e57a24538803553c305（未变）
BRANCH = master（与 origin/master 同步）
STAGED = none
MODIFIED（本轮） = none
UNTRACKED（新增）= docs/audits/2026-09-05-c9-r-adoption/
  （report.md + evidence.json）

Contract Draft = unchanged（只生成 proposal diff，未应用）
Governance = unchanged · M2 = unchanged · M2′ = unchanged
Track F = unchanged · P5 = unchanged · Frozen Zone = unchanged
Execution = unchanged · Production = unchanged · USER WIP = untouched

NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO PREREG
NO DATA ACQUISITION · NO DISCOVERY · NO VALIDATION
NO SIGNAL IMPLEMENTATION · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE（下一 Gate：Draft 更新 + Research Unit
> 批准等既有 open gates）。
