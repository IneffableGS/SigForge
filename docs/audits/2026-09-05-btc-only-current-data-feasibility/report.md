# BTC-Only Current-Data-Only BBO Feasibility Spike

* 日期：2026-09-05（UTC）
* 性质：**只读可行性 Spike**。无 Contract 修改、无 Research Unit、无采集、
  无 Discovery/LOCK/Validation、无实施。
* 唯一问题：在当前硬约束下（~22 GB 本地安全容量、n≥50、22bps、
  时间隔离），BTC 单 symbol 的 Current-Data-Only BBO 是否存在统计与证据
  上成立、本地磁盘可承受的最小闭环。

---

## 1. Executive Verdict

```text
BTC-ONLY CURRENT-DATA-ONLY = FEASIBLE WITH RETENTION CHANGE（B）

条件（全部必要）：
1) 采用 Sealed Discovery Retention（Mode B）：Discovery raw 在
   canonicalize + checksum + manifest + fingerprint + audit sealed +
   Human Gate 后允许删除；Validation raw 全程保留；
2) Validation 窗口 ≥ 60d 且 horizon = h6（per-symbol temporal）才可能
   满足 n≥50（上界）；h12/h24 在 22GB 内无法达到 n≥50；
3) actual n 依赖 BBO signal 触发率 → 需信号实现后实测校准（当前为
   上界估计，未证明）；
4) 需要 Evidence Retention Contract 修改 + 新 Human Gate（Mode B
   不是当前已批准行为）。
```

严格回答：

> **"不买 SSD、不用 OSS、不降低 n≥50、只做 BTC 单 symbol，
> Current-Data-Only BBO 能不能跑通？"**
>
> **能，但只有在 Discovery raw 允许在 sealed 后删除（Mode B retention
> change）且采用 h6 × Validation≥60d 的前提下**；在当前 Strict Raw
> Retention（Mode A）下不能。

---

## 2. Scope

```text
symbol = BTCUSDT（唯一）
source = Binance Official USD-M Futures bookTicker
mode   = Current-Data-Only；per-symbol temporal evaluation
不做   = ETH/SOL/panel/cross-symbol ranking/BTC+ETH panel
```

---

## 3. Existing Constraints（未放宽）

* 不购买 SSD；不使用 OSS/外部对象存储；
* allocatable local ≈ 22 GB（S: 24.9 GB free − safety reserve）；
* n≥50（counting criterion，validation legs）；不降；
* CI-low ≥ 22.0 bps；不降；
* Discovery → LOCK → Validation 时间隔离；无 rolling；无事后窗口选择；
* Validation 数据在 LOCK 前不可见；
* 不因结果/n 不足自动延长。

---

## 4. BTC-only Storage Measurement（MEASURED-anchored）

依据（R2 probe 官方 daily zip HEAD，2026-09-05，3 dates）：

```text
BTC daily raw ≈ 0.209 GB/day（mean）；range 0.145–0.328 GB/day
```

| Window | Raw | Raw + canonical(10%) + audit(1.5GB) |
|---:|---:|---:|
| 30d | 6.3 GB | 8.4 GB |
| 60d | 12.5 GB | 15.3 GB |
| 90d | 18.8 GB | 22.2 GB |
| 120d | 25.1 GB | 29.1 GB |
| 180d | 37.6 GB | 42.9 GB |

（估算：canonical ≈ 0.13–0.2× raw → 按 10% 计；manifest/checksum/
fingerprint/audit = KB–低 MB 级；runtime/service overhead 已并入
audit 项；safety reserve 已在 22 GB 预算中扣除。）

---

## 5. n Capacity by Horizon（per-symbol temporal，1 leg/event 上界）

理论最大 events = floor((6×days − h − 2)/h) + 1；每 event ≤ 1 leg
（per-symbol 单 target）：

| Days | h6 events | h12 events | h24 events |
|---:|---:|---:|---:|
| 30 | 29 | 14 | 7 |
| 60 | 59 | 29 | 14 |
| 90 | 89 | 44 | 22 |
| 120 | 119 | 59 | 29 |
| 180 | 179 | 89 | 44 |

