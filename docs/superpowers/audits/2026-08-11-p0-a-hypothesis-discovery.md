# P0-A Hypothesis Discovery & Design Review

> **Type:** Read-only design review（未修改代码/配置/凭据；未注册 H07；未采集数据；未下单；未碰 Frozen Zone；未 commit/push）
> **Date:** 2026-08-11
> **HEAD:** `cd98e47`（Wave K 收口后）
> **前置:** [2026-08-11-p0-a-readiness.md](./2026-08-11-p0-a-readiness.md)（P0-A STOP 结论）
> **方法:** 源码 + H1 registry（`alpha_lifecycle.db`）+ 只读 DB 盘点 + phase10/phase13 实测 IC（dry-run）+ claim/OOS 机制核查

---

## 0. 核心结论

1. 当前**唯一已注册且有数据**的假设是 **H06（ret_4h 动量）**，其实测 IC 为负 → 被证伪（dry-run killed/falsified）。这是选择期（IS）结果，不是 OOS。
2. 在“不采集新数据、不事后调参”约束下，可提出的候选只能基于**现有 4h spot OHLCV 可导出的因子**（panel 已有 ret_4h/ret_24h/vol_24h；`compute_technical` 可额外导出 return_1d/volatility_20d/rsi_14/ma_dev_20/volume_ratio）。
3. **任何新假设的 OOS 都只能从注册时刻起累计**（selection-before-cutoff 冻结），≈ 3×210 个 4h ts ≈ 105 天（约 2026-11-24）。这是硬约束，不因换假设而缩短。
4. **裸“反转动量”（把 H06 负 IC 反过来）不推荐**：sign-flip bias；除非以独立机制（如极端波动后的衰竭）重新表达并预先注册。
5. **ob_alpha_v1 当前无法判断**：代码在、数据为 0；进入候选池需先采集（本次禁止），并满足治理前置。
6. **推荐动作（等你批准）**：若你决定推进，优先注册 **H07a（24h 横截面动量，long）**——有既有设计血统（universe_momentum）、数据现成、可证伪性强；其真实 edge 未知（phase10 +0.0165 / phase13 −0.0047 不稳定），这正是预注册的价值。但**注册动作本身本次禁止**。

---

## 1. Factor / Source 数据 Inventory

### A. 当前真实有数据（可支撑研究 panel / 验证链）

| Source | 证据 | 覆盖 |
| --- | --- | --- |
| OHLCV 4h（spot） | `data/ohlcv_history_phase13.db`（13946 行）；`ohlcv_history.db`（5700 行） | 19 symbols，4h，2026-04-10→08-10（phase13）；06-15→08-04（phase10） |
| Factor panel（横截面） | `factor_panel_phase13.db`（41534 values / 13927 forward） | ret_4h / ret_24h / vol_24h × 19 symbols × 732 ts；forward horizon=4h |
| Factor IC（研究级，phase10） | `factor_panel_phase10.db` factor_ic=66 行 | ret_4h −0.0223 / ret_24h +0.0165 / vol_24h −0.0094（window 210, sample 210） |
| Universe 契约 | `data/universe/binance_spot_v1.json`（fingerprint 973815b94920） | 20 symbols（MATIC 无数据 → 实际 19） |
| Ticker 成交量缓存 | `data/universe/ticker_cache.json` | spot 24h quote volume（volume_rank_cs 用） |
| News 标题存档 | `news_archive.db` 2243 行 | 主要是 BTC/USDT 相关 RSS 标题；无 sentiment 序列 |
| 交易/评估/决策账本 | `sigforge.db` / `sigforge_evaluation.db` / `sigforge_decision_ledger.db` / `sigforge_events.db` | 执行与评估证据（不是 alpha 因子） |
| 瞬时 funding/OI 缓存 | `sigforge_market_cache.db`（funding / open_interest 各 1 条，BTC/USDT） | 仅单标的、非持久化、非横截面 |

### B. 有代码但无数据

| Source | 代码 | 现状 |
| --- | --- | --- |
| Orderbook 因子（ob_*） | `layer2_factor/orderbook.py` / `orderbook_timeseries.py` | `orderbook_timeseries.db` 与 `small_live` 同库均 0 行 |
| Trades / CVD | `layer2_factor/trades.py` | `trades_timeseries.db` 0 行 |
| Liquidation | `layer1_data/sources/liquidation/*` | `liquidation_rollup.db` 0 行 |
| Onchain | `compute_onchain` / Cryptoquant/Santiment | `data/universe/onchain_daily.json` 不存在 |
| Funding/OI 横截面序列 | `compute_derivatives` / `feature_store.py` | 无持久化多币种序列（仅瞬时单标的缓存） |
| Regime PIT labels | `alpha/regime_label.py` / ADR-0510 | 无 label store（regime 类假设无法切片验证） |
| News sentiment 序列 | `compute_news` | 标题有，sentiment/LLM 序列无；news PIT 延后（ADR-0514） |
| Volume ping（1m） | `volume_ping.py` | 需要 1m bars（无持久化 1m 历史） |

