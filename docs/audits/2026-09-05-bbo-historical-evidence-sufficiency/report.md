# Historical Evidence Sufficiency Spike — READ-ONLY SIZING PROBE

* 日期：2026-09-05（UTC）
* 性质：**READ-ONLY SPIKE EVIDENCE**（sufficiency analysis）。不是 Research
  Unit、不是 M2′ 重启、不是新 Research Family、不是 Discovery、不是 binding
  contract。
* 目的：为后续 Human Gate 提供事实依据——当前 BBO Historical Evidence 是否
  真的需要原定 19 symbols × 303 UTC days 全量；10 个代表 symbol 在
  30/60/90/303 天窗口的实际数据规模、样本规模与证据覆盖差异。
* 约束：未修改 Contract / Research Gate / universe / production code /
  configs / Frozen Zone / P5；未下载完整 archive；未购买/配置 storage；
  未启动 Track F；未交易。

---

## Scope

```text
Symbols           = ADA ATOM AVAX BTC ETH LINK NEAR SOL UNI XRP（10；probe only）
Window candidates = 30d / 60d / 90d / 303d（UTC，连续窗口）
Source            = Binance Official data.binance.vision USD-M Futures
                    bookTicker daily archive
```

10-symbol 集**不是新正式 Research Universe**；M2′ 冻结的 19-symbol universe
未改变。

---

## 方法（MEASURED / ESTIMATED / EXTRAPOLATED 明确标注）

* **MEASURED (rows/day)**：R2 probe acquisition manifest
  （`docs/audits/2026-08-22-r2-official-evidence/acquisition_manifest.json`）
  每 symbol 3 个官方 daily 文件（早/中/晚分散于 2023-06..2024-03），合计
  30 个 symbol-day，228.4M rows（57 文件全集中本 10 symbol 占 30 文件）。
* **MEASURED (zip bytes/day)**：2026-09-05 对**同一批 30 个官方文件**逐个
  HTTP HEAD `Content-Length`，30/30 成功（未下载文件体）。
* **ESTIMATED (per-symbol daily model)**：每 symbol 3 日均值/最小/最大。
* **EXTRAPOLATED (windows)**：daily model × window length（30/60/90/303）。
* **样本代表性**：3 日/symbol 不足以捕捉月内方差；数值给 mean + range，
  不伪装精确值。
* 交叉核对：本地样例文件
  `data/binance_official_sample/UNIUSDT-bookTicker-2024-03-30.zip`
  = 10.95 MB，落在 UNI daily model range 9.4–24.4 MB 内；官方 CHECKSUM
  文件存在（`*.zip.CHECKSUM`）→ 大小量级与 archive 一致。

模型与数据：`.scratch/bbo-historical-sufficiency/model.py` +
`model_output.json`（scratch，不入库）。

---

## Storage sizing（10 symbols，compressed zip）

| Window | Days | Zip total (mean) | Zip range (min–max day model) | 每 symbol 日平均范围 |
|---:|---:|---:|---:|---|
| 30d | 30 | **18.8 GB** | 11.7–29.0 GB | 0.39–0.97 GB/day |
| 60d | 60 | **37.5 GB** | 23.4–57.9 GB | 同上 |
| 90d | 90 | **56.3 GB** | 35.0–86.9 GB | 同上 |
| 303d | 303 | **189.6 GB** | 118.0–292.5 GB | 同上 |

### 303d per-symbol（mean-day model）

| Symbol | Zip 303d | Rows 303d | 日平均 rows |
|---:|---:|---:|---:|
| ADAUSDT | 12.1 GB | 933M | 3.08M |
| ATOMUSDT | 4.2 GB | 298M | 0.98M |
| AVAXUSDT | 4.9 GB | 383M | 1.26M |
| BTCUSDT | 63.2 GB | 6,104M | 20.1M |
| ETHUSDT | 31.5 GB | 2,543M | 8.39M |
| LINKUSDT | 7.6 GB | 551M | 1.82M |
| NEARUSDT | 14.4 GB | 1,165M | 3.85M |
| SOLUSDT | 26.9 GB | 2,284M | 7.54M |
| UNIUSDT | 4.5 GB | 338M | 1.11M |
| XRPUSDT | 20.3 GB | 1,484M | 4.90M |

