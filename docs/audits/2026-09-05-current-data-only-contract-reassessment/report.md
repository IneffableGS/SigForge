# Current-Data-Only Contract Reassessment — Read-only First-Principles Spike

* 日期：2026-09-05（UTC）
* 性质：只读研究 / 架构评估 Spike。**不是实施、不是 Contract 决策、不是
  M2/M2′ 修改、不启动 Discovery/Track F。**
* 问题：如果 SigForge 完全放弃 Historical Evidence（不下载 2023–2024
  Binance historical bookTicker），只使用自当前开始采集的 Current Data，
  能否重新设计出统计上严谨、fail-closed、evidence-first 的 BBO
  Research → Validation → Certification 闭环？

---

## 0. 权威依据（非凭印象）

| 依据 | 关键事实 |
|---|---|
| Master Execution Guide（2026-08-29 APPROVED） | M2 = 唯一 Research Unit（历史 archive 输入）；Research Gate = n≥50、net>0、CI-low≥22bps、PRIMARY_ONLY；§8 硬 Stop；§11 人工 Gate；BBO 后默认 RESEARCH STOP |
| M2 approved closure（2026-08-30） | M2 = BLOCKED/FAIL-CLOSED；M2′ 需新 contract + 新人工 Gate；当前 M2′ 未批准 |
| C-Track Contract Draft（2026-09-05） | Track H = M2′（19 symbols × 303d，Binance Official archive）；Track F = 独立 Forward Validation（90 clean days，90/45/135 硬停止，n≥50/22bps，primary 继承） |
| M2-D OOS sizing（`2026-08-30-bbo-research-contract-reassessment`） | wave2a 60/40 IS/OOS + purge/embargo；h12 top-1/bottom-1 ⇒ 2 legs/event；90d≈30 legs（NO）、180d≈68 legs（YES）、303d≈114–120（YES） |
| H-XSEC-4H closure（2026-08-27） | panel-19×4h r3-window 1458 bars；9 cells prereg；k6-h6 OOS long_count=279（top-3×19 结构 6 legs/event）；完整 prereg→Discovery→Robustness→Replication→Certification 链为仓库先例 |
| Source Capability Benchmark（2026-09-05） | Binance bookTicker archive 止于 2024-04-01；2025–2026 无 archive；WS 实时采集唯一 forward 路径；CryptoHFTData 等第三方不作 Evidence |
| Historical Sufficiency Spike（2026-09-05） | 10 symbols×303d ≈ 190 GB / 16.1B rows（MEASURED-anchored）；60/90d OOS legs 不足 n≥50；303d 是当前 Gate 下唯一充足窗口 |
| 环境实测 | C: 14.4 GB / D: 23.3 GB / S: 24.9 GB free；无外部存储 provision；Forward 采集 ~0.3–0.85 GB/day @19 symbols（2026-08 实测） |
| Track F 设计 | 7 天 preflight + 90 clean days（硬停止 90/45/135）；raw JSONL.gz + normalized CSV + manifest + WORM + heartbeat/coverage；service acceptance 为 EXTERNAL 前置 |

---

## 1. Historical Evidence 的职责拆解（问题 A）

| 职责 | 必须依赖 Historical？ | Current-Data-Only 替代？ | 删除后的统计缺陷 |
|---|---|---|---|
| Hypothesis formation | 否（设计选择） | 是：Current Discovery Window 内形成 | 无（formation 本身不要求历史） |
| Historical plausibility（"edge 曾存在"） | 是 | 否 | **无法主张历史持久性**；只能主张 current 窗口成立 |
| Regime coverage（跨 regime 证据） | 是（早/中/晚 2023–24） | 有限（只能等时间推移积累） | 单 regime / 早期结论泛化风险 |
| Statistical sample generation | 否（样本可由 forward 积累） | 是（代价 = 日历时间） | 无（时间换样本） |
| Universe coverage | 部分（19 symbols 全历史） | 是（19 symbols 实时采集） | 无（同 universe 可 forward 采集） |
| Discovery | 否 | 是（forward Discovery Window） | 无（见 §4 设计） |
| Anti-selection-bias | 否（prereg + 时间切分才是防偏机制） | 是（同一机制） | 无（前提：规则预注册） |
| Baseline establishment | 否（baseline 可由 forward 建立） | 是 | 无 |
| Forward validation anchor | 否（anchor = frozen primary artifact，不必来自历史） | 是（anchor 来自 current Discovery） | 无 |
| Certification prerequisite | **否（现行契约也没有把"历史证据"列为 Certification 输入；Certification 依赖 prereg/Disclosure/Robustness/Replication 链）** | 是 | 无结构缺陷；但当前 M2′ Track F 的 90d 无 primary 可继承（若 Track H 删除，需新 Discovery） |

