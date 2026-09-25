# BBO C-Track Re-Plan / Current Validation Design

* 日期：2026-09-05（UTC）
* 任务类型：**契约 / 治理分析 + 只读架构审查 + C-TRACK 设计**
  （设计完成即停止；不是实施、不下载、不 Discovery、不 Prereg、不 live capture）
* 基线证据：
  * `docs/audits/2026-09-05-bbo-source-capability-benchmark/report.md` +
    `evidence.json`（刚完成的 Capability Benchmark，本报告不推翻其结论）
  * `docs/superpowers/specs/2026-08-29-sigforge-master-execution-guide.md`
    （APPROVED；Frozen 约束来源）
  * `docs/audits/2026-08-30-m2-approved-closure/report.md` +
    `m2-final-closure` + `m2-mainline-closure`（M2 = BLOCKED/FAIL-CLOSED；
    M2' 未创建；C/D 未批准）
  * `src/sigforge/layer7_evolution/research/r2_window.py`（R2 窗口单一真源）
  * `src/sigforge/layer1_data/sources/bookticker/*`（既有 forward 采集实现）
  * `docs/ops/bookticker-forward-mainline-ops.md`、
    `docs/ops/bookticker-nssm-service-runbook.md`（既有采集运维记录）

---

## 1. Current State（2026-09-05 只读核验）

```text
RESEARCH UNIT   = NONE（唯一剩余 BBO Unit 仍在 M2 冻结契约内，未启动）
CANDIDATE       = NONE
CERTIFICATION   = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE
P5              = IN_PROGRESS（day0 2026-08-28T14:43:25Z；与 BBO 研究隔离）
```

### Git

* HEAD：`6c674fb`（master 与 origin/master 同步，ahead 0）；未 push / PR。
* staged：none。
* USER WIP：既有 7 个 modified + 未跟踪文件原样保留，未触碰。
* 本轮将新增 1 个 audit 目录（本设计报告）；无 production 改动。

### 与本设计直接相关的已存在实现（非凭记忆，逐文件核对）

| 模块 | 现状 | 与 C-TRACK 关系 |
|---|---|---|
| `r2_window.py` | R2 窗口 `2023-06-01..2024-03-29`（UTC，19 symbols，human-approved） | Track H 固定窗口 |
| `layer1_data/sources/bookticker/*` | keyless WS collector：raw JSONL.gz（authoritative）+ normalized CSV.gz、per-day SHA-256 manifest、WORM、watchdog/reconnect、heartbeat、monitor、preflight、status、audit（16 tests PASS，2026-09-05） | Track F 可复用主干 |
| `layer7_evolution/research/l1_acquisition.py` | provider registry（tardis.dev / binance-ws）、coverage audit、probe alignment、source tag | Track H/F 的确定性 ingest/审计链 |
| `layer7_evolution/research/microstructure.py` | MicrostructureStore（best bid/ask + spread_bps） | canonical 5s/事件层 BBO 落点 |
| `layer7_evolution/research/snapshot.py`、`governance.py` | snapshot manifest/fingerprint、evidence_identity、dataset pin | Evidence Package 语义 |
| `wave2a.py` | `PANEL_SYMBOLS` 19 symbols（`XXX/USDT`）；4h bar 研究结构 | Universe 单一来源 |

### Forward 采集历史（2026-08 实测，evidence 在 `S:/sigforge/l1_forward`）

* collector 于 2026-08-22 起运行，19 symbols；2026-08-25T06:22Z 最后 heartbeat
  （`running=false`，`partial_day=2026-08-25`，`reconnect_attempts=6`，
  `messages_seen=114,769,540`）→ **当前未运行**。
* raw 日文件：08-22 313.7 MB / 08-23 472.9 MB / 08-24 840.6 MB / 08-25
  402.5 MB（gzip 后；约 0.3–0.85 GB/天 @19 symbols）。
* manifests：`2026-08-22.json`（audit FAIL：~3h venue 静默 20:00–22:50Z）、
  `2026-08-24.json`；08-23 / 08-25 为 partial/FAIL 日。
* 运维教训（forward-mainline-ops 记录）：桌面进程被外部终止后无法自恢复；
  长连接静默不被 TCP 层发现（08-22 事件）；NSSM service 托管为
  **EXTERNAL / MANUAL VERIFICATION**（未在真实 service host 验证）。

### 本环境存储（实测）

* C: 14.4 GB free / D: 23.3 GB free / S: 24.9 GB free。
* R2 官方 probe 数据（57 天/137M rows，2026-08-22 audit）在 `S:/sigforge/l1_self*`
  与 `data/r2_l1_official` 相关证据目录；**完整 19-symbol 303 天 R2 数据
   未在本机保留**（此前仅 probe + supplemental）。

