# Current-Data-Only BBO Contract — Red-Team Closure Review

* 日期：2026-09-05（UTC）
* 模式：**READ-ONLY / STATISTICAL + OPERATIONAL CLOSURE**。无实施、无采集、
  无 contract mutation。
* 审查对象：`docs/audits/2026-09-05-current-data-only-contract-design/`
  （report.md + evidence.json）。
* 目标：把六个 blocker（n/independence、CI、multiplicity、discovery
  stopping、storage、universe）收口到 PASS / CONDITIONAL PASS / FAIL，并
  判断 Binding Contract 技术就绪度。

---

## 1. Executive Verdict

```text
ARCHITECTURAL DIRECTION: PASS
PROPOSAL: CONDITIONAL PASS
BINDING CONTRACT READINESS: NOT READY

CURRENT-DATA-ONLY CONTRACT RED-TEAM = CONDITIONAL PASS
```

架构方向成立（时间隔离 + 既有 evaluation/CI machinery 可支撑）；Proposal
在 6 个 blocker 上均有未闭合项；其中 **storage 为硬约束**（本地仅支持
≤2 symbols × ≤60–90d 峰值窗口的 rolling-raw 设计），universe/n 与 CI
需要 Human Gate 决策。无 Architecture 级 blocker（即不需要推翻方向），
但存在 Contract 级必须决策项。

---

## 2. Scope

只读核验：Proposal 声称的 machinery/semantics 尽量在代码或既有 evidence
确认；发现需改代码才能验证的项 → 记录 `BLOCKED BY IMPLEMENTATION CHANGE`，
不改代码。未新增 production artifact。

---

## 3. Evidence Sources（实测/核对）

| 来源 | 类型 |
|---|---|
| `src/sigforge/layer7_evolution/research/evaluator.py` | 代码：legs 计数、bootstrap CI、signal walk-forward |
| `wave2a.py` `time_cluster_bootstrap_mean_ci` / `_window_bounds` | 代码：决策时间戳聚类 CI、60/40+purge+embargo |
| `wave2b.py` `time_block_bootstrap_mean_ci` | 代码：时间块 bootstrap（串行+横截面依赖） |
| `governance.py` `MultiplicityStatus` | 代码：multiplicity 记账 |
| `features.py` | 代码：**只有 OHLCV MR-1 信号；无 BBO 报价特征实现** |
| `microstructure.py` | 代码：**存储/spread provider 层；无 BBO signal/feature** |
| H-XSEC discovery_results（2026-08-27） | evidence：1458 bars、9 cells、h6 OOS long=279/sample=558（top-3×19，6 legs/event） |
| M2-D reassessment（2026-08-30） | evidence：OOS legs 表（3M=30、6M=68、9M=104…） |
| Source benchmark + sufficiency spike（2026-09-05） | evidence：per-symbol daily zip/rows（MEASURED） |
| S: 磁盘与 collector 实测 | evidence：24.9 GB free；2026-08 日文件 0.31–0.84 GB/day |
| Master Guide / M2 closure / C-Track draft | governance 基线 |

---

## 4. Blocker-1 — n / Independence

### 代码确认的 semantics

* 每个 trade = 一条 leg（`TradeRecord` → `sample_count = len(trades)`）；
* 每个 symbol 的 signal 流按 `sampling_interval = horizon` 非重叠采样
  （`evaluate_window`：`range(start, last, horizon)`）→ **同一流内无
  holding overlap**；
* 面板级验证把各 symbol 流汇成 pooled legs；CI 在**决策时间戳**层
  resample（`time_cluster_bootstrap_mean_ci`）→ 同日不同 symbol/legs
  一起移动，**计数上算独立、推断上按聚类处理**；
* H-XSEC 先例：同一决策时间戳的 long+short（以及 top-3 的 6 条 legs）
  全部计入 sample_count=558，CI 按时间戳聚类——**legs 是计数单位，
  independence 由 CI 聚类规则承担，不是要求 leg 间统计独立**。

### 回答

* A. leg = 一条完整 round-trip trade record（entry t+1 open → exit
  t+1+horizon close，含 cost/funding）；
* B. 同一 event 的 long/short leg **分别计数**（H-XSEC sample_count =
  long+short）；independence 不假设，由决策时间戳聚类 CI 处理；
* C. 同一 symbol 相邻信号：可行——`sampling_interval=horizon` 已保证
  非重叠；若采用不同于 horizon 的采样（须论证）则 overlap 需另行 purge；
* D. h12 overlap：现有 machinery 已消除（采样间隔 = horizon）；设计不
  允许把采样间隔调小于 horizon；
