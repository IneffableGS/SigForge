# Current-Data-Only BBO Research Contract — Architectural Design Proposal

* 日期：2026-09-05（UTC）
* 性质：**Design Proposal / Audit Artifact — NOT BINDING**。供 Human Gate
  审阅与批准；不修改任何 binding contract / Master Guide / production
  code / config / Frozen Zone / P5 / Execution / Governance。
* Human 已明确方向：不再为 BBO Research 下载 Historical Data，不购买
  SSD/OSS，拟将 BBO Research 重构为 **Current-Data-Only Research**。
  本设计以 evidence 检验该方向是否成立，并把它设计成可审查的完整契约；
  不因 Human 已表达偏好而强行得出结论。

---

## Executive Decision

```text
PROPOSED DESIGN = CURRENT-DATA-ONLY（VIABLE WITH CONDITIONS）

条件（全部进入 Proposed Contract，缺一不可）：
1) 时间隔离 Discovery → LOCK → Validation（LOCK 前 Validation 数据不可见）；
2) n ≥ 50 = independent validation trade legs（不降门槛）；
3) Research Budget + single-look + multiplicity 记账；
4) universe/feature/horizon/threshold/cost/stopping 全部 LOCK 后 Validation；
5) Certification claim 限于 current validation window；
6) Local-only retention 以 governance 化阈值/停止代替随意删除；
7) 独立 Research Unit ID（不复用 M2 / M2′）；新 Human Gate 链。
```

依据摘要（详见各节）：

* Historical Evidence 是设计选择而非逻辑必需（Current-Data-Only
  Reassessment 2026-09-05）；
* 但 19×303 在无外部存储下本地不可落地（S: 24.9 GB free vs ~350 GB+），
  Historical 路线在本机现实约束下不可执行；
* Current-Only 的代价是：无历史主张、~90–180 天 Validation 等待、
  需完整契约重设计；这些已被显式纳入本 Proposal。

---

## 1. Current State（2026-09-05 实测）

```text
M2                      = CLOSED / BLOCKED / FAIL-CLOSED（2026-08-30 approved closure）
M2′ / Track H           = Historical BBO proposal, NOT APPROVED
Track F                 = existing Forward Validation design, NOT independently
                           executable（依赖 Track H primary；capture 未授权）
P5                      = IN_PROGRESS（state file day0 2026-08-28T14:43:25Z；
                           completion target 2026-09-04 已过；无新 evidence 表明
                           verifier PASS——本设计不声称 P5 完成，也不触碰）
Execution               = UNCHANGED
Governance              = UNCHANGED
Frozen Zone             = UNCHANGED
HEAD                    = 6c674fb（master，origin/master 同步）
```

数据 / 存储（实测）：

* C: 14.3 GB / D: 23.3 GB / S: 24.9 GB free；
* `S:/sigforge/l1_forward`：sealed `2026-08-22`（audit FAIL：~3h gap）、
  `2026-08-24`；08-23 / 08-25 partial/FAIL；heartbeat `running=false`
  （08-25T06:22Z 最后写入）→ **当前无活跃采集**；
* 既有 2026-08 forward 数据 = engineering evidence only，非 clean
  Evidence（Track F 设计明示）；
* collector 实现与测试：`layer1_data/sources/bookticker/*`，
  bookticker/orderbook 相关 165 tests PASS。

---

## 2. Problem Statement

原 BBO Research（M2′/Track H）以 19 symbols × 303 天 Historical archive
作为 Discovery 输入。现实约束（不下载历史、不买 SSD/OSS、本地 25 GB 级
剩余）使该路线不可落地。问题转化为：

> 在没有 Historical Evidence 的前提下，能否用自当前开始采集的 Current
> Data 重新定义 Research Unit，使其统计严谨（时间隔离、n≥50、CI-low≥
> 22bps、PRIMARY_ONLY、fail-closed）、evidence-first、可在本地长期运行？

本 Proposal 的答案是：**能，且这是本地约束下唯一可执行的完整闭环**；
代价是 claim boundary 收缩（无历史主张）与日历时间（90–180 天 Validation
等待），两者均须由 Human Gate 接受。