---

## 2. 基线确认（不推翻）

1. Binance Official `bookTicker`（archive）是 Track H 唯一 Historical
   Evidence 源；窗口 `2023-06-01..2024-03-29` 全 19 symbols 的 daily zip +
   CHECKSUM 可获得（Benchmark 实测 200；R2 probe 57 天对齐 100%）。
2. Binance Official WS `bookTicker` 是唯一可建立 2026+ Current/Forward
   Dataset 的官方路径（archive 2024-04-01 后无新文件，Benchmark 实测）。
3. CryptoHFTData L2：**不作为 BBO Evidence Dataset**；本轮不做任何形式的
   "rescue"。
4. Bybit/Bitget/OKX 实时 BBO 能力确认，但不扩大研究 universe。
5. CryptoFeed 可作为未来实时采集层候选（layer 替换/参考实现），不作为当前
   历史证据。

---

## 3. C-TRACK 双轨证据结构

```text
┌─────────────────────────────────────────────────────────────┐
│ C = Historical Evidence + Current / Forward Validation      │
├──────────────────────────────┬──────────────────────────────┤
│ TRACK H (Historical)         │ TRACK F (Current/Forward)    │
│ Binance Official bookTicker  │ Binance Official WS          │
│ archive                      │ bookTicker 自采              │
│ 2023-06-01..2024-03-29       │ 2026+（连续 UTC 日）         │
│ 19 symbols (冻结)            │ 19 symbols (同 universe)     │
│ 用途: BBO hypothesis 历史    │ 用途: 历史发现是否仍存在于    │
│ 统计成立性                    │ 当前市场                      │
└──────────────────────────────┴──────────────────────────────┘
```

### Track H — Historical Research Evidence（不可因选择 C 而修改）

* **Evidence Dataset 定义**：`data/r2_window_*` 或等效——19 symbols ×
  303 UTC 日 × Binance Official `bookTicker`（`s,b,B,a,A,E,u` 原生 BBO
  行），事件级 + 派生 4h/研究 bar 两级。
* **原始数据**：`data.binance.vision/futures/um/daily/bookTicker/{SYM}/
  {SYM}-bookTicker-YYYY-MM-DD.zip`；辅以官方 `CHECKSUM`。
* **checksum**：zip sha256（acquisition manifest，R2 probe 已实现：
  `docs/audits/2026-08-22-r2-official-evidence/acquisition_manifest.json`）。
* **manifest**：per-file/per-symbol/day（可复用 `l1_acquisition` +
  `snapshot.create_snapshot` 语义）。
* **canonical BBO schema**：事件级（`event_time_ms, symbol, best_bid,
  best_bid_qty, best_ask, best_ask_qty, source, update_id`，decimal 化）+
  研究 bar 派生按冻结 evaluator 定义；不引入新指标。
* **dataset fingerprint**：snapshot manifest → sha256（`governance.dataset_fingerprint`
  语义）。
* **deterministic reproduction**：zip + checksum + manifest + ingest
  固定版本代码（code fingerprint 记录）→ 离线 F1==F2。
* **Prereg / Discovery 使用方式**：Track H 数据锁定 → 独立 prereg（含本
  报告 §5 的冻结清单）→ Discovery（PRIMARY_ONLY）→ 产出 Historical
  Finding。**Forward 数据永不进入 Track H Discovery**。

### Track F — Current / Forward Validation（本报告主要设计对象）

候选源：Binance Official WS `bookTicker`（既有 keyless collector 实现：
`collector.py` 使用 routed URL `wss://fstream.binance.com/public/stream?streams=…`，
与 2026-04-23 迁移后唯一有效地址一致）。

---

## 4. Track F 设计（18 问逐项）

> 符号约定：Forward Evidence Day = 完成 UTC 日 + sealed manifest + 通过
> coverage audit 的日；缺失/partial 日不计入样本（fail-closed）。

### Q1–Q2. 起始时间与最小连续采集时长

* **起始**：Forward 采集窗口开始于 **Forward Contract 批准后的下一个 UTC
  日 00:00**；不 backfill（archive 无 2026+ bookTicker，自采无法回填；
  Benchmark 已证实）。
* **时长：先固定 Evidence Target，再反推天数，不拍脑袋选 7/14/30/90。**

判定目标（建议，contract 冻结用）：

```text
F1 (preflight/engineering, 非研究样本): 连续 7 个 clean UTC 日
F2 (primary evidence): 冻结 primary cell 在 forward 窗口的
  独立 4h 事件 n >= 50（与 Research Gate 同标准，不降级）
```

在 19-symbol、top-1/bottom-1、h12 primary 的保守结构下，n(legs)≈
2 × floor((bars − 12)/12)。反推：

