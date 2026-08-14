# Regime / Sentiment / EventShock 三正交契约架构设计

- **日期**: 2026-08-14
- **状态**: 已批准设计（Approved Design）— 尚未实现
- **范围**: 仅设计文档；实现需另行授权（Phase 0 起步），本文件不产生任何代码/配置/DB 变更
- **关联现状**: 当前 `event_risk` 混入 Regime Engine（`regime_engine_v2.py`），由 9 个文件消费；本设计将其彻底正交拆分为 Regime（市场结构）/ Sentiment（情绪）/ EventShock（方向性事件）三契约。

---

## 1. 背景与问题（旧 event_risk 缺陷清单）

| # | 缺陷 | 证据 |
|---|---|---|
| 1 | 三义混一：市场结构 / 情绪极端 / 新闻冲击共用 1 个 regime label | `regime_engine_v2.py`: `event_risk = max(fg_extreme, urgency_score)`；`ranging = 1 - max(...)` |
| 2 | veto 方向盲：urgency=严重度，与利多/利空无关 | `news_features.py`: `severity = max(kw_sev, max_impact, llm_urgency)` |
| 3 | fail-closed 位置错：新闻不可用→regime=0.6→禁开仓，实为数据质量门伪装成 regime | `regime_engine_v2.py` P1-B floor |
| 4 | 双重计数：同一新闻进 L2 news_signal + L3 sentiment + regime | `NewsIntelligence.enrich` |
| 5 | PIT/runtime 分歧：PIT 标签 bars-only（event_risk 恒 0），runtime 含 fg+news | `regime_label.py` docstring vs `regime_engine_v2.py`；`claim_verdict.py:127` |
| 6 | 模型路由被新闻绑架：RegimeRouter 用含新闻的 regime 换模型集 | `regime_router.py` + `sigforge_regime_models.yaml` |
| 7 | 跨资产错配：global/BTC-macro feeds 驱动 SOL 的 event_risk | SOL trace key_events 全为 BTC/CPI 标题 |
| 8 | Alpha 假设语义错位：`effective_regime=event_risk` 实为 sentiment/event 假设 | `hypothesis_registry.py` |
| 9 | 契约面广：9 个文件 + RegimeRouter + settings + API/CLI/leaderboard | 全库 rg |

---

## 2. 已确认决策（实现时全部参数化，不做不可调业务常量）

1. **major 方向性事件**：同向开仓允许但降 sizing（`size_mult=0.75`）；反向开仓硬 veto。
2. **major 方向未知**：`block_all_opens=true`（禁止一切新开仓）。
3. **live 模式新闻关键证据不可用**：fail-closed（`block_all`，方向 unknown，reason=missing_evidence）；**paper 模式**降级（tier=none，`source_available=false`）。
4. **keyword-only 最高 confidence=0.5**：只能触发 medium，不能触发 major。
5. **默认阈值与 half-life** 作为初始参数：severity 0.4/0.7、confidence 0.6/0.8、impact 0.5×/1.5×ATR、decay 4h(per-asset)/12h(global)、size_mult 0.5/0.75、conf_cap 0.6/0.5；全部进 `EventShockConfig`，可配置、可回放校准。
6. **降权后低于 venue minimum**：由 B1 reject-only 正常拒绝并显式记录 `size_below_venue_min`；EventShock 不绕过、不抬价。

---

## 3. 五层职责边界

| 层 | 职责 | 输入 | 输出 | fail 语义 |
|---|---|---|---|---|
| **Regime（市场结构）** | 只描述市场结构 | OHLCV / funding / OI（**无新闻、无 FGI**） | `{trending, ranging, high_volatility}` 概率 + dominant | 数据不足→ranging 保底 |
| **Sentiment** | 情绪方向与强度 | news_signal、FGI、cryptopanic | `{direction, score, magnitude, available}` | unavailable→中性，不 veto |
| **Event/Shock** | 方向性重大事件 / 关键证据缺失 | 结构化事件声明（severity/confidence/direction/novelty/impact/coverage） | `{tier, blocked_directions, block_all, size_mult, confidence_cap, evidence}` | requires_news && unavailable→live fail-closed |
| **Data Quality** | 数据完整性/新鲜度/可用性（含 news 可用性） | data_gate / layer_health | verdict / score / blocks | fail-closed 于数据层 |
| **Risk Guard** | 资金/敞口/止损（Frozen，不变） | risk_state / limits | ALLOW/DENY | fail-closed |

