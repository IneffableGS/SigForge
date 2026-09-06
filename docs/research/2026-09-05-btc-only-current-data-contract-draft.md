# BTC-Only Current-Data-Only BBO — Binding Contract Draft

## 1. Status / Binding State

```text
STATUS = BINDING / APPROVED
APPROVED BY HUMAN GATE 2026-09-05（UTC）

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

RESEARCH UNIT   = APPROVED / NOT STARTED（仅授权、不执行；
                  Unit initialization 需下一 Human Gate）
```

本文件自 activation 起为 Binding Contract baseline。批准不构成：
Discovery / LOCK / Data Acquisition / Validation / Production /
Live authorization；GATE-DISCOVERY-RAW-DELETE 及其余执行时序
fail-closed 条件全部保留（见 §16/§17/§28）。

依据：BTC-only feasibility spike（2026-09-05，结论 B）+
Statistical Definition Closure（2026-09-05）+ 全部前置 audit 链。

---

## 2. Purpose

在当前硬约束（无 SSD/OSS、本地 ~22 GB 安全容量、n≥50、22 bps、
Discovery→LOCK→Validation 时间隔离）下，为 BTC 单 symbol 的
Current-Data-Only BBO Research 建立最小、可审计、fail-closed 的契约。

---

## 3. Research Scope

```text
symbol    = BTCUSDT（唯一）
source    = Binance Official USD-M Futures bookTicker（WS）
evaluation= per-symbol temporal（BTC 单序列）
禁止      = ETH / SOL / 19-symbol panel / BTC+ETH panel ranking /
           cross-sectional ranking / Historical Evidence 偷渡
```

---

## 4. Current-only Claim Boundary

本契约的任何结果（包括 Certification PASS）只支持：

```text
"The frozen primary demonstrated statistically defensible forward
performance over the defined current-data validation window."
```

不支持：2023–2024 historical validity、all-regime validity、regime
invariance、future profitability、production profitability guarantee。

---

## 5. Source

Binance Official USD-M Futures WebSocket bookTicker
（`wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker`；
2026-04-23 迁移后有效 routed URL）。keyless；官方公开流。

---

## 6. Symbol

`BTCUSDT`（冻结；本 Unit 内不可增删/替换）。

---

## 7. Discovery Contract

```text
PROPOSED_DISCOVERY_CLEAN_DAYS = 60（HUMAN GATE REQUIRED）
D 在 Discovery START 前由 Human Gate 一次性冻结；
一旦开始：D 不可改变；无 early stop；无 result-dependent extension；
non-clean day 不计入 clean-day（calendar 顺延仅限 non-clean budget）；
Discovery 达到 60 clean days → 自动关闭 → Hypothesis Formation → LOCK。
```

Discovery 只使用 ≤LOCK 的 Current Data；Validation 数据不可见。

---

## 7A. Discovery Observation Semantics（Pre-LOCK）

本 Section 为语义澄清（Phase 8.1A-G 治理审计 + Human Approval），不改变任何
核心门槛：60 clean days、C9-R、n≥50、CI-low≥22 bps、Research Budget、
Multiplicity、Human Gate 全部不变。

### 7A.1 Discovery Observation

Pre-LOCK 的以下内容是 market-data / data-quality observation：

```text
raw message count · completeness · coverage · heartbeat · clock ·
reconnect · spread · mid-price · descriptive volatility ·
quote imbalance · microprice · raw realized return（作为事实数据观察）
```

它们：

```text
· 可以每日记录
· 可以形成 immutable daily evidence（DISCOVERY_OBSERVATION_SNAPSHOT）
· 可以参与 data-quality audit
· 不构成 formal hypothesis
· 不构成 formal Alpha
· 不构成 Certification Evidence
```

### 7A.2 Exploratory Conditional Analysis

如果一个分析使用 feature + direction + horizon + conditional forward return +
estimator，则它已经属于：

```text
EXPLORATION / HYPOTHESIS SEARCH
```

它不得命名为：Alpha · Net Edge · CI · Validation · Certification Evidence。
它必须：

```text
· 记录 exploration identity
· 记录 tests_conducted（失败尝试同样计入）
· 纳入现有 Multiplicity ledger（Option A / PRIMARY_ONLY）
· 遵守 Research Budget（H20/C9/P50/U3）
· 在 LOCK 时冻结探索边界
```

### 7A.3 Formal Alpha Boundary

正式 Alpha 只允许出现在 LOCK → Validation → Certification 之后。
Pre-LOCK 不产生 formal Alpha；Discovery Observation 与 Exploration 永远
不是 Alpha、Validation、Certification Evidence 或 Strategy Authority 输入。

### 7A.4 LOCK 后 D1–D60 的边界

LOCK 后即使重新使用 D1–D60 数据按 frozen primary 计算指标，该结果只能属于：

```text
discovery / primary-definition evidence
```