---

## 3. Design Principles

1. **时间隔离是唯一防 leakage 机制**：Discovery 数据与 Validation 数据
   不重叠；LOCK 是两者之间不可逆的墙；
2. **n 是独立 trade legs，不是 rows/bars/events**：不降门槛，只重述
   语义；
3. **单次判定**：每 Research Unit 一次 Validation；FAIL 重试 = 新 Unit
   （消耗预算）；
4. **fail-closed**：任何 gap / 完整性 / 时钟 / 存储问题按预定义状态机
   处理，不允许"修一修再算"；
5. **claim boundary 显式**：Certification 只主张 current window；
6. **governance 分层**：Codex 可自动执行的（采集、seal、manifest、
   coverage、日常监控）与必须 Human Gate 的（Unit 批准、LOCK、Validation
   开始、PASS、handoff）分离；
7. **删除是 governance 行为**，collector 只做阈值告警/停止。

---

## 4. Research Unit Definition

```text
RESEARCH UNIT: BBO-CURRENT-ONLY-<n>
RESEARCH FAMILY: BBO / bookTicker 报价侧微观结构（与 M2 同族，但独立 Unit）
DATA SOURCE: Binance Official WS bookTicker（USD-M futures）
DATA TYPE: book_ticker（raw event 流）

Current Data → Discovery → Hypothesis Formation → LOCK →
Locked Validation → Robustness → Replication → Certification
```

各阶段（统一 schema：purpose / input / output / allowed / forbidden /
evidence artifact / Gate / failure）：

| 阶段 | Purpose | Input | Output | Allowed | Forbidden | Evidence | Failure |
|---|---|---|---|---|---|---|---|
| Current Data | 长期采集 clean evidence | Binance WS | sealed days | 采集/审计 | 任何分析 | manifests | NON-CLEAN day |
| Discovery | 假设形成 | Discovery Window 数据（≤LOCK 点） | 候选 cells | 探索 | 看 Validation 数据 | discovery artifact | budget 用尽 |
| LOCK | 冻结 spec | Discovery 输出 | lock artifact | 冻结 | 改字段 | lock.json+hash | lock 冲突 |
| Locked Validation | 单次判定 | Validation Window 数据（>LOCK 点） | verdict | 只执行冻结 spec | 改任何 spec | validation artifact | gap/完整性 |
| Robustness | 压力/分解 | frozen primary + validation data | checks | 预定义 checks | 新参数 | robustness artifact | 任一 check FAIL |
| Replication | 独立复现 | frozen inputs | delta | 独立实现 | 共享代码覆写 | replication artifact | delta ≠ 0 |
| Certification | 综合裁决 | 全部上级 evidence | decision | governance 规则 | 手工改判 | certification artifact | 规则 FAIL |

---

## 5. Discovery Contract

### 5.1 Discovery 起点

两种候选：

* **D1：复用采集器已有 current data（2026-08-22..08-25，sealed/partial
  并存）作为 Discovery**：**否决**。该段含 audit-FAIL 日（08-22 3h gap）、
  partial 日（08-23/25）、collector 版本与监控不完整；且其采集时并非以
  Research 用途运行 → 不能作为干净 Discovery 证据；
* **D2：Discovery 从 Contract approval 后首个完整 clean UTC day 开始
  计时（推荐）**：所有 Discovery 数据满足同一 clean-day 纪律与审计标准。

结论：**D2**。Discovery Window = approval 后的连续 clean days（早于
approval 的任何 current data 只作工程参考，不进入假设形成）。

### 5.2 Discovery 最短时间

| 窗口 | 能支持什么 | 不足 |
|---|---|---|
| 30d | 报价活动基线、机制探索（spread 分布/报价不平衡语义）、collector 数据质量 | 单 regime；无假设稳定性 |
| 60d | 跨 2 个 regime 片段；可形成候选 cell 空间 | 仍窄 |
| 90d | 覆盖多 regime；Discovery 假设有可复核基础 | 仅 Discovery，Validation 另计 |
| 120d+ | 更强的 Discovery 基础（若耐心允许） | 日历成本 |