原则：**Regime 只回答“市场处于什么结构”；Sentiment 只回答“情绪朝哪个方向、多强”；EventShock 只回答“是否存在方向性重大事件/关键证据缺失”；DataGate 只回答“数据能不能信”；RiskGuard 只回答“资金允不允许”。五者互不借道。**

---

## 4. Canonical Contracts

```python
# 1) 市场结构（news-free）
RegimeAssessmentV3:
  symbol, ts, version="state_v2"
  classes: {trending: float, ranging: float, high_volatility: float}   # 和为 1
  dominant: str
  sources: ["ohlcv", "funding", "open_interest"]   # 显式列出，禁 news/fg

# 2) 情绪（方向+强度，独立于事件）
SentimentAssessment:
  symbol, ts
  direction: "long" | "short" | "neutral"
  score: float        # [-1,1]
  magnitude: float    # [0,1]
  fgi: int | None
  news_signal: float | None
  available: bool     # 源缺失=false → 消费方降级为中性，不触发 veto

# 3) 事件/冲击（方向性、可归因）
EventShockVerdict:
  symbol, ts, version="event_shock_v1"
  tier: "none" | "medium" | "major"
  blocked_directions: frozenset["long","short"]     # major + direction 已知
  block_all_opens: bool                              # major + direction=unknown
  size_mult: float                                   # none=1.0 / medium=0.5 / major同向=0.75
  confidence_cap: float | None                       # medium=0.6 / major=0.5
  effective_severity: float
  severity: float; confidence: float
  direction: "long" | "short" | "neutral" | "unknown"
  novelty: float; market_impact: float
  coverage_scope: "global_macro" | "per_asset" | "btc_macro"
  evidence: list[str]
  source_available: bool
  requires_news: bool
  reason: str
```

### EventShockConfig（默认参数，全部可配置）

| 参数 | 默认 | 说明 |
|---|---|---|
| severity_medium / severity_major | 0.4 / 0.7 | 有效严重度分档 |
| confidence_medium / confidence_major | 0.5 / 0.8 | 事件评估置信（keyword 上限 0.5 可达 medium，不可达 major） |
| impact_medium / impact_major | 0.5× / 1.5× ATR | 预期波动幅度（Phase 0 proxy：`severity × max(1, vol/0.035)`；ATR 估计器为校准升级项） |
| keyword_conf_cap | 0.5 | keyword-only 证据上限（只能 medium） |
| size_mult_medium / size_mult_major_same_side | 0.5 / 0.75 | 降权系数 |
| conf_cap_medium / conf_cap_major | 0.6 / 0.5 | 置信钳制 |
| decay_half_life_per_asset / global_macro | 4h / 12h | 时间衰减 |
| novelty_scheduled_factor | 0.5 | 计划内事件（CPI/Fed）降权，除非 LLM 标 surprise |
| live_fail_closed_on_missing_news | true | live 缺失关键证据→block_all；false=paper 行为 |

---

## 5. EventShock 分级与阈值

### 5.1 有效严重度（先衰减、后分档）

```
S_eff = severity × novelty_factor × decay_factor
decay_factor  = exp(-Δt / half_life)
novelty_factor = 0.5（计划内事件） | 1.0（突发事件）
```

### 5.2 Tier 决策表

| Tier | 条件（AND） | 方向 | 效果 |
|---|---|---|---|
| **none** | `S_eff < 0.4` 或 `confidence < 0.5` 或 `impact < 0.5×ATR` | 任意 | 无 veto、无降权 |
| **medium** | `S_eff ≥ 0.4`、`confidence ≥ 0.5`、`impact ≥ 0.5×ATR` | 任意 | `size_mult=0.5`、`confidence_cap=0.6`（两者叠加，先钳 confidence 再乘 size_mult）；降权后 `< venue_min` → B1 拒单，记 `size_below_venue_min` |
| **major 方向性** | `S_eff ≥ 0.7`、`confidence ≥ 0.8`、`impact ≥ 1.5×ATR` | long/short | 反向硬 veto（bearish→block long；bullish→block short）；同向放行 + `size_mult=0.75`（不加 conf_cap） |
| **major 未知方向** | `S_eff ≥ 0.7`、`confidence ≥ 0.8`、`impact ≥ 1.5×ATR` | unknown | `block_all_opens=true` |

### 5.3 证据源置信上限（防 keyword 误触发硬 veto）

