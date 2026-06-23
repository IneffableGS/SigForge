# Phase 4 / 4.5 / 5 Roadmap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or executing-plans.

**Goal:** Extend SigForge beyond Phase 3 with regime-aware L2 routing, provider standardization, evaluation unification, MiroFish-lite 2.0, and product-facing API exports.

**Architecture:** Phase 4 adds L2 Regime Router + optional legs (Polymarket) + Freqtrade export without replacing L5. Phase 4.5 unifies L7 EvaluationLedger, strengthens L3.5/L4 debate, removes legacy 12-agent path. Phase 5 exposes trace replay and notebook export via FastAPI.

**Tech Stack:** Python 3.11+, SQLite, FastAPI, existing layer1–7 modules.

---

## Phase 4 — Open & Evolution

- Regime Router: `detect_regime_from_snapshot` + `config/sigforge_regime_models.yaml`
- OpenBB-style `DataProvider` protocol wrapping FRED/Frankfurter
- Freqtrade signal JSON export CLI
- Polymarket optional L2 event leg
- FinRL position experiment gated on ForecastStore size

## Phase 4.5 — Hardening

- EvaluationLedger SQLite unifying forecast/signal/outcome rows
- pytest baseline gate for walk-forward vs momentum
- L3.5 entity extraction in ScenarioEngine
- Optional LLM Debate citing L2/L3.5 numbers
- Remove legacy L4 12-agent orchestrator path

## Phase 5 — Product Surface

- `GET /trace/{id}/replay` API
- `POST /analyze/export/notebook` API
- `GET /dashboard` minimal HTML status page