建议：**Discovery ≥ 90 clean days**（Human Gate 可改为 60/120，但不得低
于 60；低于 60 的 Discovery 无法支撑假设稳定性）。Discovery 长度不是
统计 Gate 输入——它是"探索期长度"。

### 5.3 Discovery 可探索 / 必须 preregister / 必须记录

* 可探索（仅 Discovery 内）：symbol 子集（流动性规则内）、feature 变体、
  horizon 候选、threshold、ranking 规则、cell 空间、signal 构造参数；
* 必须 preregister（探索开始前）：Research Family、数据源、clean-day
  定义、Discovery 窗口边界、预算（§6）、成本模型版本、评价指标族；
* 必须记录：全部尝试（含失败）→ multiplicity ledger；每个变体的
  fingerprint；探索结束的 primary 候选清单。

---

## 6. Research Budget

```text
Per Research Unit（预冻结，Human Gate 批准）：
  max hypotheses explored（Discovery）:  H_max（建议 20）
  max cells pre-registered               : C_max（建议 9，如 h6/h12/h24 × 方向/regime）
  max parameter variants                 : P_max（建议 50/Unit）
  max universe variants                  : U_max（建议 3，均需外生规则）
  max Validation attempts                : 1（single-look）
  max Discovery re-runs per Unit         : 0（Discovery 只跑一次）
  failures consume budget                : YES（每个 FAIL 记为 consumed attempt）
```

* FAIL 后重启 = **新 Research Unit**（新 ID、新 prereg、新 budget、新
  Human Gate）；累计 research attempts 记账（全局 ledger，防"换 ID 洗
  失败"——H-XSEC `multiplicity_review` 先例的 no_repeated_oos /
  no_hidden_failures 语义）；
* Discovery A→FAIL→Discovery B→FAIL→Discovery C 无限循环：**禁止**；
  全局失败预算（建议 3 个 consecutive Units FAIL → Research STOP，回
  Human Gate 决定是否结束 BBO 研究）。

---

## 7. Multiplicity Control

* 每次探索/测试计入 `tests_conducted`；primary 之外的全部 cell 为
  reporting-only（沿用 Master Guide Discovery PRIMARY_ONLY + h6/h24
  reporting-only 语义）；
* LOCK 前最后一次选择 primary = multiplicity 事件：按
  `MultiplicityStatus` 语义加校正要求（保守 Bonferroni：threshold /
  attempts 数；或 pre-registered single primary rule 免除）；
* Validation 只允许一次，天然消除 repeated OOS；
* Ledger 落盘（JSON，含时间戳、fingerprint、attempt id），随 Unit 证据
  永久保留。

---

## 8. LOCK Contract

LOCK artifact schema（`lock.json`，hash 化 + 不可变）：

```json
{
  "lock_id": "sha256(内容)[:24]",
  "research_unit_id": "BBO-CURRENT-ONLY-<n>",
  "universe": ["BTCUSDT", "ETHUSDT", "..."],
  "feature_set": "...", "feature_version": "vN",
  "horizon": 12, "threshold": 0.0,
  "ranking_rule": "top-1/bottom-1 | per-symbol",
  "cell": "primary cell id",
  "signal_construction": "ref: feature spec vN",
  "cost_model": "ref: cost model vN（round-trip bps 公式）",
  "execution_assumptions": "...",
  "evaluation_metric": "net bps, CI method",
  "primary": "frozen primary artifact ref",
  "stopping_rule": "90/45/135（或等效）",
  "validation_window_start": "UTC day",
  "research_budget": "H_max/C_max/P_max/U_max/1-look",
  "multiplicity_state": "tests_conducted=..., primary_rule=...",
  "lock_timestamp_utc": "...",
  "human_approval": "GATE: LOCK APPROVAL"
}
```

**Validation 开始后绝对禁止修改**：universe、feature_set/version、
horizon、threshold、ranking_rule、cell、signal_construction、cost_model、
execution_assumptions、evaluation_metric、primary、stopping_rule、
validation_window_start。

