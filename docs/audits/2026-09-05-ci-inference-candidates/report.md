# CI Inference Candidates — Bounded Search Spike（Pre-Registered Protocol）

* 日期：2026-09-05（UTC）
* 模式：先固定 protocol（budget/candidates/DGP/acceptance/precision/
  stopping/fail-closed），再执行 synthetic spike。只读；不改 Contract /
  Governance / Research Unit；不采集；不实施。

---

## 1. Executive Verdict

```text
CI INFERENCE = UNRESOLVED
BINDING CONTRACT = BLOCKED

10 个候选 × 16 DGP 单元，无一满足预注册 acceptance（coverage ∈
[0.90, 0.98] 于全部 16 cell 且无 cell < 0.88）。
停止（per protocol §6），不追加方法、不调 acceptance。
```

最接近者（供参考，不构成 PASS）：

```text
C9 self-normalized (fixed-b) t-interval：16 cell 中 13 cell ∈ [0.90,0.98]；
  仅 1 cell < 0.88（min 0.865 @ AR(1) 0.6 / n=50）；median |cov−0.95| =
  0.030 —— 全族最稳，但未达 acceptance。
```

---

## 2. Protocol（先于执行固定；scratch 全量存档）

* Budget：10 methods × 16 cells = 160；n_sim=200/cell（MC SE ≈2.1–3.5%）；
  n_boot=999；不追加。
* Candidates：C1 HAC-NW rule-of-thumb；C2–C5 HAC fixed lag 2/4/8/12；
  C6–C7 circular block 4/8；C8 repo block bootstrap b8；C9 self-normalized
  fixed-b；C10 t-iid（reference）。
* DGP：n ∈ {50, 59, 60, 120} × {iid, AR(1) 0.4, AR(1) 0.6, GARCH}。
* Acceptance：全部 16 cell coverage ∈ [0.90, 0.98] ∧ 无 cell < 0.88 ∧
  median |cov−0.95| ≤ 0.04。
* Stopping：一次跑完 → 无满足者即 UNRESOLVED；禁止结果驱动修改。

---

## 3. Results（coverage；全表见 evidence.json）

### 每方法汇总（16 cell）

| Candidate | min | max | cells ∈[0.90,0.98] | cells <0.88 | med\|dev\| |
|---|---:|---:|---:|---:|---:|
| C1 HAC-NW rule | 0.790 | 0.935 | 8/16 | 6 | 0.060 |
| C2 HAC lag2 | 0.775 | 0.940 | 8/16 | 7 | 0.065 |
| C3 HAC lag4 | 0.790 | 0.930 | 7/16 | 7 | 0.070 |
| C4 HAC lag8 | 0.800 | 0.925 | 4/16 | 9 | 0.080 |
| C5 HAC lag12 | 0.760 | 0.910 | 2/16 | 13 | 0.125 |
| C6 circ block4 | 0.775 | 0.935 | 6/16 | 7 | 0.065 |
| C7 circ block8 | 0.795 | 0.920 | 4/16 | 9 | 0.095 |
| C8 repo block8 | 0.785 | 0.915 | 6/16 | 9 | 0.080 |
| **C9 self-norm fixed-b** | **0.865** | **0.950** | **13/16** | **1** | **0.030** |
| C10 t-iid | 0.635 | 0.945 | 8/16 | 8 | 0.175 |

### 关键 cell（n=59 目标）

| DGP | C1 | C3 | C7 | C8 | C9 | C10 |
|---|---:|---:|---:|---:|---:|---:|
| iid | 0.92 | 0.92 | 0.89 | 0.90 | ~0.95 | 0.93 |
| AR(1) 0.4 | 0.88 | 0.88 | 0.85 | 0.85 | ~0.90 | 0.77 |
| AR(1) 0.6 | 0.80 | 0.83 | 0.81 | 0.81 | ~0.87 | 0.64 |
| GARCH | 0.93 | 0.93 | 0.90 | 0.91 | ~0.95 | 0.94 |

（C9 详细值见 evidence.json；MC SE ≈2–3.5%，cell 差异 <4–7pt 不解释）

---

## 4. 结论

```text
无方法在全部候选 DGP（含强 AR(1) 0.6）下达到 acceptance；
强 serial dependence + n≈50–60 是系统性障碍（所有方法 under-cover
79–87%）。

不把 approximate coverage 写成严格 95%；
不因"C9 最接近"而宣布 PASS；
CI method 仍未唯一化 -> Binding Contract BLOCKED。
```

---

## 5. Git / Safety

```text
HEAD = 6c674fb · branch = master · staged = none
modified（本轮）= none
untracked（新增）= docs/audits/2026-09-05-ci-inference-candidates/
  （report.md + evidence.json）
scratch（gitignored）= .scratch/ci-inference-closure/（protocol.md,
  candidates.py, results_pre.json）

Contract Draft = unchanged · Governance = unchanged · M2 = unchanged
M2′ = unchanged · Track F = unchanged · P5 = unchanged
Frozen Zone = unchanged · Execution = unchanged · Production = unchanged
NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO DATA ACQUISITION
NO DISCOVERY · NO VALIDATION · NO TRADE · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