```text
n>=50 的最小 Validation 窗口（上界）：
  h6  -> 60d（59 events）
  h12 -> 120d（59 events；raw 25.1GB > 22GB 预算 → 不可行）
  h24 -> 无 22GB 内可行窗口

实际 n = UNKNOWN until BBO signal 实现（触发率、regime/rank 过滤、
funding 可用性均会削减）；上界不是证明。
```

---

## 6. Discovery / Validation Window Analysis

| Scenario | Discovery | Validation | V n 上界(h6/h12) | Mode A 峰值 | Mode B 峰值 | 判定 |
|---|---:|---:|---|---:|---:|---|
| S1 | 60d | 60d | 59 / 29 | 29.1 GB | 15.3 GB | B 可行（h6） |
| S2 | 60d | 90d | 89 / 44 | 36.0 GB | 22.2 GB | B 边缘不可行* |
| S3 | 90d | 90d | 89 / 44 | 42.9 GB | 22.2 GB | B 边缘不可行* |
| S4 | 60d | 60d | 59 / 29 | — | 15.3 GB | **理论最小可行组合（Mode B, h6）** |

*S2/S3 的 Mode B 峰值 22.2 GB 超出 22 GB 预算（audit+canonical 估算
含 1.5 GB 固定项；若压缩至 ≤1.3 GB 则 90d V 勉强可行——以实际
canonical/audit 尺寸复核为准，不作为本 Spike 结论）。

**理论最小组合 = Scenario 1 / S4：Discovery 60d + Validation 60d，
horizon h6，Mode B。** h12/h24 无法在 22GB 内满足 n≥50。

---

## 7. Strict Raw Retention（Mode A）

```text
Discovery raw + Validation raw 全程共存（LOCK→Validation 起点两者都在盘上）
峰值 = (D+V) × 0.209 × 1.1 + 1.5
  D60+V60 = 29.1 GB
  D60+V90 = 36.0 GB
  D90+V90 = 42.9 GB
全部 > 22 GB → Mode A 在 BTC-only 下不可行。
```

---

## 8. Sealed Discovery Retention（Mode B）—— 可行性设计，非已批准

```text
Discovery raw
  -> canonicalization（canonical BBO + signal-relevant features）
  -> checksum / manifest / fingerprint
  -> audit evidence sealed
  -> Human Gate（删除批准）
  -> Discovery raw deletion
  -> LOCK
  -> Validation raw（全程保留）
```

回答：

* Discovery raw 删除后能否重建核心 Discovery evidence？——**能重建到
  canonical 层**（canonical + manifest + fingerprint + code version
  足以重算 Discovery 分析）；不能重建 raw event 层（无法重放原始帧
  或做未来新格式提取）；
* 必须永久保留：canonical、manifests（sha256）、fingerprint、audit
  （coverage/heartbeat/clock）、lock/discovery/validation artifacts、
  multiplicity ledger、collector/schema 版本；
* canonical 是否足以复现 Discovery 结果？——足以复现"以该 canonical
  为输入的分析"；不足以保证未来 raw 层审计（trade-off 需 Human 接受）；
* source_event_id / manifest / checksum / fingerprint 足够？——对
  canonical 完整性足够；对 raw 重放不足；
* 删除 raw 损害 auditability？——部分损害（raw 层 tamper 复核从"随时
  可做"降为"依赖删除前 sealed 记录"）；可接受性 = Human Gate 判断；
* 需要 Human Gate：是（Discovery raw 删除批准 = 新 Gate）；
* 需要 Evidence Retention Contract 修改：是（新增 sealed-deletion
  条款与 Retention State Machine）。

> **Mode B 不是当前 Contract 已批准的行为。**

---

## 9. Temporal Isolation

Mode B 不破坏隔离：Discovery 分析只读 ≤LOCK 数据；Discovery raw 在
LOCK 与删除批准后才清除；Validation 数据在 LOCK 前不可见（分区 +
时间戳强制）；无 rolling；无 overlap；无事后窗口选择。隔离成立。

---

## 10. Evidence Sufficiency