LOCK 流程：Discovery 输出 → lock artifact 草稿 → **Human Gate 批准** →
hash 固化入库 → 之后任何字段变化 = 新 lock = 新 Unit。

---

## 9. Discovery / Validation 时间隔离

```text
DISCOVERY [====================]   (clean days D_0 .. LOCK-1)
                                | LOCK（UTC 日界）
VALIDATION                      [=========================]
                                (clean days LOCK+1 .. LOCK+V)
```

隔离规则：

* 边界以 **UTC day** 为单位；LOCK 在 UTC 00:00 日界生效；
* Validation 窗口数据在 LOCK 前对 Discovery **完全不可见**（collector
  仍采集，但 Discovery 分析进程只读 ≤ LOCK 前数据）；由 lock 时间戳 +
  数据分区路径强制；
* purge / embargo：Validation 首个样本需 ≥ horizon + lookback 个 bar
  之后（沿用 `_window_bounds` 语义）；feature lookback 不得越过 LOCK
  读取 Validation 数据；
* delayed/late-arriving：以 event_time（交易所时间）归属 UTC 日；采集
  端 local_timestamp 只作审计；跨日迟到事件按交易所时间入当日文件
  （若与 sealed 冲突 → NON-CLEAN，不事后改写）；
* reconnect/replay：原始字节保留；重连导致的事件空洞按 coverage 规则
  归因；任何回放/修正不得改变已 sealed 文件（WORM）；
* data correction：禁止事后修改 sealed 证据；错误只能记录 + 新文件。

---

## 10. n Definition

```text
n = number of independent validation trade legs
（非 raw rows / bars / events / days）
```

计算（可复核）：

* 4h bars/day = 6；Validation clean days V；
* 若 primary = h12 panel top-1/bottom-1（19-symbol 级面板）：每 event 2
  legs；event 间隔 12 bars；可用 OOS/validation legs ≈ 2 × (V×6)/12 ×
  效率系数；
  * V=30 → ~30 legs；V=60 → ~60 legs；V=90 → ~90 legs（含 60/40 切分的
    M2-D 结构为 30/68/…——本设计 Validation 是单段，无 IS/OOS 再切分，
    全段均为 validation legs，但要求非重叠采样）；
* 若 primary = per-symbol（如 BTC/ETH 各自时序）：每 symbol 独立计数，
  每 symbol n ≥ 50（更严）或 pooled n ≥ 50（按契约定义）；
* **保证 n≥50 的最小 Validation 长度**：h12 top-1/bottom-1 面板 ≈ 60–90
  clean days；per-symbol h6 ≈ 30–45 days×symbol 数。

Contract 必须写明 cell 结构 → legs/event → 所需 Validation days 的推导
（LOCK 时以实际 bars 复核，不以理想化假设为准）。

---

## 11. Research Gate

```text
Validation PASS 当且仅当：
  n >= 50（validation legs）
  AND net > 0
  AND CI-low >= 22.0 bps
  AND PRIMARY_ONLY（单 frozen primary）
  AND Evidence Dataset valid（clean-day 纪律、fingerprint、无 integrity fail）
```

22 bps 语义：

* **statistical acceptance floor**（与 `PRODUCTION_MIN_EDGE_BPS=22.0`
  一致）；
* 不是 economic threshold 本身、不是 production minimum live edge、
  **不是 production profit guarantee**；
* 保留理由：与既有 Gate / production contract 对齐，避免"历史严格、
  current 宽松"；若 Human 认为应改变 → 仅作 Proposal，且需统计论证。

---

## 12. Universe Design

| 候选 | 结构 | 命题 | 可行性 |
|---|---|---|---|
| A: 19-symbol panel ranking | 横截面 rank | 相对强弱 | 需要足够 rank 深度；Discovery 可行性高，但采集/存储压力大 |
| B: 较小 panel（6–10） | 横截面 rank | 相对强弱 | rank 有意义（≥4–6 symbols）；本地可行 |
| C: BTC+ETH per-symbol time-series | 各自时序 | 报价侧状态可预测 | 2-symbol rank 无意义 → 命题必须改为 per-symbol |
| D: BTC/ETH 等少量核心 per-symbol | 各自时序 | 同上 | 最省存储；命题最窄 |