| 窗口 | 4h bars | h12 events (est) | legs (est) | 达到 n≥50? |
|---|---:|---:|---:|---|
| 7 d | 42 | 2–3 | 4–6 | NO（仅系统验证） |
| 14 d | 84 | 6 | 12 | NO |
| 30 d | 180 | 14 | 28 | NO |
| 60 d | 360 | 29 | 58 | YES（边际） |
| 90 d | 540 | 44 | 88 | YES（含 gap 容差） |

考虑：a) 实际存在 partial/FAIL 日（08-22/23/25 先例）；b) 事件在安静时段
可能少于理论值；c) 若历史 Discovery 最终 primary 是 h24，所需事件更少、
但单事件耗时更长。

→ **建议研究 contract 采用 90 个 clean UTC 日（约 3 个月）为 Forward
Evidence Window，并在窗口前设 7 天 preflight**（preflight 用于工程验收，
不计研究样本；若 preflight FAIL 则重新排期，不"补录"）。

### Q3–Q4. Symbols 与 universe

* 19 symbols，与 Track H / `wave2a.PANEL_SYMBOLS` 完全一致
  （ADA APT ARB ATOM AVAX BCH BNB BTC DOGE DOT ETH LINK LTC NEAR OP SOL
  SUI UNI XRP）；**不增、不减、不替换**。
* 若 Track H 因存储原因最终批准 symbol 子集（见 §9），Track F 必须使用
  同一子集——universe 是冻结参数。

### Q5. 落盘

沿用既有 collector WORM 结构：

```text
{root}/raw/{YYYY-MM-DD}/{SYM}.jsonl.gz          # authoritative raw frames
{root}/binance-futures/book_ticker/{SYM}/{SYM}-{YYYY-MM-DD}.csv.gz
                                                # normalized 7-col
{root}/manifests/{YYYY-MM-DD}.json              # sealed: sha256(raw+csv)
{root}/heartbeat.json                           # liveness truth
```

新 Forward root 建议独立于既有 `S:/sigforge/l1_forward`（其含 FAIL 证据日，
不可复用为 clean evidence root），例如 `S:/sigforge/l1_forward_v2`。

### Q6. 无 silent gap

两层互补：

1. **liveness（进程活着、在收）**：heartbeat 每 5s；watchdog 60s 无消息 →
   reconnect（5 次指数退避封顶）→ 仍失败 raise（fail-closed）。
2. **coverage（消息确实在流动）**：每个 sealed UTC 日生成 per-symbol/hour
   直方图（`coverage_audit` 语义），对比同一 symbol 的既有基线分布；小时
   桶为 0 或显著低于基线 → 标记 GAP_HOUR。08-22 的 3h 静默正是这种
   TCP 不断但事件断流的形态，只能由 coverage 层发现。

### Q7. connection/reconnect/sequence/event-time 记录

* heartbeat 已记录 `reconnect_attempts`、`messages_seen`、`active_day`、
  `u_skip_count`、pid、start_ts；
* 建议 contract 增加：每次 reconnect 的 `(utc_ts, attempt, reason)` 到
  运行日志（append-only），使任何断流区间可审计；
* event-time discontinuity：`u` 只用于 dup/out-of-order（bookTicker 的
  `u` 是 order-book id，跳跃是正常现象——`gap.py` 已注明）；event time
  单调性由 ingest 校验。

### Q8. deterministic fingerprint

* 每日：manifest_id = sha256(sorted(manifest body))（已实现）；
* 窗口：`forward_fingerprint = sha256(所有 sealed day manifest 的规范拼接)`
  （`audit.spike_fingerprint` 模式）；canonical BBO 数据集另出独立
  fingerprint；
* collector 代码版本 + ingest 代码版本进入 manifest（防止语义漂移）。

### Q9. 证明采集期数据未被修改

* sealed manifest 的 sha256 校验 + `load_day_manifest` 重算拒绝篡改
  （已实现）；`status`/`audit` 每日重核全部 sealed day；
* WORM：同一 (symbol, day) 拒绝重写/续写；crash 日 = FAIL 证据保留，绝不
  merge；
* 建议增加：以 collector 本地 UTC 时钟与 Binance REST `/fapi/v1/time`
  周期性对时记录（检测系统时钟漂移对 event-time bucket 的影响）。

### Q10. reconnect

* 指数退避 + jitter（1→60s cap），`recv_timeout` 内唤醒；
* reconnect 后 `u <= prev` 即 dup/out-of-order（计数 + 记录）；
* 5 次失败 → raise（进程退出 → service/monitor 介入，绝不在同日原地重启
  ——WORM 语义）。

### Q11–Q12. 重复 / 乱序