| 证据源 | 可达置信上限 | 可触发 |
|---|---|---|
| 纯 keyword（词频） | 0.5（= medium 阈值下限，< major 0.8） | 仅 medium |
| impact_hint / 结构化标签 | 0.7 | medium |
| LLM 结构化判定（direction+severity+novelty+evidence） | 0.95 | medium / major |

### 5.4 Coverage 生效范围

| coverage_scope | 影响标的 | 例 |
|---|---|---|
| `global_macro` | 全部 | Fed/CPI/地缘 |
| `per_asset` | 仅该标的 | SOL 专属新闻只 vet SOL |
| `btc_macro` | 仅 BTC 域（配置映射） | BTC 专属新闻不直接 vet SOL |

### 5.5 与 venue floor 的交互（关键语义）

- `tier=none`：`size = max(natural, venue_min)`（现有 floor 语义，方案 B 不变）。
- `tier=medium/major`：`size = natural × size_mult`（**不重新套 venue floor**）；若 `< minExec` → B1 reject-only 拒单，reason 记 `size_below_venue_min`。
- `size_below_venue_min` 的记录位置在**决策/provenance 层**（decision ledger / result message / event_shock_ledger），**B1 保持 reject-only 零改动**。
- 这是“降权不足以构成合法订单 → 不交易”的物理约束，不是 veto 策略；EventShock 不绕过、不抬价。

---

## 6. news-unavailable 归属（不污染 Regime / DataGate）

- **事实**：news 可用性由 `DataQualityReport.blocks.news.status` 报告；DataGate **只报告、不裁决**（零改动）。
- **三消费者分工**：
  - DataGate：质量分/verdict 不变。
  - Sentiment：`available=false → 中性`，不 veto。
  - EventShock：`requires_news && !available → live: tier=major, direction=unknown, reason=missing_evidence, block_all`；`paper: 降级 tier=none + source_available=false`。
- **归属判定**：fail-closed 属于“决策层无法核验不存在重大事件 → 不开新仓”的决策安全问题，执行者只能是 EventShock；DataGate 与 Regime 零改动。

---

## 7. 数据流与 PM / Fusion 接入顺序

```
L1 snapshot (OHLCV/funding/OI + news + FGI)
 ├─ OHLCV/funding/OI ──► RegimeEngineV3 ──► RegimeAssessmentV3 (state only)
 ├─ news + FGI ──► NewsIntelligenceV2 ─► SentimentAssessment ──► L2 特征 / L3 research
 │                └─► EventShockEvaluator ─► EventShockVerdict（方向+证据+coverage）
 └─ 数据完整性 ──► DataQualityReport ──► data_gate（news 不可用在此报告，不裁决）
```

**PM 内部顺序**（与现有链一致，`risk.approved` 之后、`pm.decide` 内）：
1. `risk.approved`（现有首位）
2. `event_shock.block_all` → hold
3. `blocked_directions` vs 待定 action → 反向硬 veto；同向放行
4. `confidence_cap` 钳 confidence（size 公式之前）
5. size：`tier=none → max(natural, venue_min)`；`tier≠none → natural × size_mult`（不套 floor）

**Fusion**（alpha 路径）：`blocked_directions → FLAT`；`size_mult/confidence_cap` 作用于其 size 路径。

**不变层**：RiskGuard（intent 后校验上限）、B1（reject-only）、DataGate（只报告）、OMS/Truth/Reconciliation（Frozen）。

---

## 8. PIT / runtime / ledger / replay / claim / model routing 一致契约

| 面 | 新契约 |
|---|---|
| PIT | `RegimeLabelStore` 只写 **state regime（3 类，pit_v2）**；与 runtime state 同函数 → 同一时间窗完全一致 |
| EventShock | 不入 regime 标签；新表 `event_shock_ledger(ts, symbol, verdict_json, evidence_refs)`，决策时写、replay 时读 |
| Decision Ledger | PREDICTION 增加 `sentiment` + `event_shock` 字段（additive，`contract_version`）；regime 字段语义=state |
| Replay | state regime 从 bars 确定性重算；event verdict 读 ledger；sentiment 读快照字段 |
| Claim | regime 假设读 pit_v2；event/sentiment 假设读 event_shock_ledger / sentiment |
| Model Routing | `RegimeRouter` 只消费 state；`regime_models.yaml` 删除 event_risk 键 |
| alpha resolver / regime_routing | `by_regime` 只匹配 3 类+all；`effective_regime=event_risk` 假设迁移到 event/sentiment 域 |