不能冒充 formal Validation。Formal Validation 必须使用 LOCK 之后的新 clean
UTC days（§10）。禁止：观察 D1–D60 → 选择最好结果 → LOCK → 用同一 D1–D60
声称 OOS Validation（hindsight / data snooping 禁止）。

---

## 8. Hypothesis Formation

* 仅在 Discovery Window 数据上进行；
* 探索全量记录入 multiplicity ledger（含失败）；
* Universe 固定 BTCUSDT；feature/horizon/threshold/ranking/signal
  候选探索受 Research Budget 约束；
* 产出 = 候选 cells + 确定性 primary selection rule 的输入。

---

## 9. LOCK Contract

LOCK 冻结字段（lock.json；hash 固化；不可修改）：

```text
research_unit_id, lock_id, symbol=BTCUSDT, source, universe={BTCUSDT},
feature_set, feature_version, horizon, threshold, ranking_rule,
signal_construction, cost_model, execution_assumptions, evaluation_metric,
primary, stopping_rule, validation_window_start, research_budget,
multiplicity_state, lock_timestamp_utc, human_approval
```

LOCK 后任何字段修改 = 新 Research Unit + 新 prereg + 新 Human Gate +
新 multiplicity accounting。

---

## 10. Validation Contract

```text
PROPOSED_VALIDATION_CLEAN_DAYS = 60（HUMAN GATE REQUIRED）
Validation 数据 = LOCK 之后的新 clean UTC days；
60 clean days 与 n>=50 是两个独立条件：
  60 clean days 且 n=42 → INCONCLUSIVE（不自动延长）；
NO AUTOMATIC EXTENSION；新 Validation window = 新 Human Gate / 新 Unit。
```

---

## 11. n Definition（沿用 closure，不改）

```text
n_raw       = 冻结 primary 在 Validation 窗口全部合格 decision 的候选 legs
n_eligible  = n_raw − regime/rank/funding-UNKNOWN/invalid/missing/
              non-clean-day 排除（= evaluator sample_count）
n_gate      = n_eligible validation trade legs
n_effective = 不定义、不使用
n >= 50 是 counting criterion，不是 independence claim
```

`n_upper=59`（60d h6）是理论上界，不是实际 n；actual n 待 BBO signal
pipeline 实现后校准。

---

## 12. CI Contract（C9-R fixed-b；Human Gate 2026-09-05 批准 candidate）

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

---

## 13. Multiplicity Contract（沿用 closure）

```text
MULTIPLICITY_POLICY = Option A
PRIMARY_ONLY
NO AUTOMATIC BONFERRONI
ALPHA = 0.05
formal_test / tests_conducted 按 closure 公式记账
```

---

## 14. Research Budget

```text
Proposal values（HUMAN GATE REQUIRED；如与现有 Governance 冲突，服从现有）：
H_max = 20 · C_max = 9 · P_max = 50 · U_max = 3
Validation attempts = 1 · Discovery reruns per Unit = 0
```

---

## 15. Evidence Contract

Raw Evidence、Canonical Evidence、Audit Evidence、Contract Evidence 四层
（详见 §16 State Machine 与 audit report）。

---

## 16. Evidence Retention State Machine（Mode B — PROPOSED）

```text
DISCOVERY_RAW_ACTIVE
  -> DISCOVERY_SEALED
  -> LOCK（raw 作为 LOCK 证据在场）
  -> HUMAN_DELETE_APPROVAL（GATE-DISCOVERY-RAW-DELETE）
  -> DISCOVERY_RAW_PURGED
  -> CANONICAL_EVIDENCE_RETAINED
  -> VALIDATION（Validation raw 全程保留）
```

顺序依据（本 Contract 写死）：LOCK 需以 raw 在场作为证据；
Validation 起点前必须 purge Discovery raw，否则 D+V raw 共存峰值
29.1 GB > 22 GB。→ **删除发生在 LOCK 批准之后、Validation 开始之前。**

### Discovery Sealed 动作

canonicalization + SHA-256 checksum + manifest + fingerprint +
source metadata + schema version + collector version + coverage audit +
heartbeat evidence + clock evidence + analysis artifacts +
multiplicity ledger + reproducibility metadata。

### Human Delete Approval（GATE-DISCOVERY-RAW-DELETE）

* Entry：Discovery sealed + LOCK 完成（human_approval 在场）；
* Evidence required：manifest/fingerprint/canonical/audit/lock artifact；
* Human decision：PASS / FAIL / INVALID；
* 无 PASS 禁止删除；
* 批准后记录：who / when / why / what deleted / checksum+manifest
  identity / sealed evidence identity；
* Codex 不得自行批准删除。

### Canonical Evidence Retained（永久）

canonical BBO dataset、SHA-256 manifests、fingerprints、source
identity/window/symbol、schema/collector/code versions、coverage audit、
heartbeat、clock evidence、Discovery artifacts、LOCK artifact、
multiplicity ledger、Human Gate decisions、deletion record。

### Evidence Boundary（明确区分）

