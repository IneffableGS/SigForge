# Module Baseline（M0）

> **Phase:** M0 Architecture Foundation  
> **Date:** 2026-07-18  
> **Scope:** `src/sigforge` module inventory + responsibility / size / duplication baseline  
> **Code changes:** None  

---

## 1. Module Baseline Analysis

### 1.1 Top-level packages (inventory)

| Package | ~LOC (scan) | Assigned plane | One-line responsibility (as-is) |
|---------|-------------|----------------|----------------------------------|
| `layer1_data` | 6537 | Cognition | Market Data Hub + sources |
| `application` | 5667 | Control | Analyze/Trade factory & use cases |
| `cli` | 4975 | Control | `sig-forge` / `sf` commands |
| `layer2_forecast` | 4272 | Cognition | ForecastEngine / models / training |
| `layer4_decision` | 3730 | Cognition | Multi-agent council / supervisor |
| `layer7_evolution` | 3648 | Evolution | Evolution, alpha gates, evaluation |
| `layer5_execution` | 2772 | Policy+Execution | Risk, OMS, pipeline, bridge, exchange, approval |
| `core` | 2351 | Cross-cutting | Config, bus, events, exchange factory, observability |
| `layer2_factor` | 2273 | Cognition | Factor lab |
| `api` | 1079 | Control | FastAPI |
| `workflow` | 1068 | Control | YAML DAG experimental track |
| `intelligence` | 958 | Cognition | News / tools |
| `layer3_research` | 831 | Cognition | ResearchEngine + plugins |
| `persistence` | 598 | Cross-cutting | Event/signal/position stores |
| `layer6_memory` | 535 | Cognition | Memory store |
| `layer0_universe` | 407 | Cognition | Universe service |
| `layer2_graph` | 254 | Cognition | Graph factors |
| `notifications` | 215 | Control | Alert channels |
| `tui` | 189 | Control | Textual dashboard |
| `layer3_scenario` | 177 | Cognition | Scenario engine |
| `contracts` | 129 | Cross-cutting | Intent / execution / position only |
| `audit` | 71 | Cross-cutting | Audit logger |
| `ui` | 8 | Control | Static UI helper |

Root identity: `sigforge` — “seven-layer gated trade intent pipeline” (`__version__ = 0.6.0`).

---

## 2. God Object candidates

| Candidate | Size signal | Why flagged | M0 disposition |
|-----------|-------------|-------------|----------------|
| `application/factory.py` | ~927 lines | Assembles hub, models, research, bus, exchanges, bridges, services | **God assembly** — slim in M2/M3/M5 Orchestrator work; **no change in M0** |
| `application` package | ~5667 LOC | Owns too many plane concerns via imports | Control plane debt |
| `cli` package | ~4975 LOC | Wide surface into layers including execution | Keep CLI; push logic behind ports later |
| `layer5_execution` package | ~2772 LOC | Policy + OMS + Adapter collocated | Split **logically** in M3; no delete/rename in M0 |
| `layer4_decision/orchestrator.py` | ~522 lines | Council pipeline concentration | Acceptable for Cognition; watch growth |
| `layer5_execution/pipeline.py` | ~452 lines | Propose/route/execute aggregation | Policy sequence target in M3 |

**Definition used:** a module that (a) spans multiple planes’ responsibilities and/or (b) is the default place every new feature lands.

---

## 3. Duplicate / overlapping responsibilities

| Concern | Implementations today | Target owner | Conflict |
|---------|----------------------|--------------|----------|
| Risk | L4 `RiskAgent` (soft) + L5 `RiskEngine` (hard) + DataGate/OpsGate/AlphaGate | Policy Risk (+ soft AI advisor) | Soft/hard naming collision |
| Portfolio / sizing | `PortfolioManagerAgent` + `risk/sizing.compute_order_amount` | Portfolio Engine | No first-class engine |
| Alpha | L7 alpha metrics/gates vs Target AlphaAssessment-only engine | Alpha Engine vs Prediction Generation | Assessment mixed with ops gates |
| Signal | `SignalStore`, bridge `signal_intents`, analyst prose | Signal Engine | No `SignalBundle` |
| Replay | EventStore.replay, analysis_trace replay, OHLCV replay-backtest | Decision Replay Engine (M5) | Three different “replay” meanings |
| Plugin registries | research / forecast / data sources / tools / workflow nodes | Plugin Host | GAP-013 |
| Execution truth | OMS positions + SignalBridge DB | OMS only | Dual book risk |

---

## 4. Engine readiness vs Target

| Engine | Baseline readiness | Notes |
|--------|-------------------|-------|
| Data | High | Hub exists |
| Research | High | Engine + plugins |
| Prediction | Medium | ForecastEngine; not Prediction contract/SM |
| Alpha | Low | Fragments only |
| Signal | Low | Store/bridge only |
| AI | Medium | Council + Supervisor; no Runtime/L0–L3 |
| Risk | Medium | Hard engine; not spine Pre→Post with Portfolio |
| Portfolio | **None** | Soft agent only |
| Approval | Medium | ApprovalManager |
| OMS | Medium | Exists; not sole truth; no OrderCommand |
| Execution | Medium | Adapters present; collocated with OMS/Policy |
| Plugin Host | Low | Multi-registry |
| Decision Ledger | Low | Scattered stores |
| Event backbone | Medium | Bus exists; catalog/envelope incomplete |

---

## 5. Module freeze rules (M0)

1. **Do not delete** `layer0`–`layer7`.  
2. **Do not** physically introduce mandatory `engines/*` tree in M0/M1.  
3. **Do not** merge packages to “clean” the SCC in M0.  
4. New code in later phases must declare Target Engine + plane in PR/ADR notes.  
5. Known debt modules (`factory.py`, `layer5_execution` mix, `bridge_paper`) are **tracked**, not refactored here.

---

## 6. Baseline file anchors (critical paths)

| Path | Role |
|------|------|
| `application/factory.py` | App composition |
| `application/trade_service.py` / AnalyzeService in factory | Use cases |
| `layer4_decision/orchestrator.py` | Council |
| `layer4_decision/agents/supervisor.py` | Intent mapping |
| `layer5_execution/pipeline.py` | Propose / route |
| `layer5_execution/oms.py` | Orders |
| `layer5_execution/risk/engine.py` | Hard risk |
| `layer5_execution/bridge/` | Freqtrade/paper bridge |
| `workflow/nodes/bridge_paper.py` | Alternate paper path |
| `contracts/intent.py` | TradeIntent |
| `core/event_bus/inprocess.py` | Bus |
| `core/events/catalog.py` | EventType |

---

## 7. Next measurement points

| When | Measure |
|------|---------|
| M1 Exit | `contracts/` LOC ↑; spine types exist |
| M2 Exit | SCC edges reduced or event emit coverage ↑ |
| M3 Exit | `layer2_factor`↛`layer5_execution`; Policy sequence tests green |
| M4 Exit | ≥2 registries behind Host |
| M5 Exit | Runtime + decision replay present |