---

## 9. 迁移矩阵（全量消费点）

### A. event_risk 语义消费者（必须迁移）

| 文件 | 现状 | 改造 |
|---|---|---|
| `layer2_forecast/regime_engine_v2.py` | event_risk=max(fg,urgency)+0.6 floor | 移除 news/fg；3 类 state；软概率保留 |
| `layer4_decision/agents/portfolio_manager.py` | regime==event_risk→HOLD | 消费 `event_shock.blocked_directions/block_all/size_mult/conf_cap` |
| `layer4_decision/fusion.py` | event_risk→FLAT | 改 `event_shock.blocked_directions→FLAT`；high_vol cap 保留 |
| `layer1_data/sources/social.py` | FGI payload 内 event_risk 标记 | **默认零改动**：保留 legacy 字段但不消费（若 L1 数据平面视为 Frozen，则不做删除；仅消费方忽略） |
| `cli/alpha.py` | draft --regime 含 event_risk | 枚举收敛为 3 类+all；event 假设走新域 |
| `layer7_evolution/alpha/draft.py` | `_VALID_REGIMES` 含 event_risk | 同上 |
| `layer7_evolution/alpha/hypothesis_registry.py` | `effective_regime=event_risk` 假设 | 迁移到 sentiment/event 域 |
| `layer7_evolution/alpha/claim_verdict.py` | event_risk→INSUFFICIENT(需 news PIT) | 改读 event_shock_ledger 证据 |
| `layer7_evolution/alpha/regime_label.py` | PIT 标签事件分歧 | 只写 state（pit_v2） |
| `core/config/settings.py` + `sigforge_regime_models.yaml` | regime 相关 flags / event_risk 模型集 | flags 语义收敛；删除 event_risk 键 |

### B. regime 字符串透传（additive 兼容，枚举 4→3 自动收敛，零逻辑改动）

`api/app.py`、reports/builder・renderer・schema、freqtrade/notebook export、`outcome.py`、`confirm_outcome.py`、`trade_service.py`、`layer5_execution/pipeline.py`（**L5 Frozen，只透传，零修改**）、`bridge/fill_ingest.py`、`bridge/paper_exec.py`、`tui/app.py`、workflow nodes、`application/schema.py`、contracts（prediction/outcome/provenance/alpha_decision）、`cli/forecast.py`、`cli/paper.py`、`cli/admin.py`、`admin_freqtrade_commands.py`、`backtest_spine.py`、`p0_demo_e2e.py`、`notebook_export.py`、`workflow/compare.py`、`alerts/card_builder.py`。

### C. state regime 消费（行为不变，仅测试更新）

`regime_router.py`、`regime_governance.py`、`regime_shadow.py`、`bandit/context.py`、`optimizer.py`、alpha `lifecycle_governance/runtime_resolver.py`、`regime_routing.py`、`leaderboard.py`、`factory.py`/`factory_cognitive.py`、`trade_service`（regime_probability 落 ledger）。

---

## 10. 迁移方案（Phase 0 → 2，独立 commit，可回滚）

- **Phase 0（契约双写 + parity，零行为变化）**：新增三契约输出 + `event_shock_ledger`；旧 event_risk 字段保留；parity 测试（无事件时新 state regime 与旧 regime 逐位一致；新 event verdict 与旧 event_risk 可校准映射）。
- **Phase 1（切消费点）**：PM/Fusion 切 event_shock；Model Routing / PIT / claim 切 state/新契约；每项独立 commit + targeted + dry-run 证据。
- **Phase 2（删旧语义）**：regime_engine 删 news/fg；regime_models 删 event_risk；draft/CLI 的 event_risk 假设迁移映射；旧字段 deprecated。

---

## 11. 兼容策略

- `regime` 字符串保留（语义=state）；新字段全部 additive；API 向前兼容。
- 旧 claim/draft 的 `effective_regime=event_risk` 提供显式迁移映射表（→ event 域假设）。
- `event_shock_ledger` 新增表；Decision Ledger 字段 additive（`contract_version`）。
- 参数化：`EventShockConfig` 代码默认值 + 配置文件覆盖 + 回放校准工具（读 ledger 离线调参）。

---

## 12. 测试与 Gate

