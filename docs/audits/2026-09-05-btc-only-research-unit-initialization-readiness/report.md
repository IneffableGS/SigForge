# BTC-Only Current-Data-Only — Research Unit Initialization / Prereg / Track F Readiness

* 日期：2026-09-05（UTC，执行于 2026-09-06 Asia/Shanghai）
* 模式：READ-ONLY readiness assessment（Superpowers spike path）。
  非 Discovery / LOCK / Validation / Signal Research。
  终端状态：READY FOR HUMAN GATE。
* Skill：using-superpowers + brainstorming（spike）。

---

## A. Contract

```text
Binding Contract identity =
  docs/research/2026-09-05-btc-only-current-data-contract-draft.md
STATUS = BINDING / APPROVED（Human Gate 2026-09-05 UTC）
Contract SHA-256 =
  8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8
Activation evidence =
  docs/audits/2026-09-05-btc-only-binding-contract-activation/
Activation commit = 5f0c43ecec75f6bf4d93eef08f2518b0dfb1cf9c
```

Precondition check（对照 Binding Contract 逐项）：

| 项目 | Contract | 当前状态 | 一致 |
|---|---|---|---|
| Contract | BINDING/APPROVED | BINDING/APPROVED | ✅ |
| Research Unit | APPROVED/NOT STARTED | APPROVED/NOT STARTED | ✅ |
| LOCK / PREREG / DATA / DISCOVERY / VALIDATION / SIGNAL | NONE | NONE | ✅ |
| C9-R | CLOSED | CLOSED（b=0.2, crit=2.553） | ✅ |
| 22bps | 22 bps | 22 bps（CI-low≥22） | ✅ |
| horizon | h6 | h6 | ✅ |
| Discovery / Validation | 60 clean UTC days | 60 / 60 | ✅ |
| n | ≥50（counting） | ≥50 | ✅ |
| Multiplicity | Option A / PRIMARY_ONLY | Option A | ✅ |
| Budget | H20/C9/P50/U3 | H20/C9/P50/U3 | ✅ |
| Retention | Mode B | Mode B | ✅ |
| M2 | CLOSED | CLOSED（2026-08-30 final closure） | ✅ |
| M2′ | UNAPPROVED | DRAFT / NOT BINDING（未触碰） | ✅ |
| P5 | unchanged | unchanged（无 diff） | ✅ |
| Frozen Zone | clean | frozen_zone_integrity = PASS | ✅ |
| Production / Live | unchanged / unauthorized | unchanged / unauthorized | ✅ |

未发现冲突证据 → 不触发 STOP / 不修复 Contract。

---

## B. Research Unit

```text
current state        = APPROVED / NOT STARTED
canonical state      = 沿用 Contract §1 + activation evidence 的
                       “RESEARCH UNIT = APPROVED / NOT STARTED”
                       （现有 Governance 无独立 Unit registration
                       registry/lifecycle 代码 primitive；prereg/lock
                       以 docs/research/*preregistration.md +
                       docs/audits/*-lock.json 为 canonical artifacts）
target state（下一 Gate 后）= INITIALIZED / NOT STARTED
scope                = BTCUSDT · Binance Official USD-M Futures bookTicker
                       · per-symbol temporal · h6 · D60 · V60 · n≥50 ·
                       C9-R · 22bps · Option A · H20/C9/P50/U3 · Mode B
claim boundary       = current-validation-only
```

### Identity（deterministic proposal；不假设最终 canonical）

Repository 现有命名惯例：`H-<FAMILY>-<...>`（H-XSEC-4H、H-OI-8H、
H-FUNDREV-CHD-2026-08-R1-h6 等）；prereg 文件位于
`docs/research/YYYY-MM-DD-h-<name>-preregistration.md`，lock JSON 位于
`docs/audits/YYYY-MM-DD-h-<name>-preregistration-lock.json`。

```text
RECOMMENDED UNIT ID = H-BBO-CD-BTCUSDT-H6
  （H-BBO  = BBO/bookTicker family；
    CD     = Current-Data-Only；
    BTCUSDT·H6 = symbol·horizon）
User 候选 BBO-CURRENT-ONLY-BTCUSDT-H6 未沿用 H- 前缀惯例 → 不直接采用
```

