# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One user: the owner of SigForge, operating it on a local single-user deployment. They keep the frontend open on a desktop or laptop screen for long sessions to watch markets and accounts, run research, review evidence, and give the human approvals the system requires. (Confirmed 2026-11-07.)

## Product Purpose

SigForge is a crypto alpha operating system. The frontend is the owner's single window onto two separate tracks: research (data, replay, runs, measurement, evidence, claims, qualification, certification) and production (authority, decision, intent, risk checks, OMS, venue, truth). Success means the owner can read the true state of research, accounts and risk at a glance, and act deliberately, never by accident.

## Positioning

Research conclusions never authorize an order. Execution requires a persisted decision, valid production execution authorization, risk checks, an attempt, venue readiness and explicit human approval. The interface shows truth as truth: UNKNOWN, INSUFFICIENT and NOT_RUN never render as a pass, missing values show "--", and simulated or fixture data is always labelled as such.

## Operating Context

- Desktop browser on the owner's machine, served by Vite on :3000 (dev) or by the backend at /ui/react/; backend on :8000.
- Five workbenches: Trading & OMS cockpit, Research & hypothesis lab, Models & compute, Governance & audit, Settings & channels, plus a market-data overview.
- Interface languages: Simplified Chinese (default) and English, switchable at runtime.
- Long viewing sessions: market panels poll every few seconds, alerts and audit logs accumulate over the day.

## Capabilities and Constraints

- Frontend is display and request layer only. Business logic, data semantics, API contracts and trading permissions belong to the backend and must not change for visual reasons.
- Mainnet orders are never sent from the browser; only the backend `POST /trade` path with API key, authorization and HITL may place them.
- Simulated (paper/demo) results must always be visibly distinguished from execution truth.
- Up = green, down = red is the trading colour convention the owner reads by.
- Stack: React 19, Vite 6, Tailwind CSS 4, lightweight-charts, lucide-react icons.

## Brand Commitments

- Name: SigForge (product line "Alpha OS").
- Visual reference pinned by the owner for the 2026-11 redesign: calm.com, translated for a professional trading terminal, light theme primary. Its pages, components and artwork are not to be copied.

## Evidence on Hand

All data shown comes from the backend at runtime. There are no customers, testimonials or benchmark claims to present, and none may be invented.

## Product Principles

1. Truth before comfort: a calm surface must never soften a failing state, a missing value or a risk.
2. Deliberate action: anything that touches money, authority or approval is explicit, labelled and hard to trigger by accident.
3. Density with air: keep a trading terminal's information density while making long sessions restful to read.
4. Research and production stay visibly separate.
