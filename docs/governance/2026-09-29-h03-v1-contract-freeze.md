# H03 v1 Research Contract Freeze

> **Type:** Research contract freeze (operator-authorized)
> **Date (UTC):** 2026-09-29
> **Status:** **FROZEN**
> **Scope:** Research contract text only. No code, no data, no provenance created.
> **Precedence:** unchanged — Accepted ADR > constitution > development constitution
> > roadmap > prior H03 audits > this document.
> **Schema note:** 沿用仓库既有 governance-decision 命名与格式约定
> (`docs/governance/YYYY-MM-DD-<slug>-decision.md`)；本文为 contract-freeze
> 变体，未发明第二套格式。

---

## 1. H03 v1 Research Question

SOLUSDT / Binance Futures / USDT-margined perpetual / 1h 的预先定义
Trending Regime 中，SMA20 与 SMA50 的事件性交叉，是否对未来 9 个 1h bars
的价格收益具有方向一致、可复现的预测能力？Long 与 Short 独立考察。

非目标：production strategy、execution proof、profitability guarantee、
certification proof、production authorization、TradeIntent、OMS、订单。

## 2. Frozen Contract

```text
hypothesis_id = H03
research_contract = H03-v1
asset = SOLUSDT
venue = Binance
market = Futures
contract = USDT-margined perpetual
timeframe = 1h
price_field = close
fast = SMA20 (closed 1h bars)
slow = SMA50 (closed 1h bars)
LONG event  = fast[t-1] <= slow[t-1] AND fast[t] > slow[t]
SHORT event = fast[t-1] >= slow[t-1] AND fast[t] < slow[t]
semantics = EVENT (STATE historically only, not reusable)
direction = LONG + SHORT (independent, never merged, no sign-negation substitute)
regime = Trending (V3: vol>0.035 high_volatility; |20d mom|>0.02 trending; else ranging)
regime_source = label_regime_from_bars (PIT-safe; NOT RegimeEngineV3.assess nowcast)
signal_ts = crossover bar (open-ms identifier, OHLCV convention)
label_ts  = same cutoff, label(ts) = f(data[:ts])
entry_ts  = first usable bar AFTER signal bar
forward   = from entry_ts (signal-bar-close start forbidden)
horizon   = 9 bars = 9h measurement window (NOT a production holding period)
```

## 3. Temporal / PIT Contract

signal_ts、label_ts、entry_ts 三独立语义；forward 不得含 signal bar 内收益；
regime label 不得使用未来 candle/return/volatility/regime。

## 4. Direction Contract

LONG/SHORT 各为独立测量子集 → 各自独立 AlphaEvidence →
各自独立既有 EvidenceIdentityV1 指纹。方向可记于既有自由 `provenance`
dict，但身份分离靠“两身份”而非隐藏字段。Claim/Qualification 的方向分读
为未来接线事项，不在本轮。

## 5. Horizon Contract

forward_horizon = 9 bars locked. 9 bars 是研究度量窗；
≠ production holding period ≠ position duration ≠ trading recommendation。

## 6. Historical Boundary (governance fact)

`50ce0726`、`96876b6f` 及此前一切 H03 canonical measurement/evidence
artifacts：**HISTORICAL ONLY**，保留、不删、不改。不得成为 v1 Evidence /
Claim / Qualification / Candidate / Certification。Mismatch 记录：
BTC≠SOL、Spot≠Futures、STATE≠EVENT、Long-only≠Long+Short、
horizon 6≠9、regime/data contract≠v1。

## 7. Identity Boundary

H03 registry identity 保留（backlog，不变）。H03 v1 为新 Research Contract
identity；历史 artifacts 保持 immutable historical identity。不新增任何
identity namespace；不新增 hypothesis version framework（沿用 run 级身份链区分）。

## 8. Market Identity Convention (documentation requirement, no schema change)

复用既有 `dataset_ref` 字符串约定（实测先例：
`binance-spot-btcusdt-1h-<start>-<end>`）。v1 要求：
`binance-futures-solusdt-1h-<start>-<end>`。schema 不动；
spot/futures/perpetual 不得混用同一 ref 前缀。

## 9. Production Boundary

H03 v1 终点止于 Research→Evidence→Claim→Qualification→Candidate→
Certification 既有链；生产资格唯一由 Production Strategy Authority 定夺。
H03/SOLUSDT/SMA/Trending/Long/Short 在 StrategyDecision/TradeIntent/OMS/
Execution 零引用（已验证）。阈值（认证三阈值等）零改动。

## 10. Lifecycle / Provenance (post-freeze facts)

H03 lifecycle = backlog（未变）；Validation = NOT_RUN；
CURRENT H03 v1 PROVENANCE = ABSENT（正确结果，非缺陷）。
Freeze 不产生 cycle/validation/evidence/claim provenance。

## 11. Known Implementation Notes (for Implementation Preflight, not this round)

1. 事件 producer 缺失（experiments lane 仅语义参考）。
2. SOL 期货 1h 物化缺失；trending 标签该窗口数据缺失。
3. 方向分读在 Claim/Qualification 层待接线。
4. 通用 MA 能力建议走通用化路线，禁 H03-specific patch（除 v1 文本本身）。
5. 旧 run 永不转正。

## 12. Freeze Record

```text
FROZEN AT HEAD = 49c0181
ARTIFACT = docs/governance/2026-09-29-h03-v1-contract-freeze.md (this file)
CODE DIFF = none
DB DIFF = none
RESEARCH ARTIFACTS = untouched
LIFECYCLE = backlog (unchanged)
PROVENANCE = ABSENT (correct)
NEXT GATE = IMPLEMENTATION PREFLIGHT (requires separate authorization)
```

---

## 13. SEMANTIC AMENDMENT (operator-approved, 2026-09-29)

### ORIGINAL FROZEN TEXT (superseded, preserved for traceability)

```text
regime = Trending (V3: vol>0.035 high_volatility; |20d mom|>0.02 trending; else ranging)
```

Status of the old text: **UNATTESTED / SUPERSEDED**. Audit proved `20d`
(480-bar) has no repository source; the wired V3 producer implements an
MA-gap rule structurally mutex with crossover events (0/184 trending).

### SEMANTIC AMENDMENT (effective)

```text
Trending = PIT momentum regime
  timeframe = 1h
  regime_lookback = 25 bars (= 25 hours; lookback only, not horizon/holding/execution)
  trending iff abs(close[t] / close[t-25] - 1) > 0.02
  label(t) = f(data[:t]); fewer than 26 closes -> NO LABEL (strict, no fallback)
  implementation: generic pit_momentum_trending (parameterized lookback/threshold),
  never RegimeEngineV3.assess for H03 labels
```

### EFFECTIVE SEMANTICS

All other frozen items unchanged: asset/venue/contract/timeframe/price,
SMA20/50, EVENT long/short, direction independence, signal/label/entry
separation, entry-based forward, horizon=9 (measurement only), dual evidence
identities, historical boundary, production boundary, no new namespaces.

### AMENDMENT PROVENANCE

- Basis: H03 v1 SEMANTIC AMENDMENT — HUMAN APPROVED (operator decision).
- Descriptive reference (not evidence): 25-bar rule yields 91/184 trending
  (Long 42 / Short 49) on the materialized SOLUSDT futures 1h dataset.
- Old runs remain HISTORICAL ONLY. No lifecycle/provenance created by this text.