### C. 有配置但无生产接入

- profile factor_sets（onchain/news/graph/orderbook）在 `factor_research` 等 profile 配置，但 phase13/phase10 panel 只落 3 个因子；`daily_factor_pipeline` 走 technical 主集。
- regime_v2 / bandit / R/R gate / `alpha_runtime_enabled`：配置默认关，见接管审计。

### D. 完全不存在

- 多币种 funding/OI 历史序列库；orderbook/trades/liq 时间序列数据；PIT regime label 库；cycle ledger（ADVANCED 事件）；measured `alpha_validation` 证据行；`alpha_registry.db`（alpha_ref 生命周期）；`model_governance/` 治理库；production `binance_futures` factor panel。

---

## 2. H01–H06 复核

| ID | 名称 | source | direction | regime | falsifiable range | status | 为什么通过/失败/未完成 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H01 | Funding Extreme Mean Reversion | funding_zscore | long | all | (−0.02,0.02) | backlog | **数据缺失**：无多币种 funding 序列/panel |
| H02 | Orderbook Imbalance Momentum | ob_imbalance | long | all | (−0.01,0.01) | backlog | **数据缺失**：orderbook timeseries 0 行 |
| H03 | Trend Following MA Crossover | ma_crossover | long | trending | (−0.015,0.015) | backlog | **数据+机制缺失**：`ma_crossover` 不在现有 factor sets；regime=trending 需 PIT labels（无） |
| H04 | Volatility Breakout | volatility_breakout | long | high_volatility | (−0.02,0.02) | backlog | **数据缺失**：因子未入 panel；regime labels 无 |
| H05 | Event Risk Sentiment Reversal | news_sentiment | short | event_risk | (−0.02,0.02) | backlog | **数据+机制缺失**：sentiment 序列无；news PIT 延后（ADR-0514） |
| H06 | Phase13 Real Momentum | ret_4h（factor） | long | all | [−0.02,0.02] | backlog（生产） | **实测被证伪**：dry-run on phase13 最新 210 窗口 ic_mean −0.0234 → killed/falsified（IC_BELOW_RANGE）；claim 级 OOS 未开始（post-approval 33/630 ts） |

**选择时间线（selection-before-cutoff）**：H01–H05 于 2026-08-05T08:05 作为 builtin 注册；H06 于 08-05T08:06 draft-approve。phase10 panel 的 IC（08-04 计算）先于 H06 批准 → 属于选择期（IS）证据；phase13 从批准后 33 个 ts 起计 OOS。**未修改任何已有假设。**

---

## 3. 候选假设（最多 3 个，仅设计稿，不注册）

所有候选满足：数据来自**现有 4h spot OHLCV 可导出因子**（不采集新数据）；横截面 IC；source_type=factor；effective_regime=all（避免依赖不存在的 regime labels）；falsifiable range 采用既有政策族 (−0.02,0.02)（H06 同款，不因观测调整）；OOS 从注册时刻起算。

### Candidate H07a — Cross-Sectional 24h Momentum（ret_24h, long）

- **Economic intuition**：横截面动量（日线级别）是经典 alpha；24h 尺度过滤 4h 微观噪声（H06 的 4h 动量被证伪不代表 24h 动量无效——不同 horizon、不同机制）。
- **required data**：ret_24h（**panel 已有**）+ 4h forward returns（已有）。
- **当前覆盖**：19 symbols × 732 ts（4h）；可直接横截面 IC。
- **venue 一致性**：研究面板为 spot；production 需 futures 面板复验（两阶段）。
- **sample size**：IS 可用 732 ts；OOS 注册后 3×210≈630 ts（≈105 天）。
- **可开始验证**：注册即开始累计；panel 已有数据可做 IS（不得当 OOS）。
- **OOS 累计时间**：≈2026-11-24（与 H06 同轨道、同面板，边际成本≈0）。
- **falsification criteria**：IC 落入 [−0.02,0.02] 或方向错误持续 ≥200 OOS 样本 → killed。
- **PIT 风险**：低（4h 收盘后因子，forward 对齐）。
- **selection-before-cutoff 风险**：**中**——ret_24h 在 phase10 被观测过（+0.0165，噪声带内）且 phase13 窗口为负（−0.0047）；方向来自既有动量设计血统（universe_momentum 权重 return_7d），非本次事后选择；真实 edge 未知。
- **与 H01–H06 重叠**：与 H06 同属动量族但 horizon 不同（24h vs 4h）；与 H01/H02/H03/H04/H05 基本正交。
- **最大风险**：24h 动量在 crypto 横截面上同样可能为噪声/被证伪（概率不低）——但这正是“易被证伪、先注册后验证”的初衷。