* E. panel 中 BTC/ETH/SOL legs：分别计数（n），CI 按时间戳聚类 → 不把
  横截面相关误当独立；
* F. per-symbol：pooled n（跨 symbol legs 合并计数）+ 时间戳聚类 CI；
  是否另设 per-symbol 最低 n 为 Human Gate 选项（见 G）；
* G. non-clean days：不计入窗口天数；validation n 只来自 clean days；
* H. purge/embargo：Validation 起点 = LOCK 后 horizon + lookback +
  buffer bar 之后；沿用 `_window_bounds` 语义；
* I. 定义：

```text
n_raw        = 全部候选 decision × 每 decision 的 legs（raw sample_count）
n_eligible   = n_raw − 被 regime/rank 过滤、funding UNKNOWN fail-closed、
               无效报价等剔除的 legs（现有 evaluator 已执行）
n_effective  = n_eligible（计数口径）；independence 不靠降 n，
               靠 CI 聚类（time-cluster/block）
RESEARCH GATE n = n_eligible（= evaluator sample_count of validation legs）
```

### 定量推导（theoretical，replay-free）

每 clean day = 6 × 4h bars；decision 间隔 = horizon bars：

| days | bars | h6 events* | h12 events* | h24 events* |
|---:|---:|---:|---:|---:|
| 30 | 180 | 29 | 14 | 7 |
| 60 | 360 | 59 | 29 | 14 |
| 90 | 540 | 89 | 44 | 22 |
| 120 | 720 | 119 | 59 | 29 |
| 180 | 1,080 | 179 | 89 | 44 |

*events = floor((bars−h−2)/h)+1（最大理论；实际受 regime mask / rank
qualification / funding availability 削减）。

per-event legs（panel top-1/bottom-1）∈ [0,2]；per-symbol ∈ [0,1]：

| days | n 上界：h12 top-1/bottom-1 (2 legs/event) | n 上界：h6 per-symbol | 判定 |
|---:|---:|---:|---|
| 30 | 28 | 29 | <50（h12 panel 上界） |
| 60 | 58 | 59 | 面板可 ≥50；per-symbol 单币 <50（除非 pooled 2+ symbols） |
| 90 | 88 | 89 | 充足 |
| 120 | 118 | 119 | 充足 |
| 180 | 178 | 179 | 充足 |

> 实际 n 还取决于 BBO 信号触发频率（feature 值、regime/rank mask），
> **当前无 BBO 信号实现 → 精确 n 为 NOT OBSERVABLE FROM CURRENT
> EVIDENCE**；上表为 upper bound，lower bound = 0（信号从不触发）。
> Proposal §10 的 "V=60 → ~60 legs" 属乐观上界，未注明下限；需要
> Contract 用"上限 0–X + Discovery 实测校准"表述。

**结论：CONDITIONAL PASS**。n 语义可由现有 machinery 精确定义
（n_eligible legs + 聚类 CI）；但 per-symbol vs pooled、以及 h6/h12/h24
的 cell 结构必须在 LOCK 前由 Human Gate 定，且精确 n 需信号实现后
实测校准。

---

## 5. Blocker-2 — CI Method

代码中已有三种：

1. `bootstrap_mean_ci`（evaluator `_aggregate`）：普通 percentile
   bootstrap（无依赖处理）→ 不适合面板/时序；
2. `time_cluster_bootstrap_mean_ci`（wave2a）：按决策时间戳聚类（同日
   legs 同采）→ 处理横截面依赖，不处理跨日串行；
3. `time_block_bootstrap_mean_ci`（wave2b）：时间块 bootstrap →
   同时处理串行与横截面（块内 legs 同移）。

回答：

* A. 最适合 = **time-block bootstrap（wave2b 语义）**：BBO 4h 信号跨
  12–24 bars 有 serial dependence，且面板同日 legs 有横截面相关；
* B/C/D. 时间相关与横截面依赖：块内全部 timestamp 的 legs 同采；块长
  决定串行记忆保留；
* E. confidence level = **95%**（percentile 2.5/97.5，代码一致）；
* F. block size：候选 = 决策时间戳的连续块（如 8–12 个 timestamp ≈
  2–3 个 horizon 周期）；**由 Human Gate 在 LOCK 前冻结**；
* G. 必须 LOCK 前冻结（CI method + block size + seed 固定，可复现）。

```text
CI_METHOD 候选（最多 2，Human Gate 选 1）：
  M1: time_block_bootstrap_mean_ci（推荐；block_size ∈ {8,12}，LOCK 冻结）
  M2: time_cluster_bootstrap_mean_ci（保守下限——只聚类同日；若采纳，
      须声明忽略跨日串行的代价）
CONFIDENCE_LEVEL = 95%
CI 单位 = pooled validation legs（decision-timestamp 聚类）
```