**结论（Q1）**：Historical Evidence 是**当前研究设计选择**，不是 BBO
Research 的逻辑必需品。其不可替代的职责只有两项——(a) 历史持久性主张
（"2023–24 曾成立"）；(b) 跨历史 regime 的即时覆盖。Current-Data-Only
可以形成"假设→验证"闭环，但**不产生历史主张**。

---

## 2. Current-Data-Only 研究链路（设计分析，不实施）

```text
Current Data Collection（每日 WORM sealed，raw + canonical）
        ↓  （日历积累）
Discovery Window（如 90–180 连续 clean days；仅用于假设形成/探索）
        ↓
Hypothesis Formation + Universe/Feature/Horizon/Threshold LOCK
        ↓
LOCK（prereg；记录在 lock 前所见的一切数据）
        ↓
Validation Window（LOCK 之后的新数据；90+ clean days 起）
        ↓
Forward Validation（单一 frozen primary；n≥50 legs；一次判定）
        ↓
Robustness → Replication → Certification（既有链，输入=forward evidence）
```

关键设计要点：

* **Discovery Window 长度**：由所需"假设空间探索 + 机制确认"决定，不是
  统计 Gate 输入。建议 ≥ 60 clean days（足够覆盖多个报价 regime 片段），
  但必须与 Validation Window 时间隔离；
* **rolling discovery**：禁止（rolling + 每轮看结果 = 反复 peeking）；
  每 Research Unit 一次 Discovery、一次 LOCK、一次 Validation；
* **feature/parameter/threshold selection**：仅限 Discovery Window 内；
  禁止使用 Validation Window 的任何数据；
* **LOCK 清单**（必须在 Validation 前冻结并入库）：universe、feature
  set/版本、horizon、threshold、cost model、execution assumptions、
  signal construction、evaluation metric、stopping rule、primary cell
  继承规则；
* **Repeated Validation**：Validation FAIL 后禁止"改假设再验"；
  重试 = 新 Research Unit = 新 prereg + 新 Human Gate（多重性计入）；
* **多 Research Unit 预算**：候选/假设/失败次数预算在契约内冻结
  （H-XSEC 先例：`multiplicity_review.json` 记录
  `no_repeated_oos` / `no_parameter_selection` / 预注册 cell 数）。

---

## 3. `n≥50` 分析（问题 4/5/6）

### 当前 `n` 的语义（明确）

* raw rows（bookTicker 事件行）**不是 n**——是数据量，不是观测数；
* 4h bars / events：中间层；
* **Gate 的 n = OOS/validation trade legs（独立 trade records）**：
  * M2-D：h12 top-1/bottom-1 ⇒ 2 legs/event；90d≈30、180d≈68、303d≈
    114–120 legs；
  * H-XSEC 先例：top-3×19 ⇒ 6 legs/event；1458 bars 的 OOS 有数百 legs
    （k6-h6 long_count=279）——**legs 密度由 cell/ranking 结构决定**。
* CI 与 n 绑定（bootstrap/time-clustered CI，`evaluator.py`）。

### Current-Data-Only 下保留还是重定义？

**Option A（保留 n≥50 且语义不变）**：validation legs ≥ 50。

* 优点：与现有 Gate 一致，无 weakening；
* 缺点：h12 top-1/bottom-1 结构下 Validation 需 ≥ ~6M 数据（M2-D），
  即 LOCK 后再等 ~180 clean days——日历成本高，但**不牺牲严谨性**；
* 统计含义：n 仍是独立 trade legs；CI/22bps 逻辑不变。

**Option B（重新定义 n）**：只有在新单元结构下才成立（例如 per-symbol
primary 而非 panel ranking、或 h6、或按 symbol 计数），此时 50 的语义
会随 cell 结构变化。

* 原则：**50 是"最小独立观测数"，不是"最小 bar 数"或"最小事件数"**；
* 若单元结构改变（例如 10-symbol per-symbol 而非 19-symbol panel），
  应重新推导 50 对应的独立 trade 数（power/effect-size 依据），
  而不是拍脑袋；
* **禁止仅以"数据少"为由降低 n**。任何变更必须伴随 cell 结构/统计功效
  论证，并作为新 Gate 语义经 Human Gate 批准。

