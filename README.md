# SigForge — Crypto Alpha Operating System (React SPA)

**SigForge** is an AI-native quantitative cryptocurrency Alpha Operating System rewritten as a modern, high-performance React application on Vite and Tailwind CSS. It encapsulates the full four-plane quantitative trading lifecycle: **Cognition (L0–L4)**, **Policy & Execution (L5 Frozen Zone)**, **Alpha Evolution (L7)**, and **Control**.

---

## ⚡ Core Architecture & Planes

1. **Cognition Plane (L0–L4)**:
   - **L1 DataHub**: Real-time tick, 15m/1h/4h/1d OHLCV, 8h perpetual funding rate, open interest (OI) dynamics, liquidation cascade detection, and basis spreads (spot vs perp).
   - **L2 Forecast Engine**: Multi-horizon directional forecasting (1h, 4h, 12h, 24h expected return in basis points).
   - **L3 Research & Narrative Radar**: Scenario simulation, crypto Tier-A RSS intelligence, ETF flows, and macroeconomic triggers.
   - **L4 Decision Council**: Quorum-based deliberation across 4 autonomous agents (`trend_follower`, `funding_carry`, `onchain_flow`, `macro_sentiment`) with weighted scoring and regime detection (`trending`, `ranging`, `high_volatility`, `event_risk`).

2. **Policy & Execution Plane (L5 Frozen Zone)**:
   - **ADR-0002 / ADR-0205 Anti-Drift Invariant**: AI models produce advice only and cannot directly execute trades.
   - **Hard Sizing Truth (PortfolioEngine)**: Absolute 8.0% account equity cap, 3 open positions maximum, 3x isolated leverage limit, and $5,000 USDT notional hard cap.
   - **Human-In-The-Loop (HITL) Gate**: Single-winner cryptographic approval token (`approval_id`) with 600-second timeout, drift checks, and confirmation workflows.
   - **Order Management System (OMS)**: Authoritative state machine for active positions, order fills, mark-to-market unrealized PnL, and protective stops (ATR-based SL/TP).
   - **Safety Controls**: Instant Kill Switch and Emergency Flatten protocols with automatic degradation and reconciliation.

3. **Evolution Plane (L7)**:
   - **AlphaScorecard**: Single source of truth for alpha performance (Information Coefficient IC, IC_IR, Net Edge bps, OOS Sample Count, Sharpe Ratio, Max Drawdown, Calmar Ratio, Stability, and Half-life decay).
   - **ADR-0514 Governance Gates**: Deterministic invariants requiring $\ge 22.0\text{ bps}$ net edge and $\ge 50$ out-of-sample forward observations before stage promotion (`backlog` $\rightarrow$ `validating` $\rightarrow$ `passed` $\rightarrow$ `shadow` $\rightarrow$ `small_capital` $\rightarrow$ `production`).

---

## 🚀 Getting Started

### Prerequisites
- Node.js 22+
- npm 10+

### Development Server
```bash
npm install
npm run dev
```
The application will launch on `http://0.0.0.0:3000`.

### Production Build
```bash
npm run build
npm run preview
```

---

## 🛠️ Interactive Features
- **Interactive Candlestick & Volume Canvas**: Real-time candle charts with MA20 trendlines, MA50 baselines, and a 14-period RSI sub-panel.
- **Decision Council Deliberator**: Real-time deliberation progress with tool trace inspector (execution latency in milliseconds and return payload).
- **TradeIntent Formulator & Simulator**: Draft and execute orders with real-time PortfolioEngine verification across Paper, Binance Demo Trading, and Mainnet Live modes.
- **Interactive SigForge CLI Console**: Direct browser terminal executing `sig-forge analyze`, `sig-forge ask`, `sig-forge forecast-walkforward`, and `sig-forge admin ops-gate`.
- **System Audit Trail**: Complete immutable event log across Cognition, Policy, Execution, and Evolution planes with JSON export.
