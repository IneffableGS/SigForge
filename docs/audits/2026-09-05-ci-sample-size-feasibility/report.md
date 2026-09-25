# CI Sample-Size Feasibility Spike

* 日期：2026-09-05（UTC）
* 模式：Superpowers spike 流程（预注册 grid → 执行 → 验证 → 报告）；
  严格只读 / fail-closed；不改 Contract / Governance / Research Unit；
  不采集；不实施。
* 问题：BTC-only Current-Data-Only Validation 结构下，n 从 50 增大后，
  是否存在达到既定 CI acceptance criterion 的现实可行区间。

---

## 1. Executive Verdict

```text
CI SAMPLE-SIZE FEASIBILITY = CONDITIONAL

statistical feasibility : YES（C9 self-normalized fixed-b 在 n=50 即满足
                           acceptance；n≥50 全部 24 cell coverage ∈
                           [0.90, 0.98]，无 cell < 0.88）
resource feasibility    : CONDITIONAL（n=50–60 → ~55–66 calendar days；
                           Mode B 单相 raw 峰值 14–17 GB ≤ 22 GB 可行；
                           Mode A 两相共存 29+ GB 不可行 —— 依赖 Mode B
                           retention 批准）
overall feasibility     : CONDITIONAL（统计 + 日历可行；CI method 须从
                           block bootstrap 切换为 C9 —— 属 Human Gate
                           决策；storage 依赖 Mode B）
```

关键转折：**上一轮结论（CI INFERENCE = UNRESOLVED）在加入 sample-size
维度后部分翻转**——不是 n 增大救活了原方法，而是 **C9
（self-normalized fixed-b）在 n=50 就满足 acceptance**；n 增大对其不是
必要条件。block-bootstrap/HAC 在 n≤240 仍不能在所有 DGP 达标。

---

## 2. Pre-Registered Grid（与上一轮同 acceptance）

```text
Methods : C1 HAC-NW rule-of-thumb；C8 repo block b8；
          C9 self-normalized fixed-b；C10 t-iid（reference）
DGP     : iid / AR(1) 0.4 / AR(1) 0.6 / GARCH(1,1)
n       : 50 / 60 / 90 / 120 / 180 / 240
Acceptance : 全部 24 cell coverage ∈ [0.90, 0.98] ∧ 无 cell < 0.88 ∧
             median |cov−0.95| ≤ 0.04
MC      : n_sim=200/cell（SE ≈2.1–3.5%）；C9 边界另以 n_sim=300 复核
不追加方法 / 不调 acceptance / 无结果驱动修改。
```

---

## 3. Coverage by n（每 DGP 列；完整表见 evidence.json）

### C9 self-normalized fixed-b（唯一达标方法）

| n | iid | AR(1) 0.4 | AR(1) 0.6 | GARCH | min |
|---:|---:|---:|---:|---:|---:|
| 50 | 0.965 | 0.930 | 0.910 | 0.965 | 0.910 |
| 60 | 0.940 | 0.935 | 0.920 | 0.950 | 0.920 |
| 90 | 0.955 | 0.955 | 0.950 | 0.950 | 0.950 |
| 120 | 0.965 | 0.965 | 0.955 | 0.970 | 0.955 |
| 180 | 0.950 | 0.945 | 0.940 | 0.945 | 0.940 |
| 240 | 0.950 | 0.950 | 0.950 | 0.950 | 0.950 |

24/24 cells ∈ [0.90, 0.98]；0 cells < 0.88；median |dev| = 0.005。
边界复核（n_sim=300）：n=50 全 DGP 0.913–0.950；n=60 0.910–0.960。

### C1 HAC-NW

min 0.815（AR(1)0.6/n=50）→ 3 cells <0.88；**未达标**（n 增大改善有限，
n=180 min 0.900，n=240 回落 0.880）。

### C8 repo block b8

min 0.805 → 4 cells <0.88；n=90–180 改善（min 0.905–0.915），n=240 回落
0.895 → **未达标**。

### C10 t-iid（reference）

AR(1) 0.6 下 coverage 0.67–0.72（全部 n）→ 确认 dependence 下失效。

---

## 4. 强 AR(1) 0.6 的 coverage 随 n 变化

| n | C1 | C8 | C9 | C10 |
|---:|---:|---:|---:|---:|
| 50 | 0.815 | 0.805 | **0.910** | 0.685 |
| 60 | 0.830 | 0.825 | **0.920** | 0.680 |
| 90 | 0.890 | 0.905 | **0.950** | 0.680 |
| 120 | 0.895 | 0.905 | **0.955** | 0.710 |
| 180 | 0.900 | 0.915 | **0.940** | 0.675 |
| 240 | 0.880 | 0.895 | **0.950** | 0.720 |

C9 在 n=50 已达 0.910（accepted）；C1/C8 需 n≈90–180 才接近 0.90 且
n=240 回落（HAC lag 规则与 block 方法在高 n 长程依赖下仍不稳）。

---

## 5. n → Calendar Duration（BTC h6，1 decision/day）

| n_ts | calendar days（+10% NON-CLEAN buffer） | Mode B raw（mean/range） | Mode B 峰值（≤22 GB?） |
|---:|---:|---:|---:|
| 50 | ~55 | 11.5 GB（8.0–18.0） | 14.1 GB ✅ |
| 60 | ~66 | 13.8 GB（9.6–21.6） | 16.7 GB ✅ |
| 90 | ~99 | 20.7 GB（14.4–32.5） | 24.3 GB ❌ |
| 120 | ~132 | 27.6 GB（19.1–43.3） | 31.8 GB ❌ |
| 180 | ~198 | 41.4 GB（28.7–64.9） | 47.0 GB ❌ |
| 240 | ~264 | 55.2 GB（38.3–86.6） | 62.2 GB ❌ |

两相共存（Discovery raw + Validation raw）：D60+V60 ≈ 29.1 GB ❌；
D60+V90 ≈ 36.0 GB ❌ → **Mode A 在任何可行 n 下都不可行**。

---

## 6. 判定

```text
statistical feasible : YES（C9 @ n=50；不需要更大的 n）
calendar feasible    : YES（n=50–60 → 55–66 calendar days；与既有
                       60d Validation 提议一致）
storage feasible     : CONDITIONAL（Mode B 单相：YES @ n=50–60；
                       Mode A：NO）
overall              : CONDITIONAL —— C9 必须被采纳为 CI method（Human
                       Gate 决策；不替 Human 选择），且 Mode B retention
                       必须批准（既有契约提议的一部分）。
```

不得把 synthetic result 描述成 market validity。

---

## 7. Git / Safety

```text
HEAD = 6c674fb · branch = master · staged = none
modified（本轮）= none
untracked（新增）= docs/audits/2026-09-05-ci-sample-size-feasibility/
  （report.md + evidence.json）
scratch（gitignored）= .scratch/ci-sample-size-feasibility/

Contract Draft = unchanged · Governance = unchanged · M2 = unchanged
M2′ = unchanged · Track F = unchanged · P5 = unchanged
Frozen Zone = unchanged · Execution = unchanged · Production = unchanged
NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO DATA ACQUISITION
NO DISCOVERY · NO VALIDATION · NO TRADE · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE.