**结论：CONDITIONAL PASS**（machinery 存在且可复现；method 选择为
Human Gate decision，LOCK 冻结）。

---

## 6. Blocker-3 — Multiplicity

### 代码/先例

* `MultiplicityStatus(tests_conducted, primary_hypothesis_id)` →
  `MULTIPLICITY_CORRECTION_REQUIRED` 当 tests>1 且非 primary；
* H-XSEC：1 hypothesis → 9 cells 全部预注册；`multiplicity_review` =
  no_repeated_oos / no_parameter_selection / no_hidden_failures /
  all pre-registered before OOS；
* 现有 Gate 采用"primary only + reporting-only cells"，不做自动
  Bonferroni（Master Guide）；校正由 governance 按 multiplicity 记账。

### 公式（Proposal 需收紧）

```text
formal_tests = 进入 Validation 判定的候选数
            （= 预注册 cells 中实际被确定性 selection rule 评估的 cell 数
               ∪ 探索期候选中被正式测试的 cell 数——两者都只可能来自
              Discovery 数据）

tests_conducted = max(1, formal_tests)
multiplicity adjustment = 不自动乘阈值；改为：
   (a) primary-only 判定（existing）；+
   (b) 若 Human 要求控制 FWER：α_eff = 0.05 / tests_conducted
       （保守 Bonferroni，仅作为 governance 记录项）
```

回答：

1. 一个 hypothesis = 一个 family；测试数按 cell 计；
2. cell 内 parameter variants：同一 cell 的 variants 若在 Discovery
   内选择后 LOCK 单一版本 → 每个被正式评估的 variant 计 1；
3. universe variant：每个进入正式评估的 universe 计 1；
4. horizon：h6/h12/h24 = 不同 cell 维度（按 C_max 计数）；
5. reporting-only cell：**计入 tests_conducted**（它们被评估过）；
6. exploratory descriptive：不计 formal tests，但全量记录（防止事后
   把描述性发现伪装成预注册）；
7. primary selection：selection rule 确定性执行不新增 test；自由选择
   则每候选 +1；
8. **H_max×C_max×P_max×U_max 不是简单乘法**——那是预算上界，不是
   tests_conducted；tests = 实际正式评估数（≤ 预算，且只计进入判定
   的）。Proposal 的乘法表述需删除。

**结论：CONDITIONAL PASS**（记账机制存在；Proposal 需用上述公式替换
"Bonferroni 或 single-primary"的悬空表述）。

---

## 7. Blocker-4 — Discovery Stopping

风险确认：若 Discovery 60d→看结果→90d→看结果→120d→看结果，构成
**hidden repeated look**（结果依赖的停止/延长）。

必须契约化：

```text
DISCOVERY_CLEAN_DAYS = D ∈ {60, 90, 120}（Human Gate 在 START 前一次性锁定）

一旦开始：
- D 不得改变；
- 不允许提前停止（无论结果好坏）；
- 不允许延长（无论结果好坏）；
- 不允许因"结果不好想再看"而继续；
- 不允许因"结果很好"而提前 LOCK；
- clean-day 未达 D 时允许 calendar 顺延（因 NON-CLEAN 日不计入），
  但顺延不得改变 D 本身；calendar 上限 = D + failure budget
  （NON-CLEAN 上限，与 Track F 45-day budget 同构）；
- Discovery 结束 = clean_days 达 D 或 budget/horizon 用尽（后两者 =
  Discovery FAIL / INCONCLUSIVE）。

NO POST-HOC STOPPING
NO RESULT-DEPENDENT EXTENSION
```

**结论：PASS**（Proposal §5.2 的 60/90/120 "Human Gate 可选"必须改为
START 前一次性锁定，否则 FAIL）。

---

## 8. Blocker-5 — Storage（Operational Closure）

### 实测输入

* S: 24.9 GB free；预留 3 GB safety → **allocatable ≈ 22 GB**；
* per-symbol daily raw（MEASURED zip-equivalent）：BTC 208.7、ETH
  103.8、SOL 88.8、XRP 66.9 MB/day …（R2 probe HEAD 2026-09-05）；
* 2026-08 实测 19-symbol 全流 0.31–0.84 GB/day。

### 全保留（raw 同时覆盖 Discovery+Validation 全程）→ 全部 NOT FEASIBLE

