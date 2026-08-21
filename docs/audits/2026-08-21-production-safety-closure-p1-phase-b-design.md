# Production Safety Closure Wave P1 — Phase B Design

Date: 2026-08-21
Baseline HEAD: e936e2f
Phase A findings: G1/G2/G3/G8/G13 all open; candidate gate flag-gated (default
False); risk-budget/leverage/position-lifecycle modules exist but unwired.

This document is a DESIGN ONLY. No code was modified.

## A. Current authority graph (verified in Phase A)

```
TradeService.trade
 ├─ [flag universe_to_candidate_v0 (default False)] run_candidate_selection
 ├─ AnalyzeService.analyze -> L4 council/PM -> intent (+ size_pct_equity from L4)
 ├─ [if selection not None] candidate bind -> authorize -> candidate_mainline_blocks_execution
 ├─ normal_live_requires_candidate_selection (mode=="live" only)
 ├─ force_open -> _force_open_intent (exempts both gates)
 ├─ venue_gate -> risk pre_check -> HITL -> confirm_and_execute
 └─ layer5: RiskGuard.pre -> PositionSizer(equity_pct_v0: equity*size_pct*leverage)
      -> RiskGuard.post -> OMS -> fill -> truth
      -> Protector.run_once (SL/TP/trailing/close) / SafetyFlatten (reduce-only)
```

Problems: candidate authority conditional on a flag and on mode; legacy L4 owns
intent and size_pct; sizing formula is equity-pct; exits are split across
pipeline/protector/flatten with no single lifecycle owner; force_open bypasses
candidate authority; TCA attribution ignores recorded slippage and leaves spread
implicit.

## B. Target authority graph

```
NO CANDIDATE -> NO INTENT -> NO ORDER -> NO POSITION

Certified Candidate -> StrategyDecision (direction/stop/risk_pct/edge)
  -> RiskGuard.pre
  -> Risk-Budget Sizing (single authority)
  -> LeverageEngine constraint (leverage never drives size)
  -> OrderIntent -> HITL -> OMS -> Fill -> Truth
  -> PositionManager (single lifecycle owner) -> OPEN
  -> Exit triggers (SL/TP/trailing/time/reversal/volatility/risk/emergency)
       -> PositionManager.request_exit -> EXIT_PRIORITY arbitration
       -> one reduce-only close (OMS.execute_reduce_only_close)
  -> Reconciliation (OMS/exchange truth vs local) -> fail-closed on mismatch
  -> TCA/Attribution (expected vs realized, UNKNOWN explicit)
```

Single owner per object:

| object | sole owner |
|---|---|
| Candidate | CandidateAuthority (unconditional gate) |
| Decision | StrategyEngine (direction/stop/risk_pct/horizon) |
| Risk | RiskGuard + RiskRules (veto only) |
| Sizing | layer5 Risk-Budget Sizer (`risk_budget_position_size`) |
| OrderIntent | StrategyEngine decision -> intent adapter |
| OMS | OMS (order lifecycle + ledger) |
| Position | PositionManager |
| Exit | PositionManager (arbitration + dispatch) |
| Reconciliation | Truth/Reconciliation service |
| TCA | TCA/Attribution module |
| Safety | SafetyGate / EmergencyFlatten (highest veto) |

Forbidden dual authorities: legacy L4/PM intent, LLM vote direction, heuristic
direction, force_open-as-normal, Protector-owned lifecycle state, second sizer.

## C. Gap designs

### C1. G3 — Candidate Authority (unconditional)

1. Remove the `universe_to_candidate_v0` conditional from `TradeService.trade`.
   Candidate resolution is always attempted; its result is always required.
2. `resolve_certified_candidate(symbol, horizon)` -> certified candidate or None.
   Runs before AnalyzeService; if None, `trade()` returns a blocked result with
   reason `NO_CERTIFIED_CANDIDATE` and records it in the decision ledger.
   Nothing is proposed, no intent is consumed from L4.
3. NO-CANDIDATE fail-closed applies to ALL modes (live/testnet/demo/soak/paper)
   with zero reliance on `mode`.
4. Legacy L4/PM is demoted to advisory/shadow: its output may be logged but can
   never become the TradeIntent that reaches the pipeline. When a certified
   candidate exists, the intent comes from StrategyEngine via the existing
   intent adapter.
5. `force_open` is removed from the normal trade path (see G13).
6. No "default flag on" trick: the conditional is deleted, not flipped.

### C2. G1 — Risk-Budget Sizing (single authority)

Math contract (reuse `risk_budget_position_size`):