Unit identity 必须绑定 Contract fingerprint
`8C219E03...B00C8`；canonical ID 由下一 Human Gate 一次性冻结。

---

## C. Prereg

```text
PREREG STATE = NOT STARTED（本轮仅 schema/template 准备；
               不提交真实 hypothesis；不选择 feature/threshold/signal/
               ranking/cost/execution/primary）
```

### LOCK fields（template；与 Contract §9 完全一致，冻结于 LOCK）

```text
research_unit_id · lock_id · symbol=BTCUSDT · source · universe={BTCUSDT}
feature_set · feature_version · horizon · threshold · ranking_rule
signal_construction · cost_model · execution_assumptions
evaluation_metric · primary · stopping_rule · validation_window_start
research_budget · multiplicity_state · lock_timestamp_utc · human_approval
```

Template 骨架（proposal，占位符明确标记 `[FROZEN_AT_LOCK]`）：

```text
unit_id            = H-BBO-CD-BTCUSDT-H6（待下一 Gate 冻结）
contract_identity  = docs/research/2026-09-05-btc-only-current-data-contract-draft.md
contract_sha256    = 8C219E03...B00C8
hypothesis         = [DISCOVERY OUTPUT — 不在本轮产生]
feature_set        = [FROZEN_AT_LOCK]
feature_version    = [FROZEN_AT_LOCK]
horizon            = h6（Contract）
threshold/ranking/signal/cost/execution = [FROZEN_AT_LOCK]
primary            = [DISCOVERY SELECTION RULE OUTPUT]
ci_method          = C9-R（见下）
multiplicity       = Option A / PRIMARY_ONLY；tests_conducted 全量记账
n_gate             = n_eligible（counting；T = n_gate @ 1 leg/timestamp）
windows            = D60 / V60（LOCK 后新 clean UTC days）
retention          = Mode B；GATE-DISCOVERY-RAW-DELETE 独立
stopping_rule      = Contract §19
```

### 时序隔离（写死）

```text
Discovery-only exploration → multiplicity ledger（含失败）
LOCK → frozen primary
Validation → 完全 post-LOCK 数据
No validation visibility before LOCK
```

### C9-R（模板必须原样引用；禁止重搜 CI method）

```text
CI_METHOD = C9-R
Kiefer–Vogelsang (2005) fixed-b Bartlett mean CI；location model
b = 0.2 · M = floor(0.2T) · crit = 2.553（KV Table I 97.5th pct；双侧 95%）
centered residuals · autocov denominator = T
CI = xbar ± 2.553 · sqrt(LRV_hat / T)
deterministic · SEED = N/A · N_BOOT = N/A
synthetic calibration PASS ≠ market calibration
LOCK BEFORE: real signal empirical calibration = REQUIRED（未删除）
```

### n semantics（原样保留）

```text
n_raw / n_eligible / n_gate / n_effective 按 Contract §11
n_gate = n_eligible · n_effective 不定义
n ≥ 50 = counting criterion（NOT independence claim）
BTC-only per-symbol temporal：1 leg / decision timestamp
  → T = n_gate = n_eligible
未来同 timestamp 多 leg → timestamp cluster mean
（pooled legs 不得直接作为 C9-R sequence elements）
```

### 22bps

```text
CI-low ≥ 22 bps（C9-R 下界）；判定语义不变
```

---

## D. Track F Readiness

Track F = collection/evidence infrastructure（≠ Research Unit；
≠ Validation Contract）。

| 能力 | 状态 | Evidence |
|---|---|---|
| collector（keyless, combined WS, per-day WORM） | PASS | `bookticker/collector.py`；tests |
| raw JSONL.gz | PASS | `worm.py` raw/{date}/{SYMBOL}.jsonl.gz |
| canonical CSV | PASS | Tardis-compatible CSV.gz（7 列） |
| SHA-256 manifest | PASS | `manifest.py`（immutable/atomic/tamper fail-closed） |
| WORM | PASS | append-only；sealed day 拒绝 reopen |
| heartbeat | PASS | 原子写；graceful exit running=false |
| coverage audit | PASS | `audit.py` + l1_acquisition coverage_audit；缺 manifest fail-closed |
| clock verification | PARTIAL | event/local microsecond + UTC ISO 已记录；
  显式 clock-drift/UTC 漂移检查未实现（最小 gap，report-only） |
