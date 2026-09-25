# Current-Data-Only BBO — Statistical Definition Closure

* 日期：2026-09-05（UTC）
* 模式：**READ-ONLY / STATISTICAL DEFINITION CLOSURE**。无实现、无采集、
  无 contract mutation、无 Research Unit 创建。
* 输入：Red-Team Review（2026-09-05）+ 实际代码（evaluator.py /
  wave2a.py / wave2b.py / governance.py）+ 外生 Human Constraints。
* Synthetic probes 位于 gitignored `.scratch/stat-definition-closure/`，
  只验证既有 machinery 的机械性质（不调参、不选方法）。

---

## 1. Executive Verdict

```text
STATISTICAL DEFINITION CLOSURE = CONDITIONAL PASS

统计定义本身可唯一化（n / CI / multiplicity 均有明确、可写死的答案）；
但 BTC+ETH × pooled-n × 22GB 本地约束组合的可行性检验显示：
不存在同时满足
  (i)  n >= 50（validation legs）
  (ii) local storage <= ~22 GB（两阶段 raw 共存）
  (iii) 时间隔离（Discovery raw + Validation raw 在 LOCK→Validation
        起点共存）
的窗口/宇宙组合——见 §5。
```

```text
FINAL RECOMMENDATION = D（NOT VIABLE —— CURRENT-ONLY CLOSED LOOP
                          NOT FEASIBLE UNDER CURRENT HARD CONSTRAINTS）
例外条件（若 Human 放宽任一硬约束）见 §7。
```

---

## 2. n Definition（唯一术语表）

### 代码事实（evaluator.py）

* `evaluate_window`：每个信号 decision `t`（间隔 = `sampling_interval`
  = horizon，非重叠）若 target ∈ {−1,+1} 且数据有效 → 生成一条
  `TradeRecord` = 一条 leg；`sample_count = len(trades)`；
* H-XSEC 先例：同一 decision timestamp 的 long+short（甚至 top-3 的 6
  legs）全部计入 sample_count（558）；CI 在 timestamp 层聚类。

### 最终术语（唯一、不重叠、单一解释）

```text
n_raw        = 冻结 primary 在 Validation 窗口全部合格 decision 点按
               sampling_interval=horizon 生成的候选 leg 数
               （= TradeRecord 数；同一 event 的 long/short 分别计数；
                 panel 不同 symbol 分别计数；不因依赖关系打折）

n_eligible   = n_raw 减去下列排除后的 leg 数：
                 - regime mask 不合格
                 - rank qualification 不达标（panel 结构）
                 - funding UNKNOWN（fail-closed，绝不视为 0）
                 - invalid quote / invalid execution / missing data
                 - non-clean day（其全部 leg 剔除）
               （现有 evaluator 已实现上述过滤 → n_eligible =
                 evaluator sample_count）

n_gate       = n_eligible（Validation legs）

n_effective  = 不定义、不使用、不估计
```

**关键写死**：

```text
Research Gate n = n_gate = n_eligible validation trade legs
n >= 50 是 counting criterion，不是 independence claim。

n >= 50 不表示 50 个统计独立 observations。

dependence_structure（替代 effective-N）：
  legs 按 decision timestamp 分组；同一 timestamp 的 legs（同日多 symbol
  / long+short）构成 cluster；跨 timestamp 的短程串行依赖由 block
  bootstrap 处理；CI 的 resampling unit = decision timestamp（block），
  不是单个 leg。
```

依据：n_effective 需要可靠的 dependence 估计量；在 n≈50–60、复杂时序/
横截面依赖下没有可审计 estimator → **伪造 effective-N 比明确"n 是计数
标准"更危险**（对应任务 A3 结论）。

---

## 3. CI Definition（唯一化）

### 代码核对（非仅函数名）

| 函数 | resampling unit | timestamp 分组 | 依赖处理 | 小 n 行为 | seed |
|---|---|---|---|---|---|
| `bootstrap_mean_ci`（evaluator） | 单 leg | 无 | 无 | len<2 退化 | `default_rng(seed)` 可复现 |
| `time_cluster_bootstrap_mean_ci`（wave2a） | timestamp | 同日 legs 同采 | 横截面 | ts<2 退化 | 同上 |
| `time_block_bootstrap_mean_ci`（wave2b） | timestamp 连续块 | 块内 legs 同移 | 横截面 + 短程串行 | `block = min(block_size, max(2, len(ts)//3))` 自适应；ts<2 退化 | 同上 |

### 推荐

```text
RECOMMENDED_CI_METHOD = time_block_bootstrap_mean_ci（wave2b）
CONFIDENCE_LEVEL      = 95%（percentile 2.5/97.5）
RESAMPLING_UNIT       = decision timestamp（连续块）
DEPENDENCE_SCOPE      = 同日多 legs（横截面）+ 块内跨 timestamp（串行）
SEED                  = LOCK 时冻结（默认 0；写死入 lock.json）
BLOCK_RULE            = 固定 block_size ∈ {8, 12}（Human Gate 在 LOCK 前
                        冻结其一；本 closure 不替选）
```