**结论**：

* **2-symbol panel 做横截面 ranking 没有统计意义**（rank 深度 2）；
  若选 BTC+ETH，必须显式改为 per-symbol temporal hypothesis，不得沿用
  panel ranking 语义；
* Universe 必须在 Discovery 前 preregister/lock（外生规则：流动性阈值、
  上市时长、报价活动下限）；禁止"探索后选表现最好的 symbol"；
* 本 Proposal 建议主推 **B（6–10 symbol panel）或 C/D（per-symbol）之一
  由 Human Gate 按研究命题选择**——Proposed Contract 提供两个 universe
  模板，不二选一预判。

---

## 13. Primary Selection

比较：

* **Option A（Discovery 内选 primary 再 LOCK）**：灵活但 multiplicity
  最大（selection 依赖结果）；需预算内校正；
* **Option B（primary 在 Discovery 前 preregister）**：最严；但 Discovery
  无法利用任何探索信息 → 假设质量受限；
* **Option C（有限 pre-registered cells + 单一 primary selection rule）**
  （推荐）：预注册 ≤C_max cells；selection rule 预冻结（如
  "IS Discovery 段 net>0 且 CI-low 最高且 n 达标的 cell 中 rank-1"）；
  primary 由确定性规则选出 → multiplicity 可记账（tests_conducted =
  C_max + 探索数）。

推荐 **Option C**：把"选 primary"从自由裁量变成确定性规则，是
Current-Only 防 post-hoc 的核心。

---

## 14. Storage / Retention（Local-Only）

### 分层 retention

| 层 | 内容 | Retention |
|---|---|---|
| Raw Evidence | raw JSONL.gz（WORM sealed day） | **滚动窗口保留**（见下），删除=governance |
| Normalized | CSV.gz | 同 raw 日滚动 |
| Canonical | canonical BBO（~0.13–0.2× raw） | 长期（Unit 生命周期内） |
| Audit Evidence | manifests/coverage/heartbeat/时钟 | **永久**（KB–MB 级） |
| Contract Evidence | lock/discovery/validation/budget/multiplicity | **永久** |

### 状态机（fail-closed，不"满了就删"）

```text
SAFE（usage < 70%）
  ↓
WARNING（70% ≤ usage < 85%）→ 告警 + 暂停新 Unit/窗口扩展
  ↓
THROTTLE/STOP（85% ≤ usage < 95%）→ 采集节流/停止新日文件
  ↓
INVALID / PAUSED（usage ≥ 95% 或违反阈值）→ Research Unit PAUSED；
  数据完整性保持；继续=需 Human Gate + 显式 retention 决策
```

* 数据删除 = **governance 行为**（Human Gate 批准 + 记录 + manifest
  更新）；collector 永不自行删除；
* 预算建议：Current root 按 symbol 数 × 目标窗口预留（19 sym ≈
  27–77 GB/90d 超 S: 24.9 GB → 主推 ≤10 sym 或 60d 窗口，或两者）；
  canonical + audit 另计（≤5 GB 级）。

---

## 15. Evidence Model

```text
Raw Evidence    : daily raw JSONL.gz（sealed，滚动 retention）
Canonical       : canonical BBO parquet（事件级/5s）
Audit Evidence  : manifests（sha256）、coverage、heartbeat、clock 对时、
                  collector/schema version、service health
Contract        : lock artifact、discovery artifact、validation artifact、
                  budget ledger、multiplicity state
```

* 永久保留：Audit + Contract + Canonical（Unit 周期）；manifest 含
  raw→canonical 重建所需全部元数据；
* 有限 retention：Raw（滚动窗口，governance 删除）；
* Evidence Package（Validation 闭合时交付）：§15 四层 + forward
  fingerprint + verdict 执行记录。

---

## 16. Failure Semantics（每个状态明确，不模糊）