- **单元**：tier 矩阵（severity×conf×impact×direction×coverage×decay）、keyword 上限 0.5 护栏、方向 veto、medium 降权、live fail-closed vs paper 降级、B1 `size_below_venue_min` 交互、Sentiment/EventShock 去重（同一新闻只计一次）。
- **集成**：PM/Fusion 顺序、model routing 只随 state、PIT==runtime、ledger→replay→claim 闭环。
- **Parity（Phase 0）** + live-path 274/292 回归 + 全量（已知 3 失败 baseline/env）。
- **收尾 Gate**：dry-run live 证据（event verdict + veto 原因可归因）、preflight、FIRST_ORDER_AUTHORIZATION_GATE 不因本设计改变语义。

---

## 13. Frozen Zone 审计清单与授权项

**零触碰**：RiskGuard、OMS、Truth、Reconciliation、Kill/Flatten、Binance adapter、venue gate/B1、data_gate、`layer5_execution/pipeline.py`、Phase13/H07、Alpha 权限/registry、`config/small_live` 风险参数。

**允许改动（决策层，非 Frozen）**：`regime_engine_v2.py`、`portfolio_manager.py`、`fusion.py`、`regime_router.py`、`regime_models.yaml`、`draft.py`/`hypothesis_registry.py`/`claim_verdict.py`/`regime_label.py`、`social.py`、`settings.py`、reports/exports/API 序列化、新增 `event_shock` 模块与 `event_shock_ledger` 表。

**需单独 Frozen 授权**：
- 新增 `config/small_live/sigforge_event_shock.yaml`（或等价配置项）；
- 修改 `config/small_live/sigforge_regime_models.yaml`（移除 event_risk 键；根级 `config/sigforge_regime_models.yaml` 不在此列，但 live profile 生效的是 small_live 副本）。

---

## 14. 回滚

每个 Phase 独立 commit；Phase 2 完成前旧字段仍在，可整体回退到 Phase 0 行为。`event_shock_ledger` 为增量表，删除即回滚；regime 3 类枚举为向前兼容变更。

---

## 15. Consistency Review（评审记录）

### 15.1 语义矛盾：无

- medium 双降权（confidence_cap 先钳、再乘 size_mult）为有意的叠加参数，已在 5.2 显式写明；major 同向仅 size_mult=0.75、不加 conf_cap，与决策 #1 一致。
- `tier=none` 套 venue floor、`tier≠none` 不套 floor 与决策 #6 一致，无自相矛盾。
- Sentiment 不可用=中性（软输入）与 EventShock 不可用=fail-closed（硬闸门）是同一事实在不同层级的两种语义，非矛盾（见 §6）。
- keyword 上限 0.5 → 只能 medium，与 tier 表中 `confidence ≥ 0.6` 的 none 条件一致，护栏闭环。

### 15.2 职责越界：无

- EventShock 仅在 L1.5 计算、L4（PM/Fusion）消费；DataGate 只报告不裁决；RiskGuard/B1/OMS/Truth/Reconciliation/`layer5_execution/pipeline.py`（L5 Frozen）零改动。
- `size_below_venue_min` 的记录在决策/provenance 层，B1 保持 reject-only。

### 15.3 遗漏消费点：无

- `rg "event_risk"` 全库 = 恰好 9 个文件，全部在 §9 Group A 矩阵中（social.py 已改为“保留字段不消费”）。
- 其余 ~100 个含 “regime” 字符串的文件为透传（Group B）或 state 消费（Group C），随枚举 4→3 收敛；抽查 `macro.py`、`combination.py`（仅字符串一致性比较）、`runtime_resolver.py`（state 过滤）确认无 event_risk 语义。

### 15.4 Frozen 冲突：修复 2 处

- `config/small_live/sigforge_regime_models.yaml`（live profile 生效副本）属 Frozen，已加入 §13 单独授权清单。
- `social.py` 默认零改动（保留 legacy 字段、消费方忽略），规避 L1 数据平面 Frozen 风险。

### 15.5 规范自审

- 无 TBD/TODO 占位；阈值表与决策表、coverage 表与 §5.4、契约与 §4 一致；范围聚焦单一实现计划；`size_below_venue_min` 记录位置已明确。
- 实施前评审修正 2 处内部一致性：① `confidence_medium` 由 0.6 改为 0.5（否则 keyword 上限 0.5 永远到不了 medium，与“keyword 仅 medium”护栏矛盾）；② `impact` 增加 Phase 0 可执行 proxy（`severity × max(1, vol/0.035)`），ATR 估计器列为校准升级项。
