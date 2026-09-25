# Real-Live Convergence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将已关闭的 C06/C07 与已批准的 C08 application ingress 接入真实 live/testnet caller，同时让 legacy strategy producer 在生产模式 fail-closed。

**Architecture:** 复用现有 `ProductionProvenanceAssembly`、`StrategyDecisionToTradeIntentAdapter`、`ProductionCanonicalTradeIntentGate` 与 `ProductionExecutionAuthority`。生产 caller 只消费显式、已持久化、可反向解析的 `strategy_decision_id`；缺失或无法解析时拒绝，不合成 Candidate、Certification 或 Authority。

**Tech Stack:** Python 3、Pydantic、现有 SigForge application factory、pytest。

**Spec:** `C:\Users\LBW_R\.codex\attachments\d1289083-6e90-49fa-928c-b00fa3506355\已粘贴的文本.txt`

## Global Constraints

- M2 Evidence Boundary、Candidate identity、EvidencePackage fingerprint、C06/C07/C07-R semantics、Frozen Zone、`REAL_TRADING_ELIGIBLE` 不变。
- 不新增 legacy-to-canonical mapping，不创建 synthetic Candidate/Certification/Authority。
- 不执行 Binance/Mainnet 资金动作。
- 所有命令使用 `rtk` 前缀；保留既有 dirty/untracked workspace。

### Task 1: Canonical production caller wiring

**Files:**
- Modify: `src/sigforge/application/production_provenance_assembly.py`
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/trade_service.py`
- Test: `tests/test_real_live_convergence_wiring.py`

**Interfaces:**
- `ProductionProvenanceAssembly` exposes a `StrategyDecisionToTradeIntentAdapter`.
- `SigForgeApp` exposes the adapter for live/testnet callers.
- `TradeService.trade(..., strategy_decision_id: str | None = None)` uses the canonical adapter in live/testnet and rejects missing IDs.

- [ ] **Step 1: Write failing tests** for factory exposure, missing-ID fail-closed behavior, and canonical adapter invocation.
- [ ] **Step 2: Run focused tests and verify failure.**
- [ ] **Step 3: Implement the smallest application-layer wiring using the existing stores/resolvers.
- [ ] **Step 4: Run focused tests and existing C06/C07/C08 regressions.**

### Task 2: Boundary verification and convergence evidence

**Files:**
- Modify: `tests/test_authority_adversarial_audit.py`
- Create: `docs/audits/2026-09-23-real-live-convergence-status.md`

**Interfaces:**
- Static audit asserts production mode does not invoke `StrategyIntentResolver`.
- The status report records the real mainline, remaining empty-authority and Mainnet blockers, and verification evidence.

- [ ] **Step 1: Add regression assertions for legacy producer isolation.**
- [ ] **Step 2: Run focused, affected, governance, compile, diff, Frozen Zone and eligibility checks.**
- [ ] **Step 3: Write evidence-backed status report without claiming Mainnet readiness.**
