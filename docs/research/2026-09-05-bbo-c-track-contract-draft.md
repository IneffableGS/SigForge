# BBO C-Track Contract Draft — Historical Evidence + Current/Forward Validation

* 日期：2026-09-05（UTC）
* 状态：**DRAFT — NOT BINDING**。本文件不是 preregistration，不是 lock，
  不构成任何采集/执行授权。文中所有 `[HUMAN GATE: …]` 字段必须由
  **GATE H**（`BBO HISTORICAL CONTRACT / ACQUISITION / PREREG APPROVAL`）
  与 **GATE F**（`BBO FORWARD CONTRACT / SERVICE / CAPTURE APPROVAL`）
  两道 Human Gate 逐项确认后，才成为 binding contract。
* Governance 边界（统一语义，全文一致）：

  ```text
  Existing M2 = CLOSED / BLOCKED / FAIL-CLOSED（2026-08-30 approved closure）
             = never reopened
  Track H     = NEW BBO Historical Contract / M2'
             = 沿用（inherited from）closed M2 的 evidence semantics
             = 需要 NEW Human Gate
  Track F     = Independent Forward Validation Contract（不属于 existing M2）
  ```

  **"沿用 M2 evidence semantics" ≠ "重新启用 M2 governance"。**
  本文件不得被理解为 restart / reopen / continue / resume M2。
* Human Gate 决策记录（2026-09-05，本文件依据）：
  * C = Historical Research Evidence + Current / Forward Validation；
  * Track H = Binance Official bookTicker archive，
    `2023-06-01..2024-03-29`，19 symbols（不缩减/替换/增加）；
  * Track F = Binance Official WS `bookTicker`，与 Track H 完全一致的
    19 symbols；**独立 Validation Track，不属于当前 M2**；
  * Forward Evidence Target = **90 clean UTC Evidence Days** +
    **7 UTC-day engineering preflight**；
  * 本轮不开始采集/下载/Discovery/Prereg Lock。

---

## 0. 术语与层级（正式区分，不得混淆）

```text
Historical Research Evidence（Track H，2023–2024 archive）
        ≠
Current Forward Validation（Track F，2026+ 自采）
        ≠
Production Live Market Data（真实交易的实时 feed）
```

Track F PASS 只证明"历史发现的 edge 在当前窗口仍存在"；最终
Real Trading Eligibility 仍由既有 Certification + Live Authorization
决定，Track F 不替代 production feed validation。

---

## 1. TRACK H — Historical Research Evidence

### 1.1 Source / Window / Universe

```text
source   = Binance Official bookTicker historical archive
           (data.binance.vision/futures/um/daily/bookTicker/{SYM}/…)
window   = 2023-06-01T00:00:00Z .. 2024-03-29T23:59:59.999Z（UTC）
           = R2_WINDOW（src/sigforge/layer7_evolution/research/r2_window.py，
           human-approved 2026-08-22，303 UTC days）
universe = 19 symbols，冻结：
           ADA APT ARB ATOM AVAX BCH BNB BTC DOGE DOT ETH LINK LTC NEAR OP
           SOL SUI UNI XRP（USDT perp；wave2a.PANEL_SYMBOLS）
```

不缩减、不替换、不增加。任何 universe 变更必须走新的人工决策。

### 1.2 Evidence Semantics（继承自 closed M2 的 evidence semantics，不改变）

> 说明：以下语义与 2026-08-30 正式关闭的 M2（FAIL-CLOSED，永不 reopen）
> **一致（inherited / consistent with）**。Track H 是新的 Historical
> Contract（M2'），沿用该 evidence semantics，但**不重新启用 M2
> governance**；其启动必须经新的 GATE H 批准。

* 原始数据：official daily zip + official `CHECKSUM`；
* 逐文件下载后 sha256（acquisition manifest，R2 probe 先例：
  `docs/audits/2026-08-22-r2-official-evidence/acquisition_manifest.json`）；