关键事实：

* 10 symbols × 303d ≈ **190 GB / 16.1B rows**（mean）；
  BTC + ETH + SOL + XRP ≈ 142 GB，占 10-symbol 总量的 75%；
* 时间差异巨大：同 symbol 日行数可差 2–5×（BTC 2023-06-27 13.0M rows
  vs 2024-02-20 35.2M rows；SOL 3.2M vs 13.1M；NEAR 1.5M vs 8.2M），
  即 **Feb–Mar 2024 报价活动显著高于 Jun–Aug 2023**；
* 若按 19-symbol 全 universe 线性外推（10-symbol ≈ 总量的一半以上），
  303d 全量 ≈ 340–560 GB（与 Benchmark 早前估算 290–520 GB 同量级）；
  本 probe 的 10-symbol 数值是 MEASURED-anchored，19-symbol 外推为
  EXTRAPOLATED。

## Event-row sizing（rows，EXTRAPOLATED from daily model）

| Window | Rows total (10 symbols) | rows/day（10 symbols 合计） |
|---:|---:|---:|
| 30d | 1.59B | ~53.1M |
| 60d | 3.18B | ~53.1M |
| 90d | 4.78B | ~53.1M |
| 303d | 16.08B | ~53.1M |

注：所有窗口共享同一 daily model，故 rows/day 恒定；差异只在长度。这是
"事件级 raw rows"；canonical 5s BBO / 4h bar 的落库行数远小于此（约
0.13–0.2×，先前 sizing）。

---

## Research Gate 理论映射（不执行 Discovery）

依据冻结语义（`2026-08-30-bbo-research-contract-reassessment` §4，
`wave2a._window_bounds`，60/40 IS/OOS + purge + embargo，4h bar）：

```text
OOS h12 events ≈ (0.4 × bars − purge/embargo) / 12；top-1/bottom-1 ⇒ 2 legs/event
```

| Window | 4h bars | OOS h12 events (est) | OOS legs (est) | n≥50？ |
|---:|---:|---:|---:|---|
| 30d | 180 | ~5 | ~10–12 | **NO** |
| 60d | 360 | ~11 | ~22–24 | **NO** |
| 90d | 540 | ~17 | ~34–36 | **NO（接近）** |
| 303d | 1,818 | ~57 | ~114–120 | **YES** |

（表格中 3M/90d ≈ 30 legs 与 M2-D 表 3M h12=30 legs 一致；303d 介于 M2-D
6M=68 与 9M=104 之间。以上为 ESTIMATED 理论映射，不是 Discovery。）

结论：

* 按冻结 Gate（OOS n≥50，h12 top-1/bottom-1），**30/60/90 天均不满足**
  ——即使 90 天也只是"接近"；只有接近或超过 6M 的窗口才达线；
* **303 天是唯一满足 OOS n≥50 且带余量的窗口候选**；
* 若未来 Human Gate 接受较低 n 或不同 cell/面板（例如 per-symbol
  primary），需要同时修改 Gate 或 prereg 语义——不属于本 spike 决策。

---

## Temporal / Regime Coverage

描述性判断（依据实测 row 密度差异 + 该窗口 BTC 市场结构变化；未跑
regime 分类器）：

* **2023-06..2023-08（早段）**：低报价活动（BTC ~13M rows/day 级、
  SOL ~3.2M）；市场低波动/震荡；
* **2023-09..2023-12（中段）**：报价活动抬升（BTC ~12–13M、SOL ~6.2M）；
  趋势启动；
* **2024-01..2024-03（晚段）**：报价活动显著放大（BTC 35M、SOL 13M、
  NEAR 8.2M、ADA 6.0M——全为 late-window 样本）；高波动/高活动 regime。

含义：

* **30d**：只能覆盖上述三段之一 → 单 regime 风险极高；
* **60d**：可覆盖约两个相邻 regime 段（取决于锚点）→ 有改善但仍窄；
* **90d**：可覆盖中→晚（2023-12..2024-03）或早→中（2023-06..09），
  ≈2 个 regime 段；
