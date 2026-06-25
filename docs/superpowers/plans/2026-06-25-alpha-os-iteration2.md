# Alpha OS Iteration 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or executing-plans.

**Goal:** 补齐 Iteration 1 遗留：`AlphaDecayMonitor` 真实滚动 IC、`admin execution-gap`、decay 接入 AlphaGate、`admin alpha-optimize` 权重调优门控。

**Architecture:** 从 SignalStore 计算 hit_rate-0.5 作为 decay；从 EvaluationLedger execution_gap 条目生成明细报告；从 ledger live_alpha 重建 Evaluation 供 RegimeWeightOptimizer 使用。

**Spec:** `docs/superpowers/specs/2026-06-25-alpha-os-dual-engine-design.md` §5.3, §5.4

---

## Tasks

- [x] Task I2-1: AlphaDecayMonitor + SignalStore window query + factory wire
- [x] Task I2-2: execution_gap report + `admin execution-gap`
- [x] Task I2-3: `admin alpha-optimize [--apply]` + alpha-report decay section
- [x] Task I2-4: Tests + README
