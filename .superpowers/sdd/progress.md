# SDD Progress Ledger — Native Shadow / Testnet / Small-Capital Live
Started: 2026-07-20
Plan: docs/superpowers/plans/2026-07-20-native-shadow-testnet-live.md
Design: docs/superpowers/specs/2026-07-20-native-shadow-testnet-live-design.md
Branch: feat/native-shadow-testnet-live
Worktree: D:\SigForge\.worktrees\native-shadow-testnet-live
Base: b6df294
HEAD: (see git log)

## Tasks
- WP-A: complete (A1..A4) — Dry Run mode, factory, submit guard, CLI
- WP-B: pending — Native alpha projection + Sample Quality
- WP-C: pending — Emergency + phased ops_gate + capital limits
- WP-D: pending — Runbook + Checklist + P0 demotion

## WP-A commits
- A1: 4f6303e TradingMode.DRY_RUN + validator
- A2: 614fa7b build_dry_run_app
- A3: 1270d97 pipeline dry_run submit deny
- A4: (latest) CLI --shadow-dry-run

## Global Constraints (held)
- Single spine; flags default OFF; G01-B/PEW T0
- No new Risk Engine / Runner / Dashboard / Phase3