* 重复：raw 全量保留（不去重）；CSV ms 级 last-wins（既有设计）；
  canonical 层按 (symbol, u) 幂等；
* 乱序：raw 按到达顺序保留 + local_timestamp；事件层排序键为
  `(event_time, u)`；`event_time` 回退 → ingest FAIL（不静默修复）。

### Q13. valid BBO 定义

```text
bid_price > 0 AND ask_price > 0 AND ask_price > bid_price
AND bid_qty/ask_qty 字符串可解析为合法 decimal（保留精度）
AND event_time 合法（>0, 不跨日回溯）
```

不满足 → 行保留在 raw（作为证据）+ 标记 malformed；canonical 层拒绝。

### Q14. "没有市场数据" vs "采集系统故障"

* 采集故障 = heartbeat stale / process dead / reconnect 耗尽 → monitor
  ALERT（已有）；
* 市场无数据 = heartbeat 新鲜但 coverage 为空窗且 Binance 侧确认无事件
  （bookTicker 仅报价变化时推送；长时间无变化合法）→ 需要
  **预定义 per-symbol 最长静默阈值**（基于历史 archive 的 p99 间隔，如
  BTCUSDT 1–10s 级；contract 冻结）：
  * 静默 ≤ 阈值：正常；
  * 静默 > 阈值且 heartbeat 新鲜：标记 `NO_MARKET_DATA_WINDOW`（记录
    起止，不自动判定故障，也不自动判 PASS）；
  * 静默 + heartbeat stale：`SYSTEM_FAILURE`。
* 两者明确分开记录，避免把市场静默误报为系统故障、或把系统故障误当作
  市场数据缺失。

### Q15. raw frames 与 canonical BBO

**两者都保留**：

* raw JSONL.gz = 审计根（可重解析、可重派生、可证明未被修改）；
* normalized CSV.gz + canonical BBO（事件级 + 5s as-of）= 分析面；
* canonical 由 raw 重放生成（raw→canonical 确定性，代码版本 pin）。

### Q16. 独立机器 / service / scheduler

* **需要独立于交互式 Codex 会话的托管**：NSSM Windows service 或专用 VPS
  （`bookticker-nssm-service-runbook.md` 已有路径，但状态
  EXTERNAL/MANUAL——正式 Track F 前必须完成真实 service host 验收）；
* Task Scheduler 5 分钟 monitor（`forward_collector_monitor_alert.ps1`
  已有）负责告警；monitor 绝不盲重启。

### Q17. 重启 / 断网 / 进程退出

* 进程退出：当日 partial → FAIL（WORM），不可原地续写；service 重启后
  若当日文件已存在则拒绝启动当日（`forward_check.restart_safety`）；
* 断网：reconnect 退避；若跨越 UTC 午夜，断档日按 partial/FAIL 处理；
* 重启：只能从新 UTC 日 00:00 后开始新文件；preflight 先验根状态。
* 结论：fail-closed 语义已实现并测试（16 tests PASS）；正式窗口要求
  所有 sample 日必须 sealed + audit PASS。

### Q18. Forward Evidence Package

```text
1. raw JSONL.gz（全部日，逐 symbol）
2. normalized CSV.gz（同）
3. sealed day manifests（sha256；篡改即 FAIL）
4. collector + ingest 代码版本 / code fingerprint
5. coverage audit（per-day/per-symbol/per-hour + gap 清单）
6. 事件日志（reconnect/异常/时钟对时记录）
7. forward_fingerprint（窗口级）
8. canonical BBO 数据集 + 其 fingerprint
9. 运行期 monitor 证据（heartbeat 序列 + alert 日志）
```

---

## 5. Historical → Current 验证关系（防 post-hoc tuning）

```text
Track H: 2023-06 → 2024-03 archive
  → Real Data Verification（checksum+manifest+fingerprint）
  → Prereg（冻结 §5.1 清单）
  → Discovery（PRIMARY_ONLY；只有历史数据）
  → Historical Finding（primary cell + 固定 spec）
        │
        ▼
Track F: FIX hypothesis / frozen spec（一字不改）
  → Forward Contract（预先锁定判定规则，与 Track H prereg 同时或在其前批准）
  → 连续采集 90 clean UTC 日（Q1-Q2 反推）
  → 仅应用冻结 primary cell → 统计
  → PASS / FAIL / INCONCLUSIVE
```

### 5.1 哪些在 Historical Track 冻结

* 假设族（BBO 报价侧微观结构：spread/报价不平衡定义）；
* feature/signal 代码版本与参数（如 k/h、regime 定义、排名窗口）；
* primary cell（Discovery 后固定，含 direction/horizon/selection rule）；
* universe（19 symbols / 批准子集）、bar 频率、成本模型（round-trip bps）、
  Research Gate（n≥50、net>0、CI-low≥22bps）；
