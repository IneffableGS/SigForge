# Binding Contract Draft Update + Consistency Audit

* 日期：2026-09-05（UTC）
* 模式：实际更新 Contract Draft（§12 / §17 GATE 6 / §28 item 6）+
  完整 consistency audit。不激活 Binding Contract；不创建 Research
  Unit；不 LOCK；不 prereg；不采集；不 Discovery；不 Validation。
* 前置批准：C9-R adoption = PASS；CI inference closure = PASS；
  C9-R = KV(2005) fixed-b Bartlett mean CI，b=0.2，crit=2.553；
  synthetic ≠ market；LOCK 前 empirical calibration gate 保留。
* 依据 proposal：`docs/audits/2026-09-05-c9-r-adoption/report.md`
  P1–P3。

---

## 1. Executive Verdict

```text
CONTRACT DRAFT UPDATE = PASS
    （P1：§12 CI Contract 已替换为 C9-R spec；
     P2：§17 GATE 6 已替换；
     P3：§28 item 6 已替换）

CONTRACT CONSISTENCY = PASS
    （C9-R 数学定义 / n 语义 / nominal-95% 与 synthetic 表述 /
     empirical calibration gate / 22bps / Human Gate 列表 /
     Mode B 删除 Gate —— 全部核对通过，无 bootstrap-era 残留）

BINDING CONTRACT = NOT READY
    （Draft 内部已一致，但 STATUS 仍为 DRAFT / PROPOSED / NOT
     APPROVED；仍有 open Human Gates：Mode B、h6、D60/V60、budget、
     deletion authority、Unit 批准。最终批准属下一 Human Gate；
     本 update 不激活任何 binding 状态）

RESEARCH UNIT = NONE
LOCK = NONE
DATA = NONE
DISCOVERY = NONE
VALIDATION = NONE
```

---

## 2. 实际更新（P1–P3 已应用）

文件：`docs/research/2026-09-05-btc-only-current-data-contract-draft.md`

### P1 — §12 CI Contract（整节替换为 C9-R）

```text
CI_METHOD  = C9-R：Kiefer–Vogelsang (2005) fixed-b Bartlett mean CI
              （location model；确定性；无重采样）
CONFIDENCE = nominal 95%，双侧对称
INPUT      = decision-time 序列 x_t, t = 1..T
             T = Validation 窗口内合格 decision timestamp 数
             BTC-only per-symbol temporal：1 leg/timestamp
               → T = n_gate = n_eligible（§11 不变）
             若未来同 timestamp 多 leg：先取 timestamp cluster mean，
             禁止 pooled legs 直接作为序列元素
FORMULA    = CI = xbar ± 2.553 · sqrt(LRV_hat / T)
             xbar = (1/T) · Σ_{t=1..T} x_t
             û_t = x_t − xbar（centered-residual 强制）
             γ_j = (1/T) · Σ_{t=j+1..T} û_t · û_{t−j}（分母 T）
             LRV_hat = γ_0 + 2 · Σ_{j=1..M} (1 − j/M) · γ_j
             M = floor(0.2 · T)，b = 0.2（冻结）
CRIT       = 2.553 = KV(2005) Table I（Bartlett kernel）97.5th pct
              @ b=0.2；双侧 95% 使用 97.5th pct；provenance：
              docs/audits/2026-09-05-c9-fixed-b-reconstruction
DETERMINISM= 确定性方法；SEED / N_BOOT = N/A（原 SEED/BLOCK_SIZE 字段删除）
EDGE       = T < 2 → 不产出 CI（fail-closed）；
             LRV ≤ 0 → floor 1e-12（实现约定，Validation 时如实记录）
CALIBRATION= synthetic acceptance PASS：12/12 cells ∈ [0.90,0.98]，
             min 0.905 @ n=50/AR(1)0.6（n_sim=2000；
             DGP iid/AR(1)0.4/AR(1)0.6/GARCH；n 50/60/120）
             —— synthetic ≠ market；
             LOCK 前真实 signal empirical calibration gate 强制保留；
             边界脆弱性：n=50/AR(1)0.6 coverage=0.905 贴近 0.90 下限，
             不表述为严格 95% 校准
CI-LOW     = C9-R 区间下界 ≥ 22 bps（§19 语义不变）
```

### P2 — §17 Human Gates（GATE 6）

```text
GATE 6  CI method = C9-R（Human Gate 2026-09-05 APPROVED candidate；
        LOCK 前 empirical calibration gate 仍保留）
```