**结论（Q4/Q5/Q6）**：保留 **n≥50（validation legs）**；在
Current-Data-Only 下 n = Validation Window 内 frozen primary 的独立
trade legs。若要改变阈值或 cell 结构，必须走新 prereg 语义 + Human
Gate，不允许"数据不够所以降门槛"。若时间成本不可接受，正确杠杆是
**改 cell/ranking 结构（更多 legs/event）或提前开始采集**，不是降 n。

---

## 4. 统计完整性风险（问题：selection / multiplicity / leakage / repeat）

* **Selection bias**：防法 = LOCK 前所有探索限于 Discovery Window；
  Validation 数据对探索者不可见（时间隔离）；prereg 时间戳 + lock
  artifact 入库（H-XSEC `multiplicity_review` 先例）；
* **Multiple testing**：探索期测试全部记录（budget 内）；Validation 只
  一次；每新增 Research Unit 追加 multiplicity 计数与校正（现有
  `MultiplicityStatus`）；
* **Temporal leakage**：Discovery→Validation 边界 + purge + embargo
  （沿用 `_window_bounds`）；rolling features 的 lookback 必须 ≤
  Discovery 内可用深度，不得回看 Validation；
* **Repeated validation**：FAIL 后重试 = 新 Unit + 新 Gate；research
  budget（失败次数/候选数）预冻结——Master Guide §8 已有默认
  RESEARCH STOP 语义，Current-Data-Only 需要显式预算条款。

---

## 5. Research Gate 逐项（问题 7/8/9/10）

| Gate | Current-Data-Only 评估 | 继承 / 重写 |
|---|---|---|
| n≥50 | 保留，n=Validation legs | 继承（语义重述） |
| net>0 | 保留（validation net） | 继承 |
| CI-low≥22bps | 保留为 statistical acceptance floor；**不是 production 收益保证、不是 execution edge 实时阈值**（与 C-Track draft 同语义） | 继承 |
| PRIMARY_ONLY | 保留（一次判定一个 primary） | 继承 |
| 60/40 IS/OOS 固定窗口切分 | **不适配**（forward 数据是时间序列累积，不能对"尚未发生"的数据做 60/40） | **重写为时间顺序 Discovery→LOCK→Validation** |
| Discovery 单元结构（3 cells h6/h12/h24） | 可继承（若 primary 从这些 cell 冻结），但 cell 密度影响时间成本 | 视新 prereg 而定 |
| Robustness/Replication/Certification | 可继承（输入变为 forward evidence；H-XSEC 链先例） | 继承（输入语义重述） |
| 22bps 来源 | `PRODUCTION_MIN_EDGE_BPS=22.0`（production contract） | 继承，但注明语义边界 |

---

## 6. 删除 Historical 后的能力边界（诚实声明）

**能做到**：current-market hypothesis discovery；current-market forward
validation；live/forward evidence accumulation；基于 forward evidence 的
Robustness→Replication→Certification（若通过）；"当前窗口 edge 存在"
的主张。

**做不到**：2023–2024 historical regime validation；历史持久性主张；
"BBO hypothesis historically existed" 的证明；跨多年 regime 覆盖的
即时证据。

**禁止出现**："没有 Historical 也等价于有 Historical。" 两者不是同一
evidence；Current-Data-Only 的 Certification 只能主张"forward-validated
current edge"，不能主张历史成立。

---

## 7. Universe（问题 5）

* Current-Data-Only **不一定需要 19 symbols**，但也不能自动缩减；
* **BTC+ETH 两 symbol 的可行性**：取决于 primary 结构。
  * 若 primary = cross-sectional panel ranking（现有 wave2a/H-XSEC
    传统）：2 symbols 使 top-1/bottom-1 失去意义（rank 只有 2 个元素，
    top-1=第 1、bottom-1=第 2 → 每 bar 恒开一多一空，与"横截面极值"
    命题不符）→ **不足**；
  * 若 primary = per-symbol 时序（如 spread/报价不平衡自身的预测性）：
    BTC+ETH 可成立（每个 symbol 独立积累 legs），n 按 per-symbol 计数；
  * **结论**：BTC+ETH 只有在假设本身就是 per-symbol 时序命题时才成立；
    panel-ranking 命题需要 ≥4–6 symbols（rank 才具意义）。
* universe selection：**必须在 Discovery 前 preregister/lock**；禁止先
  探索再选"表现最好的 symbol"（universe selection bias）；
* universe selection gate：由 prereg 定义（例如按流动性/上市时间等
  外生规则），与结果无关。

---

## 8. Storage / Operational Reality（问题 6）

