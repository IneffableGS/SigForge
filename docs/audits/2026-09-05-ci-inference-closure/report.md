# CI Inference Closure Spike

* 日期：2026-09-05（UTC）
* 模式：只读 synthetic inference-method comparison；不改 Contract /
  Governance；不采集；不实施。
* 问题：BTC-only Current-Data-Only Validation 目标结构（n≈50–60、
  decision-timestamp 结构、未知 serial dependence）下，是否存在可审计、
  可复现、有限样本可靠的 mean-performance inference method。

---

## 1. Executive Verdict

```text
CI INFERENCE = UNRESOLVED
BINDING CONTRACT = BLOCKED

没有方法在全部候选 DGP 范围内达到可辩护的 95% 校准：
  - 强 AR(1)（phi=0.6）下所有方法 coverage 84–87%（n=59）；
  - HAC(Newey-West) 是综合最强的候选（iid/GARCH ≈95%，AR(1)0.4 ≈89–91%，
    AR(1)0.6 ≈84–86%），但未达 95%；
  - block bootstrap（current/circular）在 dependence 下与 HAC 相近或略差；
  - 真实信号 dependence 未知 → 无法在 LOCK 前保证校准。
```

不降标准、不把 83–90% 描述成 95%、不强行选择。

---

## 2. Sample Structure Consistency（n_gate ↔ CI unit）

```text
n_gate            = n_eligible validation trade legs（counting criterion）
decision timestamp = 同一信号 decision 点（间隔 = horizon bars）
timestamp cluster  = 同一 timestamp 的全部 legs
CI resampling unit = decision timestamp（cluster/block 单位）
```

核对结果：

* BTC-only per-symbol temporal → **每 timestamp 1 leg** → cluster mean =
  leg value；CI 的观测序列 = n_ts 个 decision-time 值（≈59 @60d h6）；
* 多 leg timestamp（未来 panel 结构）→ CI 必须作用于 cluster means，
  不是 pooled legs（pooled 会虚增 n 并低估 SE）；
* 本 Spike 全部模拟用 n_ts = 观测数 → 与 Contract n 定义一致。

---

## 3. Methods

| ID | Method | 说明 |
|---|---|---|
| A | current `time_block_bootstrap_mean_ci` b8/b12 | baseline（截断 block） |
| B | circular block b8 | wrapped 修正（prior spike） |
| C | HAC(Newey-West) t-interval, rule-of-thumb lag | 确定性、无重采样随机性 |
| D | HAC fixed lag {2,4,8,12} | lag 敏感性 |
| E | t-interval iid SE | reference（已知失效边界） |

---

## 4. Results（coverage / width；n_sim=100/cell，MC SE ≈3–5%）

### n=59（目标）

| DGP | current b8 | circular b8 | HAC-NW | HAC lag4 | t_iid |
|---|---:|---:|---:|---:|---:|
| iid | 90.0% / 0.461 | 89.0% / 0.452 | **95.0%** / 0.494 | 95.0% | 98.0% |
| AR(1) 0.4 | 88.0% / 0.701 | 87.0% / 0.677 | **91.0%** / 0.703 | 89.0% | 78.0% |
| AR(1) 0.6 | 87.0% / 0.954 | 84.0% / 0.918 | 84.0% / 0.905 | **85.0%** | 71.0% |
| GARCH | 90.0% / 0.452 | 89.0% / 0.446 | **96.0%** / 0.488 | 96.0% | 96.0% |

### n=120

| DGP | current b8 | circular b8 | HAC-NW | HAC lag8 | t_iid |
|---|---:|---:|---:|---:|---:|
| iid | 88.0% | 90.0% | 90.0% | — | 93.0% |
| AR(1) 0.4 | 86.0% | 87.0% | **87.0%** | — | 78.0% |
| AR(1) 0.6 | 86.0% | 86.0% | 86.0% | **88.0%** | 62.0% |
| GARCH | 90.0% | 90.0% | **91.0%** | — | 94.0% |

