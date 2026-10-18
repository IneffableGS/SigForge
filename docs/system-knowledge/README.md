# SigForge System Knowledge Base

Welcome to the SigForge Autonomous Crypto Alpha Operating System knowledge repository.

## Architecture Layers & Systems

- **Layer 0**: Authoritative Market Ingestion & Precision Engine (`BinanceService`, `DecimalPrecisionEngine`, `BinanceMetadataRegistry`)
- **Layer 1-3**: Real Cognition Pipeline (`DecisionPipelineService`: Binance Live OHLCV Ingestion, Microstructure factors, Realized Volatility Percentiles, Multi-Hypothesis Quantitative Factor Engines)
- **Layer 4**: Dynamic Regime-Adaptive Council Consensus (Trend Follower, Funding Carry, Flow & Microstructure, Risk Sentinel with dynamic regime-normalized weights, and hard DecimalPrecision sizing)
- **Layer 5**: Order Management System & Hard Sizing Truth (`ExecutionTruth`, `PortfolioEngine`, `DecimalPrecisionEngine` strictly snapping down to stepSize)
- **Layer 6**: Governance & Policy Plane (ADR-0002 AI No-Direct Execution, C07 Intent Signing, C08/D8 HITL Signoff, Fail-Closed Kill Switch)
- **Layer 7**: Research, Model Registry & Alpha Lifecycle Evolution (`ResearchEvidenceService`, `ModelRegistryService`, `ComputeInfraService`, `NotificationService`)

## Frontend 5 Workbenches Architecture (Phase 3)

1. **Trading & OMS Cockpit**: Candlestick charts, real-time Binance funding rate tracker, L1-L4 Cognition Pipeline launcher & HUD, Quorum Consensus card, Active Positions truth, and Interactive CLI Console.
2. **Research & Hypothesis Lab**: Alpha validation evidence, Point-in-Time (PIT) dataset manifests, Strategy Lifecycle Registry (L7), and Market Radar.
3. **Models & Compute Engine**: AAAI 2026 Kronos & Chronos-Bolt benchmark evaluation suite, ONNX artifact lineage, and Worker Pool telemetry.
4. **Governance & Audit Center**: D7 Authorizations, cryptographic audit trail with SHA-256 intent hashes, controlled simulations, and WAL economic ledger.
5. **Settings & Channel Center**: Real-time Binance API & server connectivity diagnostics, SMTP email configuration, Feishu/Lark Webhook alerts with 5-minute deduplication, and credential masking (`********`).

## Core Invariants & Operating Truths

1. **ADR-0002**: AI has no direct execution privileges. All orders require a cryptographically traceable `TradeIntent` with deterministic checks.
2. **ADR-0514**: Research Alpha Validity Claim Gate. Zero alpha claims pass without Walk-Forward validation, Point-In-Time (PIT) dataset manifest, and 22.0 bps net edge over the 18.1 bps friction floor. Research gates are research claim falsification mechanisms and NOT production execution preconditions (see doc 41).
3. **Decimal Precision Invariant**: All order quantities must be snapped strictly downward (Floor) to `stepSize`. Prices snap directionally to `tickSize`. MinNotional must be verified before external network dispatch.
4. **Unified Notifications & Alerts**: All critical system state changes (Degraded state, Kill Switch, Trade Execution, Model Falsification) aggregate through `NotificationService` to Email and Feishu/Lark webhooks with 5-minute deduplication.
5. **CLI & E2E Truth**: The `sf` / `sigforge` CLI provides native terminal observability and operations (`sf analyze`, `sf gate status`, `sf risk kill`, `sf status`, `sf benchmark`, `sf symbols`).
6. **L1-L4 Cognition Pipeline Responsiveness**: The "Run L1→L4" trigger immediately opens the interactive `CognitionPipelineModal` HUD with live 4-step progress animation, decomposing L1 Market Ingestion, L2 Feature Engineering, L3 Factor Engines, and L4 Dynamic Regime Quorum.