```
risk_budget = equity * risk_budget_pct
base_notional = risk_budget / stop_distance_pct        # stop-out loses risk_budget
final_notional = min(base_notional, volatility_cap, liquidity_cap,
                     max_position, max_loss, portfolio_exposure_cap,
                     leverage_cap = equity * allowed_leverage)
quantity = final_notional / price
effective_leverage = final_notional / equity
```

- `stop_distance_pct` and `risk_budget_pct` are OWNED by StrategyDecision
  (entry thesis), validated by RiskGuard, and only then fed to the sizer.
- Leverage is a constraint: `allowed_leverage` comes from
  `LeverageEngine.safe_max_leverage(stop_distance, maintenance_rate,
  liquidation_buffer)` capped by governance max; leverage never scales size.
- Single sizing authority: layer5 sizer. `equity_pct_v0` is removed from the
  normal production path (kept only behind an explicit backtest-only flag that
  normal runtime never sets).
- Fail-closed: equity<=0, risk_pct<=0, stop<=0, price<=0, any UNKNOWN cap ->
  rejected result (already implemented; add portfolio-exposure wiring).
- Reuse: `risk_budget_sizing.py` (inputs already include volatility, liquidity,
  max position/loss/exposure, leverage) and `leverage_engine.py` (evaluate
  margin/liquidation/stress). Changes: PortfolioEngine gains a
  `size_risk_budget` entry that calls `risk_budget_position_size`
  (Frozen Zone, scoped); L4 size_pct source is removed from the normal path.

### C3. G2 — Position & Exit Authority

- `PositionManager` (reuse `position_lifecycle.py`) is the single lifecycle
  owner: FLAT -> ENTRY_PENDING -> OPEN -> EXIT_PENDING -> CLOSED, with the
  existing transition table and `EXIT_PRIORITY`
  (emergency=0 > liquidation=1 > risk=2 > SL=3 > TP=4 > trailing=5 >
  reversal=6 > volatility=7 > time=8 > max-hold=9).
- Entry: fill truth -> PositionManager records OPEN with entry reason/fill refs.
  Protection registration is mandatory at OPEN (exchange-native SL/TP submitted
  from the existing pipeline path, or risk-exit registered); if protection
  cannot be registered, the position does not transition to OPEN and Safety is
  escalated (reuse `protector_escalation`).
- Exit: every trigger (protector SL/TP/trailing, SafetyFlatten, kill switch,
  time-stop, signal reversal, volatility, risk) calls the single API
  `PositionManager.request_exit(trigger, position_id, reason, ts)`. PositionManager
  arbitrates priority, dedups, validates state (only OPEN -> EXIT_PENDING),
  rejects stale/duplicate/already-closed requests, and dispatches exactly one
  reduce-only close via `OMS.execute_reduce_only_close`.
- Protector/SafetyFlatten/pipeline become executors/triggers, not lifecycle
  owners. SafetyFlatten keeps the highest emergency priority and may bypass the
  manager only through the emergency path, which the manager then records.
- Invariant: every OPEN position has at least one reachable exit path; stale
  exit (position_id mismatch or timestamp older than last state change) is
  rejected; duplicate exit for one position yields one close.
- Restart/recovery: lifecycle state is rebuilt from OMS/exchange truth
  (reconciliation), never from memory; dedup by intent_id/order_id prevents
  duplicate opens.

### C4. G8 — TCA (expected vs realized closure)

- Unified schema `TcaRecord`:
  expected {fee, spread, slippage, impact, funding, precision}
  realized {fee, slippage, funding, spread}
  with per-component `source` and `None` meaning UNKNOWN.
- Realized: `fee_usdt` + `slippage_bps` from fill truth (bridge/store.py
  already records both); funding from the funding ledger; spread = None (no L1
  history; never 0, never high-low proxy).
- Attribution (`trade_attribution.py`) is extended to consume expected and
  realized, adding slippage to the existing fee+funding path. Impact remains an
  explicit documented small-notional assumption (not UNKNOWN-as-zero).
- Extension point: `spread_provider` interface. When real L1 history is
  acquired, fills carry `spread_bps` and UNKNOWN resolves to data; certification
  gates on complete cost, so this is forward-compatible.

### C5. G13 — Operational bypass isolation

- Delete `force_open` from `TradeService.trade` (no fallback). Its only purpose
  was a pre-alpha sample driver; no certified-alpha use exists.
- `scripts/ops/first_live_probe.py`: retain only as an isolated one-shot ops
  tool with a hard governance contract: (a) architecture test asserts
  `application/**` never imports it; (b) run guard requires
  `SIGFORGE_OPS_PROBE=1` + human `APPROVE_LIVE_ORDER` token; (c) single OPEN,
  reduce-only CLOSE, flat verification, full audit; (d) it never writes
  candidate authorization. If the maintainer prefers deletion, deleting the
  script is the fallback recommendation; both are safe.