| 组合 | 60d | 90d | 120d | 180d |
|---|---:|---:|---:|---:|
| BTC+ETH | 24.6 GB（超 22） | 35.3 | 46.1 | 67.7 |
| top6 | 41.3 | 60.5 | 79.7 | 118 |
| top10 | 46.2 | 67.7 | 89.3 | 132 |

（total = raw×1.15 + 3 GB safety；单位 GB）

### Rolling-retention（raw 只在 ACTIVE 阶段保留；canonical+audit 永久）

峰值需求 = max(Discovery, Validation) 窗口 raw：

| 组合 | 60d | 90d |
|---|---:|---:|
| BTC（1 sym） | 14.8 GB → **FEASIBLE** | 21.7 GB → **FEASIBLE（紧）** |
| BTC+ETH | 21.6 GB → **FEASIBLE（紧）** | 31.9 GB → NOT |
| 3 sym | 27.5 → NOT | 40.7 → NOT |

**结论：LOCAL-ONLY 现实组合 = ≤2 symbols（BTC、或 BTC+ETH）× ≤60d
（或单 symbol × 90d），且必须 rolling retention。** Proposal 的
"6–10 symbols × 90d"在 25 GB 本地不可行；"2 symbols×120d+"
（n≥50 per-symbol 所需）也不可行。→ 若 Human 坚持 n≥50 per-symbol
且无外部存储，**组合空间几乎为空**（单 symbol 60d 的 h12 上界仅 29
events）。

**结论：FAIL（在 Proposal 现有 universe/窗口假设下）；CONDITIONAL 仅在
rolling-retention + ≤2 symbols + pooled-n（或单 symbol）时成立。**

---

## 9. Retention Semantics（治理死锁检查）

"collector 永不自删" + "rolling raw retention" 存在**治理死锁风险**：

* 谁删？——若只有 Human 手动删，rolling 不可能自动运转；若无人定期
  授权，磁盘 95% → PAUSED → Unit 卡死；
* 何时删？——必须按 retention policy（阶段闭合时）；
* 如何证明删除不破坏未闭合 Unit？——删除只允许在阶段闭合且 manifest
  + canonical + audit 已固化后进行；raw 删除记录进 manifest
  （`raw_retained=false, deleted_at, approval_ref`）；
* Retention State Machine 建议：

```text
ACTIVE DISCOVERY:  raw 全保留；不可删
LOCKED:            Discovery raw 保留（直到 Validation 开始且 lock 验证 OK）
ACTIVE VALIDATION: Discovery raw 可删（canonical/audit 已固化 + Human 批准）；
                   Validation raw 全保留
CLOSED:            Validation raw 可删（verdict 固化后）
CERTIFICATION/ARCHIVED: raw 删除仅限 approval；canonical+audit+contract 永久
```

* 磁盘不足路径：THROTTLE → STOP → PAUSED → Human Gate（扩容或删除
  决策），不是 collector 自删。

**结论：CONDITIONAL PASS**（需显式授权删除角色与 manifest 记录；
否则滚动保留与"永不自删"冲突）。

---

## 10. Blocker-6 — Universe / n Semantics

| 候选 | 命题 | n | 依赖处理 | pooled 允许 | per-symbol n≥50 | prereg 时点 |
|---|---|---|---|---|---|
| A: 19-sym panel | 横截面极值 | 2/event 上界 | timestamp 聚类 | 是 | 否 | Discovery 前 |
| B: 6–10 panel | 同上 | 2/event 上界 | 同上 | 是 | 否 | Discovery 前 |
| C: BTC+ETH per-symbol | 时序可预测性 | 1/event/symbol | block bootstrap | 可（pooled CI） | Human 选项 | Discovery 前 |
| D: 少量核心 per-symbol | 同上 | 1/event/symbol | 同上 | 可 | Human 选项 | Discovery 前 |

* **2-symbol panel top-1/bottom-1 无横截面意义**（rank 深度 2 → 每
  event 恒 2 legs，与"极值选择"命题不符）→ BTC+ETH 必须改 per-symbol
  temporal proposition（Proposal 已写，确认保持）；
* pooled per-symbol：n pooled ≥50 + 时间块 CI（如 BTC+ETH 60d ≈ 58 上界
  legs）；per-symbol 各自 ≥50 在本地约束下基本不可行（BTC+ETH 需 ~90d+
  raw 超本地）；
* Discovery 中禁止增删 symbol（universe LOCK 于 Discovery 前；外生规则
  定义；中途剔除 = 需新 Unit）；
* **结论：CONDITIONAL PASS**（universe 模板 + n 语义必须与 storage
  组合一起由 Human Gate 选定；BTC+ETH pooled-n 60d 是唯一同时满足本地
  存储与 n 上界的组合）。

---

## 11. Track F Review