* 冻结文件（prereg + lock，入库）。

### 5.2 Forward Track 允许观察什么

* 冻结 primary cell 在 Forward 窗口的净收益 / CI / 每 symbol 分解；
* 相同 feature 版本在 2026 市场的描述性表现（不改变实现）；
* 数据质量事件（gap/静默）的审计。

### 5.3 Forward Track 禁止重新优化什么

* 禁止换 primary cell、改参数/阈值/horizon/selection rule/成本模型/feature
  版本/符号集合；
* 禁止"发现 Forward 上另一 cell 更好"并转正（= post-hoc）；
* 禁止用 Forward 结果回填或修正 Track H Discovery；
* 若 Forward FAIL 后想试不同 spec → 需要新的、人工批准的研究契约，
  不得复用 C-TRACK。

### 5.4 PASS / FAIL / INCONCLUSIVE 判定（预先冻结，事后不改）

```text
PASS:        forward n(legs) ≥ 50（冻结 primary）
             AND net>0
             AND CI-low ≥ 预定义 floor（建议 0 bps 起跑；
                  若需与历史同严，可设 22 bps——由 Human Gate 选择并在
                  contract 冻结，不允许两可）
             AND 窗口内无未解释 gap / 数据完整性 FAIL
FAIL:        n ≥ 50 且 (net ≤ 0 OR CI-low < floor)
             OR 数据完整性 FAIL（gap 无法归因）
INCONCLUSIVE: n < 50（样本不足/过多 FAIL 日/窗口被截断）
             OR 采集系统故障导致窗口不可信
```

### 5.5 统计问题

* **multiple-testing**：Track F 只评估一个冻结 primary → 无新 multiplicity；
  若 contract 意外要求多 cell，需 pre-register 校正（保守：Bonferroni）。
* **confidence interval**：需要（net 的 clustered CI，按决策时间聚类，
  复用 evaluator 现有 bootstrap/time-cluster 逻辑）。
* **新统计阈值**：除上述 floor 外不新增；floor 值本身必须在 contract 中
  冻结，不得事后由结果决定。

### 5.6 Historical PASS → Forward FAIL / INCONCLUSIVE 的 Gate 状态

```text
Historical PASS + Forward PASS     → Replication → Robustness → Certification
                                     （既有 M3 链；forward 作为额外证据）
Historical PASS + Forward FAIL     → Research Gate 不视为 PASS（当前市场
                                     未证实）；状态 = CLOSED / 需人工决定
                                     是否延期重试；CERTIFICATION 不到达
Historical PASS + Forward INCONCLUSIVE → 保持 NOT CERTIFIED；按 contract
                                     预定义继续采集（若预算允许）或人工
                                     决定关闭；不得自动重开
Historical FAIL                    → Research STOP（Forward 不启动——
                                     contract 只在 Discovery PASS 后触发）
```

> Forward FAIL/INCONCLUSIVE 不"推翻"历史发现，也不使历史发现升级；
> 它只回答"当前市场是否仍存在该 edge"。最终 Real Trading Eligibility
> 仍由既有 Certification + Live Authorization 决定（见 §6）。

---

## 6. 关键区分

```text
Historical Research Evidence（2023–2024 archive）  ← Track H
        ≠
Current Forward Validation（2026+ 自采）           ← Track F
        ≠
Production Live Market Data（真实交易所需的实时 feed）
```

* Track F 的 forward 数据即使 PASS，也只支持"历史发现的当前持续性"结论；
* 最终 Real Trading 仍需要独立的 production live-data / feed validation
  （真实订单流环境、主网 bookTicker 路径、延迟/断线容错、合规授权），
  这不在 Track H/F 内，也不被本设计预授权。

---

## 7. Governance 判断：Forward Track 是否属于当前 M2？

### 依据（严格读取，不是记忆）

* Master Guide M2 = "BBO/bookTicker Research Unit（唯一 Research Unit）"，
  Inputs 仅列官方 `data.binance.vision` bookTicker **daily archive**；
  Deliverables = 历史 Evidence Dataset → prereg → Discovery（3 cells
  PRIMARY_ONLY）→ M3 认证链。Guide 文本**没有**定义 Forward Validation。
* Guide §11 把"数据下载（BBO 采集）""prereg/lock""Discovery"列为必须人工
  批准；forward WS 自采属于"数据采集"，且此前 spike/forward 文档均标注
  "engineering evidence only，不得冒充认证窗口"。