唯一化判断：

* naive bootstrap：排除（无依赖处理；probe B 显示其宽度 < 依赖校正
  方法 → 会高估显著性）；
* time-cluster vs time-block：两者技术上均成立；time-block 额外处理
  短程串行依赖（probe B：block 宽度 > cluster 宽度，符合"串行相关 →
  保守"预期）。**推荐 time-block**；time-cluster 为第二候选（代价 =
  忽略跨日串行）。
* block size 8 vs 12：probe D 显示行为相近但不等（12 略宽）。统计上
  无法从现有 evidence 唯一确定（真实串行结构未知；Validation 数据不可
  用于选择）→ **HUMAN GATE DECISION**，LOCK 前冻结；禁止看结果后改
  block。

```text
CI_METHOD  = time_block_bootstrap_mean_ci（推荐）/ time_cluster（备选）
CONFIDENCE_LEVEL = 95%
BLOCK_RULE = block_size = 8 或 12（冻结；固定值，不与 horizon 联动，
             避免后验自由度的另一个来源）
SEED       = 冻结值
Validation 后不可修改；LOCK 前必须全部冻结。
```

### Probe 结果（synthetic，机械性质验证）

| Probe | 输入 | 预期 | 结果 |
|---|---|---|---|
| A 横截面 | 3 sym × 30 ts，同日完全相关 | seed 可复现；CI 正常 | reproducible_seed42=True；CI 正常输出 |
| B 串行依赖 | 2 sym × 90 ts，AR(1) 因子 | naive < cluster < block 宽度（保守排序） | naive 0.281 < cluster 0.300 < block 0.330 ✓ |
| C 小 n | 2 sym × 20/25/29/40 ts（legs 40/50/58/80） | 不崩溃、可复现 | 全部 ok=True，CI 正常输出 |
| D block 8 vs 12 | 2 sym × 60 ts | 机械比较（非选择） | block12 略宽于 block8；均值相同 |

无 production 影响；scratch 仅 gitignored。

---

## 4. Multiplicity Definition（唯一化）

```text
formal_test = 进入正式候选比较 / primary selection / Validation
              eligibility 判断的 candidate（hypothesis/cell）实例。
              规则：
              - Discovery 中被评分/比较的 cell      -> test
              - reporting-only cell（被评估过）      -> test
              - descriptive-only 且未用于 selection /
                ranking / parameter / universe / hypothesis 决策
                -> 不计 formal test，但必须入 multiplicity ledger
              - parameter / universe / horizon / threshold variant
                -> 各自计 1（若进入正式比较）
              - 同一 cell 重跑                   -> 仅首次计；重跑记录
              - 被淘汰的 candidate               -> 仍入 ledger

tests_conducted = max(1, number_of_formal_tests)

primary = exactly one（确定性 selection rule 在 Discovery 内选出；
          禁止看 Validation 再选 primary；禁止多 primary 中挑 CI 好看的）

multiplicity_policy = Option A（Primary-only + 95% CI + 无自动
          Bonferroni；通过 preregistration + single primary +
          deterministic selection + 完整 ledger 控制）
alpha    = 0.05（单 primary 判定）
adjustment = 无自动乘法校正
```

依据：Option A 与现有 Governance 一致（`MultiplicityStatus` 只记账不
调 CI；Master Guide 无 Bonferroni；Gate 为 PRIMARY_ONLY）。Option B
（FWER + CI 一致性调整）是新的 Gate 语义 → 若 Human 选择 B：
`HUMAN GATE REQUIRED`（本 closure 不改契约）。

```text
MULTIPLICITY_POLICY = Option A
CONFIDENCE_LEVEL = 95%
ALPHA = 0.05
ADJUSTMENT = none（automatic）；tests_conducted 全量记账
```

95% CI 与 multiplicity 的关系：CI 描述 frozen primary 的不确定性；
multiplicity 通过记账 + single-look 控制族错误，不通过 CI 事后缩放。

---

## 5. BTC+ETH Feasibility（storage / statistical / observability 分开）

### E1 — 2-symbol panel ranking

```text
NOT ALLOWED
```

原因：rank 深度 = 2 → top-1/bottom-1 每 decision 恒为"第 1 vs 第 2"，
与"横截面极值选择"命题无区分力；信号退化为每 bar 恒开一多一空。
BTC+ETH 只能采用 per-symbol temporal proposition。

### E2 — pooled evaluation

允许 pooled legs（跨 symbol 合并计数），但：

```text
pooled n 不得描述为 "50 independent observations"。
CI 按 decision timestamp block 聚类（同刻两 symbol 的 legs 同移）。
```