* Current-Data-Only **不消灭存储压力**：每日 raw 持续增长。2026-08
  实测 ~0.3–0.85 GB/day @19 symbols（raw gzip）；90d ≈ 27–77 GB；本地
  S: 仅 24.9 GB free → **即使 Current-Data-Only，19 symbols × 90d 也超
  本地预算**（需收缩 symbol 或缩短窗口/调 retention）；
* 设计分析（不实施）：
  * raw retention：WORM sealed 日保留（审计根）；超预算 → 归档/清理需
    策略（external storage 或批准后删除——本任务不实施）；
  * canonical retention：canonical BBO（~0.13–0.2× raw）是分析面；
  * evidence retention：manifest + fingerprint 永远保留（KB 级）；
  * daily sealing / WORM / checksum / replayability / auditability：
    Track F 既有设计已覆盖（collector/manifest/audit 165 tests）；
  * purge policy：需定义（NON-CLEAN 日保留为 FAIL 证据直到审计闭合；
    raw 超预算的滚动删除是 governance 决策，不是技术默认）。
* 现实优势：Current-Data-Only 前期不付历史存储；但 **90d+ 后与
  reduced-historical 的差异只是"是否多一段 2023–24"**。

---

## 9. 与 Track F / P5 / M2′ 的关系（问题 11/12）

* **Track F 继承？** 不能"直接继承"：Track F 是 validation-only contract
  （primary 继承自 Track H）。Current-Data-Only 需要把 Track F 拆成
  **Current Discovery（新 Research Unit）→ LOCK → Locked Validation**，
  或建立新的独立契约；采集/落盘/WORM/service 层可复用；
* **新 Human Gate**：需要（新 Research Unit + 新 contract）；
* **P5**：完全独立，不得因 Current-Data-Only 改变（保持不变）；
* **M2/M2′**：M2 = CLOSED 不动；M2′（Historical Track H）**不被本分析
  修改**；Current-Data-Only 若被采纳 = 独立于 M2/M2′ 的 hypothetical
  redesign，需单独批准；本报告只写 RECOMMENDATION/PROPOSED REDESIGN，
  不写已批准。

---

## 10. 三方案比较（问题：A/B/C）

| Dimension | A: Historical 19×303 | B: Reduced Historical | C: Current-Data-Only |
|---|---|---|---|
| Storage | ~350+ GB（19 sym）；本地不足，需外部存储 | ~190 GB（10 sym）/ ~60 GB（BTC+ETH×303）等；仍可能超本地 | 前期 ~0；90d 后 27–77 GB @19 sym（超本地），可收缩 symbol/retention |
| Historical claim | 有（2023–24 全窗口） | 部分（所选 symbol/窗口） | 无 |
| Current validation | 有（Track F 设计） | 有 | 有（但需重建 Discovery→LOCK→Validation） |
| Selection bias risk | 低（全窗口） | 中（切窗需 prereg） | 中高（需严格时间隔离 + 预算；防 research shopping） |
| Statistical strength | 高（303d OOS legs 114–120+） | 中（90d≈30 legs 不足；BTC+ETH per-symbol 视结构） | 中（时间换样本；90–180 clean days 才达 50 legs） |
| Operational complexity | 高（数百 GB 下载/存储/校验） | 中 | 中（长期采集 service + retention policy） |
| Research integrity | 高（既有链） | 中（需新 prereg 语义） | 高（若预算/单次判定/时间隔离执行严格） |
| Cost | 高（存储 + 下载 + 时间） | 中 | 中（采集服务 + 长日历时间） |
| Contract changes | M2′ 批准（现状） | M2′ 修订（窗口/universe/storage 条款） | **大改**（新 Research Unit 结构 + Gate 重述 + Track F 拆分） |
| Gate changes | 无（沿用） | n≥50 语义需按结构重述 | **重写 IS/OOS 切分语义**；n≥50 保留但重定义 validation legs |
| Candidate eligibility | 可（走既有链） | 可（条件性） | 可（forward evidence 走 Robustness→Replication→Certification） |

---

## 11. 7 个问题的直接回答

1. **Historical Evidence 是逻辑必需品，还是当前研究设计选择？**
   → **设计选择**。其不可替代职责仅为"历史持久性主张 + 历史 regime
   覆盖"；Research 闭环可由预注册的时间隔离 forward 设计替代。
2. **如果完全删除 Historical，BBO Research 是否仍然可以成立？**
   → **可以成立，但产品不同**：它验证"current window edge"，不验证
   "历史曾成立"；能力边界必须显式承认。