* `2026-08-30 m2-approved-closure`：M2 = BLOCKED / FAIL-CLOSED；
  **未来任何 BBO research 必须先提出新的 M2' contract（新窗口/锚点感知
  语义、新 Evidence 目标）并取得新人工 Gate 批准；当前不创建 M2'**。
* 本 C-TRACK 请求本身即"新 contract 设计请求"，Human Gate 尚未批准任何
  执行。

### 判断

```text
Option A（Forward 并入现有 M2）  → 与 Guide/M2 closure 冲突：
                                   M2 未含 forward 语义；并入 = 修改 M2 契约
Option B（Forward 为独立 validation track）
                                 → 与现行治理一致：Track H 可沿用 M2
                                   历史契约（若人类批准其重启）；Track F
                                   是新的 validation track，需要新 contract
                                   + 独立 Human Gate。
```

**判断 = Option B**。理由：M2 的输入/交付/停止条件均只覆盖历史证据；
Forward Validation 引入了新的数据采集、新的统计判定、新的窗口与新的
"当前市场持续性"证据目标——这些在既有 M2 中没有定义。把 Forward 塞进
M2 而不改 Guide = 用解释替代已批准的契约，违反"不修改 Master Guide /
不自行扩大范围"约束。

注意：本判断**不是决定**——最终由 Human Gate 选择 A 或 B；若选 A，必须
先显式批准"扩展 M2 定义以包含 Forward Validation"（即修改 Guide 的
授权动作），本报告不代行。

---

## 8. 三个可行方案比较

### A. Historical-only

只执行 Track H（2023–2024 archive → prereg → Discovery → M3 链）。

* 研究可信度：历史完整；当前市场相关性：**零**（2026 市场未验证）；
* 采集复杂度：archive 下载 + 确定性重建（无需常驻服务）；
* deterministic evidence：高（checksum/manifest 已有先例）；
* storage：19 symbols × 303 天约 290–520 GB 压缩（本地不够，见 §9）；
* failure modes：存储、下载断点、checksum 冲突；
* Master Guide 影响：无需改（沿用 M2）；
* Real Trading 价值：仅历史 edge，不支撑当前市场结论；
* Human Gate：仍需要（M2 重启批准 + 下载批准）。

### B. Historical + short Forward（7–14 天）

* 研究可信度：历史高、Forward 统计**不足**（n≈4–12 legs）；
* 当前市场相关性：只能做工程/rough 稳定性检查，不能下统计结论；
* 采集复杂度：低（既有 collector 可直接跑）；
* deterministic evidence：中高（同一 WORM/manifest 机制）；
* storage：7–14 天 ≈ 2–12 GB；
* failure modes：同 A + 采集期 gap/断流；
* Master Guide 影响：Forward 部分需新契约（若并入则需改 Guide）；
* Real Trading 价值：≈0（样本不足）；
* Human Gate：需要。

### C. Historical + statistically meaningful Forward（60–90 天，含 7 天 preflight）

* 研究可信度：历史高 + Forward n≥50 可判定（90 天 ≈ 88 legs est）；
* 当前市场相关性：可直接回答"edge 是否仍存在"；
* 采集复杂度：中高（需 service 托管 + monitor + 断点纪律；NSSM/VPS 为
  EXTERNAL 前提）；
* deterministic evidence：高（raw+manifest+coverage+heartbeat 全链）；
* storage：60–90 天 ≈ 18–77 GB（需先解决 root 预算，见 §9）；
* failure modes：A+B + service 生命周期、磁盘配额、长时间 gap 导致窗口
  顺延（必须预定义 FAIL 日容忍度与窗口重置规则）；
* Master Guide 影响：Track H 沿用 M2；Track F 独立契约；
* Real Trading 价值：最高（为 production feed 决策提供当前市场证据，
  但仍 ≠ production validation）；
* Human Gate：需要（且建议拆两道：H 契约批准 → F 契约批准）。

### 推荐

**C**（分阶段）：先批准 Track H（Historical Evidence 采集与 prereg），
在其执行期完成 Track F 的 service 托管验收；H 的 Discovery PASS 后再批准
Track F 90 天窗口启动。Forward 采集的原始数据可提前开始（观察性采集，
不做分析），但**判定日从 contract 批准后重新计算**，避免"边采边定规则"。

---

## 9. 两个必须由 Human Gate 处理的现实约束（设计如实暴露）

### 9.1 Track H 全量本地存储不足

* 本机 free：D: 23.3 GB、S: 24.9 GB、C: 14.4 GB；
* R2 全窗口 19 symbols ≈ 290–520 GB（压缩 zip，外推：BTC ≈ 88 MB/日、
  多数 alt 5–30 MB/日 → 19 symbols × 303 天总量级）→ **本地全量不可行**；