* per-file/per-day manifest → snapshot manifest → dataset fingerprint
  （`governance.dataset_fingerprint` / `snapshot.create_snapshot` 语义）；
* canonical BBO schema：事件级 `(event_time_ms, symbol, best_bid,
  best_bid_qty, best_ask, best_ask_qty, source, update_id)`，价格/数量
  decimal 化；研究 bar 派生由冻结 evaluator 定义；
* deterministic reproduction：raw + checksum + 固定 ingest 代码版本 →
  离线重建 canonical → fingerprint 一致（F1==F2）；
* Research Gate：n≥50、net>0、CI-low≥22bps、PRIMARY_ONLY、existing
  evaluator semantics——全部保持，不降级；
* 用途：验证 BBO hypothesis（spread/报价不平衡定义族）的历史统计成立性。

### 1.3 Storage Requirement（不因本机磁盘缩减 universe）

Human Gate 已明确：**不授权为了本机磁盘把 19 symbols 改为 3 symbols。**
两个实现选项（证据强度对比见 §3），**推荐 A+B**（§3 已冻结推荐）：

* **Option A — 外部/网络 Evidence Storage（完整 raw archive）**：
  将 19 × 303 daily zip（预计数百 GB）存入外部/网络存储；
* **Option B — Streaming acquisition + canonical retention**：
  `official zip → checksum 核验 → deterministic ingest → canonical BBO`，
  本机不长期保存全部 raw；保留 source URL + official CHECKSUM +
  downloaded sha256 + manifest + code fingerprint + canonical
  fingerprint + reproducibility procedure。

**推荐 = A+B**：raw 完整归档存外部/网络 Evidence Storage（evidence
root），本机保留 canonical dataset + manifests + fingerprints + research
working artifacts（分析面）。若当前环境尚不能提供 A+B，不得自行改为
symbol subset——保持 19 symbols = frozen，直到 Human Gate 明确批准其他
方案。

### 1.4 Reproducibility

无论 A/B（推荐 A+B）：必须能从"来源 + 校验记录 + 固定代码版本"重建同一
canonical Evidence Dataset 并得到相同 fingerprint。A 的 raw 本地/近端
可用，重建不依赖网络；B 的重建依赖重新下载（远程 archive 可用性）。
A+B 使 reproducibility 不依赖 Binance archive 持续可重新下载。

---

## 2. TRACK F — Current / Forward Validation

### 2.1 Source / Universe

```text
source   = Binance Official WebSocket bookTicker（USD-M futures）
           wss://fstream.binance.com/public/stream?streams=<sym>@bookTicker
           （2026-04-23 迁移后唯一有效 routed URL）
universe = Track H 完全一致的 19 symbols
```

### 2.2 Evidence Target

```text
7-day engineering preflight    = 系统/工程验收，NOT research evidence
90 clean UTC Evidence Days     = primary Forward Evidence Target
```

**Clean Day 定义**（当日必须全部满足才算 clean）：

* UTC 日完整（00:00:00–23:59:59.999）且已 sealed manifest；
* coverage audit PASS（per-symbol/per-hour 无 unexplained gap）；
* 无 system failure / WORM violation / tamper；
* heartbeat 序列完整且 monitor 无未解决 ALERT；
* 时钟对时记录正常（漂移 ≤ 冻结阈值；Human Gate 推荐 ≤ 1s）；
* 当日不存在按 §2.2a 三态规则判定为 NON-CLEAN 的静默区间。

**非 clean 日 = INVALID / NON-CLEAN DAY**，单独标记并从 Evidence Days
中剔除；**不自动宣布整个 Forward FAIL**。

### 2.2a Clean Day / Coverage / Silence 三态语义（冻结）

bookTicker 是 event-driven 流：**长时间没有 bookTicker event 不天然等于
交易所故障**。冻结三态分类（判定规则预先定义，事后不得主观重解释）：

