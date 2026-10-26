# SigForge L1-L4 Contracts and Naming Migration

> Status: DRAFT | Date: 2026-10-19 | HEAD: 1295d20
> Canonical naming and interface definitions for L1-L4 alignment.
>
> **命名部分已被 `docs/architecture/naming-conventions.md` 取代**：层与分析管线阶段的显示名用中文名
> （市场数据 / 预测 / 假设评估 / 决策委员会），不再写 L1–L4。下面 §2 起的合同定义仍然有效。

## 1. Canonical Layer Names

| Layer | Name | Responsibility |
|-------|------|----------------|
| L1 | DataHub | Market data ingestion, standardization, quality, supply |
| L2 | Forecast | Prediction, feature inference, market state estimation |
| L3 | Hypothesis | Strategy hypothesis formation, evaluation, selection |
| L4 | Council | Decision coordination, conflict resolution, decision output |

Non-layer objects: BinanceService (L1), DecimalPrecisionEngine (infra), GovernanceService (governance), SimulationService (execution), PersistentLedgerService (storage), ResearchService (research), NotificationService (infra), AuditObservabilityService (infra).

## 2. Canonical Contracts

### MarketData (L1 output)

interface MarketData:
  symbol: string (BTCUSDT format)
  timeframe: string (1m|5m|15m|1h|4h|1d)
  klines: KlineBar[]
  contractMeta: EnrichedSymbolMeta
  fetchedAtUtc: string
  qualityStatus: OK | STALE | INSUFFICIENT

### ForecastResult (L2 output)

interface ForecastResult:
  symbol: string
  timeframe: string
  indicators: IndicatorMetrics
  regime: MarketRegimeType
  regimeExplanation: string
  computedAtUtc: string

### MarketRegimeType (canonical enum)

- TRENDING_BULLISH
- TRENDING_BEARISH
- HIGH_VOLATILITY_EXPANSION
- LOW_VOLATILITY_RANGE
- FUNDING_ARBITRAGE

### HypothesisEvaluation (L3 output)

interface HypothesisEvaluation:
  seatId: string
  category: TREND | CARRY | FLOW | RISK
  score: number (-1.0 to 1.0)
  confidence: number (0.0 to 1.0)
  weight: number (sum approx 1.0)
  direction: LONG | SHORT | NEUTRAL
  rationale: string
  signals: Record<string, number or string>

### CouncilDecision (L4 output)

interface CouncilDecision:
  symbol: string
  timeframe: string
  timestampUtc: string
  regime: MarketRegimeType
  evaluations: HypothesisEvaluation[]
  consensusScore: number (-1.0 to 1.0)
  consensusDirection: STRONG_BUY | BUY | HOLD | SELL | STRONG_SELL
  confidence: number
  executionIntent: TradeIntent or undefined

### TradeIntent (canonical)

interface TradeIntent:
  intentId: string
  strategyDecisionId: string or null
  authorizationId: string or null
  symbol: string
  side: BUY | SELL
  orderType: LIMIT | MARKET
  requestedQty: number
  requestedPrice: number
  requestedNotionalUsdt: number
  stopLossPrice: number
  takeProfitPrice: number
  recommendedLeverage: number
  stepSize: string
  tickSize: string
  minNotionalPassed: boolean
  status: PENDING_APPROVAL | APPROVED | REJECTED | EXPIRED | EXECUTING | FILLED | CANCELLED
  createdAtUtc: string
  environment: paper | demo | mainnet
  strategySource: string
  rationale: string

## 3. Naming Migration Rules

### Field renames (snake_case to camelCase)

| Old | New |
|-----|-----|
| intent_id | intentId |
| strategy_decision_id | strategyDecisionId |
| authorization_id | authorizationId |
| requested_qty | requestedQty |
| requested_price | requestedPrice |
| requested_notional_usdt | requestedNotionalUsdt |
| created_at_utc | createdAtUtc |
| timestamp_utc | timestampUtc |
| strategy_identity | strategyIdentity |
| strategy_version | strategyVersion |
| expected_edge_bps | expectedEdgeBps |
| decision_id | decisionId |

### Frontend semantic renames

| Old (frontend) | New (canonical) |
|-----|-----|
| direction (TradeIntent) | side |
| stance (AgentSeat) | direction |
| coinQuantity | requestedQty |
| positionSizeUsdt | requestedNotionalUsdt |
| approvalId | authorizationId |
| trending | TRENDING_BULLISH or TRENDING_BEARISH |
| ranging | LOW_VOLATILITY_RANGE |
| high_volatility | HIGH_VOLATILITY_EXPANSION |
| event_risk | FUNDING_ARBITRAGE |

### Fields to delete from frontend

marginUsdt, positionSizePct, estimatedRiskUsdt, policyVerdict, engine (rule|ml|hybrid).

### Comment label renames

| Old | New | Location |
|-----|-----|----------|
| GOAL 1 | Research Endpoints | src/server/routes/api.ts |
| GOAL 2 | Governance and Simulation Endpoints | src/server/routes/api.ts |
| GOAL 3 | Platform and Model Registry Endpoints | src/server/routes/api.ts |
| L5 OMS | Execution Plane | CognitionPipelineModal.tsx |

## 4. Python Dead Code Deletion List

Delete entirely:
- src/sigforge/layer0_universe/ through layer7_evolution/ (all empty or pycache-only)
- src/sigforge/application/ (17 orphan .py files, all ImportError)
- tests/test_*.py (all ImportError)
- tests/governance/ (Python)

## 5. Compatibility Rules

1. API response fields: map snake_case to camelCase at serialization boundary.
2. WAL ledger: append-only, format unchanged.
3. Existing 74 TS tests are regression baseline.
4. Frontend types become re-exports of server/contracts canonical types.
5. TypeScript compiler guides all required call-site changes.

## 6. Implementation Priority

1. P0: Delete Python dead code (no risk)
2. P1: Unify TradeIntent contract
3. P1: Unify AgentSeat and RegimeType
4. P2: Clean Goal comments
5. P2: Unify symbol format to BTCUSDT
6. P3: Review DEFAULT_SNAPSHOTS hardcoding