3. **Current-Data-Only 下 Discovery→LOCK→Validation 能否形成
   statistically defensible 闭环？**
   → **能，有严格前提**：Discovery 与 Validation 时间隔离（LOCK 后
   才开验）、Validation 数据不可用于探索、单次判定、多重性记账、
   Research budget/stopping rule 预冻结。
4. **n≥50 是否应该保留？**
   → **保留**（n = validation trade legs，非 raw rows/bars/events）；
   不能因"数据少"降门槛。
5. **BTC+ETH 是否足以作为正式 Universe？**
   → 仅当 primary 为 per-symbol 时序命题时成立；panel-ranking 命题
   不足（2-symbol rank 无意义）。Universe 必须在 Discovery 前 lock。
6. **"不买 SSD/OSS"约束下哪种方案最合理？**
   → 本机无外部存储：A（19×303）直接不可落地；B（reduced historical）
   若减到本地可容纳仍可行但 n 不足或窗口受限；C（current-only）可
   本地起步，但需 symbol/retention 收缩 + 长期采集 + 90–180 天等待。
   **现实上 C 是唯一不需外部存储即可启动的完整研究闭环**，代价是
   日历时间与"无历史主张"。
7. **是否建议下一步正式修改 BBO Contract？**
   → 本任务不改任何 contract。若 Human 决定采纳 C：需新 Research Unit
   契约（Discovery→LOCK→Validation 结构、n 语义、budget、Track F 拆分、
   新 Human Gate）。是否建议 = 见 §12 结论等级。

---

## 12. 结论等级与 Recommendation

```text
CURRENT-DATA-ONLY FEASIBILITY =
    VIABLE WITH CONDITIONS

条件：
1) 预注册的时间隔离（Discovery→LOCK→Validation），Validation 数据
   探索期不可见；
2) n≥50 = validation legs（不降门槛）；cell/ranking 结构按统计功效选；
3) Research budget + single-look + multiplicity 记账；
4) universe/feature/horizon/threshold/cost 全部 LOCK 后才 Validation；
5) 明确不主张历史持久性；Certification 只基于 forward evidence；
6) storage：symbol/retention 收缩或 90d 后 external archive 决策；
7) 新 Human Gate + 新 Research Unit contract（Track F 拆分）。
```

```text
RECOMMENDATION =
    KEEP HISTORICAL（首选，若外部存储可得）
    / REDUCE HISTORICAL（若 19×303 不可行但历史主张仍要保留）
    / REMOVE HISTORICAL AND REDESIGN CONTRACT（仅当无外部存储且接受
      无历史主张 + 长日历时间）
```

**本 spike 的首选并不唯一取决于统计**：在"不买 SSD/OSS"约束下，
19×303 Historical 无法本地落地，因此 A 实际不可执行（除非存储决策
改变）；C 是可启动的完整闭环但需要契约重设计；B 处于两者之间。
最终取舍是 Human Gate 决策。

```text
CONTRACT MODIFICATION      = NOT PERFORMED
PRODUCTION MODIFICATION    = NONE
P5 MODIFICATION            = NONE
FROZEN ZONE MODIFICATION   = NONE
EXECUTION MODIFICATION     = NONE
GOVERNANCE MODIFICATION    = NONE
```

---

## Evidence / Git

* 本报告引用的仓库证据（全部只读）：
  * Master Execution Guide（§M2、Research Gate、§8 Stop Policy）
  * M2 approved closure；M2-D reassessment（OOS 表）
  * C-Track Contract Draft；Gate H readiness；micro-fix
  * Historical Evidence Sufficiency Spike（sizing + OOS legs 映射）
  * Source Capability Benchmark；H-XSEC closure 链
  * 代码：`wave2a.py`（`_window_bounds`）、`validation.py`（50/22bps/
    oos_frac）、`evaluator.py`（non-overlapping walk-forward）、
    `production_contract.py`（22.0）
  * 环境实测：磁盘 free（C/D/S）、forward 日增量

```text
HEAD = 6c674fb
branch = master
working tree = 既有 USER WIP 7 modified + 未跟踪文件（原样）
staged = none
modified files（本轮） = none（仅新增 audit 目录）
untracked（本轮新增）= docs/audits/2026-09-05-current-data-only-contract-reassessment/
production 修改 = none
Contract 修改 = none
Frozen Zone 修改 = none
P5 修改 = none
commit = NONE
push = NONE
PR = NONE
```

> **STOP. WAIT FOR HUMAN DECISION.** 不自行进入 Contract redesign、
> Discovery、Historical acquisition、Track F execution 或任何
> implementation。