```text
SYSTEM_FAILURE:
    heartbeat stale / process dead / reconnect exhausted
    → 当日 NON-CLEAN（system 归因）

NORMAL:
    heartbeat healthy 且静默 <= 冻结阈值
    （阈值 = per-symbol 静默上限，Human Gate 锁定；
     时钟漂移阈值推荐 <= 1s）

NO_MARKET_DATA_WINDOW:
    heartbeat healthy 且静默 > 冻结阈值
    → 当日 NON-CLEAN（market 归因；本 Contract 明确：
      NO_MARKET_DATA_WINDOW 使该日成为 NON-CLEAN，计入 failure budget）
```

规则：

* **任何无法按预定义规则解释的静默区间，不得事后通过主观解释把该日
  重新标记为 clean**；
* 历史 baseline distribution 仅作**诊断参考**，不是"2026 必须匹配"的硬
  市场行为标准——不得因 2026 市场结构变化把正常市场变化误判为系统故障，
  也不得借"市场变了"把真实系统故障解释为 clean；
* UNEXPLAINED 静默日 = NON-CLEAN（unknown 归因），计入 failure budget。

### 2.3 Maximum Calendar Horizon + Failure Budget（防无限采集）

依据（2026-08 实测运维故障）：

* 2026-08-22：~3h venue 静默（TCP 不断、事件断流）→ sealed 日 audit FAIL；
* 2026-08-23：进程被外部终止于 16:00Z → partial day；
* 2026-08-25：reconnect 6 次后停止 → partial day；
* → 8 月实测 4 天中 2 天 clean（08-24 + 08-22 扣除）级，说明 **service
  托管前 failure 率很高**；正式 service 验收后目标 failure 率应大幅下降。

冻结组合（Human Gate 确认后可改数值，但一旦锁定，语义不可事后放宽；
本 revision 起按硬 budget 表述）：

```text
Evidence Target      = 90 clean UTC days
Failure budget       = 最多 45 non-clean UTC days（90+45）
Maximum calendar horizon = 采集启动 UTC 日 + 135 个日历日
```

**硬停止逻辑（预先冻结，无例外）**：

```text
IF clean_days >= 90:
    close window and evaluate
ELIF non_clean_days > 45:
    stop（no automatic extension）
ELIF calendar_days >= 135:
    stop（no automatic extension）
ELSE:
    continue collection
```

* 45 non-clean days 是**硬 budget，不是 advisory threshold**；不得出现
  "达到 45 后再继续看看"；
* 135 日历日是**硬 horizon**；horizon 用尽即停止；
* 任何超出 budget / horizon 的继续采集，必须走新的 Human Gate / new
  contract；
* failure-day treatment：NON-CLEAN 日保留为审计证据；缺口日列表进入
  Evidence Package；窗口按 clean 日累计，不按日历日滚动；
* 任何 NON-CLEAN 的归因（system vs market vs unknown）必须在当日记录；
  unknown gap 计入 failure budget 但永久标记 `UNEXPLAINED`。

### 2.3a 90 clean days 与 n≥50 的关系（不保证）

```text
Forward Evidence Target = 90 clean UTC days（预先冻结的 primary evidence
                           window）
```

90 clean days **不保证**冻结 primary cell 在该窗口内产生 n≥50。若：

```text
dataset valid 且 clean_days = 90 且 n(primary) < 50
→ INCONCLUSIVE（§2.5）
```

不得因 n 不足而：自动延长、修改 horizon、修改 primary、修改 threshold、
换 cell、重新 Discovery。如需延长，必须走新的 Human Gate / new contract。
`n≥50` Research Gate 本身不改。

### 2.4 Statistical Gate（Forward PASS）

```text
Forward PASS 当且仅当：
  n(legs)   >= 50              （冻结 primary cell，与 Research Gate 同标准）
  AND net   >  0
  AND CI-low >= FORWARD_FLOOR_BPS
  AND Evidence Dataset valid   （clean-day 纪律 + fingerprint 一致）
```