### Candidate H07b — RSI-14 Oscillator Reversal（rsi_14, short）

- **Economic intuition**：超买/超卖振荡指标均值回归（过度反应后回落）；与动量正交的独立机制。
- **required data**：rsi_14（**可由现有 4h OHLCV 计算**；`compute_technical` 已有实现；需在实施期把该因子补入研究 panel，不采集新数据）。
- **当前覆盖**：19 symbols 的 OHLCV 足够（14 根 bar 窗口）；因子尚未入 panel（计算即可）。
- **venue 一致性**：同 H07a（研究 spot → 生产 futures 复验）。
- **sample size**：同 H07a。
- **可开始验证**：先补 panel 因子（实施期）→ 注册 → 累计 OOS。
- **OOS 累计时间**：≈2026-11-24（注册后）。
- **falsification criteria**：归一化 IC 落入 [−0.02,0.02] 或方向错误 ≥200 OOS 样本 → killed。
- **PIT 风险**：低（同 4h 收盘）。
- **selection-before-cutoff 风险**：**低**——rsi_14 未被 phase10/13 观测过；方向（short，即高 RSI → 后续回落）来自均值回归先验。
- **与 H01–H06 重叠**：低（振荡器 vs 动量/资金费率/订单簿）。
- **最大风险**：crypto 强趋势期 RSI 失效（需要 regime 后验切片；先 all 后议）。

### Candidate H07c — MA-Deviation Reversion（ma_dev_20, short）

- **Economic intuition**：价格偏离 20-bar MA 过远 → 向均线回归（与 RSI 同为振荡/反转族）。
- **required data**：ma_dev_20（`compute_technical` 已有，可计算）。
- **当前覆盖 / venue / sample / OOS**：同 H07b。
- **falsification criteria**：同 H07b。
- **PIT 风险**：低。
- **selection-before-cutoff 风险**：低（未被观测）。
- **与 H01–H06 重叠**：低；**与 H07b 同族重叠高**（不建议两个同时注册——会共享失败模式）。
- **最大风险**：与 RSI 反转高度相关，信息增量有限；若注册只取其一。

---

## 4. 反转/反转动量专项评估

**裸“ret_4h short（4h 反转动量）”不推荐。**

- 独立经济假设？弱——它直接由 H06 负 IC 推断而来，属于 sign-flip，无新增机制。
- 是否需要重新注册？需要（方向是 hypothesis 合同的一部分），但注册即“看到结果后选边”→ 选择污染。
- data-mining / sign-flip bias？**存在且明确**。H06 的 dry-run 结果已知，再定义 ret_4h short 等于用同一数据挑方向。
- selection-before-cutoff？可满足（注册后累计 OOS），但 IS 侧已被“偷看”。
- 若未来要表达反转，必须换机制载体：例如“**极端 4h 波动后的衰竭**”（|ret_4h| 或 range 突破阈值的条件因子）作为独立 factor 注册，且方向与阈值在注册前固定，禁止事后按 IC 调符号/阈值。

**结论：当前无法判断反转是否有效；禁止以裸符号反转形式提出。**

---

## 5. Orderbook Alpha（ob_alpha_v1 / H02）专项评估

**现状**：代码完整（REST 快照 + diffDepth WS 存储、5 静态因子 + timeseries 因子、`alpha-produce` S27 通路），但 `orderbook_timeseries.db` / `trades_timeseries.db` 全 0 行；无 ob factor panel；H02 已注册（(−0.01,0.01)）。

**进入候选池的前置条件（未来，本次不采集）**：