* 选项（仅列出，不选择）：symbol 子集（先例：M2-A sizing 曾用
  AVAX/NEAR/UNI ≈ 20 GB/6M）；外置/网络存储；分月处理 + 即时 BBO 重建 +
  BBO-only 保留（≈0.13–0.2× raw，19 symbols × 303 天 ≈ 40–100 GB，仍超）；
  → 需批准一个明确的最小充分数据集定义（universe × 窗口 × 保留层级）。

### 9.2 Track F root 与预算

* `S:/sigforge/l1_forward` 含 FAIL 证据日（08-22/23/25），不可作为 clean
  Forward root；需新 root（如 `S:/sigforge/l1_forward_v2`）+ 磁盘预算
  （90 天 @0.3–0.85 GB/天 ≈ 27–77 GB，超出当前 S: free 24.9 GB →
  需清理/扩容或缩短窗口）；
* NSSM/VPS 托管未在真实 service host 验证（EXTERNAL）——是启动前置条件。

---

## 10. Evidence Package / 文件边界建议（增量最小化）

* 本设计阶段新增：本报告（只读设计）。如需落一个 contract 草案文件，
  建议 `docs/research/2026-09-05-bbo-c-track-contract-draft.md`，内容由
  Human Gate 批准后才成为 binding contract；本任务**不创建 binding
  prereg/lock**。
* 执行阶段再新增（全部待批准）：Track H acquisition 配置与 runbook、
  Track F collector 配置与 service 注册、coverage/gap 配置、
  forward analysis 脚本（冻结 primary 专用，非 Discovery harness）。

---

## 11. 停止条件与本任务边界

```text
C-TRACK DESIGN = COMPLETE（本报告）
RESEARCH UNIT  = NONE
CANDIDATE      = NONE
CERTIFICATION  = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE

未执行：无下载、无 live capture、无 prereg lock、无 Discovery、无
Robustness/Replication/Certification、无交易、无 Master Guide 修改、
无 production/execution/P5/Frozen Zone 改动、无 push/PR/commit。
```

下一 Human Gate：

```text
BBO C-TRACK / RESEARCH CONTRACT APPROVAL
```

Gate 必须回答（本设计不代答）：

1. 是否正式采用 C（Historical Evidence + Current Forward Validation）？
2. Historical Track 是否继续采用 Binance Official bookTicker
   `2023-06-01..2024-03-29`（以及 §9.1 的最小充分数据集定义）？
3. 是否批准 Binance Official WS `bookTicker` 作为 Forward Validation
   Source？
4. Forward window 多长（建议 90 clean UTC 日 + 7 天 preflight；备选
   30/60 日及其对应判定门槛）？
5. Forward Track 是否属于 M2（Option A），还是独立 validation track
   （Option B——本报告推荐）？
6. 是否批准开始实时采集（需先完成 service 托管验收 + 新 root）？
7. 是否批准之后进入 Prereg（Track H prereg 与 Track F contract 的
   先后/绑定关系）？

---

## Git / Frozen / WIP / 合规

* HEAD：`6c674fb`；master 与 origin/master 同步；无 staged；无 push/PR。
* 本轮新增：`docs/audits/2026-09-05-bbo-c-track-replan/report.md`
  （未跟踪，未 stage）。
* Frozen Zone：0 diff；P5：0 touch；Execution：0 change；
  Governance：0 change；USER WIP：原样。

---

## 12. Human Gate Decision Record（2026-09-05，追加）

Human Gate 已作出正式决策并授权进入 **Contract Formalization**（记录于
`docs/research/2026-09-05-bbo-c-track-contract-draft.md`，DRAFT，非
binding）。决策摘要：

1. **Research Strategy**：正式采用 C = Historical Research Evidence +
   Current / Forward Validation；三者（Historical ≠ Forward ≠ Production
   Live）严格区分。
2. **Track H**：Binance Official bookTicker archive，
   `2023-06-01..2024-03-29`，19 symbols 不缩减/替换/增加；沿用 M2 的
   checksum / manifest / canonical / fingerprint / reproduction /
   Research Gate / PRIMARY_ONLY / evaluator 语义。
3. **Track F**：Binance Official WS `bookTicker`，19 symbols；
   **独立 Validation Track，不属于当前 M2**（与 §7 判断一致，Option B）；
   不修改 Master Execution Guide。
4. **Forward Evidence Target**：90 clean UTC Evidence Days + 7 UTC-day
   engineering preflight（preflight ≠ research evidence）。
5. **统计规则**：Forward PASS = n≥50 ∧ net>0 ∧ CI-low ≥ frozen floor ∧
   Evidence Dataset valid；floor 必须单一值；只评估 Historical Discovery
   冻结的 primary cell；禁止一切 retuning。