* Discovery：canonical + manifest + fingerprint + audit 永久保留 →
  足以支撑 LOCK 与 prereg 审计；
* Validation：raw 全程保留（Mode B 只删 Discovery raw）→ validation
  verdict 的 raw 层复核可用；
* 剩余缺口：BBO signal 未实现 → actual-n / feature 行为无法实证；
  这是 implementation prerequisite，不是 evidence 缺口本身。

---

## 11. Minimal Feasible Configuration

```text
symbol           = BTCUSDT
horizon          = h6（唯一在 22GB 内可达到 n>=50 上界的冻结候选；
                     h12/h24 不可行——本 Spike 不选择 horizon，只报告
                     约束结果）
Discovery days   = 60（Mode B；raw 于 seal+Gate 后删除）
Validation days  = 60（raw 全程保留）
estimated n      = 上界 59 legs（h6）；actual n 待信号实现后实测
raw storage      = V 60d ≈ 12.5 GB（mean；range 8.7–19.7 GB）
canonical storage≈ 1.3–2.5 GB（D+V canonical）
peak storage     = Mode B ≈ 15.3 GB（<22 GB ✓）；Mode A ≈ 29.1 GB ✗
retention mode   = B（Sealed Discovery Retention——需 Contract 变更 + Gate）
```

（若后续实际 canonical/audit 尺寸低于假设，90d Validation 也可进入
边缘可行区；以真实实现复核为准。）

---

## 12. Remaining Human Gates

1. 批准 Mode B retention change（Discovery raw sealed-deletion 契约）；
2. 确认 h6 为唯一在约束内的 horizon 候选（或批准新的 Horizon 集合——
   不得为了 n 而改语义）；
3. CI block size 8/12（沿用 closure，仍待冻结）；
4. Discovery 长度 60d（或批准其他 D；D 决定后不可改）；
5. actual-n 校准在 BBO signal 实现后进行（implementation gate）。

---

## 13. Risks / Caveats

* actual n 依赖信号触发率：59 是上界；若触发率 <85%，60d validation
  可能 <50 → INCONCLUSIVE（不自动延长，需要新 Gate）；
* BTC raw 日尺寸范围 0.145–0.328 GB/day：高波动期（如 2024-02 形态）
  使 60d 峰值达 ~19.7 GB，Mode B 余量变薄；
* canonical-only Discovery 改变证据语义（raw 重放能力损失）；
* 单 symbol 单 horizon 的研究结论宽度有限（无横截面、无 robustness
  替代）；
* 60d Discovery 的 regime 覆盖偏窄（假设形成质量风险）。

---

## 14. Final Recommendation

```text
BTC-ONLY CURRENT-DATA-ONLY = FEASIBLE WITH RETENTION CHANGE（B）

需要修改：
1) Evidence Retention Contract（Mode B sealed-deletion + Retention
   State Machine）；
2) Human Gate 矩阵新增 "Discovery raw deletion approval"；
3) 确认 h6 候选 + D=60 + V=60 的最小组合（或批准等价组合）。

不满足上述任一 → 维持 NOT FEASIBLE（C）。
```

---

## 15. Git / Frozen Zone Safety Check

```text
HEAD            = 6c674fb
branch          = master
master/origin   = in sync（ahead 0）
staged files    = none
modified files  = none（本轮）
untracked files = docs/audits/2026-09-05-btc-only-current-data-feasibility/
                  （report.md + evidence.json）+ 既有 USER WIP/audit 未跟踪项
Frozen Zone     = unchanged
P5              = unchanged
Execution       = unchanged
Governance      = unchanged
Contract        = unchanged
Production      = unchanged

NO PRODUCTION MODIFICATION
NO CONTRACT MODIFICATION
NO GOVERNANCE MODIFICATION
NO P5 MODIFICATION
NO FROZEN ZONE MODIFICATION
NO DATA ACQUISITION
NO DISCOVERY
NO LOCK
NO TRADE
NO COMMIT
NO PUSH
NO PR
```

> **STOP. WAIT FOR HUMAN GATE.** 不进入 Contract redesign、Research Unit
> creation、prereg、Discovery、LOCK、data acquisition、implementation。