```text
Canonical reproducibility（sealed 后可重算 canonical-level Discovery）
≠ Raw replayability（purge 后不可能）
```

Discovery raw purge 的后果 = 无法 raw event/frame-level replay；
本契约不声称两者等价。

---

## 17. Human Gates

```text
GATE 1  BTC-only Current-Only Research Unit 批准（本 Draft 批准）
GATE 2  Mode B Sealed Discovery Retention 批准
GATE 3  h6 为候选 horizon（约束推导，非效果选择）
GATE 4  Discovery = 60 clean days
GATE 5  Validation = 60 clean days
GATE 6  CI method = C9-R（Human Gate 2026-09-05 APPROVED candidate；
        LOCK 前 empirical calibration gate 仍保留）
GATE 7  Research Budget 数值
GATE 8  Storage retention / deletion authority
GATE-DISCOVERY-RAW-DELETE（每次 Discovery 闭合后单独批准）
```

---

## 18. Storage Contract

```text
ALLOCATABLE_LOCAL_CAPACITY ≈ 22 GB
raw + canonical + audit + contract evidence + runtime overhead +
safety reserve <= 22 GB
禁止 collector 因磁盘不足自动删除 Evidence；
删除只经 Retention State + Human Gate；
磁盘阈值状态机：SAFE -> WARNING(70%) -> THROTTLE/STOP(85%) ->
PAUSED(95%)；PAUSED 不自动删。
```

预算（估算）：V60 raw ~12.5 GB（mean；range 8.7–19.7）+ canonical/
audit ~1.5–2.5 GB；Mode B 峰值 ~15.3 GB < 22 GB。

---

## 19. Failure / INVALID / INCONCLUSIVE / STOP

```text
Discovery budget exhausted      -> STOP
LOCK conflict                   -> INVALID
Validation evidence invalid     -> INVALID
n < 50                          -> INCONCLUSIVE（不自动延长）
net <= 0                        -> FAIL
CI-low < 22 bps                 -> FAIL
WORM / checksum / tamper        -> INVALID
leakage                         -> INVALID
repeated testing                -> INVALID
storage exhaustion              -> PAUSED（不自动删除）
```

---

## 20. Robustness

仅在 Validation PASS 后进入；输入 = frozen primary + validation
evidence；预定义 checks（long/short、时间子段、成本压力、degraded、
regime 等）；任一 FAIL → 不进入 Replication。

---

## 21. Replication

独立实现复算；输入 = lock + evidence；delta=0；不产生新样本。

---

## 22. Certification

沿用既有 certification 链；输入 = prereg + discovery + lock +
validation + robustness + replication；claim boundary 见 §4；
Certification ≠ Live Authorization。

---

## 23. Track F Boundary

```text
Track F ≠ Research Unit
Track F ≠ Validation Contract
Track F = collection/evidence infrastructure
```

负责：current collection、WORM、manifest、heartbeat、coverage、
watchdog、reconnect、daily sealing、monitoring。
Research Unit 负责：Discovery、LOCK、Validation、Robustness、
Replication、Certification。

---

## 24. M2 / M2′ Boundary

```text
M2   = CLOSED / BLOCKED / FAIL-CLOSED（永不 reopen）
M2′  = UNAPPROVED HISTORICAL OPTION（不删除、不 supersede、不改其状态）
本契约 = NEW CURRENT-ONLY RESEARCH UNIT CONTRACT（与 M2/M2′ 分离）
```

---

## 25. Production Handoff Boundary

Research PASS / Certification PASS ≠ production handoff；handoff 走既有
R4–R7 + readiness audit + 独立 Human Gate。

---

## 26. Live Authorization Boundary

Live trading authorization = 独立 Human Gate；本契约不授予。

---

## 27. Audit / Reproducibility

* raw→canonical→manifest→fingerprint 链在 purge 前 sealed；
* canonical-level Discovery 可复现（code/schema/version 冻结）；
* raw replayability 在 purge 后不可用（§16 Evidence Boundary）；
* 全部 artifacts 版本化、不可变、可独立校验。

---

## 28. Open Human Decisions

```text
HUMAN GATE REQUIRED:
1) 批准 BTC-only Current-Data-Only Research Unit（本 Draft）
2) 批准 Mode B Sealed Discovery Retention
3) 批准 h6 为候选 horizon
4) 批准 Discovery = 60 clean UTC days
5) 批准 Validation = 60 clean UTC days
6) CI method = C9-R（Human Gate 2026-09-05 已批准 candidate；
   本 Draft §12/§17/§28 更新后 GATE 6 视为满足，不重新开放方法搜索）
7) Research Budget 数值
8) Storage retention / deletion authority
```

---

```text
END OF BINDING CONTRACT BASELINE
STATUS = BINDING / APPROVED（Human Gate 2026-09-05 UTC）
approved_contract_identity = docs/research/2026-09-05-btc-only-current-data-contract-draft.md
```