**FORWARD_FLOOR_BPS = 22.0（冻结的单一推荐值，不允许 0 或 22 二选一
悬空）**

> 语义：22.0 是 **Forward statistical acceptance floor**，与既有 Research
> Gate / production contract（`PRODUCTION_MIN_EDGE_BPS = 22.0`）保持一致；
> 它不是未来真实交易收益保证，也不等于 production execution 的实时 edge
> threshold。不得降为 0。

依据：

* Master Guide §7 Candidate Track：Research Gate =
  `n≥50、net>0、CI-low≥22bps，primary only`（2026-08-29 APPROVED）；
* 代码单一真源：`src/sigforge/layer7_evolution/alpha/production_contract.py`
  `PRODUCTION_MIN_EDGE_BPS = 22.0`；`validation.run_hypothesis_validation`
  默认 `min_net_ci_low_bps = PRODUCTION_MIN_EDGE_BPS`；
* Track F 若采用更低 floor（0 bps）会形成"历史严格、当前宽松"，与
  "不降低 evidence 标准"冲突。

```text
[HUMAN GATE: 最终确认 FORWARD_FLOOR_BPS = 22.0（唯一值）。本 draft 不保留
其他候选值；若 Human Gate 批准不同值，须显式替换为单一新值并记录理由。]
```

### 2.5 PASS / FAIL / INCONCLUSIVE（预先冻结）

```text
PASS:         §2.4 全部成立
FAIL:         n ≥ 50 且 (net ≤ 0 或 CI-low < floor)
              或 Evidence Dataset invalid（tamper / 无法解释的完整性破坏）
INCONCLUSIVE: n < 50（含 dataset valid 且 clean_days = 90 但 n < 50 的情形；
              或样本不足 / 过多 NON-CLEAN / horizon 用尽）
              或采集系统故障使窗口不可信
```

判定只运行一次（在窗口闭合（clean_days ≥ 90）或硬停止（budget /
horizon 用尽）后）；不重跑、不换门槛、不"再采一段看看"。

### 2.6 Primary Cell Inheritance Rule

```text
primary cell = Historical Discovery 最终冻结的 frozen artifact（自动继承）
```

* Forward 的**验证规则**在本 contract 现在即冻结（§2.1–2.8）；
* Forward 的 **primary cell 内容**只能继承 Track H Discovery 输出；
* Forward 阶段禁止：重新 Discovery、换 cell、改 threshold/horizon/
  selection rule/feature/cost model/universe；
* 若 Track H Discovery FAIL（无 frozen primary），Forward 不启动。

### 2.7 Cost Model

与 Track H prereg 冻结的 cost model 完全一致（round-trip bps 公式、
funding 处理、spread/slippage 语义）。Forward 不重估、不"更新"成本；
若期间费率结构性变化，只记录为观察项，不修改 contract。

### 2.8 Evidence Package（Forward 闭合时交付）

```text
1. raw JSONL.gz（全部 clean + non-clean 日，逐 symbol）
2. normalized CSV.gz
3. sealed day manifests（sha256）
4. collector/ingest 代码版本 + code fingerprint
5. coverage audit（per-day/symbol/hour + gap 清单 + 归因）
6. reconnect / 异常 / 时钟对时日志
7. forward_fingerprint（窗口级）
8. canonical BBO 数据集 + fingerprint
9. monitor 证据（heartbeat 序列 + alert 日志）
10. 判定执行记录（PASS/FAIL/INCONCLUSIVE + 输入统计）
```

### 2.9 No-Retuning Rule

Forward 结果出现后禁止任何基于结果的参数/规则修改。若结论需要后续动作
（延长、换 spec、关闭），一律回 Human Gate 走新 contract。

---

## 3. Track H Storage Option 证据强度对比