| 事件 | 状态 | 后续 |
|---|---|---|
| Discovery 假设空间用尽（budget） | STOP | 新 Unit 需 Human Gate |
| LOCK 冲突（字段事后被改） | INVALID | 重 LOCK = 新 Unit |
| Validation gap / non-clean day | 计入 non-clean；窗口顺延（预算内） | 超 45 non-clean → FAIL/INCONCLUSIVE |
| n < 50（窗口闭合后） | INCONCLUSIVE | 不延长；延长 = 新 Gate |
| net ≤ 0 | FAIL | 新 Unit 需 Gate |
| CI-low < 22bps | FAIL | 同上 |
| WORM violation / checksum fail / tamper | INVALID（Unit 终止） | 审计；不回放 |
| service outage / clock drift | NON-CLEAN 日 / PAUSED | 恢复后按 clean-day 纪律 |
| storage exhaustion | PAUSED（§14） | Human Gate + retention 决策 |
| validation leakage（发现） | INVALID | 审计；evidence 作废 |
| repeated testing / 超 1-look | INVALID | 审计；multiplicity 记账 |
| research budget exhaustion（全局） | STOP | Human Gate（是否结束 BBO 研究） |

---

## 17. Stop Policy

```text
calendar stop:  LOCK 后 Validation 日历上限（如 135d）到 → 停止
clean-day stop: 达到 90 clean days → 闭合判定
budget stop:    non-clean > 45 / attempts 用尽 → 停止
n stop:         闭合后 n<50 → INCONCLUSIVE（不自动延长）
integrity stop: 任一 INVALID 条件 → 停止
```

**没有 PASS 不能自动延长**；任何延长 = 新 Human Gate / new contract。

---

## 18. Human Gate Matrix

| # | Gate | 决策者 |
|---|---|---|
| 1 | Approve Current-Only Research Unit（本 Proposal 批准） | HUMAN |
| 2 | Approve Research Budget（H/C/P/U_max、全局失败预算） | HUMAN |
| 3 | Approve Universe（模板 B 或 C/D） | HUMAN |
| 4 | Approve Discovery start | HUMAN |
| 5 | Approve LOCK（lock artifact） | HUMAN |
| 6 | Approve Validation start | HUMAN |
| 7 | Validation PASS 确认 | HUMAN（Codex 可预检） |
| 8–10 | Robustness / Replication / Certification | HUMAN Gate 链（codex 执行预定义规则） |
| 11–12 | Production handoff / Live auth | HUMAN（既有授权链） |

Codex 自动（无 Gate）：采集运行、daily seal、manifest、coverage、
heartbeat、monitor、clean-day 记账、预算记账、完整性校验、证据打包。

---

## 19. Track F Repositioning

比较：

* Option A（拆 Track F 成 Discovery+Validation）：把两个职责塞进旧契约
  → 命名/语义混乱；
* Option B（Track F = 整个 Current-Only Unit 的 Validation stage）：
  需要改写 Track F 契约 → 与"独立设计"冲突；
* **Option C（推荐）：新 Research Unit 契约承载 Discovery→LOCK→
  Validation→…全链；Track F 保留其 collector/service/manifest/WORM/
  coverage 基础设施身份**（采集层），不再自称独立 Forward Validation
  Contract（除非 Human 另行处置）。

---

## 20. Robustness

输入 = frozen primary + Validation 窗口 evidence。预定义 checks（沿用
H-XSEC robustness 语义）：long/short 分解、时间子段、集中度、成本压力、
degraded、uncertainty、regime、经济解释。任一 FAIL → 该 Unit 不进入
Replication。输入全部来自 frozen artifacts（无新参数）。

---

## 21. Replication

独立实现（独立代码路径/作者），输入 = lock + raw/canonical evidence；
输出逐字段 delta=0（既有 replication machinery 语义，H-XSEC
`replication_result` 先例）。Replication 用同一 validation 数据，不产生
新样本——其作用是验证实现正确性，不是第二次统计检验。

---

## 22. Certification

进入既有 certification 链（`certify_candidate` / governance 语义），
输入 = prereg + discovery + lock + validation + robustness + replication
evidence。Certification 只能主张：

```text
"The frozen primary demonstrated statistically defensible forward
performance over the defined current-data validation window."
```

不得主张 2023–2024 历史成立或 regime invariant。Certification 通过 ≠
live trading 授权（Production handoff + Live auth 仍独立）。