Proposal §19 Option C（Track F = collection/evidence infrastructure，
不是 Research Unit / 不是 Validation Contract）与 repo 事实一致：
collector/manifest/WORM/heartbeat/coverage/audit 是基础设施层；
Research Unit 语义（M2/M2′/新 Unit）是 governance 层。可正式定义：

```text
Track F ≠ Research Unit
Track F ≠ Validation Contract
Track F = collection/evidence infrastructure（正式身份变更需 Human Gate；
          本轮只报告不修改）
```

**结论：PASS**。

---

## 12. Claim Boundary

Current-only Certification 最多主张：

```text
"The frozen primary demonstrated statistically defensible forward
performance over the defined current-data validation window."
```

不能主张：2023–2024 historical validity、regime invariance、future
performance、production profitability。Certification ≠ Production
Handoff ≠ Live Authorization。

**结论：PASS（已闭合）**。

---

## 13. Safety Review

本轮未：修改 P5/Execution/Frozen/Governance/M2/M2′/Track F
implementation/production；未创建 Research Unit/lock/prereg；未采集；
未 commit/push/PR。详见 Git State（§16）。

---

## 14. Contract-Ready Delta

### MUST DECIDE（Human）

1. CI method：M1 time-block（推荐，block ∈ {8,12}）或 M2 time-cluster；
2. Discovery 长度 D ∈ {60, 90, 120}（START 前一次性锁定）；
3. Universe 模板：per-symbol BTC+ETH（60d 本地可行）或 panel ≥6
   （本地不可行 → 需 rolling/外部存储决策）；
4. per-symbol n≥50 还是 pooled n≥50（本地约束下只有 pooled 可行）；
5. Raw retention 的授权删除角色与 manifest 记录流程。

### MUST DEFINE（Contract 写死）

* n_raw / n_eligible / n_effective 定义（§4-I）；
* CI_METHOD / CONFIDENCE_LEVEL=95% / BLOCK_RULE / SEED；
* tests_conducted 公式（§6），删除 "H×C×P×U 简单乘法"表述；
* Discovery stopping rule（§7）；
* Retention State Machine（§9）+ 阶段删除 gate；
* claim boundary 文本（§12）。

### MUST VERIFY（代码/证据）

* BBO feature/signal 层**不存在**（当前 features.py 仅 MR-1/OHLCV；
  microstructure.py 仅存储层）→ 精确 n 依赖信号实现：
  `BLOCKED BY IMPLEMENTATION CHANGE`（不阻断 Contract drafting，
  但阻断 Discovery 前的 n 实测校准）；
* time_block_bootstrap 在 pooled per-symbol 小 n（~58）下的行为需
  合成测试验证（现有 tests 覆盖 wave2b cell，未见 per-symbol pooled
  组合测试）。

### ALREADY CLOSED

* 时间隔离原则、LOCK 不可变性、single-look、预算记账、WORM/manifest/
  coverage machinery、claim boundary、Track F 基础设施身份、Gate 矩阵。

---

## 15. Final Recommendation

```text
BINDING CONTRACT READINESS = NOT READY
RECOMMENDATION = B（CONDITIONAL — READY AFTER SPECIFIC HUMAN DECISIONS）

下一 Human Gate 需一次回答 §14 MUST DECIDE 的 5 项；
在答案给出前不进入 Binding Contract drafting。
```

理由：无 Architecture blocker（方向 PASS）；6 个 blocker 中 3 个为
CONDITIONAL PASS（n、CI、multiplicity——均有 machinery，只缺冻结决策），
1 个 PASS（discovery stopping 可契约化），1 个 PASS（universe 语义
可契约化），1 个 **FAIL/条件性**（storage：Proposal 的默认 universe/
窗口组合本地不可行，必须在 rolling-retention + ≤2 symbols 下重设）。

---

## 16. Git State

```text
HEAD = 6c674fb（unchanged）
BRANCH = master
STAGED = none
MODIFIED = none（本轮）
UNTRACKED（本轮新增）= docs/audits/2026-09-05-current-data-only-contract-red-team/
  （report.md + evidence.json —— review artifacts，非 binding）

PRODUCTION = NONE
CONTRACT = NONE
M2 = NONE
M2′ = NONE
TRACK F implementation = NONE
FROZEN ZONE = NONE
P5 = NONE
EXECUTION = NONE
GOVERNANCE = NONE
COMMIT = NONE
PUSH = NONE
PR = NONE
```

> **STOP. WAIT FOR HUMAN GATE.** 不实施、不创建 Research Unit、不采集、
> 不 Discovery、不 Validation、不修改 Contract、不 commit / push / PR。