| 维度 | Option A（外部/网络 raw 全保留） | Option B（streaming + canonical） |
|---|---|---|
| raw 字节本地/近端可用 | YES（不可变证据随数据走） | NO（raw 不长期保留） |
| 离线重建 canonical | YES（无需网络） | NO（重建需重下载） |
| tamper 检测 | 最强（raw 字节可随时复核） | 强（下载时 sha256 + official checksum），但复核依赖源 |
| 源 archive 未来变更/下架 | 影响低（本地 raw 已存在） | 影响高（证据=重建能力的一部分） |
| 磁盘需求 | 数百 GB（外部/网络） | 数十 GB（canonical + manifest） |
| reproducibility procedure | 简单（本地重建） | 需文档化精确重取流程（URL+checksum+版本） |
| evidence strength | **更强（raw 为审计根）** | **可接受（条件性）**：满足 §1.4 全部记录项时 |

```text
[HUMAN GATE: 最终确认 storage implementation。推荐并默认采用 A+B：
raw 完整 archive 存外部/网络 Evidence Storage；本机保留 canonical +
manifests + fingerprints + research working artifacts。
若 A 在 Gate 时确实不可用，可批准纯 B，但必须先行验证重取流程
（小样本 F1==F2）并记录理由——不得因此缩减 19 symbols universe。]
```

---

## 4. Track F 正式采集前置条件（service acceptance）

正式 capture 启动前必须完成以下 14 项（不得以 165 tests PASS 替代真实
service-host 验收；tests 只证明代码语义，不证明托管环境）：

```text
1. 新 Forward root（独立于含 FAIL 证据的 S:/sigforge/l1_forward）
2. 足够磁盘预算（90 clean 日 ≈ 27–77 GB raw；+ failure budget 余量）
3. NSSM Windows service 或等价独立托管（真实 service host）
4. service takeover / restart / failure recovery 真实验收
5. heartbeat（运行中 fresh + 停止时 running=false）
6. coverage audit（per-day/symbol/hour，gap 归因）
7. reconnect logging（时间戳 + attempt + reason，append-only）
8. WORM（拒绝重写/续写；partial day 不可原地恢复）
9. daily sealing（UTC 日界自动 seal）
10. monitor / alert（5 分钟调度；绝不盲重启）
11. restart safety（HEALTHY / ALERT / RESTART_SAFE / RESTART_BLOCKED）
12. disk exhaustion behavior（预算阈值 + 自动停止/告警，不静默写坏）
13. network outage behavior（断网→重连→断档日归因）
14. UTC clock verification（与 Binance /fapi/v1/time 对时记录）
```

7 天 preflight 以 14 项全部 PASS 为验收标准；任一 FAIL → 修复后重新
preflight（新的 7 天），不得沿用旧 preflight 数据。

---

## 5. Track H / Track F 边界与顺序

```text
GATE H（BBO HISTORICAL CONTRACT / ACQUISITION / PREREG APPROVAL）
  ↓
Track H acquisition（storage 确认后）
  ↓ Track H Real Data Verification
  ↓ Track H Prereg / Lock
  ↓ Historical Discovery（PRIMARY_ONLY，仅历史数据）
  ↓ Frozen Primary（frozen artifact）
  ↓
GATE F（BBO FORWARD CONTRACT / SERVICE / CAPTURE APPROVAL）
  ↓
Forward frozen-spec validation（Track F Contract，本 draft §2）
  → 7-day engineering preflight（工程验收）
  → 90 clean UTC Evidence Days（统计样本；硬停止见 §2.3）
  → Forward PASS / FAIL / INCONCLUSIVE
```

```text
Existing M2 = CLOSED / BLOCKED / FAIL-CLOSED（never reopened）
Track H     = NEW BBO Historical Contract / M2'
              （沿用 closed M2 的 evidence semantics；
               不重新启用 M2 governance；需 GATE H）
Track F     = Independent Forward Validation Contract（不属于 existing M2；
               需 GATE F）
```

> **Track F design ≠ Track F capture authorization。** 本 Contract Draft
> 的存在本身不构成 live capture / 采集授权；正式 capture 只能在 GATE F
> 批准且 §4 的 14 项 service acceptance 完成后开始。