### P3 — §28 Open Human Decisions（item 6）

```text
6) CI method = C9-R（Human Gate 2026-09-05 已批准 candidate；
   本 Draft §12/§17/§28 更新后 GATE 6 视为满足，不重新开放方法搜索）
```

---

## 3. Consistency Audit

| 检查项 | 结果 | 说明 |
|---|---|---|
| 1. C9-R 数学定义与 §12 完全一致 | ✅ PASS | formula / residuals / autocov 分母 T /
  Bartlett weights / M=floor(0.2T) / b 冻结 / crit 2.553（KV Table I
  97.5th pct）/ 双侧 95% —— 与 C9-R binding spec 逐字段一致 |
| 2. decision-time 序列 / n 语义 | ✅ PASS | §12 INPUT：T = 合格 decision
  timestamp 数；BTC-only 1 leg/timestamp → T = n_gate = n_eligible；
  与 §11（n_gate = n_eligible；counting criterion；n_effective 不用）
  一致；未来多 leg → cluster mean，禁止 pooled legs |
| 3. nominal 95% 与 synthetic 表述不混淆 | ✅ PASS | §12 分开两行：
  CONFIDENCE = nominal 95% 双侧对称；CALIBRATION = synthetic acceptance
  PASS + "synthetic ≠ market"；边界 cell 0.905 脆弱性如实标注 |
| 4. empirical calibration gate 未删除/弱化 | ✅ PASS | §12 CALIBRATION
  行 + §17 GATE 6 均保留 "LOCK 前真实 signal empirical calibration
  gate 强制保留/仍保留" |
| 5. 22bps gate 未改变 | ✅ PASS | §19 "CI-low < 22 bps -> FAIL" 原样；
  §12 仅加指针 "CI-LOW = C9-R 区间下界 ≥ 22 bps（§19 语义不变）" |
| 6. Human Gate 列表无 bootstrap-era 残留 | ✅ PASS | 全文 grep：
  无 "block_size/8 或 12/RESAMPLING_UNIT/SEED=冻结/bootstrap" 残留
  （仅 §12 DETERMINISM 行记录 "原 SEED/BLOCK_SIZE 字段删除"，为删除
  记录，非契约字段）；GATE 1–8 + GATE-DISCOVERY-RAW-DELETE 完整 |
| 7. Mode B 删除仍须独立 Human Gate | ✅ PASS | §16 state machine
  HUMAN_DELETE_APPROVAL（GATE-DISCOVERY-RAW-DELETE）+ §17
  GATE-DISCOVERY-RAW-DELETE 行 + "Codex 不得自行批准删除" 未变 |

### 未改变语义复核

```text
n≥50（§11 + §10 独立条件）            = unchanged
22bps / CI-low≥22bps（§19）           = unchanged
multiplicity Option A / PRIMARY_ONLY（§13）= unchanged
temporal isolation（§7 / §10）         = unchanged
Mode B retention（§16 / §18）          = unchanged
D60 / V60（§7 / §10）                  = unchanged
budget（§14）                          = unchanged
Robustness / Replication / Certification（§20–22）= unchanged
M2 / M2′（§24）                        = unchanged
Track F（§23）                         = unchanged
production / live boundaries（§25 / §26）= unchanged
STATUS = DRAFT / PROPOSED / NOT APPROVED（§1 / §28 末尾）= unchanged
```

---

## 4. Git / Safety

```text
HEAD  = 6c674fb980f8f4bcab575e57a24538803553c305（未变）
BRANCH = master（与 origin/master 同步）
STAGED = none
MODIFIED（本轮）= docs/research/2026-09-05-btc-only-current-data-
  contract-draft.md（仅 P1–P3 三处；该文件自创建起为 untracked，
  未 commit 基线）
UNTRACKED（新增）= docs/audits/2026-09-05-btc-only-current-data-
  contract-update/（report.md + evidence.json）

Governance = unchanged · M2 = unchanged · M2′ = unchanged
Track F = unchanged · P5 = unchanged · Frozen Zone = unchanged
Execution = unchanged · Production = unchanged · USER WIP = untouched

NO CONTRACT ACTIVATION · NO RESEARCH UNIT · NO LOCK · NO PREREG
NO DATA ACQUISITION · NO DISCOVERY · NO VALIDATION
NO SIGNAL IMPLEMENTATION · NO PRODUCTION MODIFICATION
NO COMMIT · NO PUSH · NO PR
```

> STOP — WAIT FOR HUMAN GATE（最终批准 + 剩余 open gates）。
