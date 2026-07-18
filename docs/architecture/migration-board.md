# SigForge Migration Board

> **Updated:** 2026-07-18 (M1 WP0 — design aligned)  
> **Phases:** M0–M5 per `SigForge_Migration_Plan.md` / `SigForge_Implementation_Plan.md`

## Phase status

| Phase | Name | Status |
|-------|------|--------|
| M0 | Architecture Foundation | **DONE** |
| M1 | Contract Layer | **IN PROGRESS** |
| M2 | Event Backbone | BLOCKED on M1 |
| M3 | Engine Boundary | BLOCKED on M2 |
| M4 | Plugin Host | BLOCKED on M3 |
| M5 | AI Evolution | BLOCKED on M4 |

## Naming

| Label | Meaning |
|-------|---------|
| Governance Phase 0 | Historical ADR bootstrap — completed earlier |
| Runtime Citizens Phase 1 | `Phase1_Runtime_Citizens_Plan.md` (ADR-0101–0106) — coordinates with Migration M1/M3 |
| Migration M0–M5 | Quant OS target migration |

## Gap → Phase

| Gap ID | Title | Phase | Status |
|--------|-------|-------|--------|
| P0-01 | OrderCommand | M1 | In Progress |
| P0-02 | Policy sequence | M3 (types M1) | Open |
| P0-03 | Portfolio engine | M3 | Open |
| P0-04 | OMS sole truth | M3 | Open |
| P0-05 | PolicyVerdict | M1 | In Progress |
| P0-06 | AI boundary hardening | M1 types + M5 runtime | In Progress |
| P0-07 | Outcome multi-quality | M1 | In Progress |
| P0-08 | Decision Ledger | M1 v0 + M2 projector | In Progress |
| P1-01…04 | Cognition contracts | M1 | In Progress |
| P1-05/06/10 | Events / Command / projection | M2 | Open |
| P1-07/11/12 | Risk split / TradingState / OMS-Exec | M3 | Open |
| P1-08 | Plugin Host | M4 | Open |
| P1-09 | Agent Runtime | M5 | Open |
| P2-* | Schema/DLQ/Replay/Fusion/… | M2 tail / M4 / M5 | Open |

## M0 findings (debt drivers)

| ID | Finding | Owner phase |
|----|---------|-------------|
| D-M0-01 | SCC across Control/Cognition/Execution/Evolution | M2–M3 |
| D-M0-02 | `layer2_factor` → `layer5_execution` | M3 |
| D-M0-03 | Missing spine contracts | M1 |
| D-M0-04 | `factory.py` god assembly | M2–M5 incremental |
| D-M0-05 | `workflow/bridge_paper` bypasses full pipeline | M3 + ADR-0009 |
| D-M0-06 | SignalBridge second book | M3 |

## ADR freeze (Target)

| ADR | Title | Status |
|-----|-------|--------|
| 0201 | Four Plane Architecture | Accepted (M0) |
| 0202 | Contract Spine Design | Accepted (M0) |
| 0203 | Event Driven Architecture | Accepted (M0) |
| 0204 | Plugin Host Architecture | Accepted (M0) |
| 0205 | AI Permission Boundary | Accepted (M0) |
| 0206 | OMS / Execution Separation | Accepted (M0) |