* **303d**：覆盖早/中/晚全跨度，报价活动 2–5× 动态范围，是唯一能同时
  看到低活动与高活动 regime 的窗口。

注意：bookTicker row 密度 ≠ signal frequency；本判断只说明 303d 提供更宽
的报价活动与市场状态覆盖，不声称 303d 必然产生更强 edge。

---

## 30d / 60d / 90d / 303d Assessment

* **30d**：~19 GB/1.6B rows；OOS legs ~10–12 << 50 → **统计不足**；单
  regime；只能作工程/spike 或单 symbol 描述性检查。
* **60d**：~38 GB/3.2B rows；OOS legs ~22–24 << 50 → **仍统计不足**；
  开始有时间跨度，但不足以通过冻结 Gate。
* **90d**：~56 GB/4.8B rows；OOS legs ~34–36 < 50 → **不足（接近）**；
  与 M2-D 3M=30 legs 一致；若 Gate 或 cell 结构改变才可能考虑。
* **303d**：~190 GB/16.1B rows；OOS legs ~114–120 ≥ 50 → **满足**；
  覆盖三个 regime 段；reproducibility 最强（官方 archive 全窗口）。

---

## "1–2 months per symbol" Assessment

```text
A = 每 symbol 连续 30d
B = 每 symbol 连续 60d
C = 每 symbol 连续 90d
D = 全部 303d（当前 M2′）
```

* A/B 在冻结 Gate 下 OOS 样本不足（见上表）；
* C 每 symbol 90d ≈ 与"90d 全面板"相同的行量级，但仍 < 50 legs；
* **若每 symbol 窗口不同或人为分月挑取**：会产生 (a) 时间不对齐
  （4h 面板跨 symbol 的同一 bar 时间网格破坏——面板排名类信号无法
  构建）；(b) selection bias（挑"表现好的月份"＝post-hoc）；(c)
  可复现性下降（窗口规则不可审计）。
* 结论：**"减少数据量"与"随意挑数据"不是一回事**。任何缩减必须以
  全部 symbol 共享的、预先固定的连续 UTC 窗口实现，禁止 per-symbol
  自由选窗。

---

## "Can Historical Evidence be removed?" Assessment

只分析，不修改：

* 若取消 Track H（只做 Track F Forward），**能回答**：某个预先给定
  hypothesis 在当前市场是否仍成立（若该 hypothesis 来自别处）；
* **不能回答**：BBO hypothesis 是否曾在历史统计上成立——Forward 没有
  对照组、没有历史 Discovery；当前 C 结构
  `Historical ≠ Forward ≠ Production` 会退化为两层
  `Forward ≠ Production`，**hypothesis formation 环节消失**；
* 这会改变 Master Execution Guide 的 M2 Research Unit 定义与三层证据
  语义 → 需要 Master Guide / Contract 修改（本任务不修改，仅指出）；
* 且 Forward 90 clean days 的 n 也不保证 ≥50（若历史 primary 不存在，
  连"继承哪个 primary"都无定义）。

结论：**不建议取消 Historical Evidence**；若 Human 认真考虑，必须作为
独立 governance 变更处理，不是数据规模决策。

---

## 303d vs 60/90d：证据损失

| 维度 | 303d 相对 90d/60d 的增益 | 60/90d 的损失 |
|---|---|---|
| Regime 覆盖 | 早/中/晚三段全含 | 丢失低活动 regime（60/90 只能覆盖部分） |
| 样本量 | OOS legs ~114–120 vs ~34–36 | n 不足 Gate；CI 更宽 |
| Symbol 覆盖 | 19 全窗口（含 listing 后全部） | 若切 mid-window 可能丢 symbol listing 覆盖 |
| 统计置信 | n 更大 → CI 更窄 | n 小 → CI 更宽，22bps 更难 |
| Reproducibility | 全窗口官方 archive 稳定存在 | 任意切窗都需理由；易被读作 cherry-pick |
| Selection bias | 无（窗口=全量） | 切窗存在选择风险（必须预注册） |
| 存储代价 | ~190 GB（10 sym）/ ~350+ GB（19 sym） | 省 ~70%（10 sym 90d ≈ 56 GB） |

