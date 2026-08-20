# Strategy Engine 2.0 — First-Principles Baseline

Date: 2026-08-20
HEAD: ea63b54
Scope: read-only audit before Strategy Engine 2.0 implementation.

## 1. Current production call graph (real, traced)

```
TradeService.trade
  -> run_candidate_selection (Universe -> Discovery -> CandidateOpportunity)   # observational
  -> AnalyzeService.analyze
       -> run_forecast (heuristic/structural/ml-direction/kronos) -> Forecast
       -> L4 DecisionOrchestrator
            -> analysts (technical/flow/macro/sentiment + JSON council)
            -> detect_regime + compute_dual_brain(forecast, scenario)
            -> PortfolioManagerAgent.decide(reports, debate, risk, regime, ...)
                 weighted_score = sum(bias * regime_weight * confidence * calibration_scale)
                 action = open_long / open_short / hold  (threshold ~0.12)
                 position_size = min(max_position_pct, 0.03 + 0.02*confidence)
                 stop_loss_pct / take_profit_pct = ATR-based
                 leverage = 1  (hard-coded)
            -> TradeIntentBuilder.build(TradeDecision)
                 intent_type = map(action)
                 entry = EntrySpec(type="limit", price=snapshot_close, size_pct_equity=position_size)
                 exit = ExitSpec(stop_loss_pct, take_profit_pct)
                 leverage = decision.leverage
                 prediction_ref / signal_ref / alpha_ref = None (normal path)
  -> candidate recommendation / preflight / authorization (observational; blocks live when no certified candidate)
  -> pipeline.propose(TradeIntent)  # Risk -> Safety -> PendingApproval(HITL)
  -> confirm_and_execute -> OMS -> exchange
```

## 2. Authority map

| Decision | Current real authority | Correct? |
|---|---|---|
| direction | PortfolioManagerAgent weighted analyst score (technical/flow/macro/sentiment/council) | NO (heuristic/LLM) |
| expected return | ForecastEngine.forecast_return (observational; not used in direction) | NO |
| edge | AlphaGate.expected_edge (rejects <8bps, observational) | PARTIAL |
| candidate | opportunity_service (None; not certified) | N/A |
| recommendation | recommend_first_order_candidate (None) | N/A |
| entry (type/price) | TradeIntentBuilder: limit @ snapshot close | PARTIAL |
| stop / take profit | PM ATR-based (best-effort submit) | PARTIAL |
| exit | SL/TP + Protector + EmergencyFlatten; no reversal/time-stop | INCOMPLETE |
| size | compute_order_amount(equity, size_pct, price, leverage) | NO (naive) |
| leverage | TradeDecision.leverage = 1 (hard-coded) | PARTIAL |
| maximum loss | RiskEngine max_position_pct/stop/max_daily_loss (unleveraged->now leverage-aware) | PARTIAL |
| holding period | None | MISSING |

## 3. Gates (current)

- AlphaGate: min expected edge 8 bps (soak_demo) / 22 bps production contract (CI lower).
- Certification: ci_low_bps >= 22 (net edge CI lower), plus promotion/lifecycle/admission.
- Candidate mainline: normal live requires certified candidate else BLOCKED.
- Risk: max_position_pct=8%, max_risk_per_trade=1.5%, max_daily_loss=3%, max_drawdown=10%, max_leverage=3, capital band 100-200.
- Safety/HITL: live OPEN must HITL; auto_confirm_modes=[]; force_open=false.
- OMS/Truth/Reconciliation: fill price + fee now recorded from venue truth; unresolved fill fail-closed.

## 4. Frozen Zone (current)

```
src/sigforge/layer5_execution/**
src/sigforge/application/hitl_gate.py
```
(includes OMS/pipeline/exchange/risk/safety/truth/recovery; approved for correctness fixes only)

## 5. Known findings

### P0
- None open (execution-truth fill/fee + leverage-limit bugs already fixed in 2b21867/ef22bf1/ea63b54).

### P1
- Direction authority is unvalidated heuristic/LLM analyst vote (not statistically validated alpha).
- Position sizing is fixed-fraction + leverage; ignores volatility/stop/edge/liquidity/correlation/max-loss.
- No exit state machine; SL/TP best-effort; missing signal-reversal/time-stop/max-holding/volatility-exit.
- ml-direction has no proven net alpha (purged OOS negative) + confirmed lookahead leakage (purge_gap=0).
- Cost model incomplete: spread/slippage/funding are estimates; not a shared canonical live/offline model.

### P2
- Horizon/execution mismatch: model predicts 6/12/24h, execution is limit@close / seconds-scale.
- LONG/SHORT asymmetry unverified; probability calibration unverified.
- native_alpha_projection still records alpha_bps=0 for probe/force-open (no attribution).
- Trading fee was 0 in projection (fixed); spread/slippage still not in realized TCA.

### P3
- funding/OI intermittent timeouts (proxy).
- L6 memory embedding disabled warning.
- leftover docs/incident-log noise.

## 6. Data flow

Binance OHLCV/funding/OI -> MarketDataHub -> Snapshot -> Feature (ohlcv/extended) -> Forecast -> Research/Scenario -> L4 decision.

## 7. State flow

Repository positions: open/closed; PendingApproval: pending/confirmed/rejected/expired; OMS orders: created/accepted/submitted/filled/rejected; no explicit PositionManager state machine (FLAT/ENTRY_PENDING/OPEN/EXIT_PENDING/CLOSED missing).

## 8. Money flow

equity -> intent.size_pct -> compute_order_amount -> notional -> exchange order -> fill (price+fee) -> position -> close -> realized_pnl -> balance.

## 9. Strategy decision flow

analyst votes -> weighted score -> PM action/size/sl/tp/leverage=1 -> TradeIntent -> Risk -> HITL -> OMS.

## 10. Execution flow

pipeline.propose (protector+risk) -> PendingApproval -> confirm_and_execute (risk post + OMS) -> exchange -> fill -> OMS.record_fill (price+fee) -> Truth/reconciliation.

## 11. Feedback flow

fill -> native_alpha_projection (live_alpha alpha_bps) -> evaluation ledger -> bandit/evolution (weak; alpha_bps=0 for probes).

## 12. NOT_CONNECTED / DEAD / PLACEHOLDER

- candidate / recommendation / certification: observational only; do not produce direction/size.
- ml-direction.direction_prob: only dual_brain divergence gate + calibration_scale; not direction.
- expected edge / expected cost / net edge / CI / regime / holding horizon / model_version / feature_version / candidate_id / evidence_id: absent from TradeIntent.
- PortfolioManagerAgent (direction authority) should be retired under Strategy Engine 2.0.
- force_open / first-live-probe: operational only, not strategy authority.
- alpha_bps=0 projection: no attribution.

## 13. Strategy Engine 2.0 target (to be implemented next phase)

See approved plan: single StrategyEngine authority + canonical cost model + research/alpha pipeline + risk-budget sizing + leverage engine + PositionManager state machine + exit engine + portfolio risk + attribution + promotion ladder + explainability.