### HAC lag 敏感性（AR(1) 0.6）

| n | lag2 | lag4 | lag8 | lag12 |
|---|---:|---:|---:|---:|
| 59 | 82.0% | **85.0%** | 86.0% | 83.0% |
| 120 | 80.0% | 85.7% | 88.0% | 88.3% |

→ 最佳 lag 依赖 n 与真实依赖结构；**无数据无法先验选择**。

---

## 5. 分类（明确措辞）

```text
nominal confidence level = 95%（目标）
empirical coverage       = 按 DGP 实测

HAC-NW：
  iid / GARCH         -> statistically calibrated（95–96%）
  AR(1) 0.4           -> approximately calibrated（89–91%）
  AR(1) 0.6           -> under-covering（84–86%）

block bootstrap b8：
  iid                 -> approximately calibrated（90%，MC 内≈95%）
  AR(1) 0.4           -> under-covering（87–88%）
  AR(1) 0.6           -> under-covering（84–87%）

真实信号 dependence  -> methodologically unresolved
```

---

## 6. Method Recommendation（供 Human Gate；不替决策）

```text
PRIMARY   = HAC(Newey-West) t-interval on decision-timestamp means
            （确定性、可复现、无重采样随机性；iid/GARCH 校准最优；
             审计性最强）
FALLBACK  = time_block_bootstrap_mean_ci block 8
            （与 Contract 现有 machinery 兼容；dependence 下与 HAC 相近）
REJECTED  = naive iid t/bootstrap（强 dependence 下 62–79% 严重 under-cover）
          = stationary bootstrap（无增量）
          = block 12（无校准优势）

PRECONDITION（无论选哪个）：
  - lag/block 参数在 LOCK 前冻结；
  - 真实 signal 实现后必须做 empirical calibration check；
  - 若真实 dependence 呈强 AR 形态 -> n≈59 下 95% 不可达 ->
    需在 LOCK 前重新评估（更长 n / 不同方法 / 接受 approx-calibrated
    的明确代价）。
```

---

## 7. Contract Impact

* 95% CI：可保留为 nominal，但契约必须写"approximately calibrated"
  而非隐含严格 95%；
* CI method：未唯一化前 Binding Contract BLOCKED；
* LOCK 冻结：method + 参数（HAC lag rule 或 block size）+ seed +
  confidence + n_boot（如 bootstrap）；
* 新增 CI calibration test（iid / AR(1) 0.4/0.6 / GARCH × n∈{59,120}）
  为 governance 前置；
* n_gate/decision timestamp/CI unit 一致性已确认（§2），无需改 n 定义。

---

## 8. 限制

```text
synthetic calibration != market validity
```

无真实 BBO signal → 真实 dependence 不可观测；本 Spike 只证明
machinery 在已知 DGP 下的校准属性。

---

## 9. 模拟参数

n ∈ {50, 59, 60, 120}；DGP：iid N(0,1)、AR(1) phi∈{0.4, 0.6}、
GARCH(1,1)（0.1/0.1/0.8，零均值）；null mean=0；n_sim=100/cell；
n_boot=999；data seeds 1000+i；bootstrap seed=7；percentile 2.5/97.5；
HAC Bartlett kernel；t df=n−1。scratch：`.scratch/ci-inference-closure/`
（gitignored）。

---

## 10. Git / Safety

```text
HEAD = 6c674fb · branch = master · staged = none
modified（本轮）= none
untracked（新增）= docs/audits/2026-09-05-ci-inference-closure/
  （report.md + evidence.json）

Contract Draft = unchanged · Governance = unchanged · M2 = unchanged
M2′ = unchanged · Track F = unchanged · P5 = unchanged
Frozen Zone = unchanged · Execution = unchanged · Production = unchanged
NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO DATA ACQUISITION
NO DISCOVERY · NO VALIDATION · NO TRADE · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
