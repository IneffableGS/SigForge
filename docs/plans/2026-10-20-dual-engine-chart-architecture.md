# Engineering Plan: K-Line Charting Dual-Engine Architecture (Quant Pro + TradingView Pro)

> **Task Reference**: User Approval of "双模切换架构（Dual-Engine Mode）"  
> **Date**: 2026-10-20 UTC  
> **Status**: APPROVED & IMPLEMENTED  
> **Author**: SigForge Quantitative Engine Team

---

## 1. Context & Motivation

In previous design reviews, the user evaluated whether the Trading & OMS Cockpit K-line chart should completely replicate Binance's K-line tool or completely replicate TradingView's K-line tool.

The conclusion reached was:
- **SigForge Native Quant Pro Engine** excels at low latency, zero external network dependency, dynamic L1-L4 signal decomposition, customizable RSI/MACD sub-panels, and direct overlay with OMS active positions and HITL approval lines.
- **TradingView Advanced Chart Engine** provides the global gold standard for technical analysis: 80+ drawing pens (Fibonacci retracements, pitchforks, Gann boxes, long/short risk/reward rulers), 100+ indicator libraries, and Pine Script capability.

The user formally approved the **Dual-Engine Mode (双模切换架构)**.

---

## 2. Architecture Design

### 2.1 Engine Separation & Specialization
1. **Engine A: `Quant Pro (自研量化引擎)`**
   - High-performance responsive SVG/Canvas renderer.
   - Interactive zoom & pan dragging.
   - Integrated L1-L4 technical metrics: EMA 9, 21, 50, Volume.
   - Customizable sub-indicators: MACD (12, 26, 9) and RSI (14, 70, 30) with real-time parameter tweaking.
   - Zero latency, fully responsive to internal state.

2. **Engine B: `TradingView Pro (专业画线引擎)`**
   - Embedded TradingView Advanced Chart widget.
   - Connected directly to Binance USDⓈ-M Futures contracts (`BINANCE:{SYMBOL}USDT.P`).
   - Full suite of drawing tools, candlestick styles, chart templates, and technical indicators.
   - Automatic fallback to high-availability iframe if script loading is delayed.

### 2.2 Coordinated State Management
- **Symbol Synchronization**: When user selects any pair (BTC, ETH, SOL, DOGE, XRP, BNB...) in the header ticker bar or catalog modal, both engines immediately update to the corresponding Binance contract.
- **Timeframe Synchronization**: Timeframe changes (1m, 5m, 15m, 1h, 4h, 1d, 1w, 1M) are mapped and pushed to both engines.
- **User Preference Persistence**: Active engine choice (`quant` vs `tradingview`) is persisted in `localStorage` (`sigforge_chart_engine`).
