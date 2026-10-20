# Engineering Plan: Strategy Alignment, Toast Timing, Truth Navigation & Model / Charting Evaluations

> **Task Reference**: User Prompt (2026-10-20)
> **Author**: SigForge Quantitative Engine Team
> **Status**: APPROVED & IMPLEMENTED
> **Target Date**: 2026-10-20 UTC

---

## 1. Problem Statement & Scope

### 1.1 Formulate TradeIntent Toast Duration Adjustment
- **Problem**: The transition toast for `Formulate TradeIntent` in `DecisionCouncil.tsx` was displayed for 1500ms before navigating to execution. User requested adjustment to 2000ms to allow sufficient visual confirmation of intent parameters (direction, leverage, position size).
- **Scope**: Adjust auto-dismiss and navigation `setTimeout` from 1500ms to 2000ms; add clear timing feedback in the toast message.

### 1.2 Decision Council Stance Discrepancy & Strategy Divergence
- **Problem**: During user testing, when 4 Seats Council deliberated a `STRONG SHORT` stance, clicking "Draft Intent" resulted in the HITL approval banner displaying `Target: BUY`.
- **Root Cause Analysis**:
  1. In `src/App.tsx`, lines 220-227, the "Draft Intent" button in the Cockpit Overview card directly called `generateTradeIntent('BUY')` without checking the council consensus or seat direction!
  2. In `src/components/CommandConsole.tsx`, line 72, the `trade` command also hardcoded `generateTradeIntent('BUY')`.
  3. In `DecisionCouncil.tsx`, line 110, `compositeScore >= 0` evaluated to `'BUY'` even when `overallStance` was `SHORT` (e.g. edge case with floating score ~0.00).
  4. In `ExecutionPanel.tsx`, default manual intent formulation direction was statically initialized to `'BUY'`.
- **Scope**:
  - Implement dynamic target direction resolution in `App.tsx`, `DecisionCouncil.tsx`, `CommandConsole.tsx`, and `ExecutionPanel.tsx`.
  - Priority chain: `latestAnalysis.executionIntent.side` -> `councilConsensus.overallStance` -> `councilConsensus.compositeScore` -> `agentSeats` weighted voting.
  - Dynamically style the "Draft Intent" button in `App.tsx` (`Draft SELL Intent` in rose vs. `Draft BUY Intent` in cyan).

### 1.3 TimesFM Series Model Evaluation & Quant Complementarity
- **Problem**: User asks whether all models in the TimesFM series (TimesFM-1, TimesFM-2, TimesFM-2.5, TimesFM-3) should be introduced into SigForge, how TimesFM benefits quantitative trading, and how it complements existing models (Kronos, Chronos-Bolt, Jev).
- **Scope**: Provide comprehensive quantitative, architecture, and resource-tradeoff analysis; document model characteristics, benchmark metrics, frequency domains, and multi-model ensemble matrix.

### 1.4 Top Header Positions Pill Navigation Verification
- **Problem**: User reported that clicking `[ Positions: X/3 | Unrealized PnL: $Y ➔ ]` at the top of the page should jump directly to "OMS Truth Ledger: Active Positions (0)".
- **Root Cause**: The button only changed `activeTab` to `'trading'` and `tradingSubTab` to `'execution'`, but left the viewport at the top of the Execution tab rather than scrolling to the Active Positions ledger.
- **Scope**:
  - Assign `id="oms-truth-active-positions"` to the Active Positions table container.
  - Enhance `onNavigateToExecution` to scroll `#oms-truth-active-positions` smoothly into view and apply an animated highlight pulse ring.

### 1.5 K-Line Charting Tool Evaluation: Full Binance Replication vs. Full TradingView Replication
- **Problem**: User requested comparative feasibility evaluation on whether the Trading & OMS Cockpit K-line chart can completely replicate Binance's K-line tool or completely replicate TradingView's K-line tool.
- **Scope**: Provide an in-depth technical comparison covering rendering engines, WebSocket protocols, proprietary API limitations, licensing models, latency, and integration with SigForge's L1-L4 decision bands and OMS preview lines.

---

## 2. Implementation Steps

1. **Phase 1: Toast Duration & UI Feedback** (`src/components/DecisionCouncil.tsx`)
2. **Phase 2: Strategy Alignment & Dynamic Stance Resolution** (`src/App.tsx`, `src/components/DecisionCouncil.tsx`, `src/components/CommandConsole.tsx`, `src/components/ExecutionPanel.tsx`)
3. **Phase 3: Precise Header Navigation & Viewport Scroll** (`src/components/Header.tsx`, `src/components/ExecutionPanel.tsx`, `src/App.tsx`)
4. **Phase 4: TimesFM Series Architectural Evaluation** (`docs/architecture/timesfm-series-quant-evaluation.md`)
5. **Phase 5: K-Line Charting Tools Comparative Study** (`docs/architecture/kline-charting-binance-vs-tradingview-evaluation.md`)
6. **Phase 6: Compilation, Linting & Verification** (`compile_applet`, `lint_applet`)