---

## 23. Claim Boundary

```text
可主张：current validation window 内 frozen primary 的统计成立性
不可主张：历史持久性 / regime invariance / future performance / production
         profitability
```

---

## 24. P5 / Execution / Governance Isolation

```text
P5       = UNCHANGED（独立运行；本设计不读取/不修改 P5 evidence）
Execution= UNCHANGED
Frozen   = UNCHANGED
Governance= UNCHANGED

Research PASS ≠ production authorization
Certification ≠ live trading authorization
```

---

## 25. Migration / Transition（仅设计）

* M2：保持 CLOSED，不动；
* M2′ / Track H：不 reopen；标记为
  `SUPERSEDED AS UNAPPROVED HISTORICAL OPTION`（或保留为历史 proposal）；
* 新 Unit：新 ID（如 `BBO-CURRENT-ONLY-R1`），不复用 M2/M2′；
* Track F：基础设施保留（§19 Option C），契约身份重新定位；
* 过渡顺序：本 Proposal Human Gate 批准 → 新 Unit prereg（budget/
  universe/Discovery 规则）→ 采集（service acceptance）→ Discovery 计时。

---

## 26. A/B/C Comparison

| Dimension | A: Historical 19×303 | B: Reduced Historical | C: Current-Data-Only |
|---|---|---|---|
| Storage | ~350+ GB，本地不可行 | ~60–190 GB，仍超本地（≤10 sym 90d ≈56 GB 边缘） | 0 起步；90d @≤10 sym ≈ 30–56 GB 可本地（含 retention 纪律） |
| Historical claim | 有 | 部分 | 无 |
| Current claim | Track F 后才有 | 同 A | Discovery→Validation 直接有 |
| Statistical integrity | 高（历史 OOS legs 114–120+） | 中 | 高（若时间隔离+1-look 执行） |
| Selection bias | 低 | 中 | 中（由 budget/lock 控制） |
| Multiplicity | 低 | 中 | 中高（需 ledger+单次判定） |
| Research duration | 下载+处理（周级）→ Discovery | 同 A 缩小 | 90d Discovery + 90d Validation ≈ 6–12 个月 |
| Operational complexity | 高（数百 GB） | 中 | 中（service + retention 纪律） |
| Local-only feasibility | NO | 条件性 | YES（≤10 sym/60–90d） |
| Contract complexity | 现有 M2′ | 修订 | 高（全新建模，本 Proposal） |
| Human Gates | M2′ 链 | M2′ 修订链 | 新 Unit 全链（§18） |
| Certification | 可（historical claim） | 可（部分 claim） | 可（current claim only） |
| Claim boundary | 历史 + current | 部分历史 + current | current only |

---

## 27. Risks

1. 日历时间风险：6–12 个月才到 Validation；期间市场/人员/约束变化；
2. 存储滚动的 governance 删除风险（raw 丢失 → canonical 仍是审计面，
   但 raw replay 受限）——接受条件：canonical + manifest 永久保留；
3. 单 regime Discovery 风险：即使 90d，也可能只覆盖一种市场状态；
4. multiplicity 记账失误风险（探索记录不全 → 隐性多重性）；
5. service 可靠性（NSSM 未验收）→ 直接影响 clean-day 达标率；
6. 若 Human 未来想恢复 Historical，本设计不阻碍（只是当时未采集）。

---

## 28. Open Decisions（Human Gate 必须回答）

1. Universe 模板：B（6–10 panel）还是 C/D（per-symbol 少量核心）？
2. Discovery 长度：90d（建议）/ 60d / 120d？
3. Research Budget 数值（H_max/C_max/P_max/U_max、全局失败预算）？
4. Validation 最小 clean days：60 / 90（建议 90）？
5. n≥50 按 pooled legs 还是 per-symbol（若 per-symbol）？
6. Raw retention 滚动窗口长度与删除 governance 流程？
7. Track F 基础设施的契约身份（§19 Option C）确认？
8. 是否接受 claim boundary（无历史主张）？

---

## 29. Proposed Contract

