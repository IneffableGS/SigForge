# HG-BORROW-1025 — Ideas borrowed from Hyper Insight (hyper.akooi.com)

> **Type:** Governance decision record (materialization of a session-level owner decision) + implementation authorization
> **Date (UTC):** 2026-10-25
> **Change Ledger:** CHG-2026-10-023
> **Status:** **APPROVED** — owner decision, 2026-10-25, verbatim: “借鉴项全部批准执行，但要逐一执行”
> **approved_by:** IneffableGS (repository owner). Drafted by an AI assistant, which only records the decision.
> **Source:** review of hyper.akooi.com (Hyper Insight, companion site of the open-source Hyper Alpha Arena) — menus 钱包 / 策略 / 信息链 — from its public front-end bundle and read-only endpoints (`/api/info-chain/snapshot`, `/api/strategy-radar/regime-states`), 2026-10-25.
> **Out of scope (unchanged):** Frozen Zone paths; protected thresholds (22/50/200/35/3) and `PRODUCTION_MIN_EDGE_BPS`; D7 / C06–C08 / HITL; any real order; promotion stages. Nothing below authorizes trading.

## Approved items (implemented one at a time, each in its own PR)

| # | Item | Scope | Boundary |
| --- | --- | --- | --- |
| 1 | Data-source health matrix | Periodic key-free probe of every external L1 source (P50/P95 latency, availability, last success, status), local collector freshness, `GET /api/data-sources/health`, a panel in the Data Layers view, scheduled task `SigForge-Source-Health` (every 30 min). | Observation only: not a gate. Keyed sources are `NOT_PROBED` (probes never read or send credentials); no recent probe = `UNKNOWN`, never `OK`. |
| 2 | Regime state board | Per-symbol current regime with indicators, confidence, an explicit invalidation condition and a warm-up (insufficient history) state, from the existing regime labeling; invalidation also stated in analyze reports. | Research / advisory display; never authorizes an intent or an order. Insufficient data is shown as such. |
| 3 | Hyperliquid wallet positioning | New point-in-time collector of public Hyperliquid positioning (large / top wallets, aggregated per asset), then a pre-registered hypothesis before any use as a factor. | Data only until the hypothesis passes the research chain; selection by realized PnL must be point-in-time (no look-ahead / survivorship). |

## Not borrowed

- Copying a strategy card or prompt into an execution platform: it bypasses qualification, certification and human approval. At most a card may become a hypothesis draft in the registry.
- Equity-market layers (A-share / US 13F interpretation) and paid on-chain labeling (Nansen, Arkham): outside the crypto mainline.