判断：**303d 的额外存储确实换来了统计与 regime 覆盖价值，且该价值在冻结
Gate 下是必需的**（60/90d 不满足 n≥50）。存储成本本身不构成"减少数据量"
的理由——缩减到 90d 后依然不达 Gate，等于既付了存储又拿不到结论。

---

## Recommendation

```text
RECOMMENDATION = 303d（primary）

依据：
- 唯一满足冻结 OOS n≥50（h12 top-1/bottom-1 语义）的窗口候选；
- 覆盖早/中/晚三个报价活动 regime（实测 rows 2–5× 动态）；
- 全窗口 = 无切窗选择风险；官方 archive 可复现性最强；
- 数据成本：10 symbols ≈ 190 GB / 16B rows；19 symbols ≈ 340–560 GB
  （需 A+B external storage，GATE H 决策项）。

Alternative（仅在 Human Gate 显式决定缩小 universe 或修订 Gate 时）：
- 90d（10 symbols ≈ 56 GB）：OOS legs ~34–36，仍 <50 → 必须同时修订
  统计 Gate 或改 per-symbol primary 语义；
- 60d / 30d：不建议作为研究 Evidence（统计不足）。
```

**"最小充分 Historical Evidence" 回答**：在冻结 19-symbol universe 与
OOS n≥50 Gate 下，**最小充分窗口 ≈ 180–303 天**（6M 是 M2-D 表的最短
达线窗口 68 legs；303d 为其加余量版本）。任何低于 90 天的方案在现 Gate
下都不充分；90 天本身也只是"接近"。是否接受 90d+Gate 修订、或维持
303d 全量，是 Human Gate 的 governance 决策，不由本 spike 决定。

---

## Governance impact（保持不变）

```text
M2                          = CLOSED / BLOCKED / FAIL-CLOSED（unchanged）
M2′ (Track H)               = NEW BBO Historical Contract（unchanged，
                              19-symbol frozen universe 未变）
19-symbol frozen universe   = unchanged（本 spike 的 10 symbols 仅分析对象）
Track F                     = not started
Discovery                   = not started
Candidate                   = NONE
Certification               = NOT REACHED
Real Trading                = FALSE
```

---

## Evidence 清单

MEASURED：

* `docs/audits/2026-08-22-r2-official-evidence/acquisition_manifest.json`
  （30 个 symbol-day rows，10 symbols × 3 dates，早/中/晚）
* HTTP HEAD Content-Length × 30 官方 daily zip（2026-09-05，30/30 OK）
* 本地样例 `data/binance_official_sample/`（UNI 2024-03-30 daily zip
  10.95 MB 交叉核对；CHECKSUM 文件存在）

ESTIMATED / EXTRAPOLATED：

* per-symbol daily mean/min/max model（3 日样本均值）
* window totals（model × 30/60/90/303）
* OOS legs 理论映射（基于 M2-D 表 + wave2a._window_bounds 语义）
* 19-symbol 全量外推（10-symbol measured → ×~1.8–2.9）

Assumptions：

* 官方 archive 文件大小 = HEAD Content-Length（服务端 gzip/zip 存储形态）；
* 303d 窗口 = R2 全窗口（2023-06-01..2024-03-29）；
* 未下载任何文件体；未对 archive 内容做逐行解析（rows 来自 manifest
  而非本机重新解压——manifest 由 2026-08 R2 probe 在官方下载时记录）。

---

## Git / Safety

```text
HEAD = 6c674fb（master，origin/master 同步）
branch = master
staged = none
production changed = none
contract changed = none
Frozen Zone changed = none
P5 changed = none
commit = none
push = none
PR = none
新增 = docs/audits/2026-09-05-bbo-historical-evidence-sufficiency/
       （本报告，untracked）+ .scratch/bbo-historical-sufficiency/
       （model 脚本与输出，gitignored）
```

> **STOP. Do not proceed to Gate H, acquisition, prereg, Discovery, Track F,
> or any implementation.** 本 spike 的唯一产物是帮助 Human 决定 Historical
> Evidence 的合理最小规模。
