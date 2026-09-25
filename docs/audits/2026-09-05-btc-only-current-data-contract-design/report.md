# BTC-Only Current-Data-Only BBO — Contract Design Audit

* 日期：2026-09-05（UTC）
* 模式：Contract / Governance Design（只读 + 文档产物）；无实施。
* 产物：`docs/research/2026-09-05-btc-only-current-data-contract-draft.md`
  （DRAFT / NOT APPROVED）+ 本 audit report + evidence.json。

---

## Verdict

```text
BTC-ONLY CURRENT-DATA-ONLY CONTRACT DESIGN

ARCHITECTURE = PASS
STATISTICAL DEFINITIONS = CLOSED（沿用 closure）
RETENTION DESIGN = PROPOSED（Mode B，GATE-DISCOVERY-RAW-DELETE）
BINDING CONTRACT = NOT YET APPROVED
IMPLEMENTATION = NOT STARTED
RESEARCH UNIT = NOT CREATED
```

---

## 1. Design Basis

* Feasibility Spike 结论 B：BTC-only 在 Mode B（Sealed Discovery
  Retention）+ h6 + D60/V60 下可形成最小闭环（Mode B 峰值 ~15.3 GB <
  22 GB）；Mode A 不可行（29.1 GB）；
* Statistical Definition Closure：n/CI/multiplicity 已唯一化；
* 硬约束（无 SSD/OSS、22 GB、n≥50、22bps、时间隔离）全部保留。

## 2. Key Design Decision — Deletion Ordering

Contract 写死顺序：

```text
Discovery complete
  -> Discovery sealed（canonical+manifest+fingerprint+audit）
  -> LOCK（raw 在场作为 LOCK 证据；human_approval）
  -> GATE-DISCOVERY-RAW-DELETE（Human PASS）
  -> Discovery raw purge
  -> Validation start（Validation raw 全程保留）
```

依据（storage arithmetic）：

* purge 在 Validation 开始之后 → D+V raw 共存峰值 29.1 GB > 22 GB（NOT）；
* purge 在 LOCK 之前 → LOCK 决策时 raw 证据已不在场（审计弱化）；
* purge 在 LOCK 批准后、Validation 开始前 → 峰值 15.3 GB（FEASIBLE）
  且 LOCK 证据完整 → **唯一自洽顺序**。

## 3. Consistency Audit（只读逐项）

| 检查项 | 结果 |
|---|---|
| n 定义（n_gate=n_eligible；非 independence claim） | PASS |
| CI（time-block；95%；block 8/12 留 Human） | PASS（block 未自选） |
| Multiplicity（Option A；无自动 Bonferroni） | PASS |
| Temporal isolation（D→LOCK→V；无 rolling/overlap） | PASS |
| Retention（Mode B 状态机 + Human delete gate） | PASS（PROPOSED） |
| Storage（22 GB；禁止自动删除） | PASS |
| Human Gates（8+1 项列全） | PASS |
| Failure semantics（FAIL/INVALID/INCONCLUSIVE/STOP/PAUSED） | PASS |
| Claim boundary（current window only） | PASS |
| M2/M2′ 边界（不 reopen；不 supersede） | PASS |
| Track F（infrastructure only，非 Validation Contract） | PASS |
| P5/Frozen/Execution/Governance | 未触碰 |

未发现：M2 reopen、Historical 偷渡、BTC+ETH panel、h12/h24 与 storage
矛盾、自动延长、自动删除、Validation leakage、post-hoc horizon/block、
50=独立观测表述、Bonferroni×95% CI 冲突、Certification=live auth。

## 4. Storage / Budget

* ALLOCATABLE ≈ 22 GB（S: 24.9 − reserve）；
* V60 raw ~12.5 GB（mean；range 8.7–19.7）；Mode B 峰值 ~15.3 GB；
* canonical ~1.3–2.5 GB；audit/contract KB–低 MB；
* 高波动期（0.328 GB/day）60d raw ~19.7 GB → 余量变薄，保留在
  Contract 风险节。

## 5. Risks

* actual n 依赖 BBO signal 触发率（59 为上界；实现后校准）；
* BTC raw 日尺寸高波动 → Mode B 余量在极端期变薄；
* canonical-only Discovery 损失 raw replayability（契约明示边界）；
* 单 symbol/h6 研究宽度有限。

## 6. Git / Safety

```text
HEAD = 6c674fb · branch = master · master/origin in sync
staged = none · modified（本轮）= none
untracked（新增）= docs/research/2026-09-05-btc-only-current-data-
  contract-draft.md + docs/audits/2026-09-05-btc-only-current-data-
  contract-design/（本 report + evidence.json）

Frozen Zone = unchanged · P5 = unchanged · Execution = unchanged
Governance = unchanged · M2 = unchanged · M2′ = unchanged
Production = unchanged
NO DATA ACQUISITION · NO DISCOVERY · NO LOCK · NO VALIDATION
NO TRADE · NO PRODUCTION MODIFICATION · NO GOVERNANCE MUTATION
NO CONTRACT ACTIVATION · NO COMMIT · NO PUSH · NO PR
```

> **STOP — WAIT FOR HUMAN GATE.** 不进入 Contract implementation、
> data acquisition、Discovery、LOCK、Research Unit creation。