1. 数据：≥10 symbols × ≥210 个 4h 对齐桶（或声明的研究频率）的 orderbook 快照/因子序列 + trades 序列；落 `binance_futures`（venue 一致）panel。
2. 治理：H02/新假设的 falsifiable range 注册；measurement PIT 纪律（因子 ts ≤ 快照 ts，无前视）；IS/OOS 分离从注册后累计。
3. 验证：横截面 IC（ob_imbalance 等）→ scorecard → gate；S27 closure 走 `realtime_orderbook_evidence`（window_days / min_windows 已实现）。
4. 评估结论：**当前无法判断**（无数据）；只有数据与治理条件满足后才值得进入候选池。启动采集 = 需你明确批准的新数据工作。

---

## 6. 最终排序

| Rank | 候选 | 推荐度 | 理由 |
| --- | --- | --- | --- |
| 1 | **H07a — 24h 横截面动量（ret_24h, long）** | **推荐（预注册优先）** | 数据零门槛（panel 已有）、有既有设计血统、易证伪、与 H06 同轨道边际成本≈0；真实 edge 未知（诚实前置） |
| 2 | **H07b — RSI-14 振荡反转（rsi_14, short）** | 条件推荐 | 独立机制、未被观测、与动量族正交；需实施期把因子补入研究 panel（用现有 OHLCV 计算） |
| 3 | **H07c — MA-偏离回归（ma_dev_20, short）** | 不推荐（单独） | 与 H07b 同族、信息增量有限；可作为 H07b 的对照而非并行动物 |
| — | 裸 4h 反转动量（ret_4h short） | **不推荐** | sign-flip bias；禁止 |
| — | ob_alpha_v1 / H02 | **当前无法判断** | 无数据；进入候选池需先采集 + 治理前置 |
| — | H01/H03/H04/H05 | 当前无法判断/数据缺失 | funding/regime/news/orderbook 数据或 PIT 机制未就绪 |

---

## 7. 注册 H07 前置 Gate（满足后你才应批准正式注册）

1. **合同完整**：hypothesis_id / name / source（factor_id）/ source_type=factor / symbol（横截面则空）/ expected_direction / effective_regime=all / falsifiable_ic_range / invalidation_condition（≥200 OOS 样本）/ description（经济机制）。
2. **数据满足**：因子可从**现有数据**计算（H07a：panel 已有；H07b/c：实施期用现有 OHLCV 补算），无需新采集；或你已明确批准新数据工作。
3. **冻结纪律**：注册前不再查看任何 panel IC（含 phase10/13 与未来新计算）；注册动作先于一切测量。
4. **OOS 语义**：OOS 只从注册时间戳起累计（selection-before-cutoff 满足；data_cutoff=注册日）；历史 panel 只能作 IS/选择期，严禁当 OOS。
5. **阈值纪律**：falsifiable range 采用既有政策族（(−0.02,0.02)），不从观测 IC 反推；禁止符号反转/阈值后调。
6. **venue 两阶段**：研究证据基于 spot（binance_spot_v1）；production 使用前必须在 binance_futures 面板复验（不自动迁移）。
7. **你的显式批准**：你确认具体合同（id/name/source/direction/range）后，才允许执行注册（`alpha draft/approve` 路径，属治理状态写入）。
8. **不越界**：注册不要求改代码/配置；不动 Frozen Zone；不进入 P0-B。

---

## 8. 建议路线（非执行，等你指令）

1. 若批准：注册 H07a（先冻结、后测量），与 H06 共用 phase13 数据轨道，逐 cycle 验证（IS=历史、OOS=注册后累计）。
2. 可选并行：H07b 在实施期补 rsi_14 入研究 panel（纯计算，不采集），随后注册。
3. ob 数据采集与 funding/OI 横截面序列：作为独立数据工作立项，另行批准。
4. 任何候选只有通过实测 + claim 级 OOS 后才回到 P0-A implementation（edge 注入 seam）。

---

## 附录：禁止项遵守声明与证据

- 未修改任何代码/配置/凭据；未注册 H07；未采集数据；未下单；未碰 Frozen Zone；未 commit/push。
- 未把 IC 换算为 expected_edge_bps；未把 IS 当 OOS；未因观测调整假设或阈值。
- 证据：H1 registry（`alpha_lifecycle.db` 6 events）、H01–H05 builtin 定义（`hypothesis_registry.py`）、phase13 状态 JSON（NOT_READY，33/630）、phase10/13 panel IC（66 行 + 3 次 dry-run）、`market_data_cache`（funding/OI 仅单标的瞬时）、`news_archive.db`（标题无 sentiment 序列）、`ohlcv_history*.db`（4h spot 19 symbols）、`claim_evidence/oos_split/cycle_boundary/claim_guards` 门槛。