6. **Clean Day 语义修正（本设计的重要修正）**：
   * NON-CLEAN / INVALID day ≠ 整个 Forward FAIL；NON-CLEAN 日从
     Evidence Days 剔除并保留为审计证据；
   * 需冻结 **maximum calendar horizon / failure budget** 防止无限采集；
   * 90 clean days 是证据目标，不是"90 个日历日零故障"。
7. **Historical Storage**：不授权因本机磁盘（D≈23 GB、S≈25 GB free）
   缩减 19 symbols；需比较 Option A（外部/网络 full raw）与 Option B
   （streaming + canonical retention）的 evidence strength；最终选择
   仍待确认。
8. **Track F 采集前置**：14 项 precondition；NSSM 状态仍为 EXTERNAL /
   MANUAL，165 tests PASS 不等于 service-host acceptance。
9. **顺序**：Track H Contract → Historical Evidence → Prereg/Lock →
   Discovery → Historical Finding → Forward frozen-spec validation；
   Forward 规则现在冻结，primary cell 内容继承自 Discovery 输出。

### 对本设计 §4/§5 的修正落点（已并入 Contract Draft）

* §4 Q1–Q2 的窗口判定改为：90 clean UTC days（目标）+
  135 日历日 maximum horizon + 45 non-clean 日 failure budget（建议值，
  待 Gate 锁定）；
* §5.4 的 floor 从"0 或 22 二选一"改为**推荐唯一值 22.0**（依据
  Master Guide Research Gate CI-low≥22bps 与
  `PRODUCTION_MIN_EDGE_BPS = 22.0`）；仍保留 Human Gate 最终锁定动作；
* NON-CLEAN 日与整个 Forward FAIL 的语义分离（见 Contract Draft §2.2/2.3）。

### 本轮（Formalization）新增文件

* `docs/research/2026-09-05-bbo-c-track-contract-draft.md`（DRAFT）

本轮未执行：采集、下载、prereg lock、Discovery、Robustness/Replication/
Certification、交易、Master Guide/Frozen/P5/Execution 修改、push/PR/
commit。

```text
NEXT HUMAN GATE =
BBO HISTORICAL ACQUISITION / PREREG APPROVAL
+ FORWARD SERVICE / CAPTURE APPROVAL
```

---

## 13. Consistency-Pass Decision Record（2026-09-05，追加，不重写历史）

对 `docs/research/2026-09-05-bbo-c-track-contract-draft.md` 执行只读审计 +
最小文字修订（final consistency pass），修订内容：

1. **M2' 治理边界彻底明确**：Existing M2 = CLOSED / BLOCKED /
   FAIL-CLOSED / never reopened；Track H = NEW BBO Historical Contract /
   M2'（inherited evidence semantics ≠ 重新启用 M2 governance）；
   Track F = Independent Forward Validation Contract。全篇去除任何可被
   读成 restart/reopen/continue/resume M2 的措辞。
2. **90/45/135 硬停止逻辑**：`clean ≥ 90 → close`；
   `non-clean > 45 → stop`；`calendar ≥ 135 → stop`；无自动延长；
   超出 budget/horizon 必须新 Human Gate / new contract。
3. **n≥50 语义**：90 clean days 是 primary evidence window，**不保证**
   n≥50；`clean=90 ∧ n<50 → INCONCLUSIVE`；不得自动延长/改 cell/改
   threshold/重新 Discovery；`n≥50` Research Gate 不改。
4. **三态语义**：SYSTEM_FAILURE（heartbeat stale/dead/reconnect
   exhausted）/ NORMAL（healthy + 静默 ≤ 阈值）/ NO_MARKET_DATA_WINDOW
   （healthy + 静默 > 阈值 → 当日 NON-CLEAN，计入 failure budget）；
   事后主观重标 clean 被明确禁止；历史 baseline 仅诊断参考。
5. **FORWARD_FLOOR_BPS = 22.0**（唯一推荐值；statistical acceptance
   floor，非收益保证、非 production 实时 edge threshold）。
6. **Storage 推荐 = A+B**（raw 外部/网络 Evidence Storage + 本机
   canonical/manifests/fingerprints；19 symbols frozen；A 不可用时纯 B
   需记录理由 + 小样本重取验证）。
7. **Gate 顺序拆分**：GATE H（Historical Contract / Acquisition /
   Prereg）→ Track H → Frozen Primary → GATE F（Forward Contract /
   Service / Capture）→ preflight → 90 clean days。Track F design ≠
   capture authorization。

审计结果：全部一致性项 PASS（详见本任务输出报告）。

本轮文件变化：仅
`docs/research/2026-09-05-bbo-c-track-contract-draft.md`（最小修订）与
本报告（追加本 decision record）。未 commit / push / PR。