### E3 — 60d 理论上界

```text
60d -> h12 events（每 symbol）上界 29 -> pooled upper bound ~ 58 legs
58 = UPPER BOUND（假设两 symbol 信号在全部 29 个 decision 均触发且
long+short 都合格）
actual n = UNKNOWN until BBO signal exists（无实现 -> NOT OBSERVABLE
FROM CURRENT EVIDENCE）

不能把 "BTC+ETH x 60d" 写成已证明满足 n>=50。
```

### E4 — 最低窗口与存储

* pooled BTC+ETH × 60d validation raw 单阶段 ≈ 22.1 GB（含 overhead）
  已超 22 GB 预算；
* 两阶段共存（Discovery raw + Validation raw 在 LOCK→Validation 起点
  同时存在）≈ 42.8 GB；
* 单 symbol × 60d validation raw + canonical-only discovery ≈ 17.3 GB
  （可行）但 h12 per-symbol n 上界仅 ~30 legs → 不满足 n≥50；
* 单 symbol × 90d 需 ≈ 24.2 GB → 超预算。

```text
NO FEASIBLE CLOSED LOOP UNDER CURRENT CONSTRAINTS
（在不降 n、不增存储、不牺牲时间隔离的前提下）
结论：D —— 当前硬约束下不存在可行闭环。
```

---

## 6. Synthetic Probe Results（汇总）

见 §3 表。全部为 machinery 验证：seed 可复现、小 n 不崩溃、串行依赖
下 block 最保守、block 8/12 行为相近且机械正确。**未根据 probe 选
方法**（block size 留 Human Gate）。

---

## 7. Remaining Human Decisions

真正无法由工程/统计证据决定的事项：

1. **放宽哪条硬约束**（至少一项，否则维持 D）：
   a. 提供 >22 GB 本地可用（外部存储/扩容）；
   b. 接受 Discovery raw 不保留（canonical-only discovery，契约变更）+
      pooled n + 60d（可行性仍依赖信号触发率，上界 58）；
   c. 结构性重定义 Gate n（**禁止以"数据少"为由降门槛**——只有 cell
      结构变更并给出新 power 论证才可重定义）；
2. CI block size = 8 或 12（LOCK 前冻结）；
3. Multiplicity：Option A（推荐，与现 Governance 一致）或 Option B
   （FWER，需新 Gate 语义）。

---

## 8. Binding Contract Delta

### MUST DEFINE（已可写死）

* n_raw / n_eligible / n_gate / dependence_structure 术语表（§2）；
* CI_METHOD / CONFIDENCE_LEVEL=95% / RESAMPLING_UNIT / SEED（§3）；
* formal_test / tests_conducted / primary / MULTIPLICITY_POLICY（§4）；
* `n>=50 是 counting criterion，不是 independence claim`；
* pooled-n 的 CI 聚类语义（§5 E2）；
* 2-symbol panel ranking NOT ALLOWED（§5 E1）。

### MUST DECIDE（Human）

* 硬约束放宽项（§7.1）；
* block size（8/12）；
* multiplicity Option A/B。

### MUST VERIFY

* BBO signal 实现后的 actual-n 校准（implementation-blocked）；
* time_block bootstrap 在真实 pooled 数据下的块内相关结构（合成 probe
  已验 machinery，未验真实数据）。

### ALREADY CLOSED

* n 术语、CI machinery、multiplicity 记账机制、95% 与 single-look 关系、
  dependence_structure 替代 effective-N、probe 机械性质。

---

## 9. Final Recommendation

```text
FINAL RECOMMENDATION = D
NOT VIABLE — CURRENT-ONLY CLOSED LOOP NOT FEASIBLE
UNDER CURRENT HARD CONSTRAINTS（22GB local；n>=50；两阶段时间隔离）
```

统计定义（n/CI/multiplicity）本轮已闭合；**未闭合的是约束组合本身**。
若 Human 放宽 §7.1 任一约束，本 closure 的统计定义可直接复用进入
Binding Contract Draft；在放宽之前不得输出 A/B。

---

## 10. Git / Safety

```text
HEAD = 6c674fb（unchanged）· BRANCH = master · STAGED = none
MODIFIED（本轮）= none
UNTRACKED（新增）= docs/audits/2026-09-05-current-data-only-statistical-
  definition-closure/（report.md + evidence.json）
scratch（gitignored）= .scratch/stat-definition-closure/probes.py

PRODUCTION / CONTRACT / M2 / M2′ / Track F impl / FROZEN / P5 /
EXECUTION / GOVERNANCE = 全部 unchanged
COMMIT = NONE · PUSH = NONE · PR = NONE
```

> **STOP. WAIT FOR HUMAN GATE.** 不进入 Binding Contract drafting、
> 不实现 BBO、不采集、不创建 Research Unit、不 commit / push / PR。
