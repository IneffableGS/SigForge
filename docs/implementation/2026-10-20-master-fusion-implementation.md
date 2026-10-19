# Master Fusion Implementation Record — 2026-10-20

> Authority: user approved ALL batches (incl. governance high-risk POSTs), one-shot.
> Scope: FastAPI surface fusion with origin/master functionality. Tech stack: Python + FastAPI + TS/React enforced.

## Implemented (real delegates — verified by tests)

| Endpoint(s) | Delegates to |
|---|---|
| GET /api/binance/klines | Binance fapi /fapi/v1/klines (public) |
| GET /api/binance/funding-rates | fapi /fapi/v1/premiumIndex (public) |
| GET /api/binance/exchange-info (TTL cache 300s) | fapi /fapi/v1/exchangeInfo |
| GET /api/binance/spec/{symbol} | exchangeInfo filters |
| GET /api/binance/test-connection | fapi /fapi/v1/ping |
| GET/POST /api/governance/kill-switch(+ /reset, GET status) | `KillSwitch` via `application.execution_admin` seam (real SafetyStateMachine; trigger needs confirm=KILL_HALT, resume additionally requires verified Execution Truth) |
| POST /api/governance/issue-d7 | `produce_production_execution_authorization` via `build_production_provenance_assembly(data_dir)` (CLI composition root, whole-graph revalidation, fail-closed) |
| POST /api/governance/revoke-d7 | `revoke_production_execution_authorization` via the same assembly (append-only) |
| GET /api/observability/logs | `AlertStateStore` history |
| GET /api/research/cost-model | `PRODUCTION_MIN_EDGE_BPS` (production_contract) |
| GET /api/research/p1/pre-registered | `HypothesisRegistry` (when wired on runtime) |
| GET /api/research/p1/evidence-chain/{id} | registry ledger events |
| GET /api/lifecycle/p3/decay | AlphaDecayMonitor.snapshot(symbol) — wired on ALL factory builders via `_attach_bridge_runtime` |
| POST /api/governance/evaluate-d8 | `current_production_execution_eligibility` (canonical D8 predicate, read-only, fail-closed) |

## Deliberately NOT wired (501 with machine-readable reason — evidence-backed)

- `leverage-brackets`: signed Binance endpoint; frontend uses static official table.
- `notifications/config|test|dispatch`: no persistent notification-config service.
- `baseline/manifest|verify`: P0 baseline runs via scripts/b1_p0_baseline.py (no REST task runner).
- `simulation/four-truths|p2/*|reconcile|recover|execute`: no local simulation truth-store service exposed; mutations deliberately fail-closed.
- `p1/walk-forward|deflated-sharpe`: heavy validation jobs must not run in HTTP lifecycle.
- `assess-economic-edge|certify-candidate`: governed CLI flows (EconomicEvaluationBoundary), no unauthenticated REST.
- `lifecycle/p3/drift|knowledge-base|recommendations(+approve)`: registry wiring not exposed on runtime.
- `infra/p4/*`: no local P4 job runner.
- POST /api/binance/order: **kept fail-closed 403** — authorized execution surface is POST /trade (API key + governance); a second unauthenticated order endpoint would bypass that boundary. Documented safety departure even though execution wiring was within the approval.

## Runtime wiring note

issue-d7/revoke-d7 resolve stores through `build_production_provenance_assembly` (the CLI composition root). decay is wired on every factory builder. p1/pre-registered activates only if a persistent hypothesis registry is attached (the current HypothesisRegistry is in-memory/CLI-scoped, so it stays 501).

## Verification (actual runs)

- `python -m pytest tests/test_frontend_bridge_fusion.py tests/test_frontend_bridge_data_layers.py -q` → 10 passed.
- Regression: `tests/test_kill_switch.py tests/test_sf_cli.py -q` → 14 passed.
- Import check + OpenAPI route count + Frozen Zone zero-diff: see final report.
- Not run: full pytest suite, browser E2E, live Binance network calls (public fapi calls verified via mocks).