```text
STATUS = PROPOSED / NOT APPROVED

Research Unit ID        : BBO-CURRENT-ONLY-R1（示例；实际 ID 创建时定）
Research Family         : BBO / bookTicker 报价侧微观结构
Data Source             : Binance Official WS bookTicker（USD-M futures）
Data Type               : book_ticker
Universe                : [Human Gate: 模板 B 6–10 symbols 或 C/D per-symbol]
Discovery Window        : [Human Gate: 建议 ≥90 clean UTC days]
Discovery Rules         : 仅使用 ≤LOCK 数据；探索记录全量入 ledger；
                          Universe preregister；禁止 rolling/repeated
Research Budget         : H_max/C_max/P_max/U_max 预冻结；全局失败预算
Multiplicity Rules      : tests_conducted 记账；reporting-only 非 primary；
                          Bonferroni 或 single-primary 规则
LOCK Rules              : lock.json schema（§8）；Human Gate 批准；hash 固化；
                          字段不可变
Validation Window       : LOCK 后 [Human Gate: 建议 90] clean UTC days
Primary Definition      : 冻结 primary artifact（确定性 selection rule）
n Definition            : independent validation trade legs
Minimum n               : 50（不降）
Economic Gate           : net > 0
CI Gate                 : CI-low >= 22.0 bps（statistical acceptance floor）
Clean Day Definition    : sealed + coverage PASS + 无 system/WORM/tamper +
                          时钟对时 OK + 无未解释静默（三态 §Track F 语义）
Data Integrity Rules    : WORM、manifest sha256、checksum、fingerprint、
                          fail-closed on any violation
Retention Rules         : §14 分层 + governance 化删除（禁止 collector 自删）
Stop Rules              : calendar/clean-day/budget/n/integrity（§17）
Failure Rules           : §16 状态机
Robustness Rules        : 预定义 checks（frozen inputs）
Replication Rules       : 独立实现 delta=0
Certification Rules     : 既有 governance 链；current-window claim only
Claim Boundary          : §23（无历史/无 regime-invariance 主张）
Human Gates             : §18 矩阵
Production Handoff Boundary : Certification ≠ live auth；handoff 独立
```

---

## 30. Recommendation

```text
PROPOSED DESIGN = CURRENT-DATA-ONLY（VIABLE WITH CONDITIONS）
```

本设计不以 Human 偏好为证据；依据是：

1. 19×303 Historical 在"无外部存储"下本地不可执行（实测 25 GB vs 350+
   GB）→ Option A 事实上不可落地；
2. Reduced Historical 在本地约束下仅条件可行（≤10 sym 90d ≈ 56 GB，
   仍吃紧且 OOS n 不足）；
3. Current-Data-Only 是本地可启动的完整闭环，但必须接受：无历史主张、
   6–12 个月日历时间、严格时间隔离/budget/lock 纪律——本 Proposal 已
   把它们写成可审查契约。

若 Human Gate 不认可上述条件（尤其"无历史主张"或"等 6–12 个月"），
则应改选 B（Reduced Historical）并另行批准存储方案；本设计不代 Human
决策。

---

## Git / Safety

```text
HEAD = 6c674fb
BRANCH = master
STAGED = none
MODIFIED（本轮）= none
UNTRACKED（本轮新增）= docs/audits/2026-09-05-current-data-only-contract-design/
  （report.md + evidence.json —— Proposal/Audit artifacts，非 binding Contract）

PRODUCTION MODIFICATION = NONE
CONTRACT MODIFICATION = NONE
M2 MODIFICATION = NONE
M2′ MODIFICATION = NONE
FROZEN ZONE MODIFICATION = NONE
P5 MODIFICATION = NONE
EXECUTION MODIFICATION = NONE
GOVERNANCE MODIFICATION = NONE

COMMIT = NONE
PUSH = NONE
PR = NONE
```

> **STOP. WAIT FOR HUMAN GATE.** 不修改 Contract、不创建 Research Unit、
> 不启动 Discovery、不开始新的 Research Evidence 采集、不启动 Validation、
> 不修改 Track F / P5 / Execution，不 commit / push / PR。