Track F contract 的规则现在即冻结，不等待 Historical 结果；
只有 primary cell 内容继承自 Discovery 输出（§2.6）。

---

## 6. 现有实现 / 测试覆盖核对（2026-09-05 实测）

* `pytest tests/ -k 'bookticker or orderbook'` → **165 passed, 2 skipped**
  （覆盖：rows/gap/worm/manifest/collector(重连+watchdog+rollover+
  heartbeat)/forward_check/restart safety/monitor/disk/preflight/status/
  ops_alert/spike pipeline/cli）
* 与 §4 的 14 项对照：
  * tests 覆盖语义：#5 #6(部分) #7(部分) #8 #9 #10(部分) #11 #12(部分)
    #13(部分)
  * **必须真实 service-host 验收**（tests 无法覆盖）：#3 #4 以及
    #12/#13 的进程生命周期与真实网络/磁盘行为；
  * **未见实现/测试**：#14 UTC clock verification（需新增对时记录组件，
    或并入 preflight——contract 中标记为待补工程项）。
* 既有 2026-08 forward 数据（`S:/sigforge/l1_forward` 08-22..08-25）：
  **engineering evidence only**，不进入任何 clean-day 计数或 Forward
  统计（含 FAIL 日与 partial 日）。

---

## 7. 本 DRAFT 的冻结 / 未冻结状态

已冻结（Human Gate 2026-09-05 决策 + 2026-09-05 consistency pass + 本 draft）：

* C 策略；Track H source/window/universe；Track F source/universe；
  Track F = 独立 Validation Track；90 clean days + 7 天 preflight；
  no-retuning；primary inheritance；三种判定语义；
  clean-day / failure-day 分离原则；
* 90 / 45 / 135 硬停止组合（clean ≥ 90 闭合；non-clean > 45 停止；
  calendar ≥ 135 停止；无自动延长）；
* FORWARD_FLOOR_BPS = 22.0（唯一推荐值）；
* Storage 推荐 = A+B（raw 外部/网络；canonical + manifests 本机；
  19 symbols frozen）；
* M2' 治理边界（Existing M2 never reopened；Track H = new contract；
  Track F = independent contract）。

待 Human Gate 最终确认（`[HUMAN GATE: …]` 字段，确认后可改数值但不得
事后放宽语义）：

* FORWARD_FLOOR_BPS（推荐值 22.0，唯一）；
* maximum calendar horizon 与 failure budget（90 / 45 / 135）；
* clean-day 时钟漂移阈值（推荐 ≤ 1s）；
* Track H storage A+B（推荐；A 不可用时纯 B 需记录理由 + 小样本验证）；
* Track F root 位置与磁盘预算；
* service-host 验收具体环境。

---

## 8. 最终状态与下一 Gate

```text
RESEARCH UNIT = NONE
PREREG = NOT STARTED
DISCOVERY = NOT STARTED
CANDIDATE = NONE
CERTIFICATION = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE

本轮：DRAFT 形成；无采集、无下载、无 prereg lock、无 Discovery、
无 Robustness/Replication/Certification、无交易、无 Master Guide /
Frozen Zone / P5 / Execution 修改、无 push / PR / commit。
```

```text
NEXT HUMAN GATE（顺序拆分，两道独立 Gate）：

GATE H:
BBO HISTORICAL CONTRACT / ACQUISITION / PREREG APPROVAL
  （确认 Track H / M2' contract、§3 storage、采集与 prereg 次序）

GATE F:
BBO FORWARD CONTRACT / SERVICE / CAPTURE APPROVAL
  （确认 Track F contract、§2 统计与硬停止参数、§4 service acceptance、
   capture 启动——仅在此后才可开始 7 天 preflight）
```

各 Gate 需确认：§7 全部 `[HUMAN GATE]` 字段、Track H storage 选择、
Track F service-host 验收环境与预算、以及 Track H 采集与 Track F
preflight 的启动次序。未获批准前不开始下一阶段。
