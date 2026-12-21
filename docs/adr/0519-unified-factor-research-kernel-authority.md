# ADR-0519: Unified Factor Research Kernel Authority & Dual-Mode Compatibility

- **Status**: Accepted (M-1 Governance Baseline, 2026-12-17)
- **Scope**: Research Data Warehouse, Factor Library, Factor Research Engine, API Routing (`server.ts` ↔ Python `src/sigforge/`)
- **Supersedes / Relates to**: ADR-0201 (Four-Plane Architecture), ADR-0513 (Real Factor Panel Measurement Acceptance), ADR-0515 (Truth Invariant Provenance Contracts), ADR-0517 (Qualification Consumption Semantic Boundary)

---

## 1. Context & M-1 Baseline Findings (`FACT`)

An audit of the `/app/applet` runtime container versus the full SigForge repository baseline (`DESIGN.md`, `PRODUCT.md`, `CLAUDE.md`, `pyproject.toml`, `config/research/discovery/factor_library.json`) established:

1. **Root Cause of Missing Python Research Core**: The absence of `src/sigforge/`, `.git/`, `tests/`, `.venv/`, `data/research/universe100/derivatives.db`, and `data/universe/binance_index20_v1.json` in `/app/applet` is a **deployment/workspace packaging boundary**, NOT a capability absence in the full SigForge host repository (`D:\SigForge`, branch `integrated`).
2. **Existing Full-Repo Assets (Verified via `DESIGN.md` & `config/research/`)**:
   - Python `src/sigforge/` already implements `layer0_universe/`, `layer1_data/`, `research_data/`, `layer2_factor/` (`research_panels.py`, `portfolio_backtest.py`), `layer7_evolution/research/` (`purged_cv.py`, `bootstrap.py`, `data_hygiene.py`, `weekly_backtest.py`, `index20_pit_trend.py`), and `api/bridge_research_catalog.py`.
   - `config/research/discovery/factor_library.json` (`U100-FACTOR-LIBRARY`, declared `2026-11-05` under `HG-UNIVERSE-DISCOVERY-1105`) already contains 16 immutable declared factor entries.
   - `docs/registries/data_usage.json` records prior usage of historical price (`PRICE-EARLY-RESEARCH`, `DISCOVERY-WEEKLY-U100-PRICE`, `S5-ML-GBM-1W-PRICE` through `2026-11-01`) and funding series, prohibiting historical price data from masquerading as an untouched confirmatory Holdout.
3. **Standalone Applet Runtime Assets (`/app/applet`)**:
   - Node.js `v22.24.0` + Express/Vite (`server.ts` + `server/*.ts`) owns real-time Binance USDⓈ-M market data, L2 order book streaming, Market Intelligence Workbench, AI Strategy Builder, `sigforge.backtest_engine.v2.1`, `researchContracts.ts`, and `experimentRegistry.ts`.
   - Python `3.11.2` is present in `/app/applet` with stdlib only (`sqlite3`, `math`, `json`, `zipfile`, `hashlib`, `csv`), without `numpy`/`pandas`/`scipy`/`statsmodels`.
   - Public network access to `https://data.binance.vision/` (monthly historical USDⓈ-M klines, funding rates, mark/index klines, including delisted `SETTLING` contracts) and `https://fapi.binance.com/fapi/v1/exchangeInfo` (659 USDT perpetuals: 517 `TRADING` + 142 `SETTLING`) is verified operational.

---

## 2. Decision: Authoritative Ownership Matrix (Dual-Mode with Single Canonical Authority)

We adopt **Option 3 (Dual-Mode Execution under Shared Versioned Contracts with Single Authoritative Ownership per Capability)**, explicitly rejecting any attempt to rebuild or usurp the canonical Python research/certification core in TypeScript:

| Capability Domain | Canonical Authoritative Owner (Full Host Repo) | Standalone Node Runtime Role (`/app/applet` without `SIGFORGE_API_TARGET`) | Conflict / Split-Brain Guard |
|---|---|---|---|
| **Historical Data Warehouse & Official PIT Universe Certification** | **Python** (`src/sigforge/research_data/`, `data/research/universe100/derivatives.db`, `data/universe/binance_index20_v1.json`) | Partitioned local Binance Data Vision archive (`data_runs/research_archive/binance_usdm_v1/`) with real delisted contracts, explicitly labeled `PARTIAL_PIT_ARCHIVE_EXPLORATORY` | Never claims `OFFICIAL_INDEX20_CERTIFIED`; fails closed when archive is absent; never mixes REST fallback into locked snapshots |
| **Unified Factor Mathematical Specification** | **Shared Versioned Contract** (`config/research/unified_factor_research_contract.v1.json`) | Consumes the exact same contract file | Both Python and Node must conform to contract formulas within explicit numerical tolerance (`<= 1e-6` continuous values, `>= 0.999` rank correlation) |
| **Factor Library & Factor Research Computation** | **Python** (`layer2_factor/` + `api/bridge_research_catalog.py`) | Standalone exploratory engine (`server/factors/factorLibrary.ts`, `factorResearchEngine.ts`) executing the shared contract when `SIGFORGE_API_TARGET` is unset | Proxy-first routing: when `SIGFORGE_API_TARGET` is set, `/api/research/factors*` forwards to Python authoritative kernel |
| **Multi-Factor Model & Portfolio Backtest (Exploratory)** | **Python** (`weekly_backtest.py`, `shared_capital_portfolio.py`) for canonical incubation; **Node** (`strategyBacktestEngine.ts` v2.1) for interactive builder | Interactive exploratory backtesting (`OFFLINE_RESEARCH_ONLY`) | Strictly segregated from `S1/S2/S4` and production authority |
| **Experiment Registry & Confirmatory Evidence** | **Python** (`exploration_ledger.jsonl`, `docs/registries/confirmatory_tests.json`) | Local exploratory ledger (`server/experimentRegistry.ts` → `data_runs/research_registry/`) | Distinguishes `rawRecords`, `effectiveIndependentTrials`, and `comparableReturnSeriesCount`; never mutates `docs/registries/*` |
| **Research Qualification & Production Authority** | **Python + Human Gate** (`layer7_evolution/`, `layer5_execution/` Frozen Zone) | **FORBIDDEN** (`FORBIDDEN_OFFLINE_RESEARCH_ONLY`) | Zero execution endpoints; Kill Switch remains `503 LIVE_OMS_ISOLATED` |
| **Real-Time Market Data, L2 Order Book & Market Screener** | **Node** (`server.ts`, `binanceMarketData.ts`, `binanceOrderBook.ts`, `marketIntelligenceEngine.ts`) | **Node** (Authoritative for live UI observation) | Read-only observation & one-way research handoff only |

---

## 3. Compatibility & Anti-Split-Brain Rules

1. **Proxy-First Governance**: In `server.ts`, if `SIGFORGE_API_TARGET` is configured and reachable, `/api/research/factors`, `/api/research/factors/:id`, and `/api/models/experiments` MUST delegate to the authoritative Python backend rather than serving divergent local exploratory state.
2. **Honest Standalone Provenance**: In standalone mode (when `SIGFORGE_API_TARGET` is empty), endpoints served by Node MUST include explicit provenance fields (`runtime_mode: "STANDALONE_NODE_EXPLORATORY"`, `authoritative_kernel_attached: false`, `pit_status`) and MUST NOT fabricate Python certification or return empty arrays to hide missing Python endpoints. Unimplemented Python governance/authoring endpoints continue to return structured `503 PYTHON_BACKEND_NOT_ATTACHED` with remediation guidance.
3. **Immutable Historical Records**: `config/research/discovery/factor_library.json` (`U100-FACTOR-LIBRARY`), `docs/registries/confirmatory_tests.json`, and `docs/registries/data_usage.json` are strictly read-only. New CS-MFMT factors are declared in `config/research/unified_factor_research_contract.v1.json` without mutating historical entries.
4. **Blocked Host Workstreams**: Direct edits to `src/sigforge/`, host SQLite migrations, host `pytest`, `python -m sigforge.governance check`, and `.git` branch merges remain explicitly `BLOCKED` inside `/app/applet` and require host synchronization.