| watchdog | PASS | `scripts/ops/watchdog.py` + run_daily_watchdog.ps1 + tests |
| reconnect logging | PASS | 有界重连 + heartbeat reconnect state + alert log |
| daily sealing | PASS | 前一日完整 UTC day rollover sealed；partial 永不 sealed |
| monitor / alert | PASS | `ops_alert.py`；5-min monitor task；append-only alerts |
| disk monitoring | PARTIAL | start preflight MIN_DISK_FREE_GB + 写满 raise；
  runtime SAFE/WARNING/THROTTLE/PAUSED watermark（Contract §18）
  未在 collector 实现（最小 gap，report-only） |
| restart / recovery | PASS | 有界重连 + restart-safety monitor + start script/task |
| network outage | PASS | 静默 watchdog 触发重连；有界；记录 |
| disk exhaustion | PASS | raise 且绝不删除 evidence（grep：bookticker 无
  delete/purge 路径） |
| UTC clock behavior | PARTIAL | 同 clock verification |
| BTCUSDT-only 运行配置 | PARTIAL | collector 支持 `--symbols BTCUSDT`；
  现有 launcher 为 19-symbol S: root → 需新 root/launcher 配置
  （operator config；无 code change） |

```text
TRACK F READINESS = CONDITIONAL
（0 BLOCKED；PASS 主体完整；3 项 PARTIAL = BTCUSDT-only launcher/root、
 runtime disk watermark、显式 UTC drift check —— 均为 Track F start
 授权时收口的 operator/config/minimal-code 项；按 §10 规则本轮只报告，
  不实现）
```

---

## E. Storage

```text
ALLOCATABLE_LOCAL_CAPACITY ≈ 22 GB（Contract §18）
Mode B = UNCHANGED（Discovery raw active → sealed → LOCK evidence →
  GATE-DISCOVERY-RAW-DELETE → purge → Validation raw retained）
collector NEVER auto-deletes evidence（grep 证据：bookticker 模块无
  delete/remove/purge 路径）
GATE-DISCOVERY-RAW-DELETE = REQUIRED / 独立存在（本轮不批准任何删除）
本轮不开始 Discovery raw collection
```

---

## F. Safety

```text
NO DATA · NO DISCOVERY · NO LOCK · NO VALIDATION · NO SIGNAL
NO PRODUCTION · NO LIVE · NO HISTORICAL DATA ACQUISITION
NO M2 reopen · NO new Research Family
```

---

## G. Human Gate

```text
HUMAN GATE REQUIRED to authorize:
1) Research Unit initialization（H-BBO-CD-BTCUSDT-H6 registration，
   state = INITIALIZED / NOT STARTED）
2) Prereg preparation（LOCK fields template + Discovery/Hypothesis
   Formation rules）
3) Data Acquisition / Track F start（BTCUSDT-only root/launcher 配置；
   runtime disk watermark + UTC drift 项收口方案）
```

下一 Gate 之后仍不允许自动开始 Discovery / LOCK / Validation；
每步按 Contract §17/§28 独立授权。

---

## Git / Safety

```text
HEAD  = 5f0c43ecec75f6bf4d93eef08f2518b0dfb1cf9c（activation commit）
BRANCH = master（ahead of origin/master by 1；未 push）
STAGED = none
MODIFIED（本轮）= none（只读；仅新增 audit dir）
UNTRACKED（新增）= docs/audits/2026-09-05-btc-only-research-unit-
  initialization-readiness/
TESTS = 78 passed（tests/governance +
        tests/test_alpha_authority_readiness.py @ 5f0c43e）
GOVERNANCE CHECKS = frozen_zone_integrity PASS · config_invariant PASS
  · governance_state PENDING（既有：P5 time-gated；post-P5 2/7）exit 0
COMMIT = NONE（read-only；按 §13 第一分支无 code change）
USER WIP = untouched
```

```text
RESEARCH UNIT INITIALIZATION READINESS = PASS
TRACK F READINESS = CONDITIONAL
STORAGE READINESS = PASS
READY FOR HUMAN GATE
```

> STOP — WAIT FOR HUMAN GATE。