## D. State machine / invariants

- Position states: FLAT/ENTRY_PENDING/OPEN/EXIT_PENDING/CLOSED (existing table).
- Exit priority: single arbitration (C3).
- Invariants:
  I1 candidate=None -> no TradeIntent created.
  I2 no TradeIntent -> no order submitted.
  I3 no fill -> no position state OPEN.
  I4 OPEN -> at least one protection/exit registered.
  I5 OMS/exchange truth vs local mismatch -> new orders halt + Safety escalate.
  I6 restart/recovery rebuilds state from truth; no duplicate opens (dedup).
  I7 stale intent/order/exit cannot reactivate (expiry + position_id + ts).
  I8 sizing satisfies max loss/stop/leverage/exposure or is rejected.

## E. Module reuse / delete / isolate matrix

| module | action |
|---|---|
| `layer5_execution/risk/risk_budget_sizing.py` | REUSE (single sizing authority) |
| `layer5_execution/risk/leverage_engine.py` | REUSE (leverage constraint) |
| `application/strategy_engine/position_lifecycle.py` | REUSE + wire (lifecycle owner) |
| `application/strategy_engine/engine.py` + `intent_adapter.py` | REUSE (decision -> intent; remove naive notional/leverage=1) |
| `OMS.execute_reduce_only_close` | REUSE (sole exit execution primitive) |
| `protector_escalation.py`, `safety/flatten.py`, `protector.py` | REUSE as executors/triggers; lifecycle decisions move to PositionManager |
| `layer5_execution/portfolio/engine.py` equity_pct_v0 | ISOLATE to backtest-only; not in normal path |
| `TradeService.trade` force_open | DELETE |
| `scripts/ops/first_live_probe.py` | ISOLATE (governance guard + no-import test) or DELETE |
| `layer4_decision` L4/PM intent producer | DEMOTE to advisory/shadow; never normal intent |

## F. Implementation sequence (design only)

1. G3: unconditional candidate gate + NO-CANDIDATE block + decision-ledger record.
2. G3: delete force_open; isolate probe; architecture tests.
3. G1: PortfolioEngine `size_risk_budget` (Frozen Zone, scoped) + remove L4
   size_pct from normal path + leverage constraint wiring.
4. G2: wire PositionManager into fill/exit paths; bridge protector/flatten;
   EXIT_PRIORITY arbitration + stale/duplicate handling.
5. G8: TcaRecord schema + realized slippage/funding + UNKNOWN spread + attribution.
6. Phase D regression + lifecycle/safety simulation + Frozen Zone diff audit.

## G. Verification matrix (Phase C/D must pass)

NO-CANDIDATE; candidate invalid/expired; sizing missing stop; sizing exceeds
risk budget; duplicate order; partial fill; position already closed; competing
exits; stale exit; restart/recovery; reconciliation mismatch; force_open
removed; first_live_probe isolation; expected vs realized TCA; legacy L4/PM
cannot reach execution.

## H. Frozen Zone / Certification / Risk / Safety / HITL diff impact

- Frozen Zone: **minimal edits required and justified**:
  `layer5_execution/portfolio/engine.py` (add `size_risk_budget`), and the
  pipeline/protector exit hook bridging to PositionManager. These are
  correctness/risk/authority-required, done as one separate commit with
  targeted regression + adversarial review, per standing rules. No other
  Frozen Zone files change.
- 22 bps / Certification / Risk / Safety / HITL contracts: unchanged. No
  candidate produced. No Paper/Shadow/Mainnet. No new research.

## I. Residual risks / open decisions

1. Wiring PositionManager into protector/flatten requires either small Frozen
   Zone hooks or an event-bus bridge; the Frozen Zone hook option is
   recommended for true single authority (application-layer-only option
   documented as weaker).
2. `risk_budget_pct` and `stop_distance_pct` have no producer until a certified
   candidate exists; StrategyEngine defaults must be explicit (no silent
   defaults) so the no-alpha path stays NO-TRADE.
3. First-live-probe retention vs deletion is an open product decision; deletion
   is safer and recommended unless an ops requirement appears.
4. Realized spread remains UNKNOWN until L1 history is acquired; certification
   stays blocked on complete cost (unchanged).
5. Legacy L4 demotion touches runtime behavior in non-live modes; a
   shadow-only mode should be verified before removal.

## Decision record

Target invariant: NO CANDIDATE -> NO INTENT -> NO ORDER -> NO POSITION,
enforced unconditionally; single owners per object; legacy authorities
demoted/removed; everything else unchanged. Implementation begins only after
approval of this design.

