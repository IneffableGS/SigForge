# BTC-Only Current-Data-Only BBO — Binding Contract Activation

* 日期：2026-09-05（UTC）
* 模式：Governance state closure / baseline activation。非 Research
  Execution。Human Gate 已批准 Contract Draft。
* 激活对象：
  `docs/research/2026-09-05-btc-only-current-data-contract-draft.md`

---

## 1. Executive Verdict

```text
BINDING CONTRACT ACTIVATION = PASS

CONTRACT STATUS = BINDING / APPROVED
RESEARCH UNIT = APPROVED / NOT STARTED
LOCK = NONE
PREREG = NONE
DATA = NONE
DISCOVERY = NONE
VALIDATION = NONE

C9-R = CLOSED / UNCHANGED
EMPIRICAL CALIBRATION GATE = REQUIRED BEFORE LOCK
22 BPS GATE = UNCHANGED

FROZEN ZONE = CLEAN
P5 = UNCHANGED
M2 = UNCHANGED
M2′ = UNCHANGED

TESTS = 78 passed（tests/governance +
        tests/test_alpha_authority_readiness.py）
COMMIT = single standalone governance commit
HEAD = 6c674fb -> new activation commit（SHA 见最终报告）

NO PUSH · NO PR · NO MERGE
NO DATA ACQUISITION · NO DISCOVERY · NO LOCK · NO VALIDATION
NO PRODUCTION MODIFICATION · NO LIVE AUTHORIZATION
```

---

## 2. Human Gate Record

```text
approval_type   = HUMAN_GATE
approval_scope  = BTC-only Current-Data-Only BBO Research Contract
approval_date   = 2026-09-05 UTC
approved_items  =
  BTC-only
  Binance Official USD-M Futures bookTicker
  per-symbol temporal
  h6
  Discovery 60 clean UTC days
  Validation 60 clean UTC days
  n >= 50
  C9-R
  22 bps gate
  Multiplicity Option A
  Research Budget H20/C9/P50/U3
  Mode B retention
  Discovery raw deletion requires separate GATE-DISCOVERY-RAW-DELETE
claim_boundary  = current-validation-only
```

不扩大批准范围：

```text
NO historical claim
NO M2 reopen
NO new Research Family
NO production authorization
NO live authorization
NO automatic data acquisition authorization beyond the approved
   Research Unit scope
```

Contract approval 不解释为：Discovery approval / LOCK approval /
Data acquisition approval / Validation approval / Production approval /
Live authorization。执行时序 fail-closed 条件与
GATE-DISCOVERY-RAW-DELETE 全部保留。

---

## 3. Activation Actions

1. Contract Draft §1 Status 由 `DRAFT / PROPOSED / NOT APPROVED`
   转换为 `BINDING / APPROVED`，并写入 approval record；
2. Contract Draft 尾部 END 标记同步为
   `END OF BINDING CONTRACT BASELINE / STATUS = BINDING / APPROVED`；
3. 其余契约语义未做任何重新设计（见 §5 unchanged list）；
4. 生成本 activation audit（report.md + evidence.json）作为
   Binding Contract Evidence。

```text
approved_contract_identity =
  docs/research/2026-09-05-btc-only-current-data-contract-draft.md
contract_sha256 = 8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8
approval_recorded_utc = 2026-09-05T15:57:43Z
```

---

## 4. C9-R Method Identity（随 Contract 固化）

```text
method = C9-R：Kiefer–Vogelsang (2005) fixed-b Bartlett mean CI
model  = location model on decision-time series
b      = 0.2（frozen）
M      = floor(0.2·T)
crit   = 2.553（KV Table I Bartlett 97.5th pct；双侧 95%）
centered residuals; autocov denominator T; deterministic（无 seed/n_boot）
synthetic calibration PASS（12/12 cells; min 0.905 @ n=50/AR(1)0.6）
synthetic ≠ market
empirical calibration gate = REQUIRED BEFORE LOCK（未删除、未弱化）
provenance = docs/audits/2026-09-05-c9-fixed-b-reconstruction
adoption   = docs/audits/2026-09-05-c9-r-adoption
```

---

## 5. 保留语义（activation 未改动）

```text
BTCUSDT only · Binance Official bookTicker · per-symbol temporal
h6 · D60 · V60 · n >= 50（counting criterion）
C9-R（b=0.2 · M=floor(0.2T) · crit=2.553）
CI-low >= 22 bps · PRIMARY_ONLY · NO automatic Bonferroni
H20/C9/P50/U3 · Mode B retention
Discovery raw deletion = independent Human Gate
Robustness -> Replication -> Certification
Certification != Live Authorization · Track F != Research Unit
M2 CLOSED · M2′ UNAPPROVED HISTORICAL OPTION
```

---

## 6. Context Confirmation（activation 前）

```text
HEAD    = 6c674fb980f8f4bcab575e57a24538803553c305
master  = origin/master（无 ahead/behind）
Frozen Zone = CLEAN（governance check frozen_zone_integrity = PASS）
P5      = UNCHANGED（p5_continuity_state.json 无 diff）
M2      = CLOSED（docs/audits/2026-08-30-m2-final-closure 等）
M2′     = UNAPPROVED HISTORICAL OPTION（未触碰）
Governance check（pre/post activation）：
  architecture_boundary PASS · config_invariant PASS
  coverage_enforcement PASS · dead_code_report PASS
  frozen_zone_integrity PASS · security_boundary PASS
  trend_report PASS · governance_state PENDING（既有：
  P5 time-gated；post-P5 readiness 2/7）→ 总 verdict PENDING（exit 0）
```

未发现与任务前提冲突的证据；无 STOP 触发。

---

## 7. Research Unit State

```text
RESEARCH UNIT = APPROVED / NOT STARTED
（Contract approval 已覆盖 §17 GATE 1 批准；未创建 Unit registration
  artifact —— 现有 Governance 以 Contract approval 为注册边界；
  Unit initialization / Discovery start 需下一 Human Gate）

LOCK = NONE · PREREG = NONE · DATA = NONE
DISCOVERY = NONE · VALIDATION = NONE · SIGNAL = NONE
```

---

## 8. Pre-commit Verification

```text
tests = 78 passed
  （tests/governance/* + tests/test_alpha_authority_readiness.py；
   未修改任何测试）
governance checks = 7 PASS + 1 PENDING（既有 governance_state）
frozen zone = clean
staged（activation scope）= docs/research/.../contract-draft.md +
  docs/audits/2026-09-05-btc-only-binding-contract-activation/
未产生 Research / Data / LOCK / Prereq artifacts
USER WIP = untouched（既有 modified/untracked 文件未触碰）
```

---

## 9. Git / Safety

```text
NO PUSH · NO PR · NO MERGE
commit message = governance(contract): activate btc-only current-data contract
old HEAD       = 6c674fb980f8f4bcab575e57a24538803553c305
new HEAD       = （commit 后记录于最终报告）

Governance = unchanged · M2 = unchanged · M2′ = unchanged
Track F = unchanged · P5 = unchanged · Frozen Zone = unchanged
Execution = unchanged · Production = unchanged
USER WIP = untouched
```

> STOP — WAIT FOR HUMAN GATE（下一 Gate：Research Unit initialization →
> prereg preparation → Data Acquisition / Track F readiness → Discovery）。
